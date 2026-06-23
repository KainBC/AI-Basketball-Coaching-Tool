"""
Run detect_players on every frame of hudltest.mov and write an annotated
output video to Tests/Test Outputs/detection_test.mp4.

Usage:
    export ROBOFLOW_API_KEY=your_key_here
    cd "AI BASKETBALL DRAWER"
    .venv/bin/python Tests/test_detection.py
"""

import sys
import os

# Allow imports from the repo root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
from Backend.src.detection import detect_players

INPUT_PATH = "Tests/Test Videos/hudltest.mov"
OUTPUT_PATH = "Tests/Test Outputs/detection_test.mp4"

BOX_COLOR = (0, 255, 0)       # green
TEXT_COLOR = (0, 255, 0)
FONT = cv2.FONT_HERSHEY_SIMPLEX
FONT_SCALE = 0.6
THICKNESS = 2


def annotate_frame(frame, detections):
    for det in detections:
        x1, y1, x2, y2 = int(det.x1), int(det.y1), int(det.x2), int(det.y2)
        cv2.rectangle(frame, (x1, y1), (x2, y2), BOX_COLOR, THICKNESS)
        label = f"{det.confidence:.2f}"
        (tw, th), _ = cv2.getTextSize(label, FONT, FONT_SCALE, THICKNESS)
        cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), BOX_COLOR, -1)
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
        annotate_frame(frame, detections)
        writer.write(frame)

        frame_idx += 1
        print(f"\r  frame {frame_idx}/{total}  detected={len(detections)}", end="", flush=True)

    print(f"\nDone. Output written to {OUTPUT_PATH}")
    cap.release()
    writer.release()


if __name__ == "__main__":
    main()
