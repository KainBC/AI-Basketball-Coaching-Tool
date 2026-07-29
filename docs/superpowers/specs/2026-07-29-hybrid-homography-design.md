# Hybrid Keypoint + Motion-Compensated Homography — Design

**Date:** 2026-07-29
**Branch:** `local-keypoint-detection-integration`
**Status:** Approved design, pending implementation plan
**Builds on:** per-frame keypoint homography (`2026-07-28` spec + validation addendum).

## Goal

Fix the staleness that made the per-frame keypoint estimator a net regression on
Hudl footage. Validation showed the court model exposes ≥4 confident vertices in
only ~15% of frames; the per-frame estimator is accurate on those but reuses a
**stale, uncompensated** H for the other ~85%, so positions drift as the camera
pans. The hybrid keeps per-frame keypoint accuracy **and** stays live in the gaps
by ORB motion-compensating the last good keypoint homography.

## Key decisions (from brainstorming)

1. **New `HybridHomographyEstimator`** alongside the existing estimators (same
   interface), composing the keypoint fit with `CameraTracker`.
2. **Rolling reference:** every good keypoint fit re-seeds `CameraTracker` on
   that frame and stores its H; sparse frames compensate against the *most
   recent* keypoint frame (`H = H_last_keypoint @ M`). Short ORB baseline avoids
   the long-baseline drift that broke earlier multi-frame aggregation.
3. **Shared fit helper:** extract the "vertices → validated pixel→court H" step
   into `fit_homography_from_vertices(...)`, used by both
   `KeypointHomographyEstimator` and `HybridHomographyEstimator`.

## Scope

**In scope**
- `fit_homography_from_vertices(verts, ransac_thresh_px, frame_shape)` in
  `keypoint_homography.py`; refactor `KeypointHomographyEstimator.update` to call
  it (behavior unchanged — its existing tests must still pass).
- `Backend/src/hybrid_homography.py`: `HybridHomographyEstimator`.
- Three-way estimator toggle in `test_homography_animation.py`.

**Out of scope**
- Any change to the calibration path (`solve_h_ref`, `HomographyEstimator`,
  `auto_calibrate.py`, calibration JSON), `CameraTracker` (reused as-is),
  `court_config.py`, `court_keypoints.py`, `COURT_VERTICES`, `detect_court_vertices`.
- Player detection / tracking / team classification / rendering.
- A custom-trained court model (separate future data effort).

## Architecture

```
frame ─► HybridHomographyEstimator.update(frame)
           ├─ verts = [v in detect_court_vertices(frame) if conf >= min_conf]
           ├─ gray = cvtColor(frame, BGR2GRAY)
           │
           ├─ H_kp = fit_homography_from_vertices(verts, thresh, frame.shape)
           ├─ if H_kp is not None:                 # >=4 vertices, valid fit
           │      _H = _H_kp = H_kp
           │      _tracker = CameraTracker(gray)   # re-seed rolling reference
           │      _H_age = 0 ; return True
           │
           └─ else:                                # sparse or fit failed
                  if _H_kp is None: _H_age += 1 ; return False   # no reference yet
                  M = _tracker.track(gray)
                  if M is None: _H_age += 1 ; return False
                  H_t = _H_kp @ M
                  if not _valid(H_t, frame.shape): _H_age += 1 ; return False
                  _H = H_t ; _H_age += 1 ; return True           # live but aging

transform / has_homography / debug_frame ─► operate on _H (same as HomographyEstimator)
```

`H = H_kp @ M` is the calibration path's exact composition
(`HomographyEstimator.update` does `H_ref @ M`), except the reference `H_kp` rolls
forward to the most recent keypoint frame instead of a fixed calibration frame.
`M` (from `CameraTracker.track`) maps current-frame pixels → reference-frame
pixels, so `H_kp @ M` maps current pixels → court.

### `H_age` semantics
Frames since the last true **keypoint** anchor: `0` on a keypoint fit, `+1` on
every subsequent frame (including successfully ORB-compensated ones). The debug
overlay therefore shows `H_age` climbing through an ORB stretch and snapping back
to 0 whenever keypoints re-lock. `update` returns `True` whenever `_H` was
refreshed this frame (keypoint fit or successful ORB compensation), `False` when
no usable H could be produced (no reference yet, ORB failed, or invalid result) —
in which case the previous `_H` is retained.

### New / changed files

