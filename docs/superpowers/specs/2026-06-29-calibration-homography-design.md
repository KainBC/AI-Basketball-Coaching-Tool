# Calibration + Camera-Tracking Homography — Design

**Date:** 2026-06-29
**Status:** Approved
**Supersedes:** `2026-06-29-keypoint-homography-design.md` (keypoint approach abandoned — see Context).

## Context

The original color-segmentation court-corner detection in `homography.py` is geometrically broken (the convex hull of "white" pixels is not the court boundary; this gym's lines are dark green, not white; a single camera doesn't see all four corners). Diagnostics on `hudltest.mov` showed image-center projecting to `(6, −66) ft` — the mid-court clustering / out-of-bounds plotting the user reported.

We first pursued a **Roboflow court-keypoint model** (`basketball-court-detection-2/18`). Probing revealed a fatal problem on this footage: the gym is **symmetric** (both ends have near-identical baskets and "WILDE LAKE" branding), and the model **flips the end-labeling frame-to-frame** — verified by two frames 0.7s apart showing the *identical* camera view (pixel-diff 37) yet labeled with disjoint keypoint id sets (18–30 vs 0–13). With no stable index→landmark mapping, keypoint-correspondence homography is unusable here.

Further probing established the camera is **essentially static**: ORB-tracked frame corners move only 1.7–6.6 px across the whole clip (<0.3% of a 2026 px frame). It's a fixed wide Hudl camera.

