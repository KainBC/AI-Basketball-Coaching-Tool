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


def _read_frame(video_path: str, frame_index: int, required: bool = True):
    cap = cv2.VideoCapture(video_path)
    if frame_index > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_index)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        if required:
            raise RuntimeError(f"could not read frame {frame_index} from {video_path}")
        return None
    return frame


def build_anchors(video_path: str, reference_frame_index: int, num_frames: int,
                  stride: int, min_confidence: float) -> dict[str, tuple[float, float]]:
    """Sample frames, warp keypoints back to the reference frame, median-aggregate."""
    ref_frame = _read_frame(video_path, reference_frame_index, required=True)
    tracker = CameraTracker(cv2.cvtColor(ref_frame, cv2.COLOR_BGR2GRAY))

    warped_all: list[CourtKeypoint] = []
    for i in range(num_frames):
        idx = reference_frame_index + i * stride
        frame = _read_frame(video_path, idx, required=False)
        if frame is None:
            break
        keypoints = detect_court_keypoints(frame)
        if not keypoints:
            continue
        M = tracker.track(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY))
        if M is None:
            continue
        warped_all.extend(_warp_keypoints(keypoints, M))

    return _aggregate(warped_all, min_confidence)


def write_config(out_path: str, video_path: str, reference_frame_index: int,
                 anchors_by_landmark: dict[str, tuple[float, float]]) -> dict:
    """Validate (>=4) and write the calibration JSON; exit non-zero on too few."""
    if len(anchors_by_landmark) < 4:
        raise SystemExit(
            f"only {len(anchors_by_landmark)} court landmarks detected (need >= 4); "
            f"fall back to manual: python -m Backend.src.calibrate_click ..."
        )
    anchors = [
        {"landmark": name, "px": [round(x, 1), round(y, 1)]}
        for name, (x, y) in anchors_by_landmark.items()
    ]
    cfg = {
        "video": os.path.basename(video_path),
        "reference_frame_index": reference_frame_index,
        "anchors": anchors,
    }
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    with open(out_path, "w") as f:
        json.dump(cfg, f, indent=2)
    return cfg


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--frame", type=int, default=0, help="reference frame index")
    ap.add_argument("--frames", type=int, default=15, help="number of frames to sample")
    ap.add_argument("--stride", type=int, default=5, help="frames between samples")
    ap.add_argument("--min-confidence", type=float, default=0.5)
    ap.add_argument("--debug", default=None, help="optional PNG: court outline on reference frame")
    args = ap.parse_args()

    anchors = build_anchors(args.video, args.frame, args.frames, args.stride, args.min_confidence)
    cfg = write_config(args.out, args.video, args.frame, anchors)
    print(f"wrote {args.out} with {len(cfg['anchors'])} anchors:")
    for a in cfg["anchors"]:
        print(" ", a["landmark"], a["px"])

    if args.debug:
        from Backend.src.homography import HomographyEstimator
        est = HomographyEstimator.from_config(args.out, args.video)
        ref = _read_frame(args.video, args.frame, required=True)
        os.makedirs(os.path.dirname(args.debug) or ".", exist_ok=True)
        cv2.imwrite(args.debug, est.debug_frame(ref))
        print(f"wrote debug overlay to {args.debug}")


if __name__ == "__main__":
    main()
