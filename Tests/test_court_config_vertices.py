import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Backend.src.court_config import COURT_VERTICES, COURT_LANDMARKS

# vertex index -> named landmark (must agree with court_keypoints.LANDMARK_BY_VERTEX)
_NAMED = {
    0: "near_baseline_left", 5: "near_baseline_right", 9: "near_ft_left",
    11: "near_ft_right", 15: "left_sideline_half", 16: "center",
    17: "right_sideline_half", 21: "far_ft_left", 23: "far_ft_right",
    27: "far_baseline_left", 32: "far_baseline_right",
}


def test_has_33_vertices():
    assert len(COURT_VERTICES) == 33
    assert all(len(v) == 2 for v in COURT_VERTICES)


def test_corners_and_center():
    assert COURT_VERTICES[0] == (0.0, 0.0)
    assert COURT_VERTICES[5] == (50.0, 0.0)
    assert COURT_VERTICES[27] == (0.0, 94.0)
    assert COURT_VERTICES[32] == (50.0, 94.0)
    assert COURT_VERTICES[16] == (25.0, 46.99)  # center (sports ROUND_CEILING)


def test_named_vertices_agree_with_landmarks():
    for idx, name in _NAMED.items():
        vx, vy = COURT_VERTICES[idx]
        lx, ly = COURT_LANDMARKS[name]
        assert abs(vx - lx) < 0.05 and abs(vy - ly) < 0.05, name
