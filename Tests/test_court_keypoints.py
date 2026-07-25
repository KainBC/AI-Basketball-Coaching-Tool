import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import pytest
from Backend.src.court_keypoints import (
    CourtKeypoint,
    LANDMARK_BY_VERTEX,
    _vertices_to_keypoints,
)
from Backend.src.court_config import COURT_LANDMARKS


def test_landmark_map_covers_named_landmarks():
    # Every mapped name must be a real court landmark, and all 11 are covered.
    assert set(LANDMARK_BY_VERTEX.values()) == set(COURT_LANDMARKS.keys())
    assert len(LANDMARK_BY_VERTEX) == 11
    assert LANDMARK_BY_VERTEX[0] == "near_baseline_left"
    assert LANDMARK_BY_VERTEX[16] == "center"
    assert LANDMARK_BY_VERTEX[32] == "far_baseline_right"


def test_vertices_to_keypoints_maps_indices():
    n = 33
    xy = np.zeros((n, 2), dtype=np.float32)
    conf = np.zeros(n, dtype=np.float32)
    xy[16] = (100.0, 200.0)
    conf[16] = 0.9
    kps = _vertices_to_keypoints(xy, conf)
    center = [k for k in kps if k.landmark == "center"][0]
    assert center.x == 100.0 and center.y == 200.0
    assert center.confidence == pytest.approx(0.9)
    # one keypoint per mapped vertex
    assert len(kps) == len(LANDMARK_BY_VERTEX)


def test_vertices_to_keypoints_skips_out_of_bounds():
    # Short array (model returned fewer vertices) must not raise.
    xy = np.zeros((10, 2), dtype=np.float32)
    conf = np.zeros(10, dtype=np.float32)
    kps = _vertices_to_keypoints(xy, conf)
    assert all(k.landmark in {"near_baseline_left", "near_baseline_right", "near_ft_left"} for k in kps)
    assert len(kps) == 3  # only vertices 0, 5, 9 are < 10
