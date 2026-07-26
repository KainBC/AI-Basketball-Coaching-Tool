# Local Court Keypoint Detection Integration Implementation Plan

> **Executed & verified 2026-07-26.** Tasks 1–4 implemented as written and
> reviewed clean. Task 5 (empirical verification) then **reversed decision A1**:
> the warp/median aggregation in Tasks 3–4 was replaced by single-best-frame
> selection (`select_calibration_frame`), removing `_warp_keypoints`,
> `_aggregate`, and the `CameraTracker` dependency. It also required an
> Apple-Silicon torch shim in `court_keypoints._get_model`. See the design doc's
> 2026-07-26 addendum for the authoritative current design; the task text below
> is the original plan.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the manual court-calibration click step with a Roboflow court-keypoint model run locally, aggregated over several frames, producing the same calibration JSON the homography stack already consumes.

**Architecture:** A new `court_keypoints.py` isolates all local-inference calls and maps the model's fixed, ordered court vertices to the project's 11 named landmarks. A new `auto_calibrate.py` CLI samples N frames, warps each frame's detected keypoints back to a reference frame via the existing `CameraTracker` (cancelling camera pan), takes a per-landmark median, and writes the existing `{anchors}` JSON. Nothing downstream (`solve_h_ref`, `HomographyEstimator`, `CameraTracker`, `court_config`) changes; manual clicking stays as a fallback.

**Tech Stack:** Python 3.11, `inference` (Roboflow local model), `supervision` (`sv.KeyPoints.from_inference`), OpenCV (`perspectiveTransform`), NumPy, pytest.

## Global Constraints

- Do **not** modify `Backend/src/calibrate.py`, `homography.py`, `camera_tracker.py`, `court_config.py`, or `detection.py` — they are reused unchanged.
- Calibration JSON schema is fixed: `{"video": str, "reference_frame_index": int, "anchors": [{"landmark": <COURT_LANDMARKS name>, "px": [x, y]}]}`.
- Aggregated anchor pixel coordinates MUST be expressed in the **reference frame's** pixel space (decision A1: warp before aggregate).
- Require **≥ 4** surviving landmarks; on fewer, fail loudly (non-zero exit, clear message pointing to `calibrate_click.py`), write nothing.
- Court-keypoint model ID: `basketball-court-detection-2/14` (from the Roboflow basketball notebook).
- `ROBOFLOW_API_KEY` is read from the environment (same pattern as `detection.py`); the `inference` import is lazy so tests run without the package or network.
- Tests import via the repo convention: `sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))` then `from Backend.src.<mod> import ...`.

---

## Reference: model → landmark vertex map

The model emits an ordered array of 33 court vertices (index-aligned with the roboflow `sports` NBA `CourtConfiguration.vertices`). The sports frame is `(x = length 0..94 ft, y = width 0..50 ft)`; the project's `court_config` frame is `(x = width 0..50, y = length 0..94)` — a transpose. Mapping each named landmark through the transpose yields these vertex indices (verify empirically in Task 5 before trusting):

| vertex | landmark              | vertex | landmark              |
|--------|-----------------------|--------|-----------------------|
| 0      | near_baseline_left    | 16     | center                |
| 5      | near_baseline_right   | 17     | right_sideline_half   |
| 9      | near_ft_left          | 21     | far_ft_left           |
| 11     | near_ft_right         | 23     | far_ft_right          |
| 15     | left_sideline_half    | 27     | far_baseline_left     |
|        |                       | 32     | far_baseline_right    |

---

### Task 1: Court keypoint mapping foundation (`court_keypoints.py`)

**Files:**
- Create: `Backend/src/court_keypoints.py`
- Test: `Tests/test_court_keypoints.py`
- Modify: `requirements.txt` (add `inference`)

**Interfaces:**
- Produces: `CourtKeypoint(landmark: str, x: float, y: float, confidence: float)` (frozen dataclass); `LANDMARK_BY_VERTEX: dict[int, str]`; `COURT_MODEL_ID: str`; `DETECTION_CONFIDENCE: float`; `_vertices_to_keypoints(xy: np.ndarray, confidence: np.ndarray) -> list[CourtKeypoint]`.