**Chosen approach:** calibrate the court→image transform **once** from manual anchors on a reference frame, and propagate it per-frame via **camera-motion tracking** (so the design also handles panning footage in the future, even though this clip doesn't move). No landmark re-identification, so the symmetric-end confusion cannot occur.

## Decisions (from brainstorming)

- **Calibration scope:** per-video JSON config for now (automating / a frontend calibration UI is a later concern).
- **Tracking:** build full ORB camera-motion tracking (frame-to-reference), even though this clip is static — future-proofs panning footage.
- **Anchors for `hudltest.mov`:** identified by inspecting the reference frame (no GUI click tool needed in this environment).

## 1. Architecture & Data Flow

```
CALIBRATION (once, offline)
  reference frame + manual anchors (pixel ↔ known court coord, from COURT_LANDMARKS)
        └─► cv2.findHomography ─► H_ref  (image_ref → court ft)   [saved to JSON config]

PER FRAME (runtime)
  frame_t ──► CameraTracker.track() (ORB match vs reference) ──► M_t  (image_t → image_ref)
        H_t = H_ref @ M_t            (image_t → court ft)
  transform(foot_px_t) = perspectiveTransform(foot_px_t, H_t) ─► court ft
```

Static camera → `M_t ≈ I` → `H_t ≈ H_ref` every frame. Panning camera → `M_t` absorbs the motion, keeping `H_t` locked to the court. Frame-to-reference matching is drift-free and valid while frames overlap the reference (true for bounded Hudl pans; incremental re-anchoring is a future extension if pans exceed overlap).

## 2. Calibration Config

**`Backend/src/court_config.py`** — geometry + landmark vocabulary:

```python
COURT_WIDTH_FT = 50.0
COURT_LENGTH_FT = 94.0

# Recognizable landmarks → real-world (x_ft, y_ft); the calibration vocabulary.
COURT_LANDMARKS: dict[str, tuple[float, float]] = {
    "near_baseline_left":  (0.0, 0.0),
    "near_baseline_right": (50.0, 0.0),
    "near_ft_left":        (17.0, 19.0),
    "near_ft_right":       (33.0, 19.0),
    "center":              (25.0, 47.0),
    "left_sideline_half":  (0.0, 47.0),
    "right_sideline_half": (50.0, 47.0),
    "far_ft_left":         (17.0, 75.0),
    "far_ft_right":        (33.0, 75.0),
    "far_baseline_left":   (0.0, 94.0),
    "far_baseline_right":  (50.0, 94.0),
}
```
(NBA geometry: 16 ft paint → edges at x=17/33; FT line 19 ft from baseline; half-court y=47 — matches the renderer's drawn court.)

**Per-video config** `Backend/calibrations/<video_stem>.json`:
```json
{
  "video": "hudltest.mov",
  "reference_frame_index": 0,
  "anchors": [
    {"landmark": "near_ft_left", "px": [731, 402]},
    {"landmark": "center", "px": [1010, 360]}
  ]
}
```
≥4 well-distributed, non-collinear anchors required. The pipeline looks each anchor's court coord up in `COURT_LANDMARKS` and solves `H_ref`.

**Capture:** a helper `Backend/src/calibrate.py` builds/validates the config. For `hudltest.mov`, anchors are identified by inspecting the reference frame and committed. A GUI/frontend click tool is future scope.

## 3. Camera Tracker (`Backend/src/camera_tracker.py`, new)

```python
class CameraTracker:
    def __init__(self, reference_frame_gray, n_features=2000, min_inliers=30):
        self._orb = cv2.ORB_create(n_features)
        self._bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
        self._kp_ref, self._des_ref = self._orb.detectAndCompute(reference_frame_gray, None)
        self.min_inliers = min_inliers

    def track(self, frame_gray) -> "np.ndarray | None":
        """Homography image→reference, or None if the match is too weak."""
        kp, des = self._orb.detectAndCompute(frame_gray, None)
        if des is None or len(kp) < self.min_inliers:
            return None
        matches = sorted(self._bf.match(self._des_ref, des), key=lambda m: m.distance)[:200]
        if len(matches) < self.min_inliers:
            return None
        src = np.float32([kp[m.trainIdx].pt for m in matches]).reshape(-1, 1, 2)
        dst = np.float32([self._kp_ref[m.queryIdx].pt for m in matches]).reshape(-1, 1, 2)
        M, mask = cv2.findHomography(src, dst, cv2.RANSAC, 5.0)
        if M is None or mask is None or int(mask.sum()) < self.min_inliers:
            return None
        return M
```

Matches against the calibrated reference frame; the static court/bleachers dominate ORB features, moving players are RANSAC outliers (no player masking needed initially). Returns `None` on weak matches. Self-contained and unit-testable.

## 4. `homography.py` Rewrite + Interface

`HomographyEstimator` keeps `update/transform/has_homography/H_age/debug_frame`, gains a calibration-aware constructor + factory:

```python
class HomographyEstimator:
    def __init__(self, h_ref, reference_frame_gray):
        self._H_ref = h_ref                       # image_ref → court
        self._tracker = CameraTracker(reference_frame_gray)
        self._H = h_ref                           # start at reference
        self._H_age = 0

    @classmethod
    def from_config(cls, config_path, video_path) -> "HomographyEstimator":
        # load anchors → COURT_LANDMARKS lookup → solve H_ref;
        # decode reference_frame_index from video → grayscale; return cls(H_ref, ref_gray)

    def update(self, frame) -> bool:
        M = self._tracker.track(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
        if M is None:
            self._H_age += 1
            return False
        H_t = self._H_ref @ M
        if not _valid(H_t, frame.shape):
            self._H_age += 1
            return False
        self._H, self._H_age = H_t, 0
        return True

    def transform(self, pixel_points):           # unchanged: perspectiveTransform(pts, self._H)
        ...
```

- `H_t = H_ref @ M_t` composes calibration with motion (`H_ref`: image_ref→court, `M_t`: image_t→image_ref).
- `_valid(H, frame_shape)`: non-degenerate determinant + the four court corners reproject (via `H⁻¹`) within frame bounds — rejects garbage solves.
- `debug_frame`: reprojected court outline + ORB inlier count for visual checks.
- **Interface change:** callers build via `HomographyEstimator.from_config(cfg, video)`. `test_homography_animation.py` loads `Backend/calibrations/hudltest.json`. The worker `pipeline.py` call site is updated to the new signature; **automated per-game calibration is out of scope** (future upload-flow calibration), so the worker path requires a calibration config to function — a noted limitation.
- **Removed:** all color-segmentation code (`_detect_court_corners`, `_quad_corners`, `_quad_area`, floor/line HSV constants, `_WORLD_CORNERS`). `COURT_WIDTH_FT`/`COURT_LENGTH_FT` move to `court_config.py` and are re-exported from `homography.py` for existing importers.

## 5. Testing

- **`Tests/test_camera_tracker.py`** (synthetic, no video): warp a textured reference image by a known homography → `track()` recovers `M` that maps test points back within tolerance; blank/featureless frame → `None`.
- **`Tests/test_court_config.py`**: `COURT_LANDMARKS` within `[0,50]×[0,94]`, unique names, dims correct.
- **`Tests/test_homography.py`** (fake tracker injected): identity `M` → `H_t == H_ref` and round-trip; known `M` → `H_t == H_ref @ M`; `None` → False + `H_age++` + old `H` kept; `_valid` rejects garbage / accepts sane; `from_config` solves correct `H_ref` (anchors round-trip to their court coords).
- **Manual visual validation** (needs real video + committed `hudltest.json`): debug script confirms reprojected court outline aligns and image-center maps near mid-court (in-bounds) — the real acceptance check, with a calibration-correction loop if anchors are off.
- **Integration:** `test_homography_animation.py` builds via `from_config`; should now produce correct top-down plots.

## Files Touched

```
Backend/src/court_config.py          # NEW — geometry + COURT_LANDMARKS
Backend/src/camera_tracker.py        # NEW — ORB CameraTracker
Backend/src/calibrate.py             # NEW — build/validate calibration config
Backend/calibrations/hudltest.json   # NEW — committed anchors for the test video
Backend/src/homography.py            # rewrite: H_ref @ M_t; drop color code
Tests/test_camera_tracker.py         # NEW
Tests/test_court_config.py           # NEW
Tests/test_homography.py             # NEW
Tests/test_homography_animation.py   # update to from_config
Backend/worker/pipeline.py           # update HomographyEstimator construction (calibration required)
```

## Risks

- **Anchor accuracy:** wrong anchor pixels → wrong `H_ref`. Mitigated by the visual validation loop (reproject court outline, correct anchors until aligned).
- **Frame-to-reference overlap:** large future pans that lose overlap with the reference will fail to match (returns `None`, reuses last `H`). Incremental chaining + re-anchoring is the documented future fix.
- **Worker automation gap:** the automated worker can't process an arbitrary uploaded video without a calibration config; full automation (frontend calibration step) is explicitly out of scope here.

## Out of Scope

- Frontend / GUI calibration tool; automated per-game calibration in the worker.
- Incremental camera-tracking (re-anchoring) for pans beyond reference overlap.
- Player-region masking in the tracker (RANSAC handles moving players for now).
