"""Automatic court calibration via local keypoint detection.

Samples frames from a video, runs the court-keypoint model on each, warps the
detected keypoints back to a reference frame to cancel camera motion, takes a
per-landmark median, and writes the same calibration JSON as calibrate_click.py.

Usage:
    .venv/bin/python -m Backend.src.auto_calibrate \
        --video "Tests/Test Videos/hudltest.mov" \
        --out "Backend/calibrations/hudltest.json" \
        --frame 0 --frames 15 --stride 5 --min-confidence 0.5 \
        [--debug "Tests/Test Outputs/hudltest_calib.png"]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys

import cv2
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from Backend.src.court_keypoints import CourtKeypoint, detect_court_keypoints
from Backend.src.camera_tracker import CameraTracker


def _warp_keypoints(keypoints: list[CourtKeypoint], M: np.ndarray) -> list[CourtKeypoint]:
    """Apply perspective transform M (current-frame -> reference-frame) to each keypoint."""
    if not keypoints:
        return []
    pts = np.array([[kp.x, kp.y] for kp in keypoints], dtype=np.float32).reshape(-1, 1, 2)
    warped = cv2.perspectiveTransform(pts, M).reshape(-1, 2)
    return [
        CourtKeypoint(landmark=kp.landmark, x=float(wx), y=float(wy), confidence=kp.confidence)
        for kp, (wx, wy) in zip(keypoints, warped)
    ]


def _aggregate(keypoints: list[CourtKeypoint], min_confidence: float) -> dict[str, tuple[float, float]]:
    """Group by landmark, drop below min_confidence, return per-landmark median (x, y)."""
    by_landmark: dict[str, list[CourtKeypoint]] = {}
    for kp in keypoints:
        if kp.confidence < min_confidence:
            continue
        by_landmark.setdefault(kp.landmark, []).append(kp)
    result: dict[str, tuple[float, float]] = {}
    for landmark, kps in by_landmark.items():
        mx = statistics.median([k.x for k in kps])
        my = statistics.median([k.y for k in kps])
        result[landmark] = (mx, my)
    return result
