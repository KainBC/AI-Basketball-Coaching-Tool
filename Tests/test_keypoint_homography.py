import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import pytest
import Backend.src.keypoint_homography as kh
from Backend.src.court_keypoints import CourtVertex

# A benign court->pixel camera matrix; corners land inside a 2026x1134 frame.
H_C2P = np.array([[18.0, 1.5, 350.0],
                  [2.0, 9.0, 150.0],
                  [0.0004, 0.0001, 1.0]])
FRAME = np.zeros((1134, 2026, 3), np.uint8)

# Six well-spread court points (x=width, y=length).
COURT_PTS = [(0.0, 0.0), (50.0, 0.0), (25.0, 47.0),
             (0.0, 94.0), (50.0, 94.0), (17.0, 19.0)]


def _pixel(cx, cy):
    v = H_C2P @ np.array([cx, cy, 1.0])
    return v[0] / v[2], v[1] / v[2]


def _verts(court_pts, conf=0.9):
    out = []
    for cx, cy in court_pts:
        px, py = _pixel(cx, cy)
        out.append(CourtVertex(cx, cy, px, py, conf))
    return out


def test_recovers_known_homography(monkeypatch):
    monkeypatch.setattr(kh, "detect_court_vertices", lambda frame: _verts(COURT_PTS))
    est = kh.KeypointHomographyEstimator()
    assert est.update(FRAME) is True
    assert est.has_homography and est.H_age == 0
    for cx, cy in COURT_PTS:
        px, py = _pixel(cx, cy)
        got = est.transform(np.array([[px, py]], dtype=np.float32))[0]
        assert abs(got[0] - cx) < 0.5 and abs(got[1] - cy) < 0.5


def test_ransac_rejects_outlier(monkeypatch):
    good = _verts(COURT_PTS)
    good.append(CourtVertex(25.0, 47.0, 5.0, 5.0, 0.9))  # same court pt, bogus pixel
    monkeypatch.setattr(kh, "detect_court_vertices", lambda frame: good)
    est = kh.KeypointHomographyEstimator()
    assert est.update(FRAME) is True
    px, py = _pixel(0.0, 0.0)
    got = est.transform(np.array([[px, py]], dtype=np.float32))[0]
    assert abs(got[0] - 0.0) < 0.5 and abs(got[1] - 0.0) < 0.5


def test_reuse_last_good_when_sparse(monkeypatch):
    seq = [_verts(COURT_PTS), _verts(COURT_PTS[:2])]  # 6 then 2 vertices
    monkeypatch.setattr(kh, "detect_court_vertices", lambda frame: seq.pop(0))
    est = kh.KeypointHomographyEstimator()
    assert est.update(FRAME) is True
    good = est.transform(np.array([[_pixel(0.0, 0.0)]], dtype=np.float32).reshape(1, 2))[0]
    assert est.update(FRAME) is False  # only 2 vertices -> sparse
    assert est.H_age == 1 and est.has_homography  # kept last good H
    still = est.transform(np.array([[_pixel(0.0, 0.0)]], dtype=np.float32).reshape(1, 2))[0]
    assert np.allclose(good, still)


def test_low_confidence_filtered(monkeypatch):
    monkeypatch.setattr(kh, "detect_court_vertices",
                        lambda frame: _verts(COURT_PTS, conf=0.1))
    est = kh.KeypointHomographyEstimator(min_confidence=0.5)
    assert est.update(FRAME) is False
    assert not est.has_homography and est.transform(np.zeros((1, 2), np.float32)) is None


def test_findhomography_none_is_handled(monkeypatch):
    # Deterministically exercise the "findHomography returned None" branch.
    monkeypatch.setattr(kh, "detect_court_vertices", lambda frame: _verts(COURT_PTS))
    monkeypatch.setattr(kh.cv2, "findHomography", lambda *a, **k: (None, None))
    est = kh.KeypointHomographyEstimator()
    assert est.update(FRAME) is False
    assert not est.has_homography and est.H_age == 1
