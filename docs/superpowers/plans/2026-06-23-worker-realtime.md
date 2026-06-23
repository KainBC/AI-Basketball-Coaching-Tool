# Worker + Realtime Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the existing basketball pipeline into a Celery background worker that downloads source video from R2, processes it, uploads the output MP4, and streams status updates to the browser via a WebSocket endpoint.

**Architecture:** A Celery worker (Redis broker) picks up `process_game` tasks queued by `POST /games`. The worker calls a `run_pipeline()` wrapper that encapsulates the detection→tracking→team_classifier→homography→rendering loop from `test_homography_animation.py`. Game status is updated in PostgreSQL at each stage; the WebSocket endpoint polls the DB every 2 s and forwards status changes to the browser as JSON events. Clerk invitation delivery replaces the existing stub.

**Tech Stack:** Python 3.11, Celery 5, Redis, boto3 (R2 download/upload), FastAPI WebSocket, httpx (Clerk API), pytest with eager-task mode and mocked pipeline.

---

## File Map

```
Backend/
  worker/
    __init__.py             # empty — makes worker a package
    celery_app.py           # Celery app instance; broker/backend = REDIS_URL
    r2_transfer.py          # download_from_r2(key, path), upload_to_r2(path, key)
    pipeline.py             # run_pipeline(input_path, output_path) — wraps animation loop
    tasks.py                # process_game(game_id) Celery task
  api/
    routers/
      games.py              # add: enqueue task after create; add WS /games/{id}/status
    routers/
      team.py               # replace invite stub with real Clerk API call
Tests/
  worker/
    __init__.py             # empty
    conftest.py             # Celery eager mode, mock run_pipeline, mock R2
    test_tasks.py           # process_game: happy path, pipeline failure, missing game
    test_r2_transfer.py     # download_from_r2, upload_to_r2 with mocked boto3
  api/
    test_games.py           # add: WS connects, receives job_complete / job_failed
    test_team.py            # add: invite sends to Clerk, Clerk error → 502
```

---

## Task 1: Install Celery + Redis Dependencies

**Files:**
- Modify: `requirements.txt`

- [ ] **Step 1: Add packages**

Append to `requirements.txt`:

```
celery[redis]>=5.3.0
redis>=5.0.0
fakeredis>=2.20.0
```

- [ ] **Step 2: Install**

```bash
.venv/bin/pip install -r requirements.txt
```

Expected: installs without error.

- [ ] **Step 3: Verify imports**

```bash
.venv/bin/python -c "import celery, redis, fakeredis; print('OK')"
```

Expected: `OK`

- [ ] **Step 4: Create worker package**

```bash
mkdir -p Backend/worker Tests/worker
touch Backend/worker/__init__.py Tests/worker/__init__.py
```

- [ ] **Step 5: Commit**

```bash
git add requirements.txt Backend/worker/ Tests/worker/
git commit -m "feat: add Celery + Redis dependencies and worker package scaffold"
```

---

## Task 2: Celery App Configuration

**Files:**
- Create: `Backend/worker/celery_app.py`
- Create: `Tests/worker/conftest.py`

- [ ] **Step 1: Write the failing test**

Create `Tests/worker/conftest.py`:

```python
import os
import pytest

# Run tasks synchronously in tests — no broker needed
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

@pytest.fixture(autouse=True, scope="session")
def celery_eager_mode():
    from Backend.worker.celery_app import celery_app
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield
```

Create `Tests/worker/test_celery_app.py`:

```python
def test_celery_app_importable():
    from Backend.worker.celery_app import celery_app
    assert celery_app.main == "basketball_worker"

def test_celery_app_uses_redis_broker():
    from Backend.worker.celery_app import celery_app
    broker = celery_app.conf.broker_url
    assert broker.startswith("redis://")
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/worker/test_celery_app.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.worker.celery_app'`

- [ ] **Step 3: Write `Backend/worker/celery_app.py`**

