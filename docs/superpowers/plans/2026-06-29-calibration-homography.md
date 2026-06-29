# Calibration + Camera-Tracking Homography Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the broken color-segmentation homography with a one-time manual court calibration (`H_ref`) propagated per-frame by ORB camera-motion tracking (`H_t = H_ref @ M_t`), so players plot correctly on the top-down court.

**Architecture:** `court_config.py` holds court geometry + landmark coordinates. `calibrate.py` loads a per-video anchor config and solves `H_ref` (image→court). `camera_tracker.py` matches each frame to the calibrated reference frame (ORB+RANSAC) for `M_t` (image→reference). `HomographyEstimator` composes them and serves `transform()`.

**Tech Stack:** Python 3.11, OpenCV (ORB, findHomography, perspectiveTransform), NumPy, pytest.

---

## Environment / conventions

- Run from repo root: `cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"`. Use `.venv/bin/python`, `.venv/bin/pytest`.
- Tests import via `from Backend.src.X import Y`; root `conftest.py` puts the repo root on `sys.path`. Follow `Tests/test_tracking.py`'s pattern (it inserts the path too).
- Tasks 1–4, 6, 7 are pure unit work (no network/API). Tasks 5 and 8 need `Tests/Test Videos/hudltest.mov` (Task 8 also benefits from `ROBOFLOW_API_KEY` only if running the full animation — not required for the homography itself).

---

## Task 1: `court_config.py` — geometry + landmark coordinates

**Files:**
- Create: `Backend/src/court_config.py`
- Create: `Tests/test_court_config.py`

- [ ] **Step 1: Write the failing test** `Tests/test_court_config.py`

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT, COURT_LANDMARKS


def test_dimensions():
    assert COURT_WIDTH_FT == 50.0
    assert COURT_LENGTH_FT == 94.0


def test_landmarks_in_bounds_and_named():
    assert len(COURT_LANDMARKS) >= 4
    for name, (x, y) in COURT_LANDMARKS.items():
        assert isinstance(name, str) and name
        assert 0.0 <= x <= COURT_WIDTH_FT, f"{name} x={x} out of range"
        assert 0.0 <= y <= COURT_LENGTH_FT, f"{name} y={y} out of range"


def test_landmark_names_unique():
    assert len(COURT_LANDMARKS) == len(set(COURT_LANDMARKS.keys()))
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_court_config.py -v
```
Expected: `ModuleNotFoundError: No module named 'Backend.src.court_config'`.

- [ ] **Step 3: Write `Backend/src/court_config.py`**

```python
"""Basketball court geometry and named landmark coordinates.

Coordinate system (feet):
  x: 0 = left sideline  → 50 = right sideline
  y: 0 = near baseline  → 94 = far baseline
NBA-spec: 16 ft paint (edges at x=17, x=33), free-throw line 19 ft from each
baseline, half-court at y=47 — matches the renderer's drawn court.
"""
from __future__ import annotations

COURT_WIDTH_FT = 50.0
COURT_LENGTH_FT = 94.0

