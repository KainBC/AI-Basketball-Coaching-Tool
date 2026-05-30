# homography.py Design

**Date:** 2026-05-29
**Status:** Approved

## Overview

`homography.py` computes a homography matrix `H` that maps camera-view pixel coordinates to a canonical top-down NBA court coordinate system (feet). It detects white court lines in each video frame using HSV thresholding and Hough line detection, builds pixel↔world correspondences from line intersections, and fits `H` with RANSAC. When detection fails it falls back to the last valid `H`, so the pipeline keeps running on difficult frames.

## Interface

```python
class HomographyEstimator:
    def update(self, frame: np.ndarray) -> bool:
        """Run court-line detection on frame. Returns True if a new H was computed."""

    def transform(self, pixel_points: np.ndarray) -> np.ndarray | None:
        """Map (N,2) pixel coords → (N,2) world coords in feet. None if no H yet."""

    @property
    def has_homography(self) -> bool: ...
```

The caller calls `update()` once per frame and then calls `transform()` on player foot positions to get court coordinates in feet. No other state or methods are exposed.

## World Coordinate System

NBA court dimensions: 94 ft (length) × 50 ft (width).

| Court corner | World (ft) |
|---|---|
| Top-left | (0, 0) |
| Top-right | (50, 0) |
| Bottom-left | (0, 94) |
| Bottom-right | (50, 94) |

Origin is at the top-left corner of the court as seen from the filming sideline. **Orientation assumption:** the camera is always on the same sideline throughout the video. If the camera ever crosses to the opposite sideline, the x-axis mapping inverts — this is a known limitation and is not handled automatically.

## Line Detection Pipeline

Inside `update()`, each frame is processed as follows:

1. **White threshold** — convert to HSV; mask pixels where V > 180 and S < 60. Court lines are white; this isolates them from the hardwood floor and players.
2. **Morphological cleanup** — dilate the white mask with a 3×3 kernel to bridge gaps in painted lines, then erode with the same kernel to suppress noise.
3. **HoughLinesP** — run probabilistic Hough on the cleaned mask. Discard segments shorter than 8% of `min(frame_width, frame_height)`.
4. **Orientation split** — classify each segment by angle: segments within ±20° of horizontal → family H; all others → family V. The two families correspond to the two perpendicular court-line axes as projected by the camera.
5. **Intersection candidates** — compute all pairwise intersections between one H-segment and one V-segment. Each intersection is a candidate court point in pixel space.
6. **Minimum check** — if fewer than 4 non-collinear candidate intersections are found, detection fails for this frame; `update()` returns `False` and the cached `H` remains active.

## Correspondence Building

1. Sort candidate image intersections into canonical order: top-left, top-right, bottom-left, bottom-right by (x, y) pixel position.
2. Map the first 4 sorted points to the 4 court corners in world space (see World Coordinate System above).
3. If more than 4 intersections are found, include them all as correspondences — `cv2.findHomography` with RANSAC uses the extras as additional constraints and discards outliers automatically.

## Homography Computation & Caching

1. **Compute** — `cv2.findHomography(src_pts, dst_pts, cv2.RANSAC, ransacReprojThreshold=5.0)` returns `(H, inlier_mask)`.
2. **Validate** — reject the result if any of:
   - `H is None`
   - `abs(np.linalg.det(H)) < 1e-5` (degenerate matrix)
   - Fewer than 4 RANSAC inliers
3. **Cache** — `_H` stores the last valid matrix; `_H_age` counts frames since the last successful detection. On failure, `_H` is unchanged and `_H_age` increments. There is no maximum age — a stale `H` is better than `None` for a panning camera that returns to the same view.
4. **`transform()`** — applies `cv2.perspectiveTransform(pixel_points.reshape(-1,1,2), _H).reshape(-1,2)`. Returns `None` if `_H is None`.

## Internal State

| Field | Type | Purpose |
|---|---|---|
| `_H` | `np.ndarray \| None` | Last valid 3×3 homography matrix |
| `_H_age` | `int` | Frames since last successful detection |

## Testing

Tests use synthetic court images rather than live video or Roboflow API calls.

**Synthetic frame helper** (`_make_court_frame(H_inv)`): draws white lines on a dark background by warping known world-space court lines through the inverse of a known homography. This gives frames where the ground-truth `H` is exactly known.

**Unit tests in `Tests/test_homography.py`:**

| Test | What it checks |
|---|---|
| `test_no_homography_before_update` | `has_homography` is False; `transform()` returns None |
| `test_update_succeeds_on_clean_synthetic_frame` | `update()` returns True on a synthetic court frame |
| `test_transform_maps_corners_to_world_coords` | `transform(pixel_corners)` returns world corners within ±2 ft tolerance |
| `test_update_caches_H_on_failure` | After one success, blank frame → `update()` False but `has_homography` still True |
| `test_degenerate_lines_rejected` | Frame with only collinear intersections → `update()` returns False |

## Dependencies

- `opencv-python` — HSV thresholding, HoughLinesP, findHomography, perspectiveTransform (already installed)
- `numpy` — array math (already installed)

## What is Out of Scope

- Named court keypoint detection via a Roboflow model (not yet available)
- Kalman filter / EKF stabilisation of H across frames
- Handling camera-side switches (known limitation)
- Half-court or zoomed views with fewer than 4 visible corners