```python
from __future__ import annotations

import os
from celery import Celery

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "basketball_worker",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["Backend.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
)
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/worker/test_celery_app.py -v
```

Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/worker/celery_app.py Tests/worker/conftest.py Tests/worker/test_celery_app.py
git commit -m "feat: add Celery app configuration"
```

---

## Task 3: R2 Transfer Helpers

**Files:**
- Create: `Backend/worker/r2_transfer.py`
- Create: `Tests/worker/test_r2_transfer.py`

- [ ] **Step 1: Write failing tests**

Create `Tests/worker/test_r2_transfer.py`:

```python
import os
from unittest.mock import patch, MagicMock


def test_download_from_r2_calls_get_object(tmp_path):
    dest = str(tmp_path / "video.mov")
    mock_s3 = MagicMock()
    mock_s3.get_object.return_value = {
        "Body": MagicMock(read=lambda: b"fake video bytes")
    }
    with patch("Backend.worker.r2_transfer._client", return_value=mock_s3):
        from Backend.worker.r2_transfer import download_from_r2
        download_from_r2("uploads/raw/abc.mov", dest)
    mock_s3.get_object.assert_called_once_with(
        Bucket=os.environ["R2_BUCKET_NAME"], Key="uploads/raw/abc.mov"
    )


def test_upload_to_r2_calls_upload_file(tmp_path):
    src = tmp_path / "output.mp4"
    src.write_bytes(b"fake mp4")
    mock_s3 = MagicMock()
    with patch("Backend.worker.r2_transfer._client", return_value=mock_s3):
        from Backend.worker.r2_transfer import upload_to_r2
        upload_to_r2(str(src), "outputs/game1/animation.mp4")
    mock_s3.upload_file.assert_called_once_with(
        str(src), os.environ["R2_BUCKET_NAME"], "outputs/game1/animation.mp4"
    )
```

- [ ] **Step 2: Set required env vars for tests and run to verify failure**

```bash
R2_BUCKET_NAME=test-bucket .venv/bin/pytest Tests/worker/test_r2_transfer.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.worker.r2_transfer'`

- [ ] **Step 3: Write `Backend/worker/r2_transfer.py`**

```python
from __future__ import annotations

import os
import boto3
from botocore.config import Config


def _client():
    return boto3.client(
        "s3",
        endpoint_url=os.environ["R2_ENDPOINT_URL"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
        config=Config(signature_version="s3v4"),
    )


def download_from_r2(key: str, dest_path: str) -> None:
    """Download an R2 object to a local file."""
    bucket = os.environ["R2_BUCKET_NAME"]
    obj = _client().get_object(Bucket=bucket, Key=key)
    data = obj["Body"].read()
    with open(dest_path, "wb") as f:
        f.write(data)


def upload_to_r2(src_path: str, key: str) -> None:
    """Upload a local file to R2."""
    bucket = os.environ["R2_BUCKET_NAME"]
    _client().upload_file(src_path, bucket, key)
```

- [ ] **Step 4: Run tests — expect pass**

```bash
R2_BUCKET_NAME=test-bucket R2_ENDPOINT_URL=https://placeholder.r2.dev AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x .venv/bin/pytest Tests/worker/test_r2_transfer.py -v
```

Expected: `2 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/worker/r2_transfer.py Tests/worker/test_r2_transfer.py
git commit -m "feat: add R2 download and upload helpers"
```

---

## Task 4: Pipeline Wrapper

**Files:**
- Create: `Backend/worker/pipeline.py`
- Create: `Tests/worker/test_pipeline.py`

- [ ] **Step 1: Write the failing test**

Create `Tests/worker/test_pipeline.py`:

```python
def test_run_pipeline_is_callable():
    from Backend.worker.pipeline import run_pipeline
    import inspect
    sig = inspect.signature(run_pipeline)
    params = list(sig.parameters)
    assert "input_path" in params
    assert "output_path" in params
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/worker/test_pipeline.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.worker.pipeline'`

- [ ] **Step 3: Write `Backend/worker/pipeline.py`**

