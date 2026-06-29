# Keypoint-Based Homography — Design

**Date:** 2026-06-29
**Status:** Approved

## Context

The current `Backend/src/homography.py` recovers the court→top-down transform by color-segmenting the hardwood floor, finding white-line pixels, taking their convex hull, and treating its four extreme points as the four physical court corners (mapped to the full 50×94 ft rectangle).

This is geometrically broken on real Hudl footage, confirmed by diagnostics on `hudltest.mov`:
- The detected "corners" were degenerate (top-right and bottom-right collapsed to the same point on the image edge).
- Projections were nonsensical: image-center → `(6.1, −66.4) ft`, bottom-center → `(7.0, 134.0) ft` — everything squashed to a thin x≈5–7 ft strip with impossible depth, which is the observed mid-court clustering and out-of-bounds plotting.
- Root causes: (1) on this court the lines are **dark green, not white**, so the "white" pixels are jerseys/glare/scoreboard, not court lines; (2) a single sideline camera doesn't see all four baseline corners; (3) the floor mask bleeds past the court into the bleachers.

No amount of threshold tuning fixes a wrong correspondence strategy. The original homography design doc explicitly deferred "Named court keypoint detection via a Roboflow model (not yet available)", and `CLAUDE.md`'s architecture always intended keypoint-based homography. This spec implements that intended design.

## Decisions (from brainstorming)

- **Approach:** keypoint-based homography — detect named court landmarks, map each to its known court coordinate, solve `H` with RANSAC.
- **Model:** public Roboflow Universe **`basketball-court-detection-2`** (33 court landmarks, hosted inference API). We define the keypoint→coordinate mapping ourselves (the `roboflow/sports` repo ships only a soccer config).
- **Cadence:** run the keypoint model periodically (every ~30 frames, or when `H` is lost), recompute/stabilize `H`, reuse the last good `H` in between — matching the `CLAUDE.md` "reuse previous H" note and avoiding doubling per-frame API cost.
- **Remove** the color-segmentation corner detection entirely.

## 1. Architecture & Data Flow

```
frame ──► detection.detect_court_keypoints(frame)        (periodic: every N frames)
              │  → list[CourtKeypoint]: index, (x,y) px, confidence
              ▼
         HomographyEstimator.update(frame)
              │  1. keep keypoints with confidence ≥ τ and index in COURT_KEYPOINTS
              │  2. build correspondences: pixel (x,y) ↔ known court (x,y) ft
              │  3. need ≥4 → cv2.findHomography(img, world, RANSAC, 5.0)
              │  4. validate: det, ≥4 inliers, corner-reprojection sanity
              │  5. success → store H, H_age=0;  fail/sparse → keep old H, H_age++
              ▼
         transform(feet_px) ──► court coords (ft)         [unchanged interface]
```

## 2. `detection.py` — Keypoint Detection

Add alongside `detect_players`:

```python
KEYPOINT_MODEL_ID = "basketball-court-detection-2/18"  # public model, version pinned

@dataclass(frozen=True)
class CourtKeypoint:
    index: int        # slot 0..32 in the model's fixed keypoint layout
    x: float          # pixel coords
    y: float
    confidence: float

def detect_court_keypoints(frame) -> list[CourtKeypoint]:
    client = _get_client()
    result = client.infer(frame, model_id=KEYPOINT_MODEL_ID)
    # parse predictions[].keypoints[] → CourtKeypoint per slot
```

- Reuses the existing `InferenceHTTPClient` and `ROBOFLOW_API_KEY`, but calls `infer(model_id=...)` against the hosted public model (not the private player workflow).
- Returns all keypoints with confidence; filtering/lookup happens in the homography layer. `detection.py` stays logic-free.
- The exact response shape and pinned version are confirmed by probing the model on a real frame (implementation step 1).

## 3. `Backend/src/court_config.py` — Coordinate Config (new module)

```python
COURT_WIDTH_FT  = 50.0   # x: 0 (left sideline) → 50 (right sideline)
COURT_LENGTH_FT = 94.0   # y: 0 (near baseline) → 94 (far baseline)

# Model keypoint slot → known real-world court coordinate (ft).
COURT_KEYPOINTS: dict[int, tuple[float, float]] = {
    0: (0.0, 0.0),     # near-left baseline corner
    1: (50.0, 0.0),    # near-right baseline corner
    # … all identified slots
}
```

