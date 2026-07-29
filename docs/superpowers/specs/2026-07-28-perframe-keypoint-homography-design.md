# Per-Frame Keypoint Homography — Design

**Date:** 2026-07-28
**Branch:** `local-keypoint-detection-integration`
**Status:** Approved design, pending implementation plan
**Builds on:** the local court-keypoint detector (`2026-07-25` spec + addendum).

## Goal

Improve top-down projection accuracy on panning footage by computing the
homography **per frame from that frame's court keypoints**, using **all 33 court
vertices** (not just the 11 named landmarks) with a **RANSAC** fit. This attacks
the two error sources the empirical verification exposed:

1. The one-time calibration (single frame) is stretched across a moving camera.
2. Only the far half of the court is confidently detected, so an 11-point,
   least-squares fit extrapolates badly to the near side.

Per-frame recomputation means each frame's players are projected with a
homography fit to *that frame's* visible court; RANSAC over up to 33 vertices
gives more, better-spread constraints and rejects bad keypoints.

## Key decisions (from brainstorming)

1. **New class alongside the existing one** (not a replacement). Add
   `KeypointHomographyEstimator` with the same public interface as
   `HomographyEstimator`. The calibration path (`auto_calibrate.py`,
   `from_config`, `solve_h_ref`, `CameraTracker`) stays intact as a fallback.
2. **Use all 33 court vertices** via a new `COURT_VERTICES` table, not only the
   11 named `COURT_LANDMARKS`.
3. **Run detection every frame** (local model, no API cost). Reuse the last good
   H only when a frame is too sparse or the fit is rejected.
4. **RANSAC fit in pixel space**: fit `court → pixel` with
   `cv2.findHomography(..., cv2.RANSAC, thresh_px)` (threshold in intuitive pixel
   units), then invert to get the `pixel → court` matrix the pipeline uses.

## Scope

**In scope**
- `COURT_VERTICES` (33 points) in `court_config.py`.
- `detect_court_vertices(frame)` in `court_keypoints.py` (all confident vertices
  with court coords).
- `Backend/src/keypoint_homography.py`: `KeypointHomographyEstimator`.
- One-line swap in `test_homography_animation.py` to validate on real footage.

**Out of scope**
- Removing or changing the calibration path, `solve_h_ref`, `HomographyEstimator`,
  `CameraTracker`, `auto_calibrate.py`, or the calibration JSON schema.
- Player detection, tracking, team classification, rendering — unchanged.
- Adopting the roboflow `sports` package as a dependency (we vendor the 33
  vertex coordinates as constants; no new dependency).
- Fine-tuning a custom court model (a separate, future option).

## Architecture

```
frame ─► KeypointHomographyEstimator.update(frame)
           └─ detect_court_vertices(frame)  (court_keypoints.py, local model)
           └─ keep vertices with confidence >= min_conf (default 0.5)
           └─ if >= 4:  H_c2p = findHomography(court_pts, pixel_pts, RANSAC, thresh_px)
           │            H = inv(H_c2p)          # pixel -> court
           │            if _valid(H): store H, H_age = 0
           │            else:         H_age += 1 (keep last good H)
           └─ else:     H_age += 1 (keep last good H)

transform(pixel_pts) ─► court feet   (same as HomographyEstimator)
```

### New / changed files

**`Backend/src/court_config.py`** — add:
- `COURT_VERTICES: list[tuple[float, float]]` — 33 court points, indices 0–32,
  in our court frame (x = width 0–50, y = length 0–94). Derived from the roboflow
  `sports` NBA `CourtConfiguration.vertices` (sports frame x=length, y=width) by
  transposing axes and converting cm→ft (ROUND_CEILING to 0.01). The 11 indices
  that coincide with named `COURT_LANDMARKS` agree with today's
  `LANDMARK_BY_VERTEX` (cross-checked). Exact values:

  ```
  00 (0.00,0.00)   01 (2.99,0.00)   02 (17.00,0.00)  03 (33.01,0.00)
  04 (47.02,0.00)  05 (50.00,0.00)  06 (25.00,5.25)  07 (2.99,13.92)
  08 (47.02,13.92) 09 (17.00,19.00) 10 (25.00,19.00) 11 (33.01,19.00)
  12 (0.00,27.40)  13 (25.00,29.01) 14 (50.00,27.40) 15 (0.00,46.99)
  16 (25.00,46.99) 17 (50.00,46.99) 18 (0.00,66.61)  19 (25.00,65.00)
  20 (50.00,66.61) 21 (17.00,75.00) 22 (25.00,75.00) 23 (33.01,75.00)
  24 (2.99,80.09)  25 (47.02,80.09) 26 (25.00,88.75) 27 (0.00,94.00)
  28 (2.99,94.00)  29 (17.00,94.00) 30 (33.01,94.00) 31 (47.02,94.00)
  32 (50.00,94.00)
  ```
  `COURT_LANDMARKS` is unchanged.