This extracts the processing loop from `Tests/test_homography_animation.py` into a reusable function. It requires `ROBOFLOW_API_KEY` at runtime (mocked in tests).

```python
from __future__ import annotations

import cv2
import numpy as np

from Backend.src.detection import detect_players
from Backend.src.tracking import PlayerTracker
from Backend.src.team_classifier import TeamClassifier
from Backend.src.homography import HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT

# Court canvas constants (8 px/ft, 20 px padding)
_SCALE = 8
_PAD   = 20
_CW    = int(COURT_WIDTH_FT  * _SCALE) + 2 * _PAD   # 440 px
_CH    = int(COURT_LENGTH_FT * _SCALE) + 2 * _PAD   # 772 px

_TEAM_BGR   = {0: (255, 121, 41), 1: (54, 67, 244)}
_UNKNOWN    = (128, 128, 128)
_COURT_BG   = (140, 180, 210)
_LINE_CLR   = (255, 255, 255)
_FONT       = cv2.FONT_HERSHEY_SIMPLEX

_MARGIN_FT    = 5.0
_MIN_FRAMES   = 15
_OUTSIDE_RATIO = 0.70


def _in_bounds(wx: float, wy: float) -> bool:
    return (
        -_MARGIN_FT <= wx <= COURT_WIDTH_FT + _MARGIN_FT
        and -_MARGIN_FT <= wy <= COURT_LENGTH_FT + _MARGIN_FT
    )


def _px(x_ft: float, y_ft: float) -> tuple[int, int]:
    return int(x_ft * _SCALE) + _PAD, int(y_ft * _SCALE) + _PAD


def _blank_court() -> np.ndarray:
    canvas = np.full((_CH, _CW, 3), _COURT_BG, dtype=np.uint8)
    cv2.rectangle(canvas, _px(0, 0), _px(COURT_WIDTH_FT, COURT_LENGTH_FT), _LINE_CLR, 2)
    cv2.line(canvas, _px(0, COURT_LENGTH_FT / 2), _px(COURT_WIDTH_FT, COURT_LENGTH_FT / 2), _LINE_CLR, 1)
    cv2.circle(canvas, _px(COURT_WIDTH_FT / 2, COURT_LENGTH_FT / 2), int(6 * _SCALE), _LINE_CLR, 1)
    for y_base, sign in [(0.0, 1), (COURT_LENGTH_FT, -1)]:
        ft_y = y_base + sign * 19.0
        pl   = COURT_WIDTH_FT / 2 - 8.0
        pr   = COURT_WIDTH_FT / 2 + 8.0
        cv2.rectangle(canvas, _px(pl, y_base), _px(pr, ft_y), _LINE_CLR, 1)
        cv2.line(canvas, _px(pl, ft_y), _px(pr, ft_y), _LINE_CLR, 1)
        cv2.circle(canvas, _px(COURT_WIDTH_FT / 2, y_base + sign * 5.25),
                   int(0.75 * _SCALE), _LINE_CLR, 1)
    return canvas


_BLANK_COURT = _blank_court()


def _draw_court(positions: list[tuple[float, float, int | None]], h_age: int) -> np.ndarray:
    canvas = _BLANK_COURT.copy()
    for x_ft, y_ft, team in positions:
        x_ft = max(0.0, min(float(x_ft), COURT_WIDTH_FT))
        y_ft = max(0.0, min(float(y_ft), COURT_LENGTH_FT))
        color = _TEAM_BGR.get(team, _UNKNOWN) if team is not None else _UNKNOWN
        cv2.circle(canvas, _px(x_ft, y_ft), 7, color, -1)
        cv2.circle(canvas, _px(x_ft, y_ft), 7, (0, 0, 0), 1)
    label = f"H_age={h_age}" if h_age > 0 else "H: live"
    cv2.putText(canvas, label, (_PAD, _CH - _PAD), _FONT, 0.55, _LINE_CLR, 1)
    return canvas


def _annotate(frame: np.ndarray, tracked, team_of: dict) -> np.ndarray:
    out = frame.copy()
    for td in tracked:
        color = _TEAM_BGR.get(team_of.get(td.tracker_id), _UNKNOWN)
        x1, y1, x2, y2 = int(td.x1), int(td.y1), int(td.x2), int(td.y2)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        label = f"#{td.tracker_id}"
        (tw, th), _ = cv2.getTextSize(label, _FONT, 0.55, 2)
        cv2.rectangle(out, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
        cv2.putText(out, label, (x1 + 2, y1 - 4), _FONT, 0.55, (0, 0, 0), 2)
    return out


def run_pipeline(input_path: str, output_path: str) -> None:
    """Process a basketball game video and write the top-down side-by-side animation.

    Requires ROBOFLOW_API_KEY in the environment.
    """
    cap = cv2.VideoCapture(input_path)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {input_path}")

    fw  = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    fh  = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)

    scale   = fh / _CH
    panel_w = int(_CW * scale)
    out_w   = fw + panel_w

    writer = cv2.VideoWriter(
        output_path, cv2.VideoWriter_fourcc(*"mp4v"), fps, (out_w, fh),
    )

    tracker    = PlayerTracker(frame_rate=fps)
    classifier = TeamClassifier()
    estimator  = HomographyEstimator()
    team_of: dict[int, int] = {}
    inside_frames:  dict[int, int] = {}
    outside_frames: dict[int, int] = {}
    excluded_ids:   set[int] = set()

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        detections = detect_players(frame)
        tracked    = tracker.update(detections)

        for td in tracked:
            classifier.observe(td.tracker_id, frame, td)
            team = classifier.get_team(td.tracker_id)
            if team is not None:
                team_of[td.tracker_id] = team

        estimator.update(frame)

        world_pts: list[tuple[float, float, int | None]] = []
        if estimator.has_homography and tracked:
            feet  = np.array([[(td.x1 + td.x2) / 2, td.y2] for td in tracked], dtype=np.float32)
            world = estimator.transform(feet)
            if world is not None:
                for td, (wx, wy) in zip(tracked, world):
                    tid = td.tracker_id
                    if tid in excluded_ids:
                        continue
                    near = _in_bounds(float(wx), float(wy))
                    inside_frames[tid]  = inside_frames.get(tid, 0) + (1 if near else 0)
                    outside_frames[tid] = outside_frames.get(tid, 0) + (0 if near else 1)
                    obs = inside_frames.get(tid, 0) + outside_frames.get(tid, 0)
                    if obs >= _MIN_FRAMES and outside_frames.get(tid, 0) / obs >= _OUTSIDE_RATIO:
                        excluded_ids.add(tid)
                        continue
                    if 0 <= wx <= COURT_WIDTH_FT and 0 <= wy <= COURT_LENGTH_FT:
                        world_pts.append((float(wx), float(wy), team_of.get(tid)))

        cam_panel   = _annotate(frame, tracked, team_of)
        court_panel = _draw_court(world_pts, estimator.H_age)
        court_panel = cv2.resize(court_panel, (panel_w, fh), interpolation=cv2.INTER_LINEAR)
        writer.write(np.hstack([cam_panel, court_panel]))

    cap.release()
    writer.release()
```

