import os
import pytest
from unittest.mock import patch, MagicMock
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from Backend.api.database import Base
from Backend.api.models import Game, GameStatus, Team, TeamMember, TeamRole
from datetime import datetime, timezone

os.environ.setdefault("R2_BUCKET_NAME", "test-bucket")
os.environ.setdefault("R2_ENDPOINT_URL", "https://placeholder.r2.dev")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "x")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "x")

TEST_DB_URL = "sqlite:///./test_worker.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(autouse=True)
def reset_db():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def db():
    s = TestSession()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def game(db):
    team = Team(name="Test", slug="test")
    db.add(team)
    db.flush()
    g = Game(
        team_id=team.id,
        title="Test Game",
        source_video_key="uploads/raw/test.mov",
        status=GameStatus.uploading,
    )
    db.add(g)
    db.commit()
    db.refresh(g)
    return g


def test_process_game_sets_status_ready_on_success(game):
    with (
        patch("Backend.worker.tasks.download_from_r2"),
        patch("Backend.worker.tasks.upload_to_r2"),
        patch("Backend.worker.tasks.run_pipeline"),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.status == GameStatus.ready
    assert updated.output_video_key is not None


def test_process_game_sets_status_failed_on_pipeline_error(game):
    with (
        patch("Backend.worker.tasks.download_from_r2"),
        patch("Backend.worker.tasks.upload_to_r2"),
        patch("Backend.worker.tasks.run_pipeline", side_effect=RuntimeError("ROBOFLOW_API_KEY not set")),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        with pytest.raises(RuntimeError):
            process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.status == GameStatus.failed
    assert "ROBOFLOW_API_KEY" in updated.error_message


def test_process_game_exits_cleanly_when_game_not_found():
    with patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()):
        from Backend.worker.tasks import process_game
        process_game("nonexistent-id")  # must not raise


def test_process_game_end_to_end_stores_real_output(game, synthetic_video, mock_detection):
    # End-to-end with fakes: R2 download drops the synthetic clip, the REAL
    # run_pipeline processes it (detection mocked), and R2 upload captures the
    # stored output. Proves download -> process -> store wiring with the real
    # pipeline + KeypointHomographyEstimator.
    import shutil
    captured: dict = {}

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    def fake_upload(src, key):
        captured["key"] = key
        captured["size"] = os.path.getsize(src)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2", side_effect=fake_upload),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()

    assert updated.status == GameStatus.ready
    assert updated.output_video_key == f"outputs/{game.id}/animation.mp4"
    assert captured["key"] == f"outputs/{game.id}/animation.mp4"
    assert captured["size"] > 0


def test_should_write_progress_throttles():
    from Backend.worker.tasks import _should_write_progress
    assert _should_write_progress(0.02, 0.0) is True      # >= 1% step
    assert _should_write_progress(0.005, 0.0) is False     # < 1% step
    assert _should_write_progress(1.0, 0.999) is True      # always write completion


def test_process_game_sets_progress_to_one(game, synthetic_video, mock_detection):
    import shutil

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2"),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.progress == 1.0


def test_process_game_sets_thumbnail_key(game, synthetic_video, mock_detection):
    import shutil
    keys: list[str] = []

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    def fake_upload(src, key):
        keys.append(key)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2", side_effect=fake_upload),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.thumbnail_key == f"thumbnails/{game.id}.jpg"
    assert f"thumbnails/{game.id}.jpg" in keys


def test_process_game_ready_even_if_thumbnail_fails(game, synthetic_video, mock_detection):
    import shutil

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2"),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
        patch("Backend.worker.tasks.extract_frame", return_value=False),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.status == GameStatus.ready
    assert updated.thumbnail_key is None
