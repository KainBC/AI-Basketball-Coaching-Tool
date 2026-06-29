import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import cv2
from Backend.src.homography import HomographyEstimator, _valid

FRAME = np.zeros((480, 640, 3), dtype=np.uint8)
GRAY = np.zeros((480, 640), dtype=np.uint8)

H_REF = np.array([[0.07, 0.0, 0.0], [0.0, 0.19, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


class _FakeTracker:
    def __init__(self, M):
        self._M = M
    def track(self, frame_gray):
        return self._M


def _est(M):
    est = HomographyEstimator(H_REF, GRAY)
    est._tracker = _FakeTracker(M)
    return est


def test_identity_motion_gives_h_ref():
    est = _est(np.eye(3))
    assert est.update(FRAME) is True
    assert np.allclose(est._H, H_REF)
    out = est.transform(np.array([[100.0, 100.0]], dtype=np.float32))
    exp = cv2.perspectiveTransform(np.array([[[100.0, 100.0]]], dtype=np.float32), H_REF).reshape(-1)
    assert np.allclose(out[0], exp, atol=1e-3)


def test_known_motion_composes():
    M = np.array([[1, 0, 10], [0, 1, 5], [0, 0, 1]], dtype=np.float64)
    est = _est(M)
    assert est.update(FRAME) is True
    assert np.allclose(est._H, H_REF @ M)


def test_failed_track_keeps_old_H():
    est = _est(np.eye(3))
    est.update(FRAME)
    H_before = est._H.copy()
    est._tracker = _FakeTracker(None)
    assert est.update(FRAME) is False
    assert np.allclose(est._H, H_before)
    assert est.H_age >= 1


def test_valid_accepts_sane_rejects_garbage():
    assert _valid(H_REF, FRAME.shape) is True
    garbage = np.array([[1e-4, 0, 0], [0, 1e-4, 0], [0, 0, 1]], dtype=np.float64)
    assert _valid(garbage, FRAME.shape) is False


def test_from_config_builds_h_ref(tmp_path, monkeypatch):
    import json
    from Backend.src.court_config import COURT_LANDMARKS
    Hknown = np.array([[0.05, 0.0, -1.0], [0.0, 0.04, -1.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    Hinv = np.linalg.inv(Hknown)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left", "far_baseline_right"]
    anchors = []
    for n in names:
        cx, cy = COURT_LANDMARKS[n]
        v = Hinv @ np.array([cx, cy, 1.0]); anchors.append({"landmark": n, "px": [float(v[0]/v[2]), float(v[1]/v[2])]})
    cfg = {"video": "x.mov", "reference_frame_index": 0, "anchors": anchors}
    cfg_path = tmp_path / "x.json"; cfg_path.write_text(json.dumps(cfg))
    import Backend.src.homography as hm
    monkeypatch.setattr(hm, "_read_gray_frame", lambda video, idx: GRAY)
    est = HomographyEstimator.from_config(str(cfg_path), "x.mov")
    assert est.has_homography
    px = np.array([[anchors[0]["px"]]], dtype=np.float32)
    court = cv2.perspectiveTransform(px, est._H_ref).reshape(-1)
    exp = COURT_LANDMARKS[names[0]]
    assert abs(court[0]-exp[0]) < 0.5 and abs(court[1]-exp[1]) < 0.5