- [ ] **Step 4: Run test — expect pass**

```bash
.venv/bin/pytest Tests/worker/test_pipeline.py -v
```

Expected: `1 passed`

- [ ] **Step 5: Run existing pipeline tests to confirm no regressions**

```bash
.venv/bin/pytest Tests/test_tracking.py Tests/test_team_classifier.py -v
```

Expected: `15 passed`

- [ ] **Step 6: Commit**

```bash
git add Backend/worker/pipeline.py Tests/worker/test_pipeline.py
git commit -m "feat: extract run_pipeline() wrapper from test_homography_animation"
```

---

## Task 5: process_game Celery Task

**Files:**
- Create: `Backend/worker/tasks.py`
- Create: `Tests/worker/test_tasks.py`

- [ ] **Step 1: Write failing tests**

Create `Tests/worker/test_tasks.py`:

```python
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
```

- [ ] **Step 2: Run to verify they fail**

```bash
.venv/bin/pytest Tests/worker/test_tasks.py -v
```

Expected: `ModuleNotFoundError: No module named 'Backend.worker.tasks'`

- [ ] **Step 3: Write `Backend/worker/tasks.py`**

```python
from __future__ import annotations

import os
import tempfile

from Backend.worker.celery_app import celery_app
from Backend.worker.r2_transfer import download_from_r2, upload_to_r2
from Backend.worker.pipeline import run_pipeline
from Backend.api.database import SessionLocal
from Backend.api.models import Game, GameStatus


@celery_app.task(name="worker.process_game")
def process_game(game_id: str) -> None:
    """Download, process, and upload a basketball game video."""
    db = SessionLocal()
    input_path: str | None = None
    output_path: str | None = None

    try:
        game = db.query(Game).filter(Game.id == game_id).first()
        if game is None:
            return

        game.status = GameStatus.processing
        db.commit()

        # Download source video from R2
        suffix = "." + game.source_video_key.rsplit(".", 1)[-1] if "." in game.source_video_key else ".mov"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
            input_path = f.name
        download_from_r2(game.source_video_key, input_path)

        # Process
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as f:
            output_path = f.name
        run_pipeline(input_path, output_path)

        # Upload output
        output_key = f"outputs/{game_id}/animation.mp4"
        upload_to_r2(output_path, output_key)

        # Mark ready
        game = db.query(Game).filter(Game.id == game_id).first()
        game.output_video_key = output_key
        game.status = GameStatus.ready
        db.commit()

    except Exception as exc:
        game = db.query(Game).filter(Game.id == game_id).first()
        if game is not None:
            game.status = GameStatus.failed
            game.error_message = str(exc)
            db.commit()
        raise

    finally:
        db.close()
        for path in filter(None, [input_path, output_path]):
            try:
                os.unlink(path)
            except OSError:
                pass
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/worker/test_tasks.py -v
```

