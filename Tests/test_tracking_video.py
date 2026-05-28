"""
Run detect_players + PlayerTracker on every frame of hudltest.mov and write an
annotated output video to Tests/Test Outputs/tracking_test.mp4.

Each confirmed player gets a unique colour derived from their tracker ID, with
the ID number printed above the bounding box.

Usage:
    export ROBOFLOW_API_KEY=your_key_here
    cd "AI BASKETBALL DRAWER"
    .venv/bin/python Tests/test_tracking_video.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np
from Backend.src.detection import detect_players
from Backend.src.tracking import PlayerTracker

INPUT_PATH = "Tests/Test Videos/hudltest.mov"
OUTPUT_PATH = "Tests/Test Outputs/tracking_test.mp4"

FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.6
THICKNESS = 2

# 20 visually distinct BGR colours, one per tracker ID (wraps for IDs >= 20)
_PALETTE = [
    (0, 255, 0),    (0, 0, 255),    (255, 0, 0),    (0, 255, 255),
    (255, 0, 255),  (255, 255, 0),  (128, 0, 255),  (0, 128, 255),
    (0, 255, 128),  (255, 128, 0),  (128, 255, 0),  (255, 0, 128),
    (64, 0, 255),   (0, 64, 255),   (255, 64, 0),   (0, 255, 64),
    (200, 100, 50), (50, 200, 100), (100, 50, 200), (180, 180, 0),
]


def _color(tracker_id: int):
    return _PALETTE[tracker_id % len(_PALETTE)]


def annotate_frame(frame, tracked_detections):
    for td in tracked_detections:
        x1, y1, x2, y2 = int(td.x1), int(td.y1), int(td.x2), int(td.y2)
        color = _color(td.tracker_id)
        cv2.rectangle(frame, (x1, y1), (x2, y2), color, THICKNESS)
        label = f"#{td.tracker_id}"
        (tw, th), _ = cv2.getTextSize(label, FONT, FONT_SCALE, THICKNESS)
        cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
        cv2.putText(frame, label, (x1 + 2, y1 - 4), FONT, FONT_SCALE,
                    (0, 0, 0), THICKNESS)
    return frame


def main():
    cap = cv2.VideoCapture(INPUT_PATH)
    if not cap.isOpened():
        sys.exit(f"Cannot open {INPUT_PATH}")

    width  = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps    = cap.get(cv2.CAP_PROP_FPS)
    total  = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    tracker = PlayerTracker(frame_rate=fps)

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(OUTPUT_PATH, fourcc, fps, (width, height))

    print(f"Input:  {INPUT_PATH}  ({width}x{height} @ {fps:.1f}fps, {total} frames)")
    print(f"Output: {OUTPUT_PATH}")
    print()

    frame_idx = 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break

        detections = detect_players(frame)
        tracked = tracker.update(detections)
        annotate_frame(frame, tracked)
        writer.write(frame)

        frame_idx += 1
        print(f"\r  frame {frame_idx}/{total}  detected={len(detections)}  tracked={len(tracked)}",
              end="", flush=True)

    print(f"\nDone. Output written to {OUTPUT_PATH}")
    cap.release()
    writer.release()


if __name__ == "__main__":
    main()
