# Keypoint-Based Homography Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the broken color-segmentation court-corner detection with Roboflow court-keypoint detection + landmark-correspondence homography, so players plot correctly on the top-down court.

**Architecture:** A public Roboflow keypoint model (`basketball-court-detection-2`) returns named court landmarks per frame (run periodically). Each detected keypoint is matched to its known real-world court coordinate (a hardcoded table), and `cv2.findHomography(..., RANSAC)` solves the transform. `H` is stabilized across frames (reused between periodic solves).

**Tech Stack:** Python 3.11, OpenCV, NumPy, Roboflow Inference SDK (`inference_sdk`), pytest.

---

## Environment / conventions

- Run from repo root: `cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"`.
- Use the venv directly: `.venv/bin/python`, `.venv/bin/pytest`.
- Tests import via `from Backend.src.X import Y`; the root `conftest.py` puts the repo root on `sys.path`. New test files follow the existing pattern (see `Tests/test_tracking.py`).
- Tasks 2–6 are pure unit tests (Roboflow mocked) and need NO API key. Tasks 1 and 7 hit the live model and need `ROBOFLOW_API_KEY` set (it is already exported in this environment) plus `Tests/Test Videos/hudltest.mov`.

---

## Task 1: Probe the keypoint model (DISCOVERY — produces the mapping data)

This task is exploratory: it runs the live public model on a real frame to learn (a) the exact `model_id`/version that works, (b) the JSON response shape, and (c) which keypoint **index** sits on which court landmark. Its output (a confirmed response shape + a filled-in `COURT_KEYPOINTS` table) feeds Tasks 2–4.

**Files:**
- Create (scratch, not committed): `/tmp/probe_keypoints.py`
- Produces: findings recorded in this plan's "Probe results" appendix + the table used in Task 2.

- [ ] **Step 1: Write the probe script** `/tmp/probe_keypoints.py`

```python
import sys, json, cv2
sys.path.insert(0, "/Users/kaincorkeron/AI BASKETBALL DRAWER")
import os
from inference_sdk import InferenceHTTPClient

MODEL_ID = os.environ.get("KP_MODEL_ID", "basketball-court-detection-2/18")
client = InferenceHTTPClient(api_url="https://detect.roboflow.com",
                             api_key=os.environ["ROBOFLOW_API_KEY"])

cap = cv2.VideoCapture("Tests/Test Videos/hudltest.mov")
ok, frame = cap.read(); cap.release()
assert ok, "could not read frame"

result = client.infer(frame, model_id=MODEL_ID)
print("TOP-LEVEL KEYS:", list(result.keys()) if isinstance(result, dict) else type(result))
preds = result["predictions"] if isinstance(result, dict) else result
print("num predictions:", len(preds))
if preds:
    p0 = preds[0]
    print("prediction[0] keys:", list(p0.keys()))
    kps = p0.get("keypoints", [])
    print("num keypoints:", len(kps))
    if kps:
        print("keypoint[0]:", json.dumps(kps[0], indent=2))
    # overlay index labels on the frame for visual identification
    out = frame.copy()
    for kp in kps:
        x, y = int(kp["x"]), int(kp["y"])
        idx = kp.get("class_id", kp.get("class"))
        cv2.circle(out, (x, y), 6, (0, 0, 255), -1)
        cv2.putText(out, str(idx), (x + 6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    cv2.imwrite("/tmp/keypoints_overlay.jpg", out)
    print("wrote /tmp/keypoints_overlay.jpg")
```

- [ ] **Step 2: Run it and confirm the model works**

```bash
.venv/bin/python /tmp/probe_keypoints.py
```
If `basketball-court-detection-2/18` returns 0 predictions or 404s, retry with alternates by setting `KP_MODEL_ID` (e.g. `nba-court-keypoint-detection-u9n5v-gwoaa/1`, `basketball-court-detection-fevi7/1`). Record the `model_id` that returns keypoints with reasonable confidence.

- [ ] **Step 3: Identify the slot→landmark mapping**