**`Backend/src/keypoint_homography.py`** (refactor):
- Add module-level `fit_homography_from_vertices(verts: list[CourtVertex],
  ransac_thresh_px: float, frame_shape) -> np.ndarray | None`:
  returns `None` if `len(verts) < 4`; builds `court`/`pixel` arrays; fits
  `cv2.findHomography(court, pixel, cv2.RANSAC, ransac_thresh_px)`; returns `None`
  if it is `None`; inverts (returns `None` on `np.linalg.LinAlgError`); returns
  `None` if `not _valid(H, frame_shape)`; else returns the pixel→court `H`.
- `KeypointHomographyEstimator.update` becomes: filter verts by confidence →
  `H = fit_homography_from_vertices(verts, self._ransac_thresh, frame.shape)` →
  if `None`: `_H_age += 1`, return `False`; else `_H = H`, `_H_age = 0`, return
  `True`. No behavior change; the 5 existing tests must still pass.

**`Backend/src/hybrid_homography.py`** (new): `HybridHomographyEstimator` as
above. Constructor `__init__(self, min_confidence: float = 0.5,
ransac_thresh_px: float = 10.0)`. Imports `detect_court_vertices` and
`fit_homography_from_vertices` from `court_keypoints`/`keypoint_homography`,
`CameraTracker` from `camera_tracker`, and `_valid`/`_COURT_CORNERS` from
`homography`. `transform`/`debug_frame`/`has_homography`/`H_age` bodies mirror
`HomographyEstimator`.

**`Tests/test_homography_animation.py`** (change): replace the boolean
`USE_KEYPOINT_HOMOGRAPHY` with `HOMOGRAPHY_MODE = "hybrid"` (values
`"calibration"` / `"keypoint"` / `"hybrid"`) selecting the estimator.

## Error handling

- No reference yet (no keypoint fit has succeeded) and a sparse frame →
  `has_homography` `False`, `transform` returns `None`, `update` returns `False`.
- `CameraTracker.track` returns `None` (weak match) → keep last `_H`, `_H_age += 1`,
  return `False` (same posture as the calibration estimator).
- ORB-composed `H_t` failing `_valid` → keep last `_H`, `_H_age += 1`, `False`.
- Missing `ROBOFLOW_API_KEY` → `EnvironmentError` at model load (via `_get_model`).
- The estimator never raises on a bad frame.

## Testing

Unit tests mock `detect_court_vertices` and `CameraTracker` — no model, no
network — matching the existing suite.

- **`fit_homography_from_vertices`:** recovers a known pixel→court H from ≥6
  synthetic vertices (round-trip within 0.5 ft); returns `None` for `<4` vertices
  and when `cv2.findHomography` is monkeypatched to return `None`.
- **`KeypointHomographyEstimator` (regression):** the existing 5 tests still pass
  unchanged after the refactor.
- **`HybridHomographyEstimator`:**
  - *keypoint path* — ≥4 vertices → fresh H recovered, `H_age == 0`,
    `has_homography` True, and a `CameraTracker` was seeded (assert via a
    monkeypatched `CameraTracker` that records construction).
  - *ORB compensation* — a good keypoint frame, then a sparse frame with a mocked
    tracker whose `track` returns a known `M`; assert `_H` equals `H_kp @ M`
    (compare `transform` output), `H_age == 1`, `update` returns `True`.
  - *ORB failure* — sparse frame, tracker `track` returns `None` → `update`
    `False`, `H_age` increments, previous `_H` unchanged (transform stable).
  - *no reference yet* — sparse first frame → `False`, `has_homography` False.
  - *re-seed resets age* — drive age up via a sparse frame, then a keypoint frame
    → `H_age` back to `0` and tracker re-seeded.

## Validation (manual, needs model + `ROBOFLOW_API_KEY`)

Set `HOMOGRAPHY_MODE = "hybrid"`, run on `hudltest.mov`, and confirm: the reported
"H updated on N/461" is high (ORB keeps H live between keypoint locks), the debug
overlay's `H_age` resets at each keypoint re-lock, and mid-clip top-down
positions track the players through pans — beating both the ~15%-live keypoint
run and the near-side error of the calibration run.

## Risks

- **ORB re-seeding cost:** rebuilding `CameraTracker` (~70 times on hudltest) does
  ORB `detectAndCompute` per good keypoint frame. Local, offline — acceptable.
- **Compounding drift within a long ORB stretch:** if keypoints stay sparse for
  many consecutive frames, ORB drift accrues over that stretch (bounded by the
  gap length, far shorter than a whole-clip baseline). If gaps are long, the
  residual points back to the custom-model data fix.
- **Keypoint jitter between locks:** re-seeding at each keypoint frame can nudge
  the court outline when a new fit disagrees slightly with the ORB-extrapolated
  one. Not smoothed here; note if the validation overlay looks unstable.
