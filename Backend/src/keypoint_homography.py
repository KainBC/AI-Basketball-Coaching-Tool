from __future__ import annotations

import cv2
import numpy as np

from Backend.src.court_keypoints import detect_court_vertices
from Backend.src.homography import _valid, _COURT_CORNERS


class KeypointHomographyEstimator:
    """Per-frame homography from detected court vertices.

    On each update, fits court->pixel over all confident vertices with RANSAC
    (rejecting bad keypoints), inverts to pixel->court, and validates. Keeps the
    last good H when a frame is too sparse or the fit is rejected. Interface
    matches HomographyEstimator so it is a drop-in for the visual pipeline.
    """

    def __init__(self, min_confidence: float = 0.5, ransac_thresh_px: float = 10.0) -> None:
        self._min_conf = min_confidence
        self._ransac_thresh = ransac_thresh_px
        self._H: "np.ndarray | None" = None
        self._H_age = 0

    def update(self, frame: np.ndarray) -> bool:
        verts = [v for v in detect_court_vertices(frame) if v.confidence >= self._min_conf]
        if len(verts) < 4:
            self._H_age += 1
            return False

        court = np.array([[v.court_x, v.court_y] for v in verts], dtype=np.float32)
        pixel = np.array([[v.px, v.py] for v in verts], dtype=np.float32)
        H_c2p, _ = cv2.findHomography(court, pixel, cv2.RANSAC, self._ransac_thresh)
        if H_c2p is None:
            self._H_age += 1
            return False
        try:
            H = np.linalg.inv(H_c2p)
        except np.linalg.LinAlgError:
            self._H_age += 1
            return False
        if not _valid(H, frame.shape):
            self._H_age += 1
            return False

        self._H = H
        self._H_age = 0
        return True

    def transform(self, pixel_points: np.ndarray) -> "np.ndarray | None":
        if self._H is None:
            return None
        pts = pixel_points.reshape(-1, 1, 2).astype(np.float32)
        return cv2.perspectiveTransform(pts, self._H).reshape(-1, 2)

    def debug_frame(self, frame: np.ndarray) -> np.ndarray:
        out = frame.copy()
        if self._H is not None:
            Hinv = np.linalg.inv(self._H)
            corners = cv2.perspectiveTransform(_COURT_CORNERS.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
            for i, j in [(0, 1), (1, 3), (3, 2), (2, 0)]:
                cv2.line(out, tuple(corners[i].astype(int)), tuple(corners[j].astype(int)), (255, 100, 0), 3)
        cv2.putText(out, f"H_age={self._H_age}  H={'OK' if self._H is not None else 'NONE'}",
                    (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (255, 255, 255), 2)
        return out

    @property
    def has_homography(self) -> bool:
        return self._H is not None

    @property
    def H_age(self) -> int:
        return self._H_age