Expected: `3 passed`

- [ ] **Step 5: Commit**

```bash
git add Backend/worker/tasks.py Tests/worker/test_tasks.py
git commit -m "feat: add process_game Celery task"
```

---

## Task 6: Wire POST /games to Enqueue the Task

**Files:**
- Modify: `Backend/api/routers/games.py` — call `process_game.delay()` after game creation
- Modify: `Tests/api/test_games.py` — add test verifying task is enqueued

- [ ] **Step 1: Write the failing test**

Append to `Tests/api/test_games.py`:

```python
def test_create_game_enqueues_process_task(client, team_with_admin):
    from unittest.mock import patch
    with patch("Backend.api.routers.games.process_game") as mock_task:
        resp = client.post("/games", json={
            "title": "vs Bulls",
            "source_video_key": "uploads/raw/bulls.mov",
        })
    assert resp.status_code == 201
    mock_task.delay.assert_called_once_with(resp.json()["id"])
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/api/test_games.py::test_create_game_enqueues_process_task -v
```

Expected: `AssertionError: Expected 'delay' to be called once. Called 0 times.`

- [ ] **Step 3: Update `Backend/api/routers/games.py` — add task import and dispatch**

In the imports section at the top of `Backend/api/routers/games.py`, add:

```python
from Backend.worker.tasks import process_game
```

In the `create_game` function, after `db.refresh(game)` and before `return game`, add:

```python
    process_game.delay(str(game.id))
```

The full `create_game` function should look like:

```python
@router.post("", response_model=GameOut, status_code=201)
def create_game(
    body: GameCreate,
    member: TeamMember = Depends(get_current_team_member),
    db: Session = Depends(get_db),
):
    game = Game(
        team_id=member.team_id,
        title=body.title,
        source_video_key=body.source_video_key,
        recorded_at=body.recorded_at,
        status=GameStatus.uploading,
    )
    db.add(game)
    db.commit()
    db.refresh(game)
    process_game.delay(str(game.id))
    return game
```

