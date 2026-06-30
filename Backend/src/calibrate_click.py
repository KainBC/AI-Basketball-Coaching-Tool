"""Interactive court calibration tool.

Run LOCALLY (needs a desktop / GUI window). It opens a reference frame from a
video and walks you through clicking known court landmarks; it then writes a
calibration config that the homography pipeline loads.

Usage:
    .venv/bin/python -m Backend.src.calibrate_click \
        --video "Tests/Test Videos/hudltest.mov" \
        --out "Backend/calibrations/hudltest.json" \
        --frame 0

Controls:
    left-click  place the current landmark
    u           undo the last placement
    s           skip the current landmark (not visible / unsure)
    q / Enter   finish and save (needs >= 4 placed)
    Esc         abort without saving

Orientation convention (matches Backend/src/court_config.COURT_LANDMARKS):
    The LEFT basket in the video is the y=0 baseline, the RIGHT basket is y=94.
    The FAR sideline (top of frame, by the benches) is the x=0 edge; the NEAR
    sideline (bottom, closest to camera) is the x=50 edge.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import cv2

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from Backend.src.court_config import COURT_LANDMARKS

# Ordered landmarks to prompt for, with human descriptions tied to the
# orientation convention above. Click whichever you can clearly identify.
PROMPTS: list[tuple[str, str]] = [
    ("center",              "CENTER COURT — middle of the center logo/circle"),
    ("near_baseline_left",  "LEFT basket baseline x FAR (top) sideline — top-left court corner"),
    ("near_baseline_right", "LEFT basket baseline x NEAR (bottom) sideline — bottom-left court corner"),
    ("near_ft_left",        "LEFT key: free-throw line corner on the FAR (top) side"),
    ("near_ft_right",       "LEFT key: free-throw line corner on the NEAR (bottom) side"),
    ("far_baseline_left",   "RIGHT basket baseline x FAR (top) sideline — top-right court corner"),
    ("far_baseline_right",  "RIGHT basket baseline x NEAR (bottom) sideline — bottom-right court corner"),
    ("far_ft_left",         "RIGHT key: free-throw line corner on the FAR (top) side"),
    ("far_ft_right",        "RIGHT key: free-throw line corner on the NEAR (bottom) side"),
    ("left_sideline_half",  "FAR (top) sideline at HALF COURT (level with center)"),
    ("right_sideline_half", "NEAR (bottom) sideline at HALF COURT (level with center)"),
]

DISPLAY_W = 1500  # window width; frame is scaled to fit, clicks rescaled to full-res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--frame", type=int, default=0)
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    if args.frame > 0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, args.frame)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        sys.exit(f"could not read frame {args.frame} from {args.video}")

    h, w = frame.shape[:2]
    scale = DISPLAY_W / w
    disp_base = cv2.resize(frame, (DISPLAY_W, int(h * scale)))

    placed: dict[str, tuple[float, float]] = {}   # landmark -> full-res (x, y)
    order: list[str] = []                          # placement order for undo
    idx = 0                                        # current prompt index
    click: dict = {}

    def on_mouse(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN:
            click["pt"] = (x / scale, y / scale)

    win = "calibrate — click the described point | u=undo s=skip q=save Esc=abort"
    cv2.namedWindow(win)
    cv2.setMouseCallback(win, on_mouse)

    while True:
        disp = disp_base.copy()
        # draw already-placed points
        for name, (px, py) in placed.items():
            cv2.circle(disp, (int(px * scale), int(py * scale)), 6, (0, 0, 255), -1)
            cv2.putText(disp, name, (int(px * scale) + 8, int(py * scale)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
        # current prompt banner
        if idx < len(PROMPTS):
            name, desc = PROMPTS[idx]
            banner = f"[{idx+1}/{len(PROMPTS)}] {name}: {desc}"
        else:
            banner = f"All prompts done. {len(placed)} placed. q=save, u=undo."
        cv2.rectangle(disp, (0, 0), (disp.shape[1], 30), (0, 0, 0), -1)
        cv2.putText(disp, banner, (8, 21), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        cv2.imshow(win, disp)

        if "pt" in click and idx < len(PROMPTS):
            name = PROMPTS[idx][0]
            placed[name] = click.pop("pt")
            if name not in order:
                order.append(name)
            idx += 1
            continue
        click.pop("pt", None)

        key = cv2.waitKey(20) & 0xFF
        if key in (ord("q"), 13):           # q or Enter → save
            if len(placed) >= 4:
                break
            print(f"need >= 4 points, have {len(placed)} — keep clicking")
        elif key == ord("s"):                # skip current prompt
            if idx < len(PROMPTS):
                idx += 1
        elif key == ord("u") and order:      # undo last placement
            last = order.pop()
            placed.pop(last, None)
            idx = max(0, idx - 1)
        elif key == 27:                       # Esc → abort
            cv2.destroyAllWindows()
            sys.exit("aborted; nothing written")

    cv2.destroyAllWindows()

    anchors = [{"landmark": n, "px": [round(px, 1), round(py, 1)]} for n, (px, py) in placed.items()]
    cfg = {
        "video": os.path.basename(args.video),
        "reference_frame_index": args.frame,
        "anchors": anchors,
    }
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w") as f:
        json.dump(cfg, f, indent=2)
    print(f"wrote {args.out} with {len(anchors)} anchors:")
    for a in anchors:
        print(" ", a["landmark"], a["px"], "->", COURT_LANDMARKS[a["landmark"]])


if __name__ == "__main__":
    main()