# Recognizable court landmarks → real-world (x_ft, y_ft).
# The calibration vocabulary: a human marks the pixel location of whichever
# of these are visible in the reference frame.
COURT_LANDMARKS: dict[str, tuple[float, float]] = {
    "near_baseline_left":  (0.0, 0.0),
    "near_baseline_right": (50.0, 0.0),
    "near_ft_left":        (17.0, 19.0),
    "near_ft_right":       (33.0, 19.0),
    "left_sideline_half":  (0.0, 47.0),
    "right_sideline_half": (50.0, 47.0),
    "center":              (25.0, 47.0),
    "far_ft_left":         (17.0, 75.0),
    "far_ft_right":        (33.0, 75.0),
    "far_baseline_left":   (0.0, 94.0),
    "far_baseline_right":  (50.0, 94.0),
}
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/test_court_config.py -v
```
Expected: `3 passed`.

- [ ] **Step 5: Commit**

```bash
git add Backend/src/court_config.py Tests/test_court_config.py
git commit -m "feat: add court geometry + named landmark coordinates"
```

---

## Task 2: `camera_tracker.py` — ORB frame→reference tracking

**Files:**
- Create: `Backend/src/camera_tracker.py`
- Create: `Tests/test_camera_tracker.py`

- [ ] **Step 1: Write the failing tests** `Tests/test_camera_tracker.py`

Synthetic: build a textured reference image, warp it by a known homography to make a "current frame," and assert the tracker recovers a transform that maps frame points back to reference within tolerance.

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import cv2
from Backend.src.camera_tracker import CameraTracker


def _textured(w=640, h=480):
    rng = np.random.default_rng(0)
    img = rng.integers(0, 255, (h, w), dtype=np.uint8)
    # add strong corners/blobs so ORB finds stable features
    for _ in range(60):
        x, y = rng.integers(20, w - 20), rng.integers(20, h - 20)
        cv2.rectangle(img, (x, y), (x + 12, y + 12), int(rng.integers(0, 255)), -1)
    return img


def test_track_recovers_known_translation():
    ref = _textured()
    # known translation: current frame is reference shifted by (+30, +15)
    Mtrue = np.array([[1, 0, 30], [0, 1, 15], [0, 0, 1]], dtype=np.float64)
    cur = cv2.warpPerspective(ref, Mtrue, (ref.shape[1], ref.shape[0]))
    tracker = CameraTracker(ref, min_inliers=20)
    M = tracker.track(cur)            # maps current → reference
    assert M is not None
    # a point in the current frame maps back near its reference location
    p_cur = np.array([[[330.0, 215.0]]], dtype=np.float32)   # = ref point (300,200) shifted
    p_ref = cv2.perspectiveTransform(p_cur, M).reshape(-1)
    assert abs(p_ref[0] - 300.0) < 3.0 and abs(p_ref[1] - 200.0) < 3.0


def test_track_returns_none_on_blank_frame():
    ref = _textured()
    tracker = CameraTracker(ref, min_inliers=20)
    blank = np.zeros_like(ref)
    assert tracker.track(blank) is None
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_camera_tracker.py -v
```
Expected: `ModuleNotFoundError: No module named 'Backend.src.camera_tracker'`.

- [ ] **Step 3: Write `Backend/src/camera_tracker.py`**

```python
from __future__ import annotations

import cv2
import numpy as np


class CameraTracker:
    """Tracks camera motion by matching frames to a fixed reference frame.

    track() returns the homography mapping current-frame pixels back to the
    reference frame, or None if the match is too weak to trust.
    """

    def __init__(self, reference_frame_gray: np.ndarray, n_features: int = 2000, min_inliers: int = 30) -> None:
        self._orb = cv2.ORB_create(n_features)
        self._bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self._kp_ref, self._des_ref = self._orb.detectAndCompute(reference_frame_gray, None)
        self.min_inliers = min_inliers

    def track(self, frame_gray: np.ndarray) -> np.ndarray | None:
        if self._des_ref is None:
            return None
        kp, des = self._orb.detectAndCompute(frame_gray, None)
        if des is None or len(kp) < self.min_inliers:
            return None
        matches = self._bf.match(self._des_ref, des)
        if len(matches) < self.min_inliers:
            return None
        matches = sorted(matches, key=lambda m: m.distance)[:200]
        # queryIdx → reference kp, trainIdx → current kp
        cur = np.float32([kp[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
        ref = np.float32([self._kp_ref[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
        M, mask = cv2.findHomography(cur, ref, cv2.RANSAC, 5.0)
        if M is None or mask is None or int(mask.sum()) < self.min_inliers:
            return None
        return M
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/test_camera_tracker.py -v
```
Expected: `2 passed`.

- [ ] **Step 5: Commit**

```bash
git add Backend/src/camera_tracker.py Tests/test_camera_tracker.py
git commit -m "feat: add ORB camera-motion tracker"
```

---

## Task 3: `calibrate.py` — load config + solve H_ref

**Files:**
- Create: `Backend/src/calibrate.py`
- Create: `Tests/test_calibrate.py`

- [ ] **Step 1: Write the failing tests** `Tests/test_calibrate.py`