- [ ] **Step 1: Write the failing test**

Create `Tests/test_court_keypoints.py`:

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import pytest
from Backend.src.court_keypoints import (
    CourtKeypoint,
    LANDMARK_BY_VERTEX,
    _vertices_to_keypoints,
)
from Backend.src.court_config import COURT_LANDMARKS


def test_landmark_map_covers_named_landmarks():
    # Every mapped name must be a real court landmark, and all 11 are covered.
    assert set(LANDMARK_BY_VERTEX.values()) == set(COURT_LANDMARKS.keys())
    assert len(LANDMARK_BY_VERTEX) == 11
    assert LANDMARK_BY_VERTEX[0] == "near_baseline_left"
    assert LANDMARK_BY_VERTEX[16] == "center"
    assert LANDMARK_BY_VERTEX[32] == "far_baseline_right"


def test_vertices_to_keypoints_maps_indices():
    n = 33
    xy = np.zeros((n, 2), dtype=np.float32)
    conf = np.zeros(n, dtype=np.float32)
    xy[16] = (100.0, 200.0)
    conf[16] = 0.9
    kps = _vertices_to_keypoints(xy, conf)
    center = [k for k in kps if k.landmark == "center"][0]
    assert center.x == 100.0 and center.y == 200.0
    assert center.confidence == pytest.approx(0.9)
    # one keypoint per mapped vertex
    assert len(kps) == len(LANDMARK_BY_VERTEX)


def test_vertices_to_keypoints_skips_out_of_bounds():
    # Short array (model returned fewer vertices) must not raise.
    xy = np.zeros((10, 2), dtype=np.float32)
    conf = np.zeros(10, dtype=np.float32)
    kps = _vertices_to_keypoints(xy, conf)
    assert all(k.landmark in {"near_baseline_left", "near_baseline_right", "near_ft_left"} for k in kps)
    assert len(kps) == 3  # only vertices 0, 5, 9 are < 10
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_court_keypoints.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'Backend.src.court_keypoints'`

- [ ] **Step 3: Write minimal implementation**

Create `Backend/src/court_keypoints.py`:

```python
from __future__ import annotations

import os
from dataclasses import dataclass

import numpy as np
import supervision as sv

# Court-keypoint detection model (Roboflow), run LOCALLY via inference.get_model.
# Weights download once; needs ROBOFLOW_API_KEY. From the Roboflow basketball notebook.
COURT_MODEL_ID = "basketball-court-detection-2/14"

# Confidence handed to the model's infer(). Intentionally low so borderline
# keypoints survive to aggregation, where auto_calibrate applies the real gate.
DETECTION_CONFIDENCE = 0.3

# The model emits an ordered, fixed set of court vertices, index-aligned with the
# roboflow `sports` NBA CourtConfiguration.vertices. The sports frame (x=length,
# y=width) is the transpose of our court_config frame (x=width, y=length); mapping
# each named landmark through that transpose gives the vertex indices below.
# VERIFY EMPIRICALLY (auto_calibrate --debug) before trusting the orientation.
LANDMARK_BY_VERTEX: dict[int, str] = {
    0:  "near_baseline_left",
    5:  "near_baseline_right",
    9:  "near_ft_left",
    11: "near_ft_right",
    15: "left_sideline_half",
    16: "center",
    17: "right_sideline_half",
    21: "far_ft_left",
    23: "far_ft_right",
    27: "far_baseline_left",
    32: "far_baseline_right",
}


@dataclass(frozen=True)
class CourtKeypoint:
    landmark: str
    x: float
    y: float
    confidence: float


_model = None


def _get_model():
    global _model
    if _model is None:
        api_key = os.environ.get("ROBOFLOW_API_KEY")
        if not api_key:
            raise EnvironmentError("ROBOFLOW_API_KEY environment variable is not set")
        from inference import get_model  # lazy: heavy import, only needed at runtime
        _model = get_model(model_id=COURT_MODEL_ID, api_key=api_key)
    return _model


