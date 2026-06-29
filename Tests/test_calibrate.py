import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import cv2
import pytest
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_LANDMARKS


def _anchors_from_known_H(H, names):
    Hinv = np.linalg.inv(H)
    anchors = []
    for name in names:
        cx, cy = COURT_LANDMARKS[name]
        v = Hinv @ np.array([cx, cy, 1.0])
        anchors.append({"landmark": name, "px": [float(v[0] / v[2]), float(v[1] / v[2])]})
    return anchors


def test_solve_h_ref_roundtrips_anchors():
    H = np.array([[0.05, 0.001, -2.0], [0.002, 0.04, -1.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left", "far_baseline_right", "center"]
    anchors = _anchors_from_known_H(H, names)
    H_ref = solve_h_ref(anchors)
    for a in anchors:
        px = np.array([[a["px"]]], dtype=np.float32)
        court = cv2.perspectiveTransform(px, H_ref).reshape(-1)
        exp = COURT_LANDMARKS[a["landmark"]]
        assert abs(court[0] - exp[0]) < 0.5 and abs(court[1] - exp[1]) < 0.5


def test_solve_h_ref_rejects_too_few_anchors():
    with pytest.raises(ValueError):
        solve_h_ref([{"landmark": "center", "px": [1, 2]}])


def test_solve_h_ref_rejects_unknown_landmark():
    anchors = [{"landmark": "not_a_real_point", "px": [1, 2]}] * 4
    with pytest.raises(KeyError):
        solve_h_ref(anchors)


def test_load_calibration(tmp_path):
    cfg = {"video": "x.mov", "reference_frame_index": 3,
           "anchors": [{"landmark": "center", "px": [10, 20]}]}
    p = tmp_path / "x.json"
    p.write_text(json.dumps(cfg))
    loaded = load_calibration(str(p))
    assert loaded["reference_frame_index"] == 3
    assert loaded["anchors"][0]["landmark"] == "center"