```python
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import cv2
import pytest
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_LANDMARKS


def _anchors_from_known_H(H, names):
    """Project known court coords through H^-1 to fabricate pixel anchors."""
    Hinv = np.linalg.inv(H)
    anchors = []
    for name in names:
        cx, cy = COURT_LANDMARKS[name]
        v = Hinv @ np.array([cx, cy, 1.0])
        anchors.append({"landmark": name, "px": [float(v[0] / v[2]), float(v[1] / v[2])]})
    return anchors


def test_solve_h_ref_roundtrips_anchors():
    # a known image->court homography
    H = np.array([[0.05, 0.001, -2.0], [0.002, 0.04, -1.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left", "far_baseline_right", "center"]
    anchors = _anchors_from_known_H(H, names)
    H_ref = solve_h_ref(anchors)
    # each anchor pixel should map to its landmark's court coord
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
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_calibrate.py -v
```
Expected: `ModuleNotFoundError: No module named 'Backend.src.calibrate'`.

- [ ] **Step 3: Write `Backend/src/calibrate.py`**

```python
from __future__ import annotations

import json
import cv2
import numpy as np

from Backend.src.court_config import COURT_LANDMARKS


def load_calibration(config_path: str) -> dict:
    """Load a per-video calibration config JSON."""
    with open(config_path) as f:
        return json.load(f)


def solve_h_ref(anchors: list[dict]) -> np.ndarray:
    """Solve the reference homography (image pixels → court feet) from anchors.

    Each anchor: {"landmark": <name in COURT_LANDMARKS>, "px": [x, y]}.
    Requires >= 4 anchors. Raises KeyError for unknown landmark names.
    """
    if len(anchors) < 4:
        raise ValueError(f"need >= 4 anchors, got {len(anchors)}")
    img_pts = np.array([a["px"] for a in anchors], dtype=np.float32)
    court_pts = np.array([COURT_LANDMARKS[a["landmark"]] for a in anchors], dtype=np.float32)
    H, _ = cv2.findHomography(img_pts, court_pts, 0)   # least-squares over all anchors
    if H is None:
        raise ValueError("findHomography failed — anchors may be collinear/degenerate")
    return H
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest Tests/test_calibrate.py -v
```
Expected: `4 passed`.

- [ ] **Step 5: Commit**

```bash
git add Backend/src/calibrate.py Tests/test_calibrate.py
git commit -m "feat: add calibration config loader + H_ref solver"
```

---

## Task 4: `homography.py` rewrite — compose H_ref @ M_t

**Files:**
- Modify: `Backend/src/homography.py` (full rewrite)
- Create: `Tests/test_homography.py`

- [ ] **Step 1: Write the failing tests** `Tests/test_homography.py`

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import cv2
from Backend.src.homography import HomographyEstimator, _valid

FRAME = np.zeros((480, 640, 3), dtype=np.uint8)
GRAY = np.zeros((480, 640), dtype=np.uint8)

