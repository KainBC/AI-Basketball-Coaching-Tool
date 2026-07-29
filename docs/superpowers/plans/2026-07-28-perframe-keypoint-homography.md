# Per-Frame Keypoint Homography Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a `KeypointHomographyEstimator` that recomputes the homography every frame from all 33 detected court vertices with a RANSAC fit, improving top-down accuracy on panning footage — alongside (not replacing) the existing calibration-based estimator.

**Architecture:** `court_config.py` gains a 33-entry `COURT_VERTICES` table (sports-lib NBA court, transposed into our frame). `court_keypoints.py` gains `detect_court_vertices(frame)` returning every confident vertex paired with its court coordinate. A new `Backend/src/keypoint_homography.py` fits `court→pixel` via `cv2.findHomography(..., RANSAC)` each frame, inverts to `pixel→court`, reuses the last good H when a frame is sparse, and reuses `_valid`/`_COURT_CORNERS`/`transform`/`debug_frame` semantics from `homography.py`. The visual script swaps estimator via one constant.

**Tech Stack:** Python 3.11, OpenCV (`findHomography` RANSAC, `perspectiveTransform`), NumPy, `supervision` + local `inference` model (already wired), pytest.

## Global Constraints

- **Non-destructive:** do NOT change `solve_h_ref`, `HomographyEstimator`, `CameraTracker`, `auto_calibrate.py`, `detect_court_keypoints`, `LANDMARK_BY_VERTEX`, `COURT_LANDMARKS`, or the calibration JSON schema. All are reused/kept as the fallback path.
- `COURT_VERTICES` are in our court frame (x = width 0–50, y = length 0–94), 33 entries, indices 0–32, exact values from the spec table.
- `KeypointHomographyEstimator` must expose exactly: `update(frame) -> bool`, `transform(pixel_points) -> np.ndarray | None`, `has_homography` (property), `H_age` (property), `debug_frame(frame) -> np.ndarray` — matching `HomographyEstimator` so the visual script swaps in one line.
- RANSAC fit is `court → pixel` (threshold in pixels, default 10.0), then inverted for the stored `pixel → court` matrix.
- On <4 confident vertices, `findHomography` None, singular inverse, or `_valid` failure: keep the last good H, increment `H_age`, return `False`. Never raise on a bad frame.
- The `inference`/torch imports stay lazy (via `_get_model`); unit tests mock detection and run offline.
- Tests import via `sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))` then `from Backend.src.<mod> import ...`.

---

### Task 1: `COURT_VERTICES` table (`court_config.py`)

**Files:**
- Modify: `Backend/src/court_config.py` (append)
- Test: `Tests/test_court_config_vertices.py`

**Interfaces:**
- Produces: `COURT_VERTICES: list[tuple[float, float]]` (33 entries, our court frame).

- [ ] **Step 1: Write the failing test**

Create `Tests/test_court_config_vertices.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_court_config_vertices.py -v`
Expected: FAIL — `ImportError: cannot import name 'COURT_VERTICES'`

- [ ] **Step 3: Write minimal implementation**

Append to `Backend/src/court_config.py`:

