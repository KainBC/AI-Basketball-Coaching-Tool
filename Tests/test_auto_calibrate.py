import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
import pytest
from Backend.src.court_keypoints import CourtKeypoint
from Backend.src.auto_calibrate import _warp_keypoints, _aggregate


def test_warp_keypoints_translation():
    # M translates current-frame pixels by (+10, +5) into reference space.
    M = np.array([[1.0, 0.0, 10.0], [0.0, 1.0, 5.0], [0.0, 0.0, 1.0]])
    kps = [CourtKeypoint("center", 100.0, 200.0, 0.9)]
    out = _warp_keypoints(kps, M)
    assert out[0].x == pytest.approx(110.0)
    assert out[0].y == pytest.approx(205.0)
    assert out[0].landmark == "center" and out[0].confidence == pytest.approx(0.9)


def test_aggregate_median():
    kps = [
        CourtKeypoint("center", 10.0, 20.0, 0.9),
        CourtKeypoint("center", 12.0, 24.0, 0.9),
        CourtKeypoint("center", 14.0, 28.0, 0.9),
    ]
    agg = _aggregate(kps, min_confidence=0.5)
    assert agg["center"] == (12.0, 24.0)  # component-wise median


def test_aggregate_filters_low_confidence():
    kps = [
        CourtKeypoint("center", 10.0, 20.0, 0.9),
        CourtKeypoint("center", 999.0, 999.0, 0.1),  # dropped
    ]
    agg = _aggregate(kps, min_confidence=0.5)
    assert agg["center"] == (10.0, 20.0)


def test_aggregate_warp_collapse():
    # Keypoints seen in a panned frame + the warp back to reference collapse
    # onto the same reference position.
    M = np.array([[1.0, 0.0, -30.0], [0.0, 1.0, -15.0], [0.0, 0.0, 1.0]])
    panned = [
        CourtKeypoint("center", 130.0, 215.0, 0.9),
        CourtKeypoint("center", 130.0, 215.0, 0.9),
    ]
    warped = _warp_keypoints(panned, M)
    agg = _aggregate(warped, min_confidence=0.5)
    assert agg["center"][0] == pytest.approx(100.0)
    assert agg["center"][1] == pytest.approx(200.0)


import Backend.src.auto_calibrate as ac
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_LANDMARKS


def test_build_anchors_output_is_solvable(monkeypatch, tmp_path):
    # Fake a stationary camera (identity warp) with 5 detected landmarks whose
    # pixel positions come from a known homography, so solve_h_ref recovers it.
    H = np.array([[0.05, 0.001, -2.0], [0.002, 0.04, -1.0], [0.0, 0.0, 1.0]])
    Hinv = np.linalg.inv(H)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left",
             "far_baseline_right", "center"]

    def _px(name):
        cx, cy = COURT_LANDMARKS[name]
        v = Hinv @ np.array([cx, cy, 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])

    detected = [CourtKeypoint(n, *_px(n), 0.9) for n in names]

    monkeypatch.setattr(ac, "_read_frame",
                        lambda path, idx, required=True: np.zeros((720, 1280, 3), np.uint8))
    monkeypatch.setattr(ac, "detect_court_keypoints", lambda frame: list(detected))

    class _IdentityTracker:
        def __init__(self, ref_gray): pass
        def track(self, gray): return np.eye(3)

    monkeypatch.setattr(ac, "CameraTracker", _IdentityTracker)

    anchors = ac.build_anchors("x.mov", 0, num_frames=3, stride=2, min_confidence=0.5)
    assert set(anchors.keys()) == set(names)

    out = tmp_path / "cfg.json"
    cfg = ac.write_config(str(out), "x.mov", 0, anchors)
    loaded = load_calibration(str(out))
    H_ref = solve_h_ref(loaded["anchors"])
    for name in names:
        px = np.array([[list(_px(name))]], dtype=np.float32)
        court = cv2.perspectiveTransform(px, H_ref).reshape(-1)
        exp = COURT_LANDMARKS[name]
        assert abs(court[0] - exp[0]) < 0.5 and abs(court[1] - exp[1]) < 0.5


def test_build_anchors_too_few_raises(monkeypatch):
    monkeypatch.setattr(ac, "_read_frame",
                        lambda path, idx, required=True: np.zeros((720, 1280, 3), np.uint8))
    monkeypatch.setattr(ac, "detect_court_keypoints",
                        lambda frame: [CourtKeypoint("center", 1.0, 2.0, 0.9)])

    class _IdentityTracker:
        def __init__(self, ref_gray): pass
        def track(self, gray): return np.eye(3)

    monkeypatch.setattr(ac, "CameraTracker", _IdentityTracker)

    anchors = ac.build_anchors("x.mov", 0, num_frames=2, stride=1, min_confidence=0.5)
    with pytest.raises(SystemExit):
        ac.write_config("unused.json", "x.mov", 0, anchors)
