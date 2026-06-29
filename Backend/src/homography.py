from __future__ import annotations

import cv2
import numpy as np

from Backend.src.camera_tracker import CameraTracker
from Backend.src.calibrate import load_calibration, solve_h_ref
from Backend.src.court_config import COURT_WIDTH_FT, COURT_LENGTH_FT  # re-exported for importers

_COURT_CORNERS = np.array(
    [[0.0, 0.0], [COURT_WIDTH_FT, 0.0], [0.0, COURT_LENGTH_FT], [COURT_WIDTH_FT, COURT_LENGTH_FT]],
    dtype=np.float32,
)


def _read_gray_frame(video_path: str, frame_index: int) -> np.ndarray:
    cap = cv2.VideoCapture(video_path)
    if frame_index > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError(f"could not read frame {frame_index} from {video_path}")
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


class HomographyEstimator:
    """Maps camera-view pixels to top-down court feet via a calibrated reference
    homography composed with per-frame camera-motion tracking."""

    def __init__(self, h_ref: np.ndarray, reference_frame_gray: np.ndarray) -> None:
        self._H_ref = h_ref
        self._tracker = CameraTracker(reference_frame_gray)
        self._H: "np.ndarray | None" = h_ref
        self._H_age = 0

    @classmethod
    def from_config(cls, config_path: str, video_path: str) -> "HomographyEstimator":
        cfg = load_calibration(config_path)
        h_ref = solve_h_ref(cfg["anchors"])
        ref_gray = _read_gray_frame(video_path, int(cfg.get("reference_frame_index", 0)))
        return cls(h_ref, ref_gray)

    def update(self, frame: np.ndarray) -> bool:
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        M = self._tracker.track(gray)
        if M is None:
            self._H_age += 1
            return False
        H_t = self._H_ref @ M
        if not _valid(H_t, frame.shape):
            self._H_age += 1
            return False
        self._H = H_t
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


def _valid(H, frame_shape) -> bool:
    if H is None:
        return False
    if abs(np.linalg.det(H)) < 1e-12:
        return False
    h, w = frame_shape[:2]
    try:
        Hinv = np.linalg.inv(H)
    except np.linalg.LinAlgError:
        return False
    corners_img = cv2.perspectiveTransform(_COURT_CORNERS.reshape(-1, 1, 2), Hinv).reshape(-1, 2)
    for x, y in corners_img:
        if not (-w <= x <= 2 * w and -h <= y <= 2 * h):
            return False
    return True
