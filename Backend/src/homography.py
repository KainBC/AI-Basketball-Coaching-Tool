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
        intersections = _detect_intersections(frame)
        if intersections is None:
            self._H_age += 1
            return False

        corners = _quad_corners(intersections)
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

    @property
    def has_homography(self) -> bool:
        return self._H is not None


def _detect_intersections(frame: np.ndarray) -> np.ndarray | None:
    h, w = frame.shape[:2]
    min_line_len = int(min(h, w) * 0.08)

    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (0, 0, 180), (180, 60, 255))

    k = np.ones((3, 3), np.uint8)
    mask = cv2.dilate(mask, k)
    mask = cv2.erode(mask, k)

    lines = cv2.HoughLinesP(
        mask,
        rho=1,
        theta=np.pi / 180,
        threshold=50,
        minLineLength=min_line_len,
        maxLineGap=20,
    )
    if lines is None or len(lines) < 2:
        return None

    lines = lines.reshape(-1, 4)
    dx = (lines[:, 2] - lines[:, 0]).astype(float)
    dy = (lines[:, 3] - lines[:, 1]).astype(float)
    angles = np.arctan2(np.abs(dy), np.abs(dx))  # acute angle from horizontal [0, π/2]

    thresh = np.deg2rad(20)
    h_lines = lines[angles < thresh]
    v_lines = lines[angles > np.pi / 2 - thresh]

    if len(h_lines) == 0 or len(v_lines) == 0:
        return None

    pts = []
    for hl in h_lines:
        for vl in v_lines:
            pt = _intersect(hl, vl)
            if pt is not None:
                x, y = pt
                if 0 <= x < w and 0 <= y < h:
                    pts.append([x, y])

    if len(pts) < 4:
        return None

    return np.array(pts, dtype=np.float32)


def _intersect(l1, l2):
    x1, y1, x2, y2 = l1
    x3, y3, x4, y4 = l2
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-6:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom
    return x1 + t * (x2 - x1), y1 + t * (y2 - y1)


def _quad_corners(pts: np.ndarray) -> np.ndarray | None:
    hull_idx = cv2.convexHull(pts, returnPoints=False)
    if hull_idx is None or len(hull_idx) < 4:
        return None
    hull = pts[hull_idx.reshape(-1)]

    s = hull.sum(axis=1)       # x + y
    d = hull[:, 1] - hull[:, 0]  # y - x

    tl = hull[np.argmin(s)]
    br = hull[np.argmax(s)]
    tr = hull[np.argmin(d)]   # min(y - x)  →  largest x relative to y
    bl = hull[np.argmax(d)]   # max(y - x)  →  largest y relative to x

    return np.array([tl, tr, bl, br], dtype=np.float32)


def _valid(H, mask) -> bool:
    if H is None:
        return False
    if abs(np.linalg.det(H)) < 1e-5:
        return False
    if mask is None or int(mask.sum()) < 4:
        return False
    return True
