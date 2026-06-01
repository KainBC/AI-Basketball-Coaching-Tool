import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import numpy as np
import pytest
from Backend.src.tracking import TrackedDetection
from Backend.src.team_classifier import TeamClassifier, _OBSERVATIONS_NEEDED


def _det(x1=0.0, y1=0.0, x2=100.0, y2=100.0, tracker_id=0):
    return TrackedDetection(
        x1=float(x1), y1=float(y1), x2=float(x2), y2=float(y2),
        confidence=0.9, tracker_id=tracker_id,
    )


def _solid(color_bgr, height=200, width=200):
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:] = color_bgr
    return frame


RED  = _solid((0, 0, 255))    # pure red in BGR
BLUE = _solid((255, 0, 0))    # pure blue in BGR


def _observe_n(clf, tracker_id, frame, n=_OBSERVATIONS_NEEDED):
    """Call observe() n times so the classifier accumulates enough crops."""
    det = _det(tracker_id=tracker_id)
    for _ in range(n):
        clf.observe(tracker_id, frame, det)


def test_get_team_returns_none_before_enough_observations():
    clf = TeamClassifier()
    # Fewer than _OBSERVATIONS_NEEDED calls → colour not finalised yet
    for _ in range(_OBSERVATIONS_NEEDED - 1):
        clf.observe(0, RED, _det(tracker_id=0))
    assert clf.get_team(0) is None


def test_unknown_id_returns_none():
    clf = TeamClassifier()
    assert clf.get_team(99) is None


def test_backfill_classifies_first_id():
    clf = TeamClassifier()
    _observe_n(clf, 0, RED)
    assert clf.get_team(0) is None       # only 1 colour stored, not yet 2 IDs
    _observe_n(clf, 1, BLUE)
    assert clf.get_team(0) is not None   # back-filled after second ID finalises
    assert clf.get_team(1) is not None


def test_two_distinct_colours_get_different_teams():
    clf = TeamClassifier()
    _observe_n(clf, 0, RED)
    _observe_n(clf, 1, BLUE)
    assert clf.get_team(0) != clf.get_team(1)


def test_similar_colours_get_same_team():
    clf = TeamClassifier()
    red1 = _solid((0, 0, 200))
    red2 = _solid((0, 0, 230))
    _observe_n(clf, 0, red1)
    _observe_n(clf, 1, red2)
    _observe_n(clf, 2, BLUE)
    _observe_n(clf, 3, BLUE)
    assert clf.get_team(0) == clf.get_team(1)   # both red → same team
    assert clf.get_team(2) == clf.get_team(3)   # both blue → same team
    assert clf.get_team(0) != clf.get_team(2)   # red vs blue → different teams


def test_observe_noop_for_seen_id():
    clf = TeamClassifier()
    # First _OBSERVATIONS_NEEDED calls are red → colour locked in as red
    _observe_n(clf, 0, RED)
    # Further calls with BLUE are ignored — ID 0 is already finalised
    clf.observe(0, BLUE, _det(tracker_id=0))
    _observe_n(clf, 1, BLUE)
    assert clf.get_team(0) != clf.get_team(1)


def test_degenerate_crop_skips_silently():
    clf = TeamClassifier()
    # Bbox completely outside a 100×100 frame — crop clamps to zero area
    det = _det(x1=190.0, y1=190.0, x2=250.0, y2=250.0, tracker_id=0)
    frame = _solid((0, 255, 0), height=100, width=100)
    clf.observe(0, frame, det)   # should not raise
    assert clf.get_team(0) is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