Open `/tmp/keypoints_overlay.jpg`. For each labeled index that lands on a recognizable court line/intersection, note which physical landmark it is (e.g., "index 0 = near-left baseline corner"). You won't need all 33 — record every index whose physical location you can identify confidently.

- [ ] **Step 4: Record findings in this plan**

Append to the "## Probe results" section at the bottom of this file:
- the working `model_id` (with version),
- the confirmed response shape (where keypoints live, and whether the slot id is in `class_id` or `class`),
- the slot→landmark identifications.

- [ ] **Step 5: Commit the recorded findings**

```bash
git add docs/superpowers/plans/2026-06-29-keypoint-homography.md
git commit -m "docs: record keypoint model probe results"
```

---

## Task 2: `court_config.py` — geometry + keypoint→coordinate table

**Files:**
- Create: `Backend/src/court_config.py`
- Create: `Tests/test_court_config.py`

Court coordinate system: `x` ∈ [0, 50] across the width (0 = left sideline), `y` ∈ [0, 94] along the length (0 = near baseline). Coordinates below are NBA-spec landmarks (16 ft paint → paint edges at x=17 and x=33; free-throw line 19 ft from baseline; half-court at y=47). Fill the dict from Task 1's identified slots — the entries below are the canonical coordinates for the common landmarks; key each by the index Task 1 found for that landmark.

- [ ] **Step 1: Write the failing test** `Tests/test_court_config.py`

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT, COURT_KEYPOINTS


def test_court_dimensions():
    assert COURT_WIDTH_FT == 50.0
    assert COURT_LENGTH_FT == 94.0


def test_keypoints_within_bounds():
    assert len(COURT_KEYPOINTS) >= 4
    for idx, (x, y) in COURT_KEYPOINTS.items():
        assert isinstance(idx, int)
        assert 0.0 <= x <= COURT_WIDTH_FT, f"slot {idx} x={x} out of range"
        assert 0.0 <= y <= COURT_LENGTH_FT, f"slot {idx} y={y} out of range"


def test_keypoint_indices_unique():
    assert len(COURT_KEYPOINTS) == len(set(COURT_KEYPOINTS.keys()))
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_court_config.py -v
```
Expected: `ModuleNotFoundError: No module named 'Backend.src.court_config'`.

- [ ] **Step 3: Write `Backend/src/court_config.py`**

Use the indices recorded in Task 1. Template with canonical coordinates for the standard landmarks (adjust the keys to match Task 1's index assignments; include exactly the slots you identified):

```python
"""Basketball court geometry and the model-keypoint → court-coordinate table.

Coordinate system (feet):
  x: 0 = left sideline  → 50 = right sideline
  y: 0 = near baseline  → 94 = far baseline
NBA-spec dimensions: 16 ft paint (edges at x=17, x=33), free-throw line 19 ft
from each baseline, half-court at y=47.
"""
from __future__ import annotations

COURT_WIDTH_FT = 50.0
COURT_LENGTH_FT = 94.0

