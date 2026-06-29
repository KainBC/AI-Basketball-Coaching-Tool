import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT, COURT_LANDMARKS


def test_dimensions():
    assert COURT_WIDTH_FT == 50.0
    assert COURT_LENGTH_FT == 94.0


def test_landmarks_in_bounds_and_named():
    assert len(COURT_LANDMARKS) >= 4
    for name, (x, y) in COURT_LANDMARKS.items():
        assert isinstance(name, str) and name
        assert 0.0 <= x <= COURT_WIDTH_FT, f"{name} x={x} out of range"
        assert 0.0 <= y <= COURT_LENGTH_FT, f"{name} y={y} out of range"


def test_landmark_names_unique():
    assert len(COURT_LANDMARKS) == len(set(COURT_LANDMARKS.keys()))