```python
# Full 33-vertex court model, index-aligned with the court-keypoint model's
# output (roboflow `sports` NBA CourtConfiguration.vertices). Transposed from the
# sports frame (x=length, y=width) into our frame (x=width 0-50, y=length 0-94)
# and converted cm->ft (ROUND_CEILING to 0.01). The 11 indices that coincide with
# COURT_LANDMARKS agree with court_keypoints.LANDMARK_BY_VERTEX.
COURT_VERTICES: list[tuple[float, float]] = [
    (0.00, 0.00),    # 00 near_baseline_left
    (2.99, 0.00),    # 01
    (17.00, 0.00),   # 02
    (33.01, 0.00),   # 03
    (47.02, 0.00),   # 04
    (50.00, 0.00),   # 05 near_baseline_right
    (25.00, 5.25),   # 06 near rim
    (2.99, 13.92),   # 07
    (47.02, 13.92),  # 08
    (17.00, 19.00),  # 09 near_ft_left
    (25.00, 19.00),  # 10 near ft center
    (33.01, 19.00),  # 11 near_ft_right
    (0.00, 27.40),   # 12
    (25.00, 29.01),  # 13 near 3pt apex
    (50.00, 27.40),  # 14
    (0.00, 46.99),   # 15 left_sideline_half
    (25.00, 46.99),  # 16 center
    (50.00, 46.99),  # 17 right_sideline_half
    (0.00, 66.61),   # 18
    (25.00, 65.00),  # 19 far 3pt apex
    (50.00, 66.61),  # 20
    (17.00, 75.00),  # 21 far_ft_left
    (25.00, 75.00),  # 22 far ft center
    (33.01, 75.00),  # 23 far_ft_right
    (2.99, 80.09),   # 24
    (47.02, 80.09),  # 25
    (25.00, 88.75),  # 26 far rim
    (0.00, 94.00),   # 27 far_baseline_left
    (2.99, 94.00),   # 28
    (17.00, 94.00),  # 29
    (33.01, 94.00),  # 30
    (47.02, 94.00),  # 31
    (50.00, 94.00),  # 32 far_baseline_right
]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_court_config_vertices.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Commit**

```bash
git add Backend/src/court_config.py Tests/test_court_config_vertices.py
git commit -m "feat: add 33-vertex COURT_VERTICES court model"
```

---

### Task 2: `detect_court_vertices` (`court_keypoints.py`)

**Files:**
- Modify: `Backend/src/court_keypoints.py`
- Test: `Tests/test_court_vertices.py`

**Interfaces:**
- Consumes: `COURT_VERTICES` (Task 1); existing `_get_model`, `DETECTION_CONFIDENCE`, `sv` (unchanged).
- Produces: `CourtVertex(court_x: float, court_y: float, px: float, py: float, confidence: float)` (frozen dataclass); `_vertices_to_court_vertices(xy, confidence) -> list[CourtVertex]`; `detect_court_vertices(frame) -> list[CourtVertex]`.

- [ ] **Step 1: Write the failing test**

Create `Tests/test_court_vertices.py`:

```python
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
        self.confidence = confidence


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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_court_vertices.py -v`
Expected: FAIL — `ImportError: cannot import name 'CourtVertex'`

- [ ] **Step 3: Write minimal implementation**

In `Backend/src/court_keypoints.py`, add the import near the top (after `import supervision as sv`):

```python
from Backend.src.court_config import COURT_VERTICES
```

Then append at the end of the module:

```python
@dataclass(frozen=True)
class CourtVertex:
    court_x: float
    court_y: float
    px: float
    py: float
    confidence: float


def _vertices_to_court_vertices(xy: np.ndarray, confidence: np.ndarray) -> list[CourtVertex]:
    """Pair each in-bounds model vertex with its COURT_VERTICES coordinate.

    xy: shape (N, 2) pixel coords; confidence: shape (N,). Emits one CourtVertex
    per vertex index within bounds of both arrays. No confidence filtering here.
    """
    vertices: list[CourtVertex] = []
    n = len(xy)
    for idx, (cx, cy) in enumerate(COURT_VERTICES):
        if idx >= n:
            continue
        vertices.append(CourtVertex(
            court_x=cx,
            court_y=cy,
            px=float(xy[idx][0]),
            py=float(xy[idx][1]),
            confidence=float(confidence[idx]),
        ))
    return vertices


