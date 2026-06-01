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

    @property
    def has_homography(self) -> bool:
        return self._H is not None


def _detect_court_corners(frame: np.ndarray) -> np.ndarray | None:
    """Return (4,2) array of court boundary corners in (TL,TR,BL,BR) pixel order."""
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

    if len(h_lines) < 2 or len(v_lines) < 2:
        return None

    # Use only the outermost lines in each family — these are the court boundaries.
    # Interior lines (paint, free throw, mid-court) lie between the boundaries and
    # will never be the extremal line in their respective family.
    h_avg_y = (h_lines[:, 1] + h_lines[:, 3]) / 2.0
    v_avg_x = (v_lines[:, 0] + v_lines[:, 2]) / 2.0

    top_line    = h_lines[np.argmin(h_avg_y)]   # far sideline
    bottom_line = h_lines[np.argmax(h_avg_y)]   # near sideline
    left_line   = v_lines[np.argmin(v_avg_x)]   # left baseline
    right_line  = v_lines[np.argmax(v_avg_x)]   # right baseline

    # Intersect pairs → 4 boundary corners (allowed to be off-screen)
    tl = _intersect(top_line, left_line)
    tr = _intersect(top_line, right_line)
    bl = _intersect(bottom_line, left_line)
    br = _intersect(bottom_line, right_line)

    if any(c is None for c in (tl, tr, bl, br)):
        return None

    return np.array([tl, tr, bl, br], dtype=np.float32)


def _intersect(l1, l2):
    x1, y1, x2, y2 = l1
    x3, y3, x4, y4 = l2
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-6:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom
    return x1 + t * (x2 - x1), y1 + t * (y2 - y1)



def _valid(H, mask) -> bool:
    if H is None:
        return False
    if abs(np.linalg.det(H)) < 1e-5:
        return False
    if mask is None or int(mask.sum()) < 4:
        return False
    return True
