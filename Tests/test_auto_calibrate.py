import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import cv2
import numpy as np
import pytest
from Backend.src.court_keypoints import CourtKeypoint
import Backend.src.auto_calibrate as ac
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_LANDMARKS


def test_selects_frame_with_most_high_conf_landmarks(monkeypatch):
    # _read_frame returns the index itself as a stand-in "frame"; detect maps
    # the index -> a landmark set so we can assert the richest frame wins.
    monkeypatch.setattr(ac, "_read_frame", lambda path, idx, required=True: idx)

    def fake_detect(frame_idx):
        # sampled indices with start=0, stride=2, num=5 -> 0, 2, 4, 6, 8
        if frame_idx == 4:
            names = ["near_baseline_left", "near_baseline_right",
                     "far_baseline_left", "far_baseline_right", "center"]
        else:
            names = ["center", "left_sideline_half"]
        return [CourtKeypoint(n, float(i), float(i), 0.9) for i, n in enumerate(names)]

    monkeypatch.setattr(ac, "detect_court_keypoints", fake_detect)

    idx, anchors = ac.select_calibration_frame(
        "x.mov", start_frame=0, num_frames=5, stride=2, min_confidence=0.5)
    assert idx == 4
    assert len(anchors) == 5


def test_select_filters_low_confidence(monkeypatch):
    monkeypatch.setattr(ac, "_read_frame", lambda path, idx, required=True: idx)
    monkeypatch.setattr(ac, "detect_court_keypoints", lambda f: [
        CourtKeypoint("center", 10.0, 20.0, 0.9),
        CourtKeypoint("far_baseline_left", 999.0, 999.0, 0.1),  # dropped
    ])
    idx, anchors = ac.select_calibration_frame(
        "x.mov", start_frame=0, num_frames=1, stride=1, min_confidence=0.5)
    assert anchors == {"center": (10.0, 20.0)}


def test_select_stops_at_end_of_video(monkeypatch):
    # _read_frame returns None past index 2 (EOF); selection must not crash and
    # picks the best among the readable frames.
    def read(path, idx, required=True):
        if idx > 2:
            if required:
                raise RuntimeError("eof")
            return None
        return idx

    monkeypatch.setattr(ac, "_read_frame", read)

    def detect(f):
        names = (["center", "far_baseline_left", "far_ft_left", "far_ft_right"]
                 if f == 2 else ["center"])
        return [CourtKeypoint(n, 0.0, 0.0, 0.9) for n in names]

    monkeypatch.setattr(ac, "detect_court_keypoints", detect)

    idx, anchors = ac.select_calibration_frame(
        "x.mov", start_frame=0, num_frames=10, stride=2, min_confidence=0.5)
    assert idx == 2 and len(anchors) == 4


def test_select_output_is_solvable(monkeypatch, tmp_path):
    # The selected frame shows 5 landmarks whose pixel positions come from a
    # known homography; the written config must round-trip through solve_h_ref.
    H = np.array([[0.05, 0.001, -2.0], [0.002, 0.04, -1.0], [0.0, 0.0, 1.0]])
    Hinv = np.linalg.inv(H)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left",
             "far_baseline_right", "center"]

    def _px(name):
        cx, cy = COURT_LANDMARKS[name]
        v = Hinv @ np.array([cx, cy, 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])

    detected = [CourtKeypoint(n, *_px(n), 0.9) for n in names]
    monkeypatch.setattr(ac, "_read_frame", lambda path, idx, required=True: idx)
    monkeypatch.setattr(ac, "detect_court_keypoints", lambda f: list(detected))

    idx, anchors = ac.select_calibration_frame(
        "x.mov", start_frame=7, num_frames=1, stride=1, min_confidence=0.5)
    assert idx == 7
    assert set(anchors.keys()) == set(names)

    out = tmp_path / "cfg.json"
    cfg = ac.write_config(str(out), "x.mov", idx, anchors)
    assert cfg["reference_frame_index"] == 7

    loaded = load_calibration(str(out))
    H_ref = solve_h_ref(loaded["anchors"])
    for name in names:
        px = np.array([[list(_px(name))]], dtype=np.float32)
        court = cv2.perspectiveTransform(px, H_ref).reshape(-1)
        exp = COURT_LANDMARKS[name]
        assert abs(court[0] - exp[0]) < 0.5 and abs(court[1] - exp[1]) < 0.5


def test_select_too_few_raises(monkeypatch):
    monkeypatch.setattr(ac, "_read_frame", lambda path, idx, required=True: idx)
    monkeypatch.setattr(ac, "detect_court_keypoints",
                        lambda f: [CourtKeypoint("center", 1.0, 2.0, 0.9)])
    idx, anchors = ac.select_calibration_frame(
        "x.mov", start_frame=0, num_frames=2, stride=1, min_confidence=0.5)
    with pytest.raises(SystemExit):
        ac.write_config("unused.json", "x.mov", idx, anchors)
