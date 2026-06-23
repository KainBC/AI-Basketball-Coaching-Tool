from __future__ import annotations

import cv2
import numpy as np

COURT_LENGTH_FT = 94.0
COURT_WIDTH_FT = 50.0

# World-space corners in (TL, TR, BL, BR) order
_WORLD_CORNERS = np.array([
    [0.0,             0.0            ],
    [COURT_WIDTH_FT,  0.0            ],
    [0.0,             COURT_LENGTH_FT],
    [COURT_WIDTH_FT,  COURT_LENGTH_FT],
], dtype=np.float32)

# HSV range for the hardwood court floor.
# Calibrated from pixel sampling: H≈34-40, S≈60-73, V≈195-228.
# Margins added so the range survives lighting variation across frames.
_FLOOR_LO = np.array([15,  30, 140], dtype=np.uint8)
_FLOOR_HI = np.array([55, 120, 255], dtype=np.uint8)

# HSV range for white court line markings (baselines, sidelines, arc, etc.).
# White paint: near-zero saturation, high value — distinct from the warm floor.
_LINE_LO = np.array([0,   0, 190], dtype=np.uint8)
_LINE_HI = np.array([180, 50, 255], dtype=np.uint8)


class HomographyEstimator:
    def __init__(self) -> None:
        self._H: np.ndarray | None = None
        self._H_age: int = 0

    def update(self, frame: np.ndarray) -> bool:
        corners = _detect_court_corners(frame)
        if corners is None:
            self._H_age += 1
            return False

        H, mask = cv2.findHomography(corners, _WORLD_CORNERS, cv2.RANSAC, 5.0)
        if not _valid(H, mask):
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
        """Return a copy of frame with floor mask and detected corners drawn."""
        out = frame.copy()

        # Draw floor mask as a semi-transparent green overlay
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        floor_mask = cv2.inRange(hsv, _FLOOR_LO, _FLOOR_HI)
        k = np.ones((25, 25), np.uint8)
        floor_mask = cv2.morphologyEx(floor_mask, cv2.MORPH_CLOSE, k)
        floor_mask = cv2.morphologyEx(floor_mask, cv2.MORPH_OPEN,
                                      np.ones((7, 7), np.uint8))
        overlay = out.copy()
        overlay[floor_mask > 0] = (0, 200, 0)
        cv2.addWeighted(overlay, 0.35, out, 0.65, 0, out)

        # Draw contours
        contours, _ = cv2.findContours(floor_mask, cv2.RETR_EXTERNAL,
                                       cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(out, contours, -1, (0, 255, 255), 2)

        # Draw white line mask as a blue overlay
        if contours:
            court_contour = max(contours, key=cv2.contourArea)
            floor_clean = np.zeros(frame.shape[:2], dtype=np.uint8)
            cv2.drawContours(floor_clean, [court_contour], -1, 255, cv2.FILLED)
            line_mask = cv2.inRange(hsv, _LINE_LO, _LINE_HI)
            line_mask = cv2.bitwise_and(line_mask, floor_clean)
            lk = np.ones((5, 5), np.uint8)
            line_mask = cv2.morphologyEx(line_mask, cv2.MORPH_CLOSE, lk)
            line_mask = cv2.morphologyEx(line_mask, cv2.MORPH_OPEN,  lk)
            overlay2 = out.copy()
            overlay2[line_mask > 0] = (255, 100, 0)
            cv2.addWeighted(overlay2, 0.5, out, 0.5, 0, out)

        # Draw detected corners
        corners = _detect_court_corners(frame)
        if corners is not None:
            for pt in corners:
                cv2.circle(out, (int(pt[0]), int(pt[1])), 14, (0, 0, 255), -1)
            for i, j in [(0, 1), (1, 3), (3, 2), (2, 0)]:
                cv2.line(out, tuple(corners[i].astype(int)),
                         tuple(corners[j].astype(int)), (0, 255, 0), 3)

        status = f"H_age={self._H_age}  corners={'OK' if corners is not None else 'NONE'}"
        cv2.putText(out, status, (10, 60), cv2.FONT_HERSHEY_SIMPLEX,
                    1.2, (255, 255, 255), 2)
        return out

    @property
    def has_homography(self) -> bool:
        return self._H is not None

    @property
    def H_age(self) -> int:
        return self._H_age


def _detect_court_corners(frame: np.ndarray) -> np.ndarray | None:
    """Detect (TL, TR, BL, BR) pixel corners from white court line markings.

    White painted lines (baselines, sidelines) define the actual playing
    boundary regardless of how far the hardwood floor extends beyond them.
    The floor mask is used only to constrain the white-line search to the
    court area.  Falls back to the floor convex hull if white line detection
    yields too few pixels or a degenerate quad.
    """
    h, w = frame.shape[:2]

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

    # ── Step 1: find the hardwood floor region ────────────────────────────
    floor_mask = cv2.inRange(hsv, _FLOOR_LO, _FLOOR_HI)
    k_close = np.ones((25, 25), np.uint8)
    k_open  = np.ones((7,  7),  np.uint8)
    floor_mask = cv2.morphologyEx(floor_mask, cv2.MORPH_CLOSE, k_close)
    floor_mask = cv2.morphologyEx(floor_mask, cv2.MORPH_OPEN,  k_open)

    contours, _ = cv2.findContours(floor_mask, cv2.RETR_EXTERNAL,
                                   cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    court_contour = max(contours, key=cv2.contourArea)
    if cv2.contourArea(court_contour) < 0.10 * h * w:
        return None

    # Restrict white-line search to the largest floor blob only.
    floor_clean = np.zeros((h, w), dtype=np.uint8)
    cv2.drawContours(floor_clean, [court_contour], -1, 255, cv2.FILLED)

    # ── Step 2: detect white court line pixels within the floor region ────
    line_mask = cv2.inRange(hsv, _LINE_LO, _LINE_HI)
    line_mask = cv2.bitwise_and(line_mask, floor_clean)
    lk = np.ones((5, 5), np.uint8)
    line_mask = cv2.morphologyEx(line_mask, cv2.MORPH_CLOSE, lk)
    line_mask = cv2.morphologyEx(line_mask, cv2.MORPH_OPEN,  lk)

    pts = cv2.findNonZero(line_mask)
    if pts is not None and len(pts) >= 500:
        pts_flat = pts.reshape(-1, 2).astype(np.float32)
        hull = cv2.convexHull(
            pts_flat.reshape(-1, 1, 2).astype(np.int32)
        ).reshape(-1, 2).astype(np.float32)
        corners = _quad_corners(hull)
        if corners is not None and _quad_area(corners) > 0.10 * h * w:
            return corners

    # ── Fallback: floor boundary hull (less accurate) ─────────────────────
    hull = cv2.convexHull(court_contour).reshape(-1, 2).astype(np.float32)
    return _quad_corners(hull)


def _quad_corners(pts: np.ndarray) -> np.ndarray | None:
    """Extract TL, TR, BL, BR from an arbitrary point cloud."""
    if len(pts) < 4:
        return None
    s = pts.sum(axis=1)
    d = pts[:, 1] - pts[:, 0]
    tl = pts[np.argmin(s)]
    br = pts[np.argmax(s)]
    tr = pts[np.argmin(d)]
    bl = pts[np.argmax(d)]
    corners = np.array([tl, tr, bl, br], dtype=np.float32)
    if _quad_area(corners) < 1.0:
        return None
    return corners


def _quad_area(corners: np.ndarray) -> float:
    pts = corners[[0, 1, 3, 2]]
    n = len(pts)
    area = 0.0
    for i in range(n):
        j = (i + 1) % n
        area += pts[i, 0] * pts[j, 1]
        area -= pts[j, 0] * pts[i, 1]
    return abs(area) / 2.0


def _valid(H, mask) -> bool:
    if H is None:
        return False
    if abs(np.linalg.det(H)) < 1e-5:
        return False
    if mask is None or int(mask.sum()) < 4:
        return False
    return True