def _vertices_to_keypoints(xy: np.ndarray, confidence: np.ndarray) -> list[CourtKeypoint]:
    """Map an ordered vertex array + confidences to named CourtKeypoints.

    xy: shape (N, 2) pixel coords; confidence: shape (N,). Only vertex indices in
    LANDMARK_BY_VERTEX and within bounds are emitted. No confidence filtering here.
    """
    keypoints: list[CourtKeypoint] = []
    n = len(xy)
    for idx, landmark in LANDMARK_BY_VERTEX.items():
        if idx >= n:
            continue
        keypoints.append(CourtKeypoint(
            landmark=landmark,
            x=float(xy[idx][0]),
            y=float(xy[idx][1]),
            confidence=float(confidence[idx]),
        ))
    return keypoints
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_court_keypoints.py -v`
Expected: PASS (3 tests)

- [ ] **Step 5: Add the `inference` dependency**

Append to `requirements.txt` (heavier than `inference-sdk`; pulls torch/onnx and downloads model weights on first run):

```
inference>=0.9.0
```

- [ ] **Step 6: Commit**

```bash
git add Backend/src/court_keypoints.py Tests/test_court_keypoints.py requirements.txt
git commit -m "feat: court keypoint -> landmark mapping foundation"
```

---

### Task 2: Local detection wrapper (`detect_court_keypoints`)

**Files:**
- Modify: `Backend/src/court_keypoints.py`
- Test: `Tests/test_court_keypoints.py`

**Interfaces:**
- Consumes: `_vertices_to_keypoints`, `_get_model` (Task 1).
- Produces: `detect_court_keypoints(frame: np.ndarray) -> list[CourtKeypoint]`.

- [ ] **Step 1: Write the failing test**

Append to `Tests/test_court_keypoints.py`:

```python
import Backend.src.court_keypoints as ck


class _FakeKeyPoints:
    def __init__(self, xy, confidence):
        self.xy = xy
        self.confidence = confidence


def test_detect_court_keypoints_parses(monkeypatch):
    n = 33
    xy = np.zeros((1, n, 2), dtype=np.float32)
    conf = np.zeros((1, n), dtype=np.float32)
    xy[0, 16] = (100.0, 200.0)
    conf[0, 16] = 0.9

    class _FakeModel:
        def infer(self, frame, confidence):
            return ["raw"]  # element [0] is handed to from_inference

    monkeypatch.setattr(ck, "_get_model", lambda: _FakeModel())
    monkeypatch.setattr(ck.sv.KeyPoints, "from_inference",
                        staticmethod(lambda raw: _FakeKeyPoints(xy, conf)))

    kps = ck.detect_court_keypoints(np.zeros((10, 10, 3), dtype=np.uint8))
    center = [k for k in kps if k.landmark == "center"][0]
    assert center.x == 100.0 and center.y == 200.0


