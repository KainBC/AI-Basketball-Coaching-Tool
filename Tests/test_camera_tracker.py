import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import cv2
from Backend.src.camera_tracker import CameraTracker


def _textured(w=640, h=480):
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (h, w), dtype=np.uint8)
    for _ in range(60):
        x, y = rng.integers(20, w - 20), rng.integers(20, h - 20)
        cv2.rectangle(img, (x, y), (x + 12, y + 12), int(rng.integers(0, 255)), -1)
    return img


def test_track_recovers_known_translation():
    ref = _textured()
    Mtrue = np.array([[1, 0, 30], [0, 1, 15], [0, 0, 1]], dtype=np.float64)
    cur = cv2.warpPerspective(ref, Mtrue, (ref.shape[1], ref.shape[0]))
    tracker = CameraTracker(ref, min_inliers=20)
    M = tracker.track(cur)
    assert M is not None
    p_cur = np.array([[[330.0, 215.0]]], dtype=np.float32)
    p_ref = cv2.perspectiveTransform(p_cur, M).reshape(-1)
    assert abs(p_ref[0] - 300.0) < 3.0 and abs(p_ref[1] - 200.0) < 3.0


def test_track_returns_none_on_blank_frame():
    ref = _textured()
    tracker = CameraTracker(ref, min_inliers=20)
    blank = np.zeros_like(ref)
    assert tracker.track(blank) is None
