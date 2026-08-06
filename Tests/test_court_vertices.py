import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import pytest
import Backend.src.court_keypoints as ck
from Backend.src.court_keypoints import CourtVertex, _vertices_to_court_vertices
from Backend.src.court_config import COURT_VERTICES


def test_vertices_to_court_vertices_pairs_coords():
    n = 33
    xy = np.zeros((n, 2), dtype=np.float32)
    conf = np.zeros(n, dtype=np.float32)
    xy[16] = (100.0, 200.0)
    conf[16] = 0.9
    verts = _vertices_to_court_vertices(xy, conf)
    assert len(verts) == 33
    v16 = verts[16]
    assert (v16.court_x, v16.court_y) == COURT_VERTICES[16]
    assert v16.px == 100.0 and v16.py == 200.0 and v16.confidence == pytest.approx(0.9)


def test_vertices_to_court_vertices_out_of_bounds():
    xy = np.zeros((10, 2), dtype=np.float32)
    conf = np.zeros(10, dtype=np.float32)
    verts = _vertices_to_court_vertices(xy, conf)
    assert len(verts) == 10  # only vertices 0..9 have data


class _FakeKeyPoints:
    def __init__(self, xy, confidence):
        self.xy = xy
        self.keypoint_confidence = confidence


def test_detect_court_vertices_parses(monkeypatch):
    n = 33
    xy = np.zeros((1, n, 2), dtype=np.float32)
    conf = np.zeros((1, n), dtype=np.float32)
    xy[0, 32] = (500.0, 600.0)
    conf[0, 32] = 0.8

    class _FakeModel:
        def infer(self, frame, confidence):
            return ["raw"]

    monkeypatch.setattr(ck, "_get_model", lambda: _FakeModel())
    monkeypatch.setattr(ck.sv.KeyPoints, "from_inference",
                        staticmethod(lambda raw: _FakeKeyPoints(xy, conf)))
    verts = ck.detect_court_vertices(np.zeros((10, 10, 3), np.uint8))
    v32 = verts[32]
    assert (v32.court_x, v32.court_y) == COURT_VERTICES[32]
    assert v32.px == 500.0 and v32.py == 600.0


def test_detect_court_vertices_empty(monkeypatch):
    class _FakeModel:
        def infer(self, frame, confidence):
            return ["raw"]

    monkeypatch.setattr(ck, "_get_model", lambda: _FakeModel())
    monkeypatch.setattr(ck.sv.KeyPoints, "from_inference",
                        staticmethod(lambda raw: _FakeKeyPoints(np.empty((0, 0, 2)), None)))
    assert ck.detect_court_vertices(np.zeros((10, 10, 3), np.uint8)) == []