- [ ] **Step 4: Run all API tests — expect pass**

```bash
.venv/bin/pytest Tests/api/ -v
```

Expected: `35 passed` (all prior + 1 new)

- [ ] **Step 5: Commit**

```bash
git add Backend/api/routers/games.py Tests/api/test_games.py
git commit -m "feat: enqueue process_game task when game is created"
```

---

## Task 7: WebSocket Game Status Endpoint

**Files:**
- Modify: `Backend/api/routers/games.py` — add `WS /games/{id}/status`
- Modify: `Tests/api/test_games.py` — add WebSocket tests

- [ ] **Step 1: Write failing tests**

Append to `Tests/api/test_games.py`:

```python
def test_websocket_sends_job_complete_when_game_ready(client, team_with_admin, game, db):
    from Backend.api.models import GameStatus
    game.status = GameStatus.ready
    game.output_video_key = "outputs/test-id/animation.mp4"
    db.commit()

    with client.websocket_connect(f"/games/{game.id}/status") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "job_complete"
    assert msg["output_video_key"] == "outputs/test-id/animation.mp4"


def test_websocket_sends_job_failed_when_game_failed(client, team_with_admin, game, db):
    from Backend.api.models import GameStatus
    game.status = GameStatus.failed
    game.error_message = "Pipeline crashed"
    db.commit()

    with client.websocket_connect(f"/games/{game.id}/status") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "job_failed"
    assert msg["error"] == "Pipeline crashed"


def test_websocket_sends_processing_status_update(client, team_with_admin, game, db):
    from Backend.api.models import GameStatus
    game.status = GameStatus.processing
    db.commit()

    # Set to ready after 1 poll cycle to avoid infinite loop in test
    import threading

    def flip_to_ready():
        import time
        time.sleep(0.3)
        s = db.__class__(bind=db.get_bind())
        g = s.query(Game).filter(Game.id == game.id).first()
        g.status = GameStatus.ready
        g.output_video_key = "outputs/test/animation.mp4"
        s.commit()
        s.close()

    t = threading.Thread(target=flip_to_ready, daemon=True)
    t.start()

    messages = []
    with client.websocket_connect(f"/games/{game.id}/status") as ws:
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] in ("job_complete", "job_failed"):
                break

    t.join()
    types = [m["type"] for m in messages]
    assert "job_progress" in types
    assert "job_complete" in types
```

- [ ] **Step 2: Run to verify they fail**

```bash
.venv/bin/pytest Tests/api/test_games.py::test_websocket_sends_job_complete_when_game_ready Tests/api/test_games.py::test_websocket_sends_job_failed_when_game_failed -v
```