**`Backend/src/court_keypoints.py`** — add:
- `@dataclass(frozen=True) CourtVertex`: `court_x: float`, `court_y: float`,
  `px: float`, `py: float`, `confidence: float`.
- `detect_court_vertices(frame) -> list[CourtVertex]` — run the same local model
  (`_get_model`, incl. the Apple-Silicon shim), read `sv.KeyPoints.from_inference`,
  and for every vertex index `i` within bounds of `COURT_VERTICES`, emit a
  `CourtVertex` pairing `COURT_VERTICES[i]` with the detected pixel + confidence.
  No confidence filtering here (the estimator gates). Empty-guard identical to
  `detect_court_keypoints`.
- Existing `detect_court_keypoints`, `LANDMARK_BY_VERTEX`, `CourtKeypoint`,
  `DETECTION_CONFIDENCE`, `COURT_MODEL_ID` — unchanged.

**`Backend/src/keypoint_homography.py`** (new) — `KeypointHomographyEstimator`:
- `__init__(self, min_confidence: float = 0.5, ransac_thresh_px: float = 10.0)`.
- Internal `self._H: np.ndarray | None = None`, `self._H_age: int = 0`.
- `update(self, frame) -> bool`:
  - `verts = [v for v in detect_court_vertices(frame) if v.confidence >= min_confidence]`
  - if `len(verts) < 4`: `self._H_age += 1`; return `False`.
  - `court = [[v.court_x, v.court_y] for v]`, `pixel = [[v.px, v.py] for v]`.
  - `H_c2p, _ = cv2.findHomography(np.array(court), np.array(pixel), cv2.RANSAC, ransac_thresh_px)`.
  - if `H_c2p is None`: `self._H_age += 1`; return `False`.
  - `H = np.linalg.inv(H_c2p)` (guard `LinAlgError` → age++/False).
  - if not `_valid(H, frame.shape)` (imported from `homography.py`): `self._H_age += 1`; return `False`.
  - else `self._H = H`; `self._H_age = 0`; return `True`.
- `transform(self, pixel_points) -> np.ndarray | None` — identical body to
  `HomographyEstimator.transform`.
- `debug_frame(self, frame) -> np.ndarray` — identical body to
  `HomographyEstimator.debug_frame` (draws the court outline via `inv(H)`).
- `has_homography` (property) and `H_age` (property) — same as `HomographyEstimator`.

  Reuse `_valid` and `_COURT_CORNERS` by importing them from `homography.py`
  rather than duplicating.

### Interface parity

`KeypointHomographyEstimator` exposes exactly `update`, `transform`,
`has_homography`, `H_age`, `debug_frame` — the members
`test_homography_animation.py` uses. Swapping is a one-line constructor change;
no other pipeline code changes.

## Error handling

- Missing `ROBOFLOW_API_KEY` → `EnvironmentError` at model load (inherited from
  `_get_model`, same as the calibration path).
- Fewer than 4 confident vertices, `findHomography` returning `None`, a singular
  `H_c2p`, or an out-of-bounds `H` → keep the last good `H`, increment `H_age`,
  return `False`. The estimator never raises on a bad frame; it degrades to the
  previous homography exactly like the calibration estimator's stale-H behavior.
- Before any successful frame, `has_homography` is `False` and `transform`
  returns `None` (callers already handle this).