# Model keypoint slot (class_id) → known court coordinate (x_ft, y_ft).
# Keys MUST match the indices identified in the Task 1 probe.
COURT_KEYPOINTS: dict[int, tuple[float, float]] = {
    # --- near baseline ---
    0:  (0.0,  0.0),     # near-left baseline corner
    1:  (50.0, 0.0),     # near-right baseline corner
    2:  (17.0, 0.0),     # near paint, left edge @ baseline
    3:  (33.0, 0.0),     # near paint, right edge @ baseline
    # --- near free-throw line (19 ft) ---
    4:  (17.0, 19.0),    # near FT line, left
    5:  (33.0, 19.0),    # near FT line, right
    # --- half court (y=47) ---
    6:  (0.0,  47.0),    # left sideline @ half court
    7:  (50.0, 47.0),    # right sideline @ half court
    8:  (25.0, 47.0),    # center
    # --- far free-throw line (94-19=75) ---
    9:  (17.0, 75.0),    # far FT line, left
    10: (33.0, 75.0),    # far FT line, right
    # --- far baseline ---
    11: (17.0, 94.0),    # far paint, left edge @ baseline
    12: (33.0, 94.0),    # far paint, right edge @ baseline
    13: (0.0,  94.0),    # far-left baseline corner
    14: (50.0, 94.0),    # far-right baseline corner
}
```

(Keep only the slots actually identified in Task 1; delete or remap any that the probe didn't confirm. The test only requires ≥4 valid, unique, in-bounds entries.)

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/test_court_config.py -v
```
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add Backend/src/court_config.py Tests/test_court_config.py
git commit -m "feat: add court geometry + keypoint coordinate table"
```

---

## Task 3: `detection.py` — CourtKeypoint + detect_court_keypoints

**Files:**
- Modify: `Backend/src/detection.py`
- Create: `Tests/test_detect_keypoints.py`

- [ ] **Step 1: Write the failing test** `Tests/test_detect_keypoints.py`

Mocks the Inference client so no network/API key is needed. The mock response uses the shape confirmed in Task 1 (keypoints nested under `predictions[0]`, each with `x`, `y`, `confidence`, `class_id`).

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from unittest.mock import patch, MagicMock
import numpy as np
from Backend.src.detection import detect_court_keypoints, CourtKeypoint


def _fake_result():
    return {
        "predictions": [
            {
                "x": 1000, "y": 500, "width": 1, "height": 1,
                "confidence": 0.9, "class": "court", "class_id": 0,
                "keypoints": [
                    {"x": 181.0, "y": 685.0, "confidence": 0.92, "class_id": 0, "class": "0"},
                    {"x": 1989.0, "y": 822.0, "confidence": 0.40, "class_id": 1, "class": "1"},
                    {"x": 46.0, "y": 1133.0, "confidence": 0.88, "class_id": 6, "class": "6"},
                ],
            }
        ],
        "image": {"width": 2026, "height": 1134},
    }


def test_detect_court_keypoints_parses_all_points():
    frame = np.zeros((1134, 2026, 3), dtype=np.uint8)
    mock_client = MagicMock()
    mock_client.infer.return_value = _fake_result()
    with patch("Backend.src.detection._get_client", return_value=mock_client):
        kps = detect_court_keypoints(frame)
    assert len(kps) == 3
    assert all(isinstance(k, CourtKeypoint) for k in kps)
    k0 = next(k for k in kps if k.index == 0)
    assert k0.x == 181.0 and k0.y == 685.0 and abs(k0.confidence - 0.92) < 1e-6


def test_detect_court_keypoints_empty_when_no_predictions():
    frame = np.zeros((10, 10, 3), dtype=np.uint8)
    mock_client = MagicMock()
    mock_client.infer.return_value = {"predictions": [], "image": {}}
    with patch("Backend.src.detection._get_client", return_value=mock_client):
        assert detect_court_keypoints(frame) == []
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_detect_keypoints.py -v
```
Expected: `ImportError: cannot import name 'detect_court_keypoints'`.

- [ ] **Step 3: Add to `Backend/src/detection.py`**

Add the constant near the other module constants:
```python
KEYPOINT_MODEL_ID = "basketball-court-detection-2/18"  # confirmed/overridden by Task 1
```

Add the dataclass after `PlayerDetection`:
```python
@dataclass(frozen=True)
class CourtKeypoint:
    index: int
    x: float
    y: float
    confidence: float
```