Expected: `2 failures` (404 — WS route doesn't exist)

- [ ] **Step 3: Add WebSocket imports to `Backend/api/routers/games.py`**

Add these imports at the top of `Backend/api/routers/games.py` (alongside existing imports):

```python
import asyncio
from fastapi import WebSocket, WebSocketDisconnect
```

- [ ] **Step 4: Add the WebSocket endpoint to `Backend/api/routers/games.py`**

Append to the bottom of the file (after `get_game`):

```python
@router.websocket("/{game_id}/status")
async def game_status_ws(
    websocket: WebSocket,
    game_id: str,
    db: Session = Depends(get_db),
):
    """Stream game processing status updates to the browser.

    Polls the DB every 2 s and sends an event whenever status changes.
    Closes automatically on job_complete or job_failed.
    """
    await websocket.accept()
    last_status: str | None = None
    try:
        while True:
            game = db.query(Game).filter(Game.id == game_id).first()
            if game is None:
                await websocket.send_json({"type": "error", "message": "Game not found"})
                break

            current = str(game.status)
            if current != last_status:
                last_status = current
                if game.status == GameStatus.failed:
                    await websocket.send_json({
                        "type": "job_failed",
                        "error": game.error_message or "Unknown error",
                    })
                    break
                elif game.status == GameStatus.ready:
                    await websocket.send_json({
                        "type": "job_complete",
                        "output_video_key": game.output_video_key,
                    })
                    break
                else:
                    await websocket.send_json({
                        "type": "job_progress",
                        "status": current,
                    })

            await asyncio.sleep(2)
    except WebSocketDisconnect:
        pass
```

- [ ] **Step 5: Run WebSocket tests — expect pass**

```bash
.venv/bin/pytest Tests/api/test_games.py -v
```

Expected: `38 passed` (all previous + 3 new)

- [ ] **Step 6: Commit**

```bash
git add Backend/api/routers/games.py Tests/api/test_games.py
git commit -m "feat: add WebSocket /games/{id}/status endpoint"
```

---

## Task 8: Clerk Invitation Integration

**Files:**
- Modify: `Backend/api/routers/team.py` — replace stub with real Clerk API call
- Modify: `Tests/api/test_team.py` — add invite tests

- [ ] **Step 1: Write failing tests**

Append to `Tests/api/test_team.py`:

```python
def test_send_invite_calls_clerk_api(client, team_with_admin):
    from unittest.mock import patch, MagicMock
    import os
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    with (
        patch.dict(os.environ, {"CLERK_SECRET_KEY": "sk_test_secret"}),
        patch("Backend.api.routers.team.httpx.post", return_value=mock_resp) as mock_post,
    ):
        resp = client.post("/team/invites", json={"email": "player@example.com", "role": "player"})
    assert resp.status_code == 202
    assert resp.json() == {"status": "invite_sent"}
    mock_post.assert_called_once()
    call_kwargs = mock_post.call_args
    assert call_kwargs.kwargs["json"]["email_address"] == "player@example.com"
    assert call_kwargs.kwargs["json"]["public_metadata"]["role"] == "player"
    assert call_kwargs.kwargs["json"]["public_metadata"]["team_id"] == team_with_admin.id


def test_send_invite_returns_502_when_clerk_fails(client, team_with_admin):
    from unittest.mock import patch, MagicMock
    import os
    mock_resp = MagicMock()
    mock_resp.status_code = 422
    mock_resp.text = "Unprocessable"
    with (
        patch.dict(os.environ, {"CLERK_SECRET_KEY": "sk_test_secret"}),
        patch("Backend.api.routers.team.httpx.post", return_value=mock_resp),
    ):
        resp = client.post("/team/invites", json={"email": "bad@example.com", "role": "coach"})
    assert resp.status_code == 502


def test_send_invite_requires_clerk_secret_key(client, team_with_admin):
    import os
    env = {k: v for k, v in os.environ.items() if k != "CLERK_SECRET_KEY"}
    from unittest.mock import patch
    with patch.dict(os.environ, env, clear=True):
        resp = client.post("/team/invites", json={"email": "x@example.com", "role": "coach"})
    assert resp.status_code == 500
```

- [ ] **Step 2: Run to verify they fail**

```bash
.venv/bin/pytest Tests/api/test_team.py::test_send_invite_calls_clerk_api Tests/api/test_team.py::test_send_invite_returns_502_when_clerk_fails Tests/api/test_team.py::test_send_invite_requires_clerk_secret_key -v
```

Expected: `3 failures` (current stub always returns 202 and never calls Clerk)

- [ ] **Step 3: Add httpx import to `Backend/api/routers/team.py`**

Add to the import block at the top of `Backend/api/routers/team.py`:

```python
import os
import httpx
```

- [ ] **Step 4: Replace the `send_invite` stub in `Backend/api/routers/team.py`**

Find the existing `send_invite` function and replace it entirely:

```python
@router.post("/team/invites", status_code=202)
def send_invite(
    body: "InviteCreate",
    member: TeamMember = Depends(get_current_team_member),
):
    secret_key = os.environ.get("CLERK_SECRET_KEY")
    if not secret_key:
        raise HTTPException(
            status_code=500,
            detail={"error": "Clerk secret key not configured", "code": "CLERK_NOT_CONFIGURED"},
        )
    resp = httpx.post(
        "https://api.clerk.com/v1/invitations",
        headers={"Authorization": f"Bearer {secret_key}"},
        json={
            "email_address": body.email,
            "public_metadata": {"team_id": member.team_id, "role": body.role},
        },
        timeout=10.0,
    )
    if resp.status_code not in (200, 201):
        raise HTTPException(
            status_code=502,
            detail={"error": "Failed to send invitation", "code": "INVITE_FAILED"},
        )
    return {"status": "invite_sent"}
```

Also add `InviteCreate` to the imports from `Backend.api.schemas`:

```python
from Backend.api.schemas import (
    TeamCreate, TeamOut, TeamUpdate, TeamMemberOut, MemberRoleUpdate, InviteCreate,
)
```

- [ ] **Step 5: Run team tests — expect pass**

```bash
.venv/bin/pytest Tests/api/test_team.py -v
```

Expected: `12 passed` (9 existing + 3 new)

- [ ] **Step 6: Commit**

```bash
git add Backend/api/routers/team.py Tests/api/test_team.py
git commit -m "feat: replace invite stub with real Clerk API call"
```

---

## Task 9: Full Suite Verification

**Files:** None new — verify integration

- [ ] **Step 1: Run all worker tests**

```bash
R2_BUCKET_NAME=test-bucket R2_ENDPOINT_URL=https://placeholder.r2.dev AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x .venv/bin/pytest Tests/worker/ -v
```

Expected: `8 passed` (test_celery_app: 2, test_r2_transfer: 2, test_pipeline: 1, test_tasks: 3)

- [ ] **Step 2: Run all API tests**

```bash
.venv/bin/pytest Tests/api/ -v
```

Expected: `47 passed`

- [ ] **Step 3: Run pipeline tests to confirm no regressions**

```bash
.venv/bin/pytest Tests/test_tracking.py Tests/test_team_classifier.py -v
```

Expected: `15 passed`

- [ ] **Step 4: Run full suite (excluding integration scripts)**

```bash
R2_BUCKET_NAME=test-bucket R2_ENDPOINT_URL=https://placeholder.r2.dev AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x \
  .venv/bin/pytest Tests/ -v \
  --ignore=Tests/test_homography_animation.py \
  --ignore=Tests/test_homography_plot.py \
  --ignore=Tests/test_detection.py
```

Expected: all pass. The excluded files are integration scripts requiring `ROBOFLOW_API_KEY` and a video file.

- [ ] **Step 5: Verify worker can start**

```bash
DATABASE_URL=sqlite:///./basketball.db REDIS_URL=redis://localhost:6379/0 \
  .venv/bin/celery -A Backend.worker.celery_app worker --loglevel=info --dry-run 2>&1 | head -10 || true
```

Expected: Celery prints task list including `worker.process_game` before exiting. (Dry-run; no Redis needed for import check.)

- [ ] **Step 6: Final commit if any uncommitted changes remain**

```bash
git status
git add -A
git commit -m "feat: complete Worker + Realtime — pipeline wired, WebSocket live, invites integrated"
```

---

## Environment Variables Required in Production

```
# Worker (Celery process)
REDIS_URL             redis://your-railway-redis:6379/0
DATABASE_URL          postgresql://user:pass@host:5432/basketball
ROBOFLOW_API_KEY      <your roboflow key>
R2_ENDPOINT_URL       https://<account-id>.r2.cloudflarestorage.com
AWS_ACCESS_KEY_ID     <r2-access-key>
AWS_SECRET_ACCESS_KEY <r2-secret-key>
R2_BUCKET_NAME        basketball-videos

# API (FastAPI process — existing + new)
REDIS_URL             (same as above, for Celery dispatch)
CLERK_SECRET_KEY      sk_live_<your-clerk-backend-key>
```

Start the worker in production with:

```bash
celery -A Backend.worker.celery_app worker --loglevel=info --concurrency=2
```
