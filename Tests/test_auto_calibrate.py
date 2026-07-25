import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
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
