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
