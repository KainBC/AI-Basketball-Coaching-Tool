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


def test_colour_keeps_refining_after_first_observations():
    # A track's colour must NOT freeze after its first few crops. In production
    # those are consecutive frames milliseconds apart — near-identical images,
    # often mid-occlusion — so an early lock cements a bad colour for the whole
    # video. Sustained evidence has to win.
    clf = TeamClassifier()
    _observe_n(clf, 0, RED)                       # first crops say red
    for _ in range(30):                           # sustained evidence says blue
        clf.observe(0, BLUE, _det(tracker_id=0))
    _observe_n(clf, 1, BLUE, n=33)
    _observe_n(clf, 2, RED, n=33)

    assert clf.get_team(0) == clf.get_team(1)     # track 0 moved to the blues
    assert clf.get_team(0) != clf.get_team(2)


def _bbox_frame(jersey_bgr, background_bgr, size=200):
    """A 60x160 player bbox at (50,20): jersey band on a background-filled box.

    Mirrors a loose detection box in real footage — the jersey occupies only a
    band across the torso, and everything around it is court floor or wall.
    """
    frame = np.zeros((size, size, 3), dtype=np.uint8)
    frame[:] = background_bgr
    x1, y1, w, h = 50, 20, 60, 160
    frame[int(y1 + h * 0.15):int(y1 + h * 0.45),
          int(x1 + w * 0.25):int(x1 + w * 0.75)] = jersey_bgr
    return frame, _det(x1=x1, y1=y1, x2=x1 + w, y2=y1 + h)


def test_jersey_colour_decides_team_not_background():
    # The classifier must key on the jersey, not on how bright the court behind
    # the player happens to be. Two white-jersey players on very different
    # backgrounds belong on the same team as each other, not with a navy player
    # who shares their background.
    WHITE_JERSEY = (238, 238, 238)
    NAVY_JERSEY  = (70, 40, 25)
    BRIGHT_BG    = (150, 195, 235)   # sunlit hardwood
    DARK_BG      = (55, 70, 90)      # shadowed wall

    clf = TeamClassifier()
    for tid, (jersey, bg) in enumerate([
        (WHITE_JERSEY, BRIGHT_BG),   # 0
        (WHITE_JERSEY, DARK_BG),     # 1
        (NAVY_JERSEY,  BRIGHT_BG),   # 2
        (NAVY_JERSEY,  DARK_BG),     # 3
    ]):
        frame, det = _bbox_frame(jersey, bg)
        det = _det(x1=det.x1, y1=det.y1, x2=det.x2, y2=det.y2, tracker_id=tid)
        for _ in range(_OBSERVATIONS_NEEDED):
            clf.observe(tid, frame, det)

    assert clf.get_team(0) == clf.get_team(1), "white jerseys split by background"
    assert clf.get_team(2) == clf.get_team(3), "navy jerseys split by background"
    assert clf.get_team(0) != clf.get_team(2), "white and navy landed on one team"


def test_degenerate_crop_skips_silently():
    clf = TeamClassifier()
    # Bbox completely outside a 100×100 frame — crop clamps to zero area
    det = _det(x1=190.0, y1=190.0, x2=250.0, y2=250.0, tracker_id=0)
    frame = _solid((0, 255, 0), height=100, width=100)
    clf.observe(0, frame, det)   # should not raise
    assert clf.get_team(0) is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