Add the function at the end of the file:
```python
def detect_court_keypoints(frame: np.ndarray) -> list["CourtKeypoint"]:
    """Run the public court-keypoint model on a BGR frame.

    Returns every detected keypoint with its model slot index (class_id),
    pixel position, and confidence. No filtering — the homography layer
    decides which to use.
    """
    client = _get_client()
    result = client.infer(frame, model_id=KEYPOINT_MODEL_ID)

    preds = result.get("predictions", []) if isinstance(result, dict) else result
    if not preds:
        return []

    raw_kps = preds[0].get("keypoints", [])
    keypoints: list[CourtKeypoint] = []
    for kp in raw_kps:
        idx = kp.get("class_id")
        if idx is None:
            cls = kp.get("class")
            idx = int(cls) if cls is not None and str(cls).isdigit() else None
        if idx is None:
            continue
        keypoints.append(CourtKeypoint(
            index=int(idx),
            x=float(kp["x"]),
            y=float(kp["y"]),
            confidence=float(kp.get("confidence", 0.0)),
        ))
    return keypoints
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/test_detect_keypoints.py -v
```
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add Backend/src/detection.py Tests/test_detect_keypoints.py
git commit -m "feat: add court keypoint detection to detection.py"
```

---

## Task 4: `homography.py` rewrite — keypoint-driven solve

**Files:**
- Modify: `Backend/src/homography.py` (full rewrite)
- Create: `Tests/test_homography.py`

- [ ] **Step 1: Write the failing tests** `Tests/test_homography.py`

These tests **patch `COURT_KEYPOINTS`** with a controlled, non-degenerate table (four court corners + center — general position, well-conditioned for `findHomography`) so they don't depend on whatever indices Task 1 produces.

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from unittest.mock import patch
import numpy as np
from Backend.src.homography import HomographyEstimator, _valid
from Backend.src.detection import CourtKeypoint

FRAME = np.zeros((1134, 2026, 3), dtype=np.uint8)

# Controlled non-degenerate court table for tests (no 3 points collinear).
_TEST_COURT = {
    0: (0.0, 0.0), 1: (50.0, 0.0), 2: (0.0, 94.0), 3: (50.0, 94.0), 4: (25.0, 47.0),
}

# A known, well-conditioned world->image homography to synthesize keypoints.
_W2I = np.array([[ 18.0,  2.0, 300.0],
                 [  1.0, 11.0, 120.0],
                 [  0.0,  0.0,   1.0]], dtype=np.float64)


def _project(world_xy):
    v = _W2I @ np.array([world_xy[0], world_xy[1], 1.0])
    return v[0] / v[2], v[1] / v[2]


def _synth_keypoints(indices, conf=0.9):
    out = []
    for idx in indices:
        ix, iy = _project(_TEST_COURT[idx])
        out.append(CourtKeypoint(index=idx, x=ix, y=iy, confidence=conf))
    return out


def test_update_solves_and_transform_roundtrips():
    est = HomographyEstimator(detect_every=1, min_confidence=0.5)
    with patch("Backend.src.homography.COURT_KEYPOINTS", _TEST_COURT), \
         patch("Backend.src.homography.detect_court_keypoints",
               return_value=_synth_keypoints([0, 1, 2, 3, 4])):
        assert est.update(FRAME) is True
    assert est.has_homography
    ix, iy = _project(_TEST_COURT[4])           # center → should map back to (25, 47)
    out = est.transform(np.array([[ix, iy]], dtype=np.float32))
    assert out is not None
    assert abs(out[0][0] - 25.0) < 1.0 and abs(out[0][1] - 47.0) < 1.0


def test_sparse_keypoints_keep_old_H():
    est = HomographyEstimator(detect_every=1, min_confidence=0.5)
    with patch("Backend.src.homography.COURT_KEYPOINTS", _TEST_COURT), \
         patch("Backend.src.homography.detect_court_keypoints",
               return_value=_synth_keypoints([0, 1, 2, 3, 4])):
        est.update(FRAME)
    H_before = est._H.copy()
    with patch("Backend.src.homography.COURT_KEYPOINTS", _TEST_COURT), \
         patch("Backend.src.homography.detect_court_keypoints",
               return_value=_synth_keypoints([0, 1])):       # only 2 → too few
        assert est.update(FRAME) is False
    assert est.has_homography
    assert np.allclose(est._H, H_before)
    assert est.H_age >= 1


def test_low_confidence_filtered_out():
    est = HomographyEstimator(detect_every=1, min_confidence=0.8)
    with patch("Backend.src.homography.COURT_KEYPOINTS", _TEST_COURT), \
         patch("Backend.src.homography.detect_court_keypoints",
               return_value=_synth_keypoints([0, 1, 2, 3, 4], conf=0.5)):
        assert est.update(FRAME) is False       # all filtered → too few
    assert not est.has_homography


def test_cadence_skips_detection_between_intervals():
    est = HomographyEstimator(detect_every=30, min_confidence=0.5)
    with patch("Backend.src.homography.COURT_KEYPOINTS", _TEST_COURT), \
         patch("Backend.src.homography.detect_court_keypoints",
               return_value=_synth_keypoints([0, 1, 2, 3, 4])) as mock_det:
        est.update(FRAME)             # frame 1 → solves
        for _ in range(28):
            est.update(FRAME)         # frames 2..29 → skipped
        assert mock_det.call_count == 1
    assert est.has_homography


def test_valid_rejects_garbage_homography():
    # A good H (recovered from the synthetic projection) passes.
    good = HomographyEstimator(detect_every=1, min_confidence=0.5)
    with patch("Backend.src.homography.COURT_KEYPOINTS", _TEST_COURT), \
         patch("Backend.src.homography.detect_court_keypoints",
               return_value=_synth_keypoints([0, 1, 2, 3, 4])):
        good.update(FRAME)
    mask4 = np.ones((4, 1), dtype=np.uint8)
    assert _valid(good._H, mask4, FRAME.shape) is True
    # A garbage H that reprojects court corners far outside the frame is rejected.
    garbage = np.array([[1e-3, 0, 0], [0, 1e-3, 0], [0, 0, 1]], dtype=np.float64)
    assert _valid(garbage, mask4, FRAME.shape) is False
    # Too few inliers is rejected regardless of H quality.
    assert _valid(good._H, np.ones((3, 1), dtype=np.uint8), FRAME.shape) is False
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_homography.py -v
```
Expected: failures (current `HomographyEstimator` has no `detect_every` kwarg / `_valid` signature differs and uses color detection).

