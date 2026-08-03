import os
import pytest

import cv2
import numpy as np

import Backend.worker.pipeline as pipeline
import Backend.src.keypoint_homography as kh
from Backend.src.detection import PlayerDetection
from Backend.src.court_keypoints import CourtVertex

os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

@pytest.fixture(autouse=True, scope="session")
def celery_eager_mode():
    from Backend.worker.celery_app import celery_app
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = True
    yield


# ── Offline pipeline fixtures ────────────────────────────────────────────────
# A tiny synthetic input video + mocked detection so the real run_pipeline (and
# the worker task that calls it) run end-to-end with no network, no models, and
# no ROBOFLOW_API_KEY.

_W, _H, _N = 640, 360, 6

# Five well-spread court points and an affine court->pixel map whose court
# corners land inside the frame (so KeypointHomographyEstimator._valid passes).
_COURT_PTS = [(0.0, 0.0), (50.0, 0.0), (25.0, 46.99), (0.0, 94.0), (50.0, 94.0)]


def _court_px(cx: float, cy: float) -> tuple[float, float]:
    return (70 + (cx / 50) * 500, 40 + (cy / 94) * 280)


def _write_synthetic_video(path: str) -> None:
    vw = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (_W, _H))
    for _ in range(_N):
        f = np.full((_H, _W, 3), 60, np.uint8)
        cv2.rectangle(f, (100, 150), (140, 230), (200, 80, 80), -1)
        cv2.rectangle(f, (300, 150), (340, 230), (80, 80, 200), -1)
        vw.write(f)
    vw.release()


@pytest.fixture
def synthetic_video(tmp_path):
    """Path to a small generated .mp4 (6 frames, two colored player boxes)."""
    p = tmp_path / "in.mp4"
    _write_synthetic_video(str(p))
    return str(p)


@pytest.fixture
def mock_detection(monkeypatch):
    """Patch player detection and court-vertex detection with offline fakes."""
    monkeypatch.setattr(
        pipeline, "detect_players",
        lambda frame: [
            PlayerDetection(100, 150, 140, 230, 0.9),
            PlayerDetection(300, 150, 340, 230, 0.9),
        ],
    )
    monkeypatch.setattr(
        kh, "detect_court_vertices",
        lambda frame: [
            CourtVertex(cx, cy, *_court_px(cx, cy), 0.9) for cx, cy in _COURT_PTS
        ],
    )