- Coordinate system matches the renderer/old homography (50×94 ft, 16 ft paint, 19 ft free-throw line) so plots align with the drawn court.
- Slot→landmark assignment is determined by probing the model and visually identifying which index sits on which line intersection (implementation step 1); each gets its textbook court coordinate.
- `COURT_WIDTH_FT`/`COURT_LENGTH_FT` move here; `homography.py` imports them (keeps the table and geometry in one focused module).

## 4. `homography.py` Rewrite

Public interface unchanged (`update(frame) -> bool`, `transform(pts)`, `has_homography`, `H_age`) so the worker `pipeline.py` and `test_homography_animation.py` callers are untouched.

```python
class HomographyEstimator:
    def __init__(self, detect_every=30, min_keypoints=4, min_confidence=0.5):
        self._H = None; self._H_age = 0; self._frame_idx = 0

    def update(self, frame) -> bool:
        self._frame_idx += 1
        due = (self._frame_idx % self.detect_every == 1) or self._H is None or self._H_age > self.detect_every
        if not due:
            return False
        kps = detect_court_keypoints(frame)
        img_pts, world_pts = [], []
        for kp in kps:
            if kp.confidence >= self.min_confidence and kp.index in COURT_KEYPOINTS:
                img_pts.append((kp.x, kp.y)); world_pts.append(COURT_KEYPOINTS[kp.index])
        if len(img_pts) < self.min_keypoints:
            self._H_age += 1; return False
        H, mask = cv2.findHomography(np.array(img_pts, np.float32),
                                     np.array(world_pts, np.float32), cv2.RANSAC, 5.0)
        if not _valid(H, mask):
            self._H_age += 1; return False
        self._H, self._H_age = H, 0
        return True
```

- **`_valid(H, mask, frame_shape)`**: non-degenerate determinant; ≥4 RANSAC inliers; **corner-reprojection sanity** — the four court corners `(0,0)/(50,0)/(0,94)/(50,94)` mapped back through `H⁻¹` must land within the image frame bounds (`frame_shape` passed in so the check knows width/height). Rejects wildly wrong solves like the current one.
- **Cadence/reuse:** solves periodically; between solves `update` returns False and the last good `H` keeps serving `transform`. A failed periodic solve retains the old `H` (never cleared on failure).
- **`debug_frame`:** remove floor/white masks; draw detected keypoints (dot + index, colored by confidence) and reproject the court outline via `H` for visual alignment checking.
- **Removed:** `_detect_court_corners`, `_quad_corners`, `_quad_area`, `_WORLD_CORNERS`, and the floor/line HSV constants.

## 5. Testing

**Unit tests** (`Tests/test_homography.py`, new) — `detect_court_keypoints` mocked, no Roboflow:
- *Solves a known transform:* synthetic keypoints = a known `H` applied to `COURT_KEYPOINTS` world coords → `update()` True, `transform()` round-trips points within tolerance.
- *Sparse keypoints:* <4 above confidence → `update()` False, `H_age` increments, prior `H` retained.
- *Cadence:* `detect_every=30` → model invoked on frame 1, not 2–30 (assert mock call count); reused `H` still transforms.
- *Low-confidence filtering:* points below `min_confidence` excluded.
- *Sanity rejection:* garbage correspondences fail `_valid`, don't replace a good `H`.

**`court_config.py` test:** every `COURT_KEYPOINTS` value within `[0,50]×[0,94]`; indices unique.

**Manual visual validation** (not automated; needs API key + frame): debug script runs real keypoint detection on a `hudltest.mov` frame, prints detected indices/confidence, writes `debug_frame`. This confirms the slot→coordinate mapping and that players plot in-bounds — the real acceptance check.

**Integration:** existing `test_homography_animation.py` stays as the end-to-end check; it should now produce correct top-down plots.

## Files Touched

```
Backend/src/court_config.py     # NEW — court geometry + keypoint→coord table
Backend/src/detection.py        # +CourtKeypoint, +detect_court_keypoints
Backend/src/homography.py       # rewrite: keypoint-driven solve; drop color code
Tests/test_homography.py        # NEW — unit tests (mocked keypoints)
Tests/test_court_config.py      # NEW — config sanity test
```

## Risks

- **Keypoint layout unknown until probed.** The slot→landmark mapping is the riskiest piece; implementation step 1 probes the model on a real frame and builds the table before anything else. If the public model's accuracy on this footage is poor, fallback options are a different Universe model (e.g. `nba-court-keypoint-detection`) or training a custom one — out of scope here, flagged if hit.
- **Model version** (`/18`) confirmed during probing; pin whatever the probe validates.

## Out of Scope

- Training a custom keypoint model.
- Per-frame keypoint detection (periodic chosen).
- Rendering/smoothing changes.