- [ ] **Step 3: Rewrite `Backend/src/homography.py` entirely**

```python
from __future__ import annotations

import cv2
import numpy as np

from Backend.src.detection import detect_court_keypoints
from Backend.src.court_config import COURT_KEYPOINTS, COURT_WIDTH_FT, COURT_LENGTH_FT

_COURT_CORNERS = np.array(
    [[0.0, 0.0], [COURT_WIDTH_FT, 0.0], [0.0, COURT_LENGTH_FT], [COURT_WIDTH_FT, COURT_LENGTH_FT]],
    dtype=np.float32,
)


class HomographyEstimator:
    def __init__(self, detect_every: int = 30, min_keypoints: int = 4, min_confidence: float = 0.5) -> None:
        self.detect_every = detect_every
        self.min_keypoints = min_keypoints
        self.min_confidence = min_confidence
        self._H: np.ndarray | None = None
        self._H_age: int = 0
        self._frame_idx: int = 0

    def update(self, frame: np.ndarray) -> bool:
        self._frame_idx += 1
        due = (self._frame_idx % self.detect_every == 1) or self._H is None or self._H_age > self.detect_every
        if not due:
            return False

        kps = detect_court_keypoints(frame)
        img_pts: list[tuple[float, float]] = []
        world_pts: list[tuple[float, float]] = []
        for kp in kps:
            if kp.confidence >= self.min_confidence and kp.index in COURT_KEYPOINTS:
                img_pts.append((kp.x, kp.y))
                world_pts.append(COURT_KEYPOINTS[kp.index])

        if len(img_pts) < self.min_keypoints:
            self._H_age += 1
            return False

        H, mask = cv2.findHomography(
            np.array(img_pts, dtype=np.float32),
            np.array(world_pts, dtype=np.float32),
            cv2.RANSAC, 5.0,
        )
        if not _valid(H, mask, frame.shape):
            self._H_age += 1
            return False

        self._H = H
        self._H_age = 0
        return True

    def transform(self, pixel_points: np.ndarray) -> np.ndarray | None:
        if self._H is None:
            return None
        pts = pixel_points.reshape(-1, 1, 2).astype(np.float32)
        return cv2.perspectiveTransform(pts, self._H).reshape(-1, 2)

    def debug_frame(self, frame: np.ndarray) -> np.ndarray:
        """Draw detected keypoints (idx + confidence) and, if H exists, the
        reprojected court outline, for visual alignment checking."""
        out = frame.copy()
        h, w = frame.shape[:2]
        try:
            kps = detect_court_keypoints(frame)
        except Exception:
            kps = []
        for kp in kps:
            used = kp.confidence >= self.min_confidence and kp.index in COURT_KEYPOINTS
            color = (0, 255, 0) if used else (0, 0, 255)
            cv2.circle(out, (int(kp.x), int(kp.y)), 6, color, -1)
            cv2.putText(out, f"{kp.index}:{kp.confidence:.2f}", (int(kp.x) + 6, int(kp.y)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        if self._H is not None:
            Hinv = np.linalg.inv(self._H)
            corners_img = cv2.perspectiveTransform(
                _COURT_CORNERS.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
            order = [0, 1, 3, 2]
            for i in range(4):
                a = tuple(corners_img[order[i]].astype(int))
                b = tuple(corners_img[order[(i + 1) % 4]].astype(int))
                cv2.line(out, a, b, (255, 100, 0), 3)
        status = f"H_age={self._H_age}  H={'OK' if self._H is not None else 'NONE'}"
        cv2.putText(out, status, (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        return out

    @property
    def has_homography(self) -> bool:
        return self._H is not None

    @property
    def H_age(self) -> int:
        return self._H_age


def _valid(H, mask, frame_shape) -> bool:
    if H is None:
        return False
    if abs(np.linalg.det(H)) < 1e-9:
        return False
    if mask is None or int(mask.sum()) < 4:
        return False
    # Sanity: the four court corners must reproject inside the image frame
    # (with generous margin), rejecting wildly distorted solves.
    h, w = frame_shape[:2]
    try:
        Hinv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return False
    corners_img = cv2.perspectiveTransform(_COURT_CORNERS.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
    margin_x, margin_y = w, h  # allow up to one frame-size beyond edges
    for x, y in corners_img:
        if not (-margin_x <= x <= 2 * w and -margin_y <= y <= 2 * h):
            return False
    return True
```