def test_detect_court_keypoints_empty(monkeypatch):
    class _FakeModel:
        def infer(self, frame, confidence):
            return ["raw"]

    monkeypatch.setattr(ck, "_get_model", lambda: _FakeModel())
    monkeypatch.setattr(ck.sv.KeyPoints, "from_inference",
                        staticmethod(lambda raw: _FakeKeyPoints(np.empty((0, 0, 2)), None)))
    assert ck.detect_court_keypoints(np.zeros((10, 10, 3), dtype=np.uint8)) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_court_keypoints.py::test_detect_court_keypoints_parses -v`
Expected: FAIL — `AttributeError: module ... has no attribute 'detect_court_keypoints'`

- [ ] **Step 3: Write minimal implementation**

Append to `Backend/src/court_keypoints.py`:

```python
def detect_court_keypoints(frame: np.ndarray) -> list[CourtKeypoint]:
    """Run the local court-keypoint model on one BGR frame -> named CourtKeypoints.

    Returns [] when the model detects nothing (no keypoints / no confidences).
    """
    model = _get_model()
    result = model.infer(frame, confidence=DETECTION_CONFIDENCE)[0]
    key_points = sv.KeyPoints.from_inference(result)
    if key_points.confidence is None or len(key_points.xy) == 0:
        return []
    return _vertices_to_keypoints(key_points.xy[0], key_points.confidence[0])
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_court_keypoints.py -v`
Expected: PASS (5 tests total)

- [ ] **Step 5: Commit**

```bash
git add Backend/src/court_keypoints.py Tests/test_court_keypoints.py
git commit -m "feat: detect_court_keypoints local inference wrapper"
```

---

### Task 3: Aggregation + warp helpers (`auto_calibrate.py`)

**Files:**
- Create: `Backend/src/auto_calibrate.py`
- Test: `Tests/test_auto_calibrate.py`

**Interfaces:**
- Consumes: `CourtKeypoint` (Task 1).
- Produces: `_warp_keypoints(keypoints: list[CourtKeypoint], M: np.ndarray) -> list[CourtKeypoint]`; `_aggregate(keypoints: list[CourtKeypoint], min_confidence: float) -> dict[str, tuple[float, float]]`.

- [ ] **Step 1: Write the failing test**

Create `Tests/test_auto_calibrate.py`:

```python
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
import pytest
from Backend.src.court_keypoints import CourtKeypoint
from Backend.src.auto_calibrate import _warp_keypoints, _aggregate


def test_warp_keypoints_translation():
    # M translates current-frame pixels by (+10, +5) into reference space.
    M = np.array([[1.0, 0.0, 10.0], [0.0, 1.0, 5.0], [0.0, 0.0, 1.0]])
    kps = [CourtKeypoint("center", 100.0, 200.0, 0.9)]
    out = _warp_keypoints(kps, M)
    assert out[0].x == pytest.approx(110.0)
    assert out[0].y == pytest.approx(205.0)
    assert out[0].landmark == "center" and out[0].confidence == pytest.approx(0.9)


def test_aggregate_median():
    kps = [
        CourtKeypoint("center", 10.0, 20.0, 0.9),
        CourtKeypoint("center", 12.0, 24.0, 0.9),
        CourtKeypoint("center", 14.0, 28.0, 0.9),
    ]
    agg = _aggregate(kps, min_confidence=0.5)
    assert agg["center"] == (12.0, 24.0)  # component-wise median


def test_aggregate_filters_low_confidence():
    kps = [
        CourtKeypoint("center", 10.0, 20.0, 0.9),
        CourtKeypoint("center", 999.0, 999.0, 0.1),  # dropped
    ]
    agg = _aggregate(kps, min_confidence=0.5)
    assert agg["center"] == (10.0, 20.0)