def detect_court_vertices(frame: np.ndarray) -> list[CourtVertex]:
    """Run the local court-keypoint model on one BGR frame -> all court vertices.

    Returns [] when the model detects nothing. Confidence filtering is the
    caller's responsibility (KeypointHomographyEstimator gates on it).
    """
    model = _get_model()
    result = model.infer(frame, confidence=DETECTION_CONFIDENCE)[0]
    key_points = sv.KeyPoints.from_inference(result)
    if key_points.confidence is None or len(key_points.xy) == 0:
        return []
    return _vertices_to_court_vertices(key_points.xy[0], key_points.confidence[0])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_court_vertices.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add Backend/src/court_keypoints.py Tests/test_court_vertices.py
git commit -m "feat: detect_court_vertices returns all 33 court vertices"
```

---

### Task 3: `KeypointHomographyEstimator` (`keypoint_homography.py`)

**Files:**
- Create: `Backend/src/keypoint_homography.py`
- Test: `Tests/test_keypoint_homography.py`

**Interfaces:**
- Consumes: `detect_court_vertices`, `CourtVertex` (Task 2); `_valid`, `_COURT_CORNERS` (from `homography.py`, existing).
- Produces: `KeypointHomographyEstimator(min_confidence=0.5, ransac_thresh_px=10.0)` with `update`, `transform`, `has_homography`, `H_age`, `debug_frame`.

- [ ] **Step 1: Write the failing test**

Create `Tests/test_keypoint_homography.py`:

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_keypoint_homography.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'Backend.src.keypoint_homography'`

- [ ] **Step 3: Write minimal implementation**

Create `Backend/src/keypoint_homography.py`:

```python
from __future__ import annotations

import cv2
import numpy as np

from Backend.src.court_keypoints import detect_court_vertices
from Backend.src.homography import _valid, _COURT_CORNERS


class KeypointHomographyEstimator:
    """Per-frame homography from detected court vertices.

    On each update, fits court->pixel over all confident vertices with RANSAC
    (rejecting bad keypoints), inverts to pixel->court, and validates. Keeps the
    last good H when a frame is too sparse or the fit is rejected. Interface
    matches HomographyEstimator so it is a drop-in for the visual pipeline.
    """

    def __init__(self, min_confidence: float = 0.5, ransac_thresh_px: float = 10.0) -> None:
        self._min_conf = min_confidence
        self._ransac_thresh = ransac_thresh_px
        self._H: "np.ndarray | None" = None
        self._H_age = 0

    def update(self, frame: np.ndarray) -> bool:
        verts = [v for v in detect_court_vertices(frame) if v.confidence >= self._min_conf]
        if len(verts) < 4:
            self._H_age += 1
            return False

        court = np.array([[v.court_x, v.court_y] for v in verts], dtype=np.float32)
        pixel = np.array([[v.px, v.py] for v in verts], dtype=np.float32)
        H_c2p, _ = cv2.findHomography(court, pixel, cv2.RANSAC, self._ransac_thresh)
        if H_c2p is None:
            self._H_age += 1
            return False
        try:
            H = np.linalg.inv(H_c2p)
        except np.linalg.LinAlgError:
            self._H_age += 1
            return False
        if not _valid(H, frame.shape):
            self._H_age += 1
            return False

        self._H = H
        self._H_age = 0
        return True

    def transform(self, pixel_points: np.ndarray) -> "np.ndarray | None":
        if self._H is None:
            return None
        pts = pixel_points.reshape(-1, 1, 2).astype(np.float32)
        return cv2.perspectiveTransform(pts, self._H).reshape(-1, 2)

    def debug_frame(self, frame: np.ndarray) -> np.ndarray:
        out = frame.copy()
        if self._H is not None:
            Hinv = np.linalg.inv(self._H)
            corners = cv2.perspectiveTransform(_COURT_CORNERS.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
            for i, j in [(0, 1), (1, 3), (3, 2), (2, 0)]:
                cv2.line(out, tuple(corners[i].astype(int)), tuple(corners[j].astype(int)), (255, 100, 0), 3)
        cv2.putText(out, f"H_age={self._H_age}  H={'OK' if self._H is not None else 'NONE'}",
                    (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        return out

    @property
    def has_homography(self) -> bool:
        return self._H is not None

    @property
    def H_age(self) -> int:
        return self._H_age
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_keypoint_homography.py -v`
Expected: PASS (5 tests)