## Testing

Unit tests mock detection — no model, no network — matching the existing suite.

- **`COURT_VERTICES` (court_config):** exactly 33 entries; spot-check
  `COURT_VERTICES[0] == (0.0, 0.0)`, `[32] == (50.0, 94.0)`, `[16] == (25.0, 46.99)`;
  and that the 11 indices in `LANDMARK_BY_VERTEX` map to a `COURT_VERTICES` point
  within 0.05 ft of the corresponding `COURT_LANDMARKS` value.
- **`detect_court_vertices` (court_keypoints, model mocked):** a fake
  `KeyPoints.from_inference` result yields one `CourtVertex` per in-bounds vertex
  index, each carrying the right `COURT_VERTICES` coord, pixel, and confidence;
  empty result → `[]`.
- **`KeypointHomographyEstimator` (detection mocked):**
  - *recovers a known H* — synthesize pixels from a known `pixel→court` homography
    for ≥6 vertices; after `update`, `transform(pixel)→court` is within 0.5 ft and
    `has_homography` is `True`, `H_age == 0`.
  - *RANSAC rejects an outlier* — same set plus one grossly wrong keypoint; the
    recovered projection stays within tolerance for the good points.
  - *reuse-last-good* — after a good frame, a frame with <4 confident vertices
    leaves `transform` unchanged and increments `H_age`; `update` returns `False`.
  - *degenerate rejected* — collinear/degenerate vertices (or a `None` from
    `findHomography`) → `update` returns `False`, no stored H on the first call.

## Validation (manual, needs model + `ROBOFLOW_API_KEY`)

Swap `test_homography_animation.py` to `KeypointHomographyEstimator()`, run on
`hudltest.mov`, and compare the top-down overlay to the calibration-based run —
specifically whether near-side positions track better as the camera pans. Keep
both estimators available so the comparison is one line.

## Risks

- **Near-court still unseen.** If the model never confidently detects near-court
  vertices in *any* frame, per-frame homography improves accuracy for the visible
  region and removes camera-drift/stale-calibration error, but cannot fully
  constrain the near side. Then the remaining lever is a custom-trained model
  (out of scope here). This is the honest ceiling of a code-only fix.
- **Per-frame cost.** ~one local inference per frame (~461 for hudltest). No API
  cost; CPU/MPS latency only. Acceptable for offline rendering.
- **Fit jitter.** Independent per-frame fits can make the court outline jitter
  frame-to-frame. Not smoothed here (rendering already smooths player paths);
  note it if the validation overlay looks unstable.

---

## Addendum — 2026-07-28: validation result (Task 5)

Ran the per-frame estimator on `hudltest.mov` (461 frames) and A/B'd against the
calibration+ORB path. **The per-frame approach is a net regression on this
footage**, for a data reason the feature cannot overcome alone:

- **H updated on only 70/461 frames (~15%).** A homography needs ≥4 points, but
  the court model confidently exposes ≥4 vertices in only ~15% of frames — most
  of the clip it sees ~3 (the far-key trio). The estimator is accurate on the 70
  frames where it fires.
- **No motion compensation in the gaps.** For the other ~85% it reuses the last
  good H unchanged (`H_age` climbing to 348), so as the camera pans the stale H
  maps players to increasingly wrong court positions (e.g. frame 250, `H_age=118`:
  dots pushed to a baseline while players are at center court). The calibration
  path avoids this because `CameraTracker` (ORB) re-warps its reference H every
  frame.

**Conclusion:** the estimator is correct and merge-ready (additive, behind
`USE_KEYPOINT_HOMOGRAPHY`, review-clean, provably accurate when ≥4 vertices are
present), but per-frame-keypoint-alone does not beat calibration+ORB here.

**Recommended next step — hybrid estimator:** compute the homography from
keypoints when ≥4 confident vertices are present; otherwise ORB-compensate the
last keypoint-derived H via `CameraTracker` (the same motion model the
calibration path already uses). That combines per-frame accuracy when available
with live motion compensation in the gaps. Beyond that, a custom-trained court
model (more confident vertices per frame) remains the higher-ceiling data fix.
