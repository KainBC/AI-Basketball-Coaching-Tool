"""Automatic court calibration via local keypoint detection.

Samples frames from a video, runs the court-keypoint model on each, and picks
the single frame that shows the most court landmarks above a confidence
threshold. That frame's landmarks become the calibration anchors, written in the
same JSON format as calibrate_click.py.

Why a single frame rather than aggregating across many: the calibration anchors
live in one reference frame's pixel space. Combining detections from several
frames of Hudl footage requires warping them into a common frame to cancel the
constant camera pan, and that warp drifts enough to corrupt the anchors. A
single frame that clearly shows >=4 court points needs no warp and yields a
cleaner homography.

Usage:
    .venv/bin/python -m Backend.src.auto_calibrate \
        --video "Tests/Test Videos/hudltest.mov" \
        --out "Backend/calibrations/hudltest.json" \
        --frame 0 --frames 15 --stride 5 --min-confidence 0.5 \
        [--debug "Tests/Test Outputs/hudltest_calib.png"]

--frame is the first frame of the scan window; the frame actually used for
calibration is auto-selected and recorded as reference_frame_index in the output.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from Backend.src.court_keypoints import detect_court_keypoints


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


def select_calibration_frame(video_path: str, start_frame: int, num_frames: int,
                             stride: int, min_confidence: float
                             ) -> tuple[int, dict[str, tuple[float, float]]]:
    """Scan sampled frames; return (best_frame_index, {landmark: (x, y)}).

    The best frame is the one with the most detected landmarks at or above
    min_confidence. No cross-frame warping: each returned anchor is a direct
    detection in the selected frame's own pixel space. Sampling starts at
    start_frame and steps by stride, stopping early at end of video.
    """
    best_index = start_frame
    best_anchors: dict[str, tuple[float, float]] = {}
    for i in range(num_frames):
        idx = start_frame + i * stride
        frame = _read_frame(video_path, idx, required=(i == 0))
        if frame is None:
            break
        anchors = {
            kp.landmark: (kp.x, kp.y)
            for kp in detect_court_keypoints(frame)
            if kp.confidence >= min_confidence
        }
        if len(anchors) > len(best_anchors):
            best_anchors = anchors
            best_index = idx
    return best_index, best_anchors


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
    ap.add_argument("--frame", type=int, default=0, help="first frame of the scan window")
    ap.add_argument("--frames", type=int, default=15, help="number of frames to sample")
    ap.add_argument("--stride", type=int, default=5, help="frames between samples")
    ap.add_argument("--min-confidence", type=float, default=0.5)
    ap.add_argument("--debug", default=None, help="optional PNG: court outline on selected frame")
    args = ap.parse_args()

    idx, anchors = select_calibration_frame(
        args.video, args.frame, args.frames, args.stride, args.min_confidence)
    cfg = write_config(args.out, args.video, idx, anchors)
    print(f"selected frame {idx}; wrote {args.out} with {len(cfg['anchors'])} anchors:")
    for a in cfg["anchors"]:
        print(" ", a["landmark"], a["px"])

    if args.debug:
        from Backend.src.homography import HomographyEstimator
        est = HomographyEstimator.from_config(args.out, args.video)
        ref = _read_frame(args.video, idx, required=True)
        os.makedirs(os.path.dirname(args.debug) or ".", exist_ok=True)
        cv2.imwrite(args.debug, est.debug_frame(ref))
        print(f"wrote debug overlay to {args.debug}")


if __name__ == "__main__":
    main()