- [ ] **Step 4: Run the homography tests — expect pass**

```bash
.venv/bin/pytest Tests/test_homography.py -v
```
Expected: `5 passed`.

- [ ] **Step 5: Confirm dependent modules still import**

The worker `Backend/worker/pipeline.py` imports `HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT` from `Backend.src.homography`. The rewrite re-exports `COURT_WIDTH_FT`/`COURT_LENGTH_FT` (imported from `court_config`), so that import still resolves. Verify:

```bash
.venv/bin/python -c "from Backend.src.homography import HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT; print('import ok', COURT_WIDTH_FT, COURT_LENGTH_FT)"
```
Expected: `import ok 50.0 94.0`.

- [ ] **Step 6: Commit**

```bash
git add Backend/src/homography.py Tests/test_homography.py
git commit -m "feat: keypoint-driven homography with RANSAC + cadence/reuse"
```

---

## Task 5: Verify the animation test still wires up

**Files:**
- Inspect/adjust: `Tests/test_homography_animation.py`

The animation script imports `COURT_WIDTH_FT, COURT_LENGTH_FT` from `Backend.src.homography` and calls `estimator.update(frame)` / `estimator.transform(feet)` / `estimator.debug_frame(frame)` / `estimator.H_age` — all preserved by the rewrite. No `_in_bounds`/corner internals are referenced.