def test_aggregate_warp_collapse():
    # Keypoints seen in a panned frame + the warp back to reference collapse
    # onto the same reference position.
    M = np.array([[1.0, 0.0, -30.0], [0.0, 1.0, -15.0], [0.0, 0.0, 1.0]])
    panned = [
        CourtKeypoint("center", 130.0, 215.0, 0.9),
        CourtKeypoint("center", 130.0, 215.0, 0.9),
    ]
    warped = _warp_keypoints(panned, M)
    agg = _aggregate(warped, min_confidence=0.5)
    assert agg["center"][0] == pytest.approx(100.0)
    assert agg["center"][1] == pytest.approx(200.0)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_auto_calibrate.py -v`
Expected: FAIL — `ModuleNotFoundError: No module named 'Backend.src.auto_calibrate'`

- [ ] **Step 3: Write minimal implementation**

Create `Backend/src/auto_calibrate.py`:

```python
"""Automatic court calibration via local keypoint detection.

Samples frames from a video, runs the court-keypoint model on each, warps the
detected keypoints back to a reference frame to cancel camera motion, takes a
per-landmark median, and writes the same calibration JSON as calibrate_click.py.

Usage:
    .venv/bin/python -m Backend.src.auto_calibrate \
        --video "Tests/Test Videos/hudltest.mov" \
        --out "Backend/calibrations/hudltest.json" \
        --frame 0 --frames 15 --stride 5 --min-confidence 0.5 \
        [--debug "Tests/Test Outputs/hudltest_calib.png"]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from Backend.src.court_keypoints import CourtKeypoint, detect_court_keypoints
from Backend.src.camera_tracker import CameraTracker


def _warp_keypoints(keypoints: list[CourtKeypoint], M: np.ndarray) -> list[CourtKeypoint]:
    """Apply perspective transform M (current-frame -> reference-frame) to each keypoint."""
    if not keypoints:
        return []
    pts = np.array([[kp.x, kp.y] for kp in keypoints], dtype=np.float32).reshape(-1, 1, 2)
    warped = cv2.perspectiveTransform(pts, M).reshape(-1, 2)
    return [
        CourtKeypoint(landmark=kp.landmark, x=float(wx), y=float(wy), confidence=kp.confidence)
        for kp, (wx, wy) in zip(keypoints, warped)
    ]


def _aggregate(keypoints: list[CourtKeypoint], min_confidence: float) -> dict[str, tuple[float, float]]:
    """Group by landmark, drop below min_confidence, return per-landmark median (x, y)."""
    by_landmark: dict[str, list[CourtKeypoint]] = {}
    for kp in keypoints:
        if kp.confidence < min_confidence:
            continue
        by_landmark.setdefault(kp.landmark, []).append(kp)
    result: dict[str, tuple[float, float]] = {}
    for landmark, kps in by_landmark.items():
        mx = statistics.median([k.x for k in kps])
        my = statistics.median([k.y for k in kps])
        result[landmark] = (mx, my)
    return result
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_auto_calibrate.py -v`
Expected: PASS (4 tests)

- [ ] **Step 5: Commit**

```bash
git add Backend/src/auto_calibrate.py Tests/test_auto_calibrate.py
git commit -m "feat: warp + median aggregation helpers for auto calibration"
```

---

### Task 4: Build-anchors orchestration + CLI

**Files:**
- Modify: `Backend/src/auto_calibrate.py`
- Test: `Tests/test_auto_calibrate.py`

**Interfaces:**
- Consumes: `_warp_keypoints`, `_aggregate` (Task 3); `detect_court_keypoints` (Task 2); `CameraTracker` (existing); `load_calibration` + `solve_h_ref` (existing, for the schema test).
- Produces: `build_anchors(video_path: str, reference_frame_index: int, num_frames: int, stride: int, min_confidence: float) -> dict[str, tuple[float, float]]`; `write_config(out_path, video_path, reference_frame_index, anchors_by_landmark) -> dict`; `main()`.

- [ ] **Step 1: Write the failing test**

Append to `Tests/test_auto_calibrate.py`:

```python
import Backend.src.auto_calibrate as ac
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_LANDMARKS


def test_build_anchors_output_is_solvable(monkeypatch, tmp_path):
    # Fake a stationary camera (identity warp) with 5 detected landmarks whose
    # pixel positions come from a known homography, so solve_h_ref recovers it.
    H = np.array([[0.05, 0.001, -2.0], [0.002, 0.04, -1.0], [0.0, 0.0, 1.0]])
    Hinv = np.linalg.inv(H)
    names = ["near_baseline_left", "near_baseline_right", "far_baseline_left",
             "far_baseline_right", "center"]

    def _px(name):
        cx, cy = COURT_LANDMARKS[name]
        v = Hinv @ np.array([cx, cy, 1.0])
        return float(v[0] / v[2]), float(v[1] / v[2])

    detected = [CourtKeypoint(n, *_px(n), 0.9) for n in names]

    monkeypatch.setattr(ac, "_read_frame",
                        lambda path, idx, required=True: np.zeros((720, 1280, 3), np.uint8))
    monkeypatch.setattr(ac, "detect_court_keypoints", lambda frame: list(detected))

    class _IdentityTracker:
        def __init__(self, ref_gray): pass
        def track(self, gray): return np.eye(3)

    monkeypatch.setattr(ac, "CameraTracker", _IdentityTracker)

    anchors = ac.build_anchors("x.mov", 0, num_frames=3, stride=2, min_confidence=0.5)
    assert set(anchors.keys()) == set(names)

    out = tmp_path / "cfg.json"
    cfg = ac.write_config(str(out), "x.mov", 0, anchors)
    loaded = load_calibration(str(out))
    H_ref = solve_h_ref(loaded["anchors"])
    for name in names:
        px = np.array([[list(_px(name))]], dtype=np.float32)
        court = cv2.perspectiveTransform(px, H_ref).reshape(-1)
        exp = COURT_LANDMARKS[name]
        assert abs(court[0] - exp[0]) < 0.5 and abs(court[1] - exp[1]) < 0.5


def test_build_anchors_too_few_raises(monkeypatch):
    monkeypatch.setattr(ac, "_read_frame",
                        lambda path, idx, required=True: np.zeros((720, 1280, 3), np.uint8))
    monkeypatch.setattr(ac, "detect_court_keypoints",
                        lambda frame: [CourtKeypoint("center", 1.0, 2.0, 0.9)])

    class _IdentityTracker:
        def __init__(self, ref_gray): pass
        def track(self, gray): return np.eye(3)

    monkeypatch.setattr(ac, "CameraTracker", _IdentityTracker)

    anchors = ac.build_anchors("x.mov", 0, num_frames=2, stride=1, min_confidence=0.5)
    with pytest.raises(SystemExit):
        ac.write_config("unused.json", "x.mov", 0, anchors)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/test_auto_calibrate.py::test_build_anchors_output_is_solvable -v`
Expected: FAIL — `AttributeError: module ... has no attribute 'build_anchors'`

- [ ] **Step 3: Write minimal implementation**

Append to `Backend/src/auto_calibrate.py`:

```python
def _read_frame(video_path: str, frame_index: int, required: bool = True):
    cap = cv2.VideoCapture(video_path)
    if frame_index > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        if required:
            raise RuntimeError(f"could not read frame {frame_index} from {video_path}")
        return None
    return frame


def build_anchors(video_path: str, reference_frame_index: int, num_frames: int,
                  stride: int, min_confidence: float) -> dict[str, tuple[float, float]]:
    """Sample frames, warp keypoints back to the reference frame, median-aggregate."""
    ref_frame = _read_frame(video_path, reference_frame_index, required=True)
    tracker = CameraTracker(cv2.cvtColor(ref_frame, cv2.COLOR_BGR2GRAY))

    warped_all: list[CourtKeypoint] = []
    for i in range(num_frames):
        idx = reference_frame_index + i * stride
        frame = _read_frame(video_path, idx, required=False)
        if frame is None:
            break
        keypoints = detect_court_keypoints(frame)
        if not keypoints:
            continue
        M = tracker.track(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
        if M is None:
            continue
        warped_all.extend(_warp_keypoints(keypoints, M))

    return _aggregate(warped_all, min_confidence)


def write_config(out_path: str, video_path: str, reference_frame_index: int,
                 anchors_by_landmark: dict[str, tuple[float, float]]) -> dict:
    """Validate (>=4) and write the calibration JSON; exit non-zero on too few."""
    if len(anchors_by_landmark) < 4:
        raise SystemExit(
            f"only {len(anchors_by_landmark)} court landmarks detected (need >= 4); "
            f"fall back to manual: python -m Backend.src.calibrate_click ..."
        )
    anchors = [
        {"landmark": name, "px": [round(x, 1), round(y, 1)]}
        for name, (x, y) in anchors_by_landmark.items()
    ]
    cfg = {
        "video": os.path.basename(video_path),
        "reference_frame_index": reference_frame_index,
        "anchors": anchors,
    }
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(cfg, f, indent=2)
    return cfg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--frame", type=int, default=0, help="reference frame index")
    ap.add_argument("--frames", type=int, default=15, help="number of frames to sample")
    ap.add_argument("--stride", type=int, default=5, help="frames between samples")
    ap.add_argument("--min-confidence", type=float, default=0.5)
    ap.add_argument("--debug", default=None, help="optional PNG: court outline on reference frame")
    args = ap.parse_args()

    anchors = build_anchors(args.video, args.frame, args.frames, args.stride, args.min_confidence)
    cfg = write_config(args.out, args.video, args.frame, anchors)
    print(f"wrote {args.out} with {len(cfg['anchors'])} anchors:")
    for a in cfg["anchors"]:
        print(" ", a["landmark"], a["px"])

    if args.debug:
        from Backend.src.homography import HomographyEstimator
        est = HomographyEstimator.from_config(args.out, args.video)
        ref = _read_frame(args.video, args.frame, required=True)
        os.makedirs(os.path.dirname(args.debug) or ".", exist_ok=True)
        cv2.imwrite(args.debug, est.debug_frame(ref))
        print(f"wrote debug overlay to {args.debug}")


if __name__ == "__main__":
    main()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/test_auto_calibrate.py -v`
Expected: PASS (6 tests total)

- [ ] **Step 5: Run the full suite for no regressions**

Run: `.venv/bin/pytest Tests/ -q`
Expected: all pass (existing tests untouched; new modules do not import `inference` at module load).

- [ ] **Step 6: Commit**

```bash
git add Backend/src/auto_calibrate.py Tests/test_auto_calibrate.py
git commit -m "feat: auto_calibrate build_anchors orchestration + CLI"
```

---

### Task 5: Empirical orientation verification (manual gate)

This task validates `LANDMARK_BY_VERTEX` and the model's orientation against real footage. It is a **manual** step — not CI — because it needs the `inference` package, the model weights, `ROBOFLOW_API_KEY`, and a real clip.

**Files:**
- No code changes unless the overlay reveals a mirrored/rotated court (then fix `LANDMARK_BY_VERTEX` and re-run).

- [ ] **Step 1: Install the runtime dependency**

Run: `.venv/bin/pip install "inference>=0.9.0"`
Expected: installs (pulls torch/onnx; may take a few minutes).

- [ ] **Step 2: Run auto-calibration with the debug overlay on a real clip**

Run:
```bash
ROBOFLOW_API_KEY=$ROBOFLOW_API_KEY .venv/bin/python -m Backend.src.auto_calibrate \
  --video "Tests/Test Videos/hudltest.mov" \
  --out "Backend/calibrations/hudltest.json" \
  --frame 0 --frames 15 --stride 5 --min-confidence 0.5 \
  --debug "Tests/Test Outputs/hudltest_calib.png"
```
Expected: prints ≥ 4 anchors and writes the overlay PNG. (If it exits with "need >= 4", lower `--min-confidence` or pick a `--frame` with a clearer court view.)

- [ ] **Step 3: Inspect the overlay**

Open `Tests/Test Outputs/hudltest_calib.png` (Read tool renders it). The blue court outline drawn by `HomographyEstimator.debug_frame` must sit on the real court, correctly oriented — **not** mirrored or rotated.

- [ ] **Step 4: If mirrored/rotated, correct the map and re-verify**

The failure mode is the model's canonical orientation differing from `court_config`'s (left basket = y0, bench sideline = x0). Fix by swapping the affected entries in `LANDMARK_BY_VERTEX` (e.g. near↔far or left↔right pairs), then re-run Step 2 until the overlay lands correctly. Commit any correction:

```bash
git add Backend/src/court_keypoints.py
git commit -m "fix: correct court vertex->landmark orientation from empirical check"
```

- [ ] **Step 5: Record the verified calibration**

Once correct, the committed `Backend/calibrations/hudltest.json` and overlay confirm the integration end-to-end. Note in the PR description which clip was used to verify orientation.

---

## Notes for the implementer

- The two new modules must **not** import `inference` at module load — the `from inference import get_model` line lives inside `_get_model()` so the unit tests (Tasks 1–4) run without the heavy package or any network/API key.
- `supervision` (already installed, 0.28.0) provides `sv.KeyPoints.from_inference`; importing it at module top is fine.
- Everything in Tasks 1–4 is fully offline and deterministic. Only Task 5 touches the real model.