# A sane image->court homography (maps the 640x480 frame onto the court).
H_REF = np.array([[0.07, 0.0, 0.0], [0.0, 0.19, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)


class _FakeTracker:
    def __init__(self, M):
        self._M = M
    def track(self, frame_gray):
        return self._M


def _est(M):
    est = HomographyEstimator(H_REF, GRAY)
    est._tracker = _FakeTracker(M)        # inject deterministic motion
    return est


def test_identity_motion_gives_h_ref():
    est = _est(np.eye(3))
    assert est.update(FRAME) is True
    # H_t == H_ref @ I == H_ref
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
    est._tracker = _FakeTracker(None)     # tracking fails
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
    # fabricate anchors that solve to a known H_ref
    Hknown = np.array([[0.05, 0.0, -1.0], [0.0, 0.04, -1.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    Hinv = np.linalg.inv(Hknown)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left", "far_baseline_right"]
    anchors = []
    for n in names:
        cx, cy = COURT_LANDMARKS[n]
        v = Hinv @ np.array([cx, cy, 1.0]); anchors.append({"landmark": n, "px": [float(v[0]/v[2]), float(v[1]/v[2])]})
    cfg = {"video": "x.mov", "reference_frame_index": 0, "anchors": anchors}
    cfg_path = tmp_path / "x.json"; cfg_path.write_text(json.dumps(cfg))
    # mock the video decode to return a gray frame
    import Backend.src.homography as hm
    monkeypatch.setattr(hm, "_read_gray_frame", lambda video, idx: GRAY)
    est = HomographyEstimator.from_config(str(cfg_path), "x.mov")
    assert est.has_homography
    # H_ref should round-trip an anchor to its court coord
    px = np.array([[anchors[0]["px"]]], dtype=np.float32)
    court = cv2.perspectiveTransform(px, est._H_ref).reshape(-1)
    exp = COURT_LANDMARKS[names[0]]
    assert abs(court[0]-exp[0]) < 0.5 and abs(court[1]-exp[1]) < 0.5
```

- [ ] **Step 2: Run to verify it fails**

```bash
.venv/bin/pytest Tests/test_homography.py -v
```
Expected: failures (current `HomographyEstimator()` takes no args / has color code, no `_valid(H, shape)` / `from_config`).

- [ ] **Step 3: Rewrite `Backend/src/homography.py` entirely**

```python
from __future__ import annotations

import cv2
import numpy as np

from Backend.src.camera_tracker import CameraTracker
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT  # re-exported for importers

_COURT_CORNERS = np.array(
    [[0.0, 0.0], [COURT_WIDTH_FT, 0.0], [0.0, COURT_LENGTH_FT], [COURT_WIDTH_FT, COURT_LENGTH_FT]],
    dtype=np.float32,
)


def _read_gray_frame(video_path: str, frame_index: int) -> np.ndarray:
    cap = cv2.VideoCapture(video_path)
    if frame_index > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"could not read frame {frame_index} from {video_path}")
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


class HomographyEstimator:
    """Maps camera-view pixels to top-down court feet via a calibrated reference
    homography composed with per-frame camera-motion tracking."""

    def __init__(self, h_ref: np.ndarray, reference_frame_gray: np.ndarray) -> None:
        self._H_ref = h_ref
        self._tracker = CameraTracker(reference_frame_gray)
        self._H: np.ndarray | None = h_ref     # static camera → reference is correct
        self._H_age = 0

    @classmethod
    def from_config(cls, config_path: str, video_path: str) -> "HomographyEstimator":
        cfg = load_calibration(config_path)
        h_ref = solve_h_ref(cfg["anchors"])
        ref_gray = _read_gray_frame(video_path, int(cfg.get("reference_frame_index", 0)))
        return cls(h_ref, ref_gray)

    def update(self, frame: np.ndarray) -> bool:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        M = self._tracker.track(gray)
        if M is None:
            self._H_age += 1
            return False
        H_t = self._H_ref @ M
        if not _valid(H_t, frame.shape):
            self._H_age += 1
            return False
        self._H = H_t
        self._H_age = 0
        return True

    def transform(self, pixel_points: np.ndarray) -> np.ndarray | None:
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


def _valid(H, frame_shape) -> bool:
    if H is None:
        return False
    if abs(np.linalg.det(H)) < 1e-12:
        return False
    h, w = frame_shape[:2]
    try:
        Hinv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return False
    corners_img = cv2.perspectiveTransform(_COURT_CORNERS.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
    for x, y in corners_img:
        if not (-w <= x <= 2 * w and -h <= y <= 2 * h):
            return False
    return True
```

- [ ] **Step 4: Run homography tests — expect pass**

```bash
.venv/bin/pytest Tests/test_homography.py -v
```
Expected: `5 passed`.

- [ ] **Step 5: Commit**

```bash
git add Backend/src/homography.py Tests/test_homography.py
git commit -m "feat: calibration + camera-tracking homography (H_ref @ M_t)"
```

---

## Task 5: Calibrate `hudltest.mov` (DISCOVERY — produces anchor data)

This task identifies the reference-frame anchor pixels by inspecting the frame, then writes & validates the committed calibration config. It needs `Tests/Test Videos/hudltest.mov`. The controller (not a fresh subagent) performs the visual identification, since it requires looking at the frame.

**Files:**
- Create: `Backend/calibrations/hudltest.json`

- [ ] **Step 1: Save the reference frame for inspection**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
.venv/bin/python -c "
import cv2
cap = cv2.VideoCapture('Tests/Test Videos/hudltest.mov')
ok, f = cap.read(); cap.release()
cv2.imwrite('/tmp/ref_frame.jpg', f)
print('saved /tmp/ref_frame.jpg', f.shape)
"
```

- [ ] **Step 2: Identify ≥4 well-distributed, non-collinear landmark pixels**

Inspect `/tmp/ref_frame.jpg`. For each visible landmark in `COURT_LANDMARKS`, read off its pixel `(x, y)`. Pick at least 4 (ideally 6+) spread across the frame and NOT collinear — e.g. the two near free-throw-line corners (`near_ft_left/right`), `center`, and points toward the far/side of the visible court. Avoid points all on one line. Record `landmark → [px_x, px_y]`.

- [ ] **Step 3: Write `Backend/calibrations/hudltest.json`** with the identified anchors:

```json
{
  "video": "hudltest.mov",
  "reference_frame_index": 0,
  "anchors": [
    {"landmark": "<name>", "px": [<x>, <y>]},
    {"landmark": "<name>", "px": [<x>, <y>]},
    {"landmark": "<name>", "px": [<x>, <y>]},
    {"landmark": "<name>", "px": [<x>, <y>]}
  ]
}
```

- [ ] **Step 4: Validate the config solves a sane H_ref**

```bash
.venv/bin/python -c "
from Backend.src.calibrate import load_calibration, solve_h_ref
import numpy as np, cv2
cfg = load_calibration('Backend/calibrations/hudltest.json')
H = solve_h_ref(cfg['anchors'])
print('H_ref det:', float(np.linalg.det(H)))
# project image center of a 2026x1134 frame to court
c = cv2.perspectiveTransform(np.array([[[1013.0, 567.0]]], dtype=np.float32), H).reshape(-1)
print('image-center -> court ft:', c)
"
```
Expected: a non-zero determinant and an image-center court coordinate that is plausibly on/near the court (roughly within 0–50 x, 0–94 y, not `(6, -66)`). If wildly off, re-pick anchors in Step 2.

- [ ] **Step 5: Commit**

```bash
git add Backend/calibrations/hudltest.json
git commit -m "feat: add calibration anchors for hudltest.mov"
```

---

## Task 6: Update call sites to `from_config`

**Files:**
- Modify: `Tests/test_homography_animation.py` (line ~24 import, line ~164 construction)
- Modify: `Backend/worker/pipeline.py` (line 9 import, line ~109 construction)

- [ ] **Step 1: Update `Tests/test_homography_animation.py`**

The import on line 24 (`from Backend.src.homography import HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT`) still resolves (constants are re-exported). Change only the construction. Replace line ~164:

```python
    estimator  = HomographyEstimator()
```
with:
```python
    estimator  = HomographyEstimator.from_config("Backend/calibrations/hudltest.json", INPUT_PATH)
```

- [ ] **Step 2: Update `Backend/worker/pipeline.py`**

`run_pipeline(input_path, output_path)` constructs `HomographyEstimator()` at line ~109. The worker needs a calibration config per video; for now derive a conventional path from the input filename and require it to exist (automated calibration is future scope). Add near the top of `run_pipeline`, before the estimator construction, and replace the construction:

Replace:
```python
    estimator  = HomographyEstimator()
```
with:
```python
    import os
    _stem = os.path.splitext(os.path.basename(input_path))[0]
    _calib = os.path.join("Backend", "calibrations", f"{_stem}.json")
    if not os.path.exists(_calib):
        raise RuntimeError(
            f"No calibration config at {_calib}. Court calibration is required "
            f"(automated calibration is not yet implemented)."
        )
    estimator  = HomographyEstimator.from_config(_calib, input_path)
```

- [ ] **Step 3: Confirm both files still parse and import**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
.venv/bin/python -c "import ast; ast.parse(open('Tests/test_homography_animation.py').read()); ast.parse(open('Backend/worker/pipeline.py').read()); print('parse ok')"
.venv/bin/python -c "from Backend.worker.pipeline import run_pipeline; from Backend.src.homography import HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT; print('import ok', COURT_WIDTH_FT, COURT_LENGTH_FT)"
```
Expected: `parse ok`; `import ok 50.0 94.0`.

- [ ] **Step 4: Confirm worker tests still pass** (they mock `run_pipeline`, so the calibration requirement doesn't fire)

```bash
R2_BUCKET_NAME=test-bucket R2_ENDPOINT_URL=https://placeholder AWS_ACCESS_KEY_ID=x AWS_SECRET_ACCESS_KEY=x .venv/bin/pytest Tests/worker/ -q
```
Expected: `8 passed`.

- [ ] **Step 5: Commit**

```bash
git add Tests/test_homography_animation.py Backend/worker/pipeline.py
git commit -m "feat: build HomographyEstimator from calibration config at call sites"
```

---

## Task 7: Full unit verification

**Files:** none (verification only)

- [ ] **Step 1: Run all new + existing pipeline unit tests**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
.venv/bin/pytest Tests/test_court_config.py Tests/test_camera_tracker.py Tests/test_calibrate.py Tests/test_homography.py Tests/test_tracking.py Tests/test_team_classifier.py -v
```
Expected: all pass (court_config 3, camera_tracker 2, calibrate 4, homography 5, tracking 8, team_classifier 7 = 29).

- [ ] **Step 2: Confirm no stale references to removed color internals**

```bash
grep -rnE "_detect_court_corners|_quad_corners|_quad_area|_FLOOR_LO|_LINE_LO|_WORLD_CORNERS" Backend/ Tests/ | grep -v __pycache__ || echo "CLEAN"
```
Expected: `CLEAN`.

- [ ] **Step 3: Proceed (nothing to commit).**

---

## Task 8: Manual visual validation on `hudltest.mov`

The real acceptance check: confirm the reprojected court outline aligns with the real court and players plot in-bounds. Needs `Tests/Test Videos/hudltest.mov` and the committed `hudltest.json`. Controller-run (visual judgment).

**Files:**
- Create (scratch, not committed): `/tmp/validate_calib.py`

- [ ] **Step 1: Write `/tmp/validate_calib.py`**

```python
import sys, cv2, numpy as np
sys.path.insert(0, "/Users/kaincorkeron/AI BASKETBALL DRAWER")
from Backend.src.homography import HomographyEstimator
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT

est = HomographyEstimator.from_config("Backend/calibrations/hudltest.json", "Tests/Test Videos/hudltest.mov")
cap = cv2.VideoCapture("Tests/Test Videos/hudltest.mov")
ok, frame = cap.read(); cap.release()
print("update:", est.update(frame), "has_H:", est.has_homography, "H_age:", est.H_age)
h, w = frame.shape[:2]
for name, p in {"center": [w/2, h/2], "bottom": [w/2, h-1], "top": [w/2, 1]}.items():
    c = est.transform(np.array([p], dtype=np.float32))[0]
    inb = 0 <= c[0] <= COURT_WIDTH_FT and 0 <= c[1] <= COURT_LENGTH_FT
    print(f"  {name:7s} -> ({c[0]:6.1f},{c[1]:6.1f}) ft  {'in' if inb else 'OUT'}")
cv2.imwrite("/tmp/calib_dbg.jpg", est.debug_frame(frame))
print("wrote /tmp/calib_dbg.jpg")
```

- [ ] **Step 2: Run and inspect**

```bash
.venv/bin/python /tmp/validate_calib.py
```
Open `/tmp/calib_dbg.jpg`. **Acceptance:** the orange reprojected court outline aligns with the real court boundary, and the probe points report plausible in-bounds court coordinates (image-center near the visible play area, not `(6, -66)`). If the outline is skewed, the anchors are off — re-pick them in Task 5 Step 2 and re-run.

- [ ] **Step 3: Report alignment result to the controller.** If misaligned, list which anchors looked wrong so the config can be corrected.

---

## Verification (definition of done)

- 29 unit tests pass (court_config, camera_tracker, calibrate, homography, tracking, team_classifier).
- No references to removed color-segmentation internals remain.
- `Backend/worker/pipeline.py` and `test_homography_animation.py` build the estimator via `from_config`; worker tests (8) still pass.
- Manual validation: the reprojected court outline aligns with the real court on a `hudltest.mov` frame, and image-center projects in-bounds (not the old `(6, −66)` garbage).
```