- [ ] **Step 1: Confirm the script imports and references resolve**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
.venv/bin/python -c "import ast; ast.parse(open('Tests/test_homography_animation.py').read()); print('parses')"
grep -nE "homography import|estimator\.|HomographyEstimator|_in_bounds|_detect_court" Tests/test_homography_animation.py
```
Expected: `parses`; the grep shows only `update/transform/debug_frame/H_age/has_homography` usage and the `COURT_WIDTH_FT/COURT_LENGTH_FT` import — no references to removed internals (`_in_bounds`, `_detect_court_corners`). If any removed symbol is referenced, update that line to use the public API (it should not be).

- [ ] **Step 2: Commit if any edit was needed**

```bash
git add Tests/test_homography_animation.py
git commit -m "chore: align animation test with keypoint homography API"
```
(If no edit was needed, skip the commit and note it.)

---

## Task 6: Full unit-test verification

**Files:** none (verification only)

- [ ] **Step 1: Run the full unit suite (Roboflow-mocked tests + existing pipeline)**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
.venv/bin/pytest Tests/test_court_config.py Tests/test_detect_keypoints.py Tests/test_homography.py Tests/test_tracking.py Tests/test_team_classifier.py -v
```
Expected: all pass (court_config 3, detect_keypoints 2, homography 5, tracking 8, team_classifier 7 = 25).

- [ ] **Step 2: Confirm no stale references to removed homography internals**

```bash
grep -rnE "_detect_court_corners|_quad_corners|_quad_area|_FLOOR_LO|_LINE_LO" Backend/ Tests/ | grep -v __pycache__ || echo "CLEAN"
```
Expected: `CLEAN`.

- [ ] **Step 3: Commit (no-op if clean)** — nothing to commit; proceed.

---

## Task 7: Manual visual validation on real footage (needs API key)

**Files:**
- Create (scratch, not committed): `/tmp/homog_validate.py`

This is the real acceptance check — confirms the slot→coordinate table is correct and that points project in-bounds. Requires `ROBOFLOW_API_KEY` and `Tests/Test Videos/hudltest.mov`.

- [ ] **Step 1: Write `/tmp/homog_validate.py`**

```python
import sys, cv2, numpy as np
sys.path.insert(0, "/Users/kaincorkeron/AI BASKETBALL DRAWER")
from Backend.src.homography import HomographyEstimator
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT

cap = cv2.VideoCapture("Tests/Test Videos/hudltest.mov")
ok, frame = cap.read(); cap.release()
est = HomographyEstimator(detect_every=1, min_confidence=0.5)
print("update:", est.update(frame), "has_H:", est.has_homography)
if est.has_homography:
    h, w = frame.shape[:2]
    probes = {"img_center": [w/2, h/2], "bottom_center": [w/2, h-1], "top_center": [w/2, 1]}
    world = est.transform(np.array(list(probes.values()), dtype=np.float32))
    for (name, _), wc in zip(probes.items(), world):
        inb = 0 <= wc[0] <= COURT_WIDTH_FT and 0 <= wc[1] <= COURT_LENGTH_FT
        print(f"  {name:14s} -> ({wc[0]:6.1f}, {wc[1]:6.1f}) ft  {'in' if inb else 'OUT'}")
cv2.imwrite("/tmp/homog_dbg_kp.jpg", est.debug_frame(frame))
print("wrote /tmp/homog_dbg_kp.jpg")
```

- [ ] **Step 2: Run and inspect**

```bash
.venv/bin/python /tmp/homog_validate.py
```
Open `/tmp/homog_dbg_kp.jpg`. **Acceptance:** the reprojected court outline (orange) aligns with the real court lines, used keypoints (green) sit on their landmarks, and the probe points report sensible in-bounds court coordinates (image center near mid-court, not `(6, -66)`). If the outline is misaligned, the slot→coordinate mapping in `court_config.py` is wrong for some index — fix those entries (Task 2) and re-run.

- [ ] **Step 3: Report results to the controller**

Report whether the court outline aligned and the probe coordinates were sane. If misaligned, list which slots looked wrong so the mapping can be corrected.

---

## Verification (definition of done)

- 25 unit tests pass (court_config, detect_keypoints, homography, tracking, team_classifier).
- No references to removed color-segmentation internals remain.
- `Backend/worker/pipeline.py` and `test_homography_animation.py` import/run against the unchanged public `HomographyEstimator` API.
- Manual validation: reprojected court outline aligns with the real court on a `hudltest.mov` frame; image-center projects near mid-court (in-bounds), not the old `(6, −66)` garbage.

## Probe results

_(Task 1 fills this in: working model_id, response shape, slot→landmark identifications.)_
