from __future__ import annotations

import json
import cv2
import numpy as np

from Backend.src.court_config import COURT_LANDMARKS


def load_calibration(config_path: str) -> dict:
    """Load a per-video calibration config JSON."""
    with open(config_path) as f:
        return json.load(f)


def solve_h_ref(anchors: list[dict]) -> np.ndarray:
    """Solve the reference homography (image pixels -> court feet) from anchors.

    Each anchor: {"landmark": <name in COURT_LANDMARKS>, "px": [x, y]}.
    Requires >= 4 anchors. Raises KeyError for unknown landmark names.
    """
    if len(anchors) < 4:
        raise ValueError(f"need >= 4 anchors, got {len(anchors)}")
    img_pts = np.array([a["px"] for a in anchors], dtype=np.float32)
    court_pts = np.array([COURT_LANDMARKS[a["landmark"]] for a in anchors], dtype=np.float32)
    H, _ = cv2.findHomography(img_pts, court_pts, 0)
    if H is None:
        raise ValueError("findHomography failed -- anchors may be collinear/degenerate")
    return H
