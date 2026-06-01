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
        """Return a copy of frame with detected lines and corners drawn for diagnostics."""
        out = frame.copy()
        h, w = frame.shape[:2]

        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        mask = cv2.inRange(hsv, (0, 0, 180), (180, 60, 255))
        k = np.ones((3, 3), np.uint8)
        mask = cv2.dilate(mask, k)
        mask = cv2.erode(mask, k)

        lines = cv2.HoughLines(mask, rho=1, theta=np.pi / 180, threshold=80)
        if lines is not None:
            for line in lines:
                rho, theta = line[0]
                a, b = np.cos(theta), np.sin(theta)
                x0, y0 = a * rho, b * rho
                ext = max(w, h) * 2
                pt1 = (int(x0 + ext * (-b)), int(y0 + ext * a))
                pt2 = (int(x0 - ext * (-b)), int(y0 - ext * a))
                cv2.line(out, pt1, pt2, (0, 255, 255), 1)

        corners = _detect_court_corners(frame)
        if corners is not None:
            for pt in corners:
                cv2.circle(out, (int(pt[0]), int(pt[1])), 10, (0, 0, 255), -1)
            for i, j in [(0, 1), (1, 3), (3, 2), (2, 0)]:
                cv2.line(out, tuple(corners[i].astype(int)),
                         tuple(corners[j].astype(int)), (0, 255, 0), 2)

        cv2.putText(out, f"H_age={self._H_age}", (10, 60),
                    cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
        return out

    @property
    def has_homography(self) -> bool:
        return self._H is not None

    @property
    def H_age(self) -> int:
        return self._H_age


def _detect_court_corners(frame: np.ndarray) -> np.ndarray | None:
    """Return (4,2) array of court boundary corners in (TL,TR,BL,BR) pixel order."""
    h, w = frame.shape[:2]

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 0, 180), (180, 60, 255))
    k = np.ones((3, 3), np.uint8)
    mask = cv2.dilate(mask, k)
    mask = cv2.erode(mask, k)

    # Standard Hough gives full infinite lines — more reliable than HoughLinesP
    # for boundary lines that may only be partially visible in a panning shot.
    lines = cv2.HoughLines(mask, rho=1, theta=np.pi / 180, threshold=80)
    if lines is None or len(lines) < 4:
        return None

    rhos   = lines[:, 0, 0].astype(float)
    thetas = lines[:, 0, 1].astype(float)

    # Classify: theta is the normal angle.
    # theta ≈ π/2  → horizontal line (sideline)
    # theta ≈ 0 or π → vertical line (baseline)
    ang_thr = np.deg2rad(25)
    is_h = np.abs(thetas - np.pi / 2) < ang_thr
    is_v = (thetas < ang_thr) | (thetas > np.pi - ang_thr)

    if is_h.sum() < 2 or is_v.sum() < 2:
        return None

    h_rhos, h_thetas = rhos[is_h], thetas[is_h]
    v_rhos, v_thetas = rhos[is_v], thetas[is_v]

    # For each line, evaluate its position at the image centre to sort reliably.
    # H-line: y at x = w/2  →  (rho - (w/2)*cos(t)) / sin(t)
    # V-line: x at y = h/2  →  (rho - (h/2)*sin(t)) / cos(t)
    h_ys = (h_rhos - (w / 2) * np.cos(h_thetas)) / np.sin(h_thetas)
    v_cos = np.cos(v_thetas)
    safe = np.abs(v_cos) > 1e-6
    if safe.sum() < 2:
        return None
    v_xs = np.where(safe, (v_rhos - (h / 2) * np.sin(v_thetas)) / np.where(safe, v_cos, 1.0), 0.0)

    top_i   = np.argmin(h_ys);  bot_i   = np.argmax(h_ys)
    left_i  = np.argmin(v_xs);  right_i = np.argmax(v_xs)

    top_l   = (h_rhos[top_i],   h_thetas[top_i])
    bot_l   = (h_rhos[bot_i],   h_thetas[bot_i])
    left_l  = (v_rhos[left_i],  v_thetas[left_i])
    right_l = (v_rhos[right_i], v_thetas[right_i])

    tl = _rt_intersect(*top_l,  *left_l)
    tr = _rt_intersect(*top_l,  *right_l)
    bl = _rt_intersect(*bot_l,  *left_l)
    br = _rt_intersect(*bot_l,  *right_l)

    if any(c is None for c in (tl, tr, bl, br)):
        return None

    corners = np.array([tl, tr, bl, br], dtype=np.float32)

    # Sanity check: quad must cover at least 15% of frame area
    area = _quad_area(corners)
    if area < 0.15 * h * w:
        return None

    return corners


def _rt_intersect(rho1, theta1, rho2, theta2):
    """Intersect two lines in (rho, theta) Hough parameterization."""
    ct1, st1 = np.cos(theta1), np.sin(theta1)
    ct2, st2 = np.cos(theta2), np.sin(theta2)
    denom = ct1 * st2 - ct2 * st1
    if abs(denom) < 1e-6:
        return None
    x = (rho1 * st2 - rho2 * st1) / denom
    y = (rho2 * ct1 - rho1 * ct2) / denom
    return (x, y)


def _quad_area(corners: np.ndarray) -> float:
    """Shoelace formula for a quadrilateral given in (TL, TR, BL, BR) order."""
    # Reorder to winding: TL → TR → BR → BL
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