- [ ] **Step 5: Run the full offline suite**

Run: `.venv/bin/pytest Tests/ -q`
Expected: all pass; no new module imports `inference`/torch at load time.

- [ ] **Step 6: Commit**

```bash
git add Backend/src/keypoint_homography.py Tests/test_keypoint_homography.py
git commit -m "feat: KeypointHomographyEstimator (per-frame RANSAC homography)"
```

---

### Task 4: Wire the estimator toggle into the visual pipeline

**Files:**
- Modify: `Tests/test_homography_animation.py`

**Interfaces:**
- Consumes: `KeypointHomographyEstimator` (Task 3); existing `HomographyEstimator.from_config`.

This task adds a one-constant toggle so the same script runs either estimator. No unit test (it is a visual smoke script); it is compile-checked, and validated manually in Task 5.

- [ ] **Step 1: Add the import and toggle**

In `Tests/test_homography_animation.py`, add after the existing `from Backend.src.homography import ...` line:

```python
from Backend.src.keypoint_homography import KeypointHomographyEstimator

# True  -> per-frame keypoint homography (no calibration file needed)
# False -> calibration-based estimator (Backend/calibrations/hudltest.json)
USE_KEYPOINT_HOMOGRAPHY = True
```

- [ ] **Step 2: Swap the estimator construction**

Replace the line:

```python
    estimator  = HomographyEstimator.from_config(CALIB_PATH, INPUT_PATH)
```

with:

```python
    estimator  = (KeypointHomographyEstimator() if USE_KEYPOINT_HOMOGRAPHY
                  else HomographyEstimator.from_config(CALIB_PATH, INPUT_PATH))
```

- [ ] **Step 3: Compile-check**

Run: `.venv/bin/python -m py_compile Tests/test_homography_animation.py`
Expected: no output (exit 0).

- [ ] **Step 4: Commit**

```bash
git add Tests/test_homography_animation.py
git commit -m "feat: toggle KeypointHomographyEstimator in homography animation script"
```

---

### Task 5: Manual validation on real footage (needs model + key)

Not CI — requires the `inference` model, weights, and `ROBOFLOW_API_KEY`.

- [ ] **Step 1: Run the per-frame pipeline**

Run:
```bash
ROBOFLOW_API_KEY=$ROBOFLOW_API_KEY .venv/bin/python Tests/test_homography_animation.py
```
Expected: processes ~461 frames; per-frame `H=OK` on most frames. Writes
`Tests/Test Outputs/homography_animation.mp4` + `homography_debug_frame.jpg`.

- [ ] **Step 2: Compare overlays**

Extract a mid-clip frame from the output video and inspect the top-down panel
against the calibration-based run (set `USE_KEYPOINT_HOMOGRAPHY = False` and
re-run for the A/B). Confirm whether near-side positions track better as the
camera pans, and whether the court outline is stable (note jitter if present).

- [ ] **Step 3: Record findings**

Note the result in the PR / spec addendum: does per-frame + 33-vertex + RANSAC
visibly improve near-court accuracy, and is any per-frame jitter acceptable? If
the model still never exposes near-court vertices, record that the remaining
lever is a custom-trained model.

---

## Notes for the implementer

- Tasks 1–4 are fully offline and deterministic; only Task 5 touches the real model.
- Keep the `inference`/torch imports lazy (inside `_get_model` / `_ensure_mps_stream_compat`) — do not import them at module top in `court_keypoints.py` or `keypoint_homography.py`.
- `_valid` and `_COURT_CORNERS` are imported from `homography.py`; do not duplicate them.
- Do not modify the calibration path — this is additive.
