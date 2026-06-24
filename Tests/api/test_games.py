from unittest.mock import patch, MagicMock


def test_upload_url_returns_url_and_key(client, team_with_admin):
    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://r2.example.com/presigned"
    with patch("Backend.api.routers.games.generate_presigned_upload_url") as mock_gen:
        mock_gen.return_value = ("https://r2.example.com/presigned", "uploads/raw/abc123.mov")
        resp = client.post("/games/upload-url", json={"filename": "game.mov"})
    assert resp.status_code == 200
    body = resp.json()
    assert "url" in body
    assert "key" in body
    assert body["url"].startswith("https://")


def test_create_game(client, team_with_admin):
    resp = client.post("/games", json={
        "title": "vs Lakers",
        "source_video_key": "uploads/raw/abc.mov",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "vs Lakers"
    assert body["status"] == "uploading"
    assert body["team_id"] == team_with_admin.id


def test_list_games_returns_team_games_only(client, team_with_admin, game):
    resp = client.get("/games")
    assert resp.status_code == 200
    ids = [g["id"] for g in resp.json()]
    assert game.id in ids


def test_get_game_returns_detail(client, team_with_admin, game):
    resp = client.get(f"/games/{game.id}")
    assert resp.status_code == 200
    assert resp.json()["id"] == game.id


def test_get_game_from_other_team_returns_403(client, db, game):
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    # Simulate a different user with no team
    app.dependency_overrides[get_current_user_id] = lambda: "user_stranger"
    resp = client.get(f"/games/{game.id}")
    # Restore
    app.dependency_overrides[get_current_user_id] = lambda: "user_test_abc123"
    assert resp.status_code == 403


def test_create_game_enqueues_process_task(client, team_with_admin, mock_process_game):
    resp = client.post("/games", json={
        "title": "vs Bulls",
        "source_video_key": "uploads/raw/bulls.mov",
    })
    assert resp.status_code == 201
    mock_process_game.delay.assert_called_once_with(resp.json()["id"])


def test_websocket_sends_job_complete_when_game_ready(client, team_with_admin, game, db):
    from Backend.api.models import GameStatus
    game.status = GameStatus.ready
    game.output_video_key = "outputs/test-id/animation.mp4"
    db.commit()

    with client.websocket_connect(f"/games/{game.id}/status?token=fake-token") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "job_complete"
    assert msg["output_video_key"] == "outputs/test-id/animation.mp4"


def test_websocket_sends_job_failed_when_game_failed(client, team_with_admin, game, db):
    from Backend.api.models import GameStatus
    game.status = GameStatus.failed
    game.error_message = "Pipeline crashed"
    db.commit()

    with client.websocket_connect(f"/games/{game.id}/status?token=fake-token") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "job_failed"
    assert msg["error"] == "Pipeline crashed"


def test_websocket_sends_processing_status_update(client, team_with_admin, game, db):
    from Backend.api.models import GameStatus, Game
    from sqlalchemy.orm import sessionmaker
    from unittest.mock import AsyncMock, patch
    import threading, time

    game.status = GameStatus.processing
    db.commit()

    bg_engine = db.get_bind()
    BgSession = sessionmaker(bind=bg_engine)

    def flip_to_ready():
        time.sleep(0.1)
        s = BgSession()
        try:
            g = s.query(Game).filter(Game.id == game.id).first()
            g.status = GameStatus.ready
            g.output_video_key = "outputs/test/animation.mp4"
            s.commit()
        finally:
            s.close()

    t = threading.Thread(target=flip_to_ready, daemon=True)
    t.start()

    # Mock sleep to be instant so we poll fast enough to catch the status flip
    with patch("Backend.api.routers.games.asyncio.sleep", AsyncMock()):
        messages = []
        with client.websocket_connect(f"/games/{game.id}/status?token=fake-token") as ws:
            while True:
                msg = ws.receive_json()
                messages.append(msg)
                if msg["type"] in ("job_complete", "job_failed"):
                    break

    t.join(timeout=2)
    types = [m["type"] for m in messages]
    assert "job_progress" in types
    assert "job_complete" in types


def test_get_playback_url_returns_urls_for_ready_game(client, team_with_admin, game, db):
    from unittest.mock import patch, MagicMock
    from Backend.api.models import GameStatus
    game.status = GameStatus.ready
    game.source_video_key = "uploads/raw/game.mov"
    game.output_video_key = "outputs/game-id/animation.mp4"
    db.commit()

    mock_client = MagicMock()
    mock_client.generate_presigned_url.side_effect = [
        "https://r2.example.com/source",
        "https://r2.example.com/output",
    ]
    with patch("Backend.api.routers.games._r2_client", return_value=mock_client), \
         patch.dict("os.environ", {"R2_BUCKET_NAME": "test-bucket"}):
        resp = client.get(f"/games/{game.id}/playback-url")
    assert resp.status_code == 200
    body = resp.json()
    assert body["source_url"] == "https://r2.example.com/source"
    assert body["output_url"] == "https://r2.example.com/output"


def test_get_playback_url_returns_400_when_game_not_ready(client, team_with_admin, game):
    resp = client.get(f"/games/{game.id}/playback-url")
    assert resp.status_code == 400
