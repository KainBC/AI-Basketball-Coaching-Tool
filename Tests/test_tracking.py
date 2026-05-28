import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import dataclasses
import pytest
from Backend.src.detection import PlayerDetection
from Backend.src.tracking import PlayerTracker, TrackedDetection


def _dets(boxes):
    return [
        PlayerDetection(x1=b[0], y1=b[1], x2=b[2], y2=b[3], confidence=b[4])
        for b in boxes
    ]


BOXES = [
    (10.0, 20.0, 50.0, 80.0, 0.9),
    (100.0, 150.0, 200.0, 300.0, 0.85),
]


def test_tracked_detection_is_frozen():
    td = TrackedDetection(x1=1.0, y1=2.0, x2=3.0, y2=4.0, confidence=0.9, tracker_id=1)
    with pytest.raises(dataclasses.FrozenInstanceError):
        td.tracker_id = 99


def test_tracked_detection_fields_are_typed():
    td = TrackedDetection(x1=1.0, y1=2.0, x2=3.0, y2=4.0, confidence=0.9, tracker_id=1)
    assert isinstance(td.x1, float)
    assert isinstance(td.y1, float)
    assert isinstance(td.x2, float)
    assert isinstance(td.y2, float)
    assert isinstance(td.confidence, float)
    assert isinstance(td.tracker_id, int)


def test_empty_input_returns_empty():
    tracker = PlayerTracker(frame_rate=30.0)
    assert tracker.update([]) == []


def test_first_frame_all_unconfirmed():
    # BYTETrack requires at least one prior frame for motion estimation,
    # so frame 1 always returns no confirmed tracks.
    tracker = PlayerTracker(
        frame_rate=30.0,
        minimum_consecutive_frames=1,
        track_activation_threshold=0.1,
    )
    result = tracker.update(_dets(BOXES))
    assert result == []


def test_confirmed_after_two_frames():
    # minimum_consecutive_frames=1: confirmed by frame 2
    tracker = PlayerTracker(
        frame_rate=30.0,
        minimum_consecutive_frames=1,
        track_activation_threshold=0.1,
    )
    dets = _dets(BOXES)
    tracker.update(dets)        # frame 1: unconfirmed
    result = tracker.update(dets)  # frame 2: confirmed
    assert len(result) == 2
    assert all(isinstance(d, TrackedDetection) for d in result)
    assert all(d.tracker_id >= 0 for d in result)


def test_tracker_id_stable_across_frames():
    tracker = PlayerTracker(
        frame_rate=30.0,
        minimum_consecutive_frames=1,
        track_activation_threshold=0.1,
    )
    dets = _dets(BOXES)
    tracker.update(dets)              # frame 1: unconfirmed
    result2 = tracker.update(dets)    # frame 2: confirmed
    result3 = tracker.update(dets)    # frame 3: still confirmed
    ids2 = {d.tracker_id for d in result2}
    ids3 = {d.tracker_id for d in result3}
    assert ids2 == ids3


def test_production_defaults_confirm_on_frame_two():
    # Default PlayerTracker() passes minimum_consecutive_frames=2 to ByteTrackTracker.
    # Despite the value, ByteTrackTracker confirms tracks on frame 2 for values 1 or 2;
    # frame 1 is always unconfirmed (no prior frame for motion estimation).
    tracker = PlayerTracker(frame_rate=30.0, track_activation_threshold=0.1)
    dets = _dets(BOXES)
    assert tracker.update(dets) == []   # frame 1: always unconfirmed
    result = tracker.update(dets)       # frame 2: confirmed
    assert len(result) == 2
    assert all(d.tracker_id >= 0 for d in result)


def test_bbox_values_preserved():
    tracker = PlayerTracker(
        frame_rate=30.0,
        minimum_consecutive_frames=1,
        track_activation_threshold=0.1,
    )
    dets = _dets([(10.0, 20.0, 50.0, 80.0, 0.9)])
    tracker.update(dets)             # frame 1
    result = tracker.update(dets)    # frame 2: confirmed
    assert len(result) == 1
    td = result[0]
    assert abs(td.x1 - 10.0) < 1.0
    assert abs(td.y1 - 20.0) < 1.0
    assert abs(td.x2 - 50.0) < 1.0
    assert abs(td.y2 - 80.0) < 1.0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
