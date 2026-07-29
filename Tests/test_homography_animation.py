"""
Side-by-side animation: original camera frame (team-coloured bboxes) on the left,
top-down court view with player dots on the right.

Output video is written to Tests/Test Outputs/homography_animation.mp4.

Usage:
    export ROBOFLOW_API_KEY=your_key_here
    cd "AI BASKETBALL DRAWER"
    .venv/bin/python Tests/test_homography_animation.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np

from Backend.src.detection import detect_players
from Backend.src.tracking import PlayerTracker
from Backend.src.team_classifier import TeamClassifier
from Backend.src.homography import HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT
from Backend.src.keypoint_homography import KeypointHomographyEstimator

# True  -> per-frame keypoint homography (no calibration file needed)
# False -> calibration-based estimator (Backend/calibrations/hudltest.json)
USE_KEYPOINT_HOMOGRAPHY = True

INPUT_PATH   = "Tests/Test Videos/hudltest.mov"
OUTPUT_PATH  = "Tests/Test Outputs/homography_animation.mp4"
DEBUG_PATH   = "Tests/Test Outputs/homography_debug_frame.jpg"  # first frame diagnostic
CALIB_PATH   = "Backend/calibrations/hudltest.json"  # auto-calibration (see auto_calibrate.py)

# Court canvas at 8 px/ft with 20 px padding
COURT_SCALE = 8
COURT_PAD   = 20
COURT_W_PX  = int(COURT_WIDTH_FT  * COURT_SCALE) + 2 * COURT_PAD   # 440
COURT_H_PX  = int(COURT_LENGTH_FT * COURT_SCALE) + 2 * COURT_PAD   # 772

# BGR colours
TEAM_BGR     = {0: (255, 121, 41), 1: (54, 67, 244)}   # blue-ish, red-ish
UNKNOWN_BGR  = (128, 128, 128)
COURT_BG     = (140, 180, 210)   # light hardwood tan
LINE_CLR     = (255, 255, 255)
FONT         = cv2.FONT_HERSHEY_SIMPLEX

# Out-of-bounds filtering: IDs that project outside court bounds more than
# OUTSIDE_RATIO of the time (after MIN_FRAMES observations) are excluded.
_COURT_MARGIN_FT    = 5.0   # allow a small buffer beyond court edge
_MIN_FRAMES         = 15    # observations needed before a verdict
_OUTSIDE_RATIO      = 0.70  # >70% outside → exclude permanently


def _in_bounds(wx: float, wy: float) -> bool:
    return (
        -_COURT_MARGIN_FT <= wx <= COURT_WIDTH_FT + _COURT_MARGIN_FT
        and -_COURT_MARGIN_FT <= wy <= COURT_LENGTH_FT + _COURT_MARGIN_FT
    )


# ── Court canvas helpers ─────────────────────────────────────────────────────

def _px(x_ft: float, y_ft: float) -> tuple[int, int]:
    return (
        int(x_ft * COURT_SCALE) + COURT_PAD,
        int(y_ft * COURT_SCALE) + COURT_PAD,
    )


def _make_blank_court() -> np.ndarray:
    canvas = np.full((COURT_H_PX, COURT_W_PX, 3), COURT_BG, dtype=np.uint8)

    # Outer boundary
    cv2.rectangle(canvas, _px(0, 0), _px(COURT_WIDTH_FT, COURT_LENGTH_FT), LINE_CLR, 2)

    # Mid-court line
    cv2.line(canvas, _px(0, COURT_LENGTH_FT / 2), _px(COURT_WIDTH_FT, COURT_LENGTH_FT / 2), LINE_CLR, 1)

    # Centre circle (r = 6 ft)
    cv2.circle(canvas, _px(COURT_WIDTH_FT / 2, COURT_LENGTH_FT / 2), int(6 * COURT_SCALE), LINE_CLR, 1)

    for y_base, sign in [(0.0, 1), (COURT_LENGTH_FT, -1)]:
        ft_y        = y_base + sign * 19.0
        paint_left  = COURT_WIDTH_FT / 2 - 8.0
        paint_right = COURT_WIDTH_FT / 2 + 8.0

        # Paint / key box
        cv2.rectangle(canvas, _px(paint_left, y_base), _px(paint_right, ft_y), LINE_CLR, 1)

        # Free throw line
        cv2.line(canvas, _px(paint_left, ft_y), _px(paint_right, ft_y), LINE_CLR, 1)

        # Free throw circle (r = 6 ft), only upper half
        centre     = _px(COURT_WIDTH_FT / 2, ft_y)
        r_px       = int(6 * COURT_SCALE)
        angle_start = 180 if sign == 1 else 0
        cv2.ellipse(canvas, centre, (r_px, r_px), 0, angle_start, angle_start + 180, LINE_CLR, 1)

        # Basket (5.25 ft from baseline)
        cv2.circle(canvas, _px(COURT_WIDTH_FT / 2, y_base + sign * 5.25),
                   int(0.75 * COURT_SCALE), LINE_CLR, 1)

    return canvas


# Pre-build the blank court once — copy each frame to avoid redrawing lines
_BLANK_COURT = _make_blank_court()


def draw_court_frame(world_positions: list[tuple[float, float, int | None]],
                     h_age: int = 0) -> np.ndarray:
    """world_positions: list of (x_ft, y_ft, team_id_or_None)."""
    canvas = _BLANK_COURT.copy()
    for x_ft, y_ft, team in world_positions:
        # Clamp to court bounds so out-of-range positions still appear at edges
        x_ft = max(0.0, min(float(x_ft), COURT_WIDTH_FT))
        y_ft = max(0.0, min(float(y_ft), COURT_LENGTH_FT))
        color = TEAM_BGR.get(team, UNKNOWN_BGR) if team is not None else UNKNOWN_BGR
        cv2.circle(canvas, _px(x_ft, y_ft), 7, color, -1)
        cv2.circle(canvas, _px(x_ft, y_ft), 7, (0, 0, 0), 1)
    # Show how many frames since last successful H detection
    age_txt = f"H_age={h_age}" if h_age > 0 else "H: live"
    cv2.putText(canvas, age_txt, (COURT_PAD, COURT_H_PX - COURT_PAD),
                FONT, 0.55, (255, 255, 255), 1)
    return canvas


# ── Camera frame annotation ──────────────────────────────────────────────────

def annotate_camera(frame: np.ndarray, tracked, team_of: dict[int, int]) -> np.ndarray:
    out = frame.copy()
    for td in tracked:
        color = TEAM_BGR.get(team_of.get(td.tracker_id), UNKNOWN_BGR)
        x1, y1, x2, y2 = int(td.x1), int(td.y1), int(td.x2), int(td.y2)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        label = f"#{td.tracker_id}"
        (tw, th), _ = cv2.getTextSize(label, FONT, 0.55, 2)
        cv2.rectangle(out, (x1, y1 - th - 6), (x1 + tw + 4, y1), color, -1)
        cv2.putText(out, label, (x1 + 2, y1 - 4), FONT, 0.55, (0, 0, 0), 2)
    return out


# ── Main ─────────────────────────────────────────────────────────────────────

def main() -> None:
    cap = cv2.VideoCapture(INPUT_PATH)
    if not cap.isOpened():
        sys.exit(f"Cannot open {INPUT_PATH}")

    frame_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    frame_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps     = cap.get(cv2.CAP_PROP_FPS)
    total   = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

    # Scale court panel to match camera frame height
    court_scale_factor = frame_h / COURT_H_PX
    panel_w = int(COURT_W_PX * court_scale_factor)
    panel_h = frame_h
    out_w   = frame_w + panel_w

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    writer = cv2.VideoWriter(
        OUTPUT_PATH, cv2.VideoWriter_fourcc(*"mp4v"), fps, (out_w, frame_h),
    )

    tracker    = PlayerTracker(frame_rate=fps)
    classifier = TeamClassifier()
    estimator  = (KeypointHomographyEstimator() if USE_KEYPOINT_HOMOGRAPHY
                  else HomographyEstimator.from_config(CALIB_PATH, INPUT_PATH))
    team_of: dict[int, int] = {}
    inside_frames:  dict[int, int] = {}
    outside_frames: dict[int, int] = {}
    excluded_ids:   set[int] = set()

    print(f"Input:  {INPUT_PATH}  ({frame_w}x{frame_h} @ {fps:.1f}fps, {total} frames)")
    print(f"Output: {OUTPUT_PATH}  ({out_w}x{frame_h})")
    print(f"Debug:  {DEBUG_PATH}  (first frame line detection)")
    print()

    debug_saved = False
    h_frames  = 0
    frame_idx = 0

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        detections = detect_players(frame)
        tracked    = tracker.update(detections)

        for td in tracked:
            classifier.observe(td.tracker_id, frame, td)
            team = classifier.get_team(td.tracker_id)
            if team is not None:
                team_of[td.tracker_id] = team

        updated = estimator.update(frame)

        # Save a diagnostic frame on the first frame to show what Hough sees
        if not debug_saved:
            debug_img = estimator.debug_frame(frame)
            cv2.imwrite(DEBUG_PATH, debug_img)
            debug_saved = True

        # Project foot points to court coordinates
        world_pts: list[tuple[float, float, int | None]] = []
        if estimator.has_homography and tracked:
            feet = np.array(
                [[(td.x1 + td.x2) / 2, td.y2] for td in tracked],
                dtype=np.float32,
            )
            world = estimator.transform(feet)
            if world is not None:
                if updated:
                    h_frames += 1
                for td, (wx, wy) in zip(tracked, world):
                    tid = td.tracker_id
                    if tid in excluded_ids:
                        continue
                    near_court = _in_bounds(float(wx), float(wy))
                    if near_court:
                        inside_frames[tid]  = inside_frames.get(tid, 0) + 1
                    else:
                        outside_frames[tid] = outside_frames.get(tid, 0) + 1
                    obs_count = inside_frames.get(tid, 0) + outside_frames.get(tid, 0)
                    if obs_count >= _MIN_FRAMES:
                        ratio = outside_frames.get(tid, 0) / obs_count
                        if ratio >= _OUTSIDE_RATIO:
                            excluded_ids.add(tid)
                            continue
                    # Only plot when truly within court — no clamping to edges.
                    if (0 <= wx <= COURT_WIDTH_FT and
                            0 <= wy <= COURT_LENGTH_FT):
                        world_pts.append((float(wx), float(wy), team_of.get(tid)))

        # Build output frame
        cam_panel   = annotate_camera(frame, tracked, team_of)
        court_panel = draw_court_frame(world_pts, estimator.H_age)
        court_panel = cv2.resize(court_panel, (panel_w, panel_h),
                                 interpolation=cv2.INTER_LINEAR)

        combined = np.hstack([cam_panel, court_panel])
        writer.write(combined)

        frame_idx += 1
        print(
            f"\r  frame {frame_idx}/{total}  tracked={len(tracked)}  "
            f"plotted={len(world_pts)}  excluded={len(excluded_ids)}  "
            f"H={'OK' if updated else '--'}  age={estimator.H_age}",
            end="", flush=True,
        )

    print(f"\nDone.  H updated on {h_frames}/{frame_idx} frames.  Written to {OUTPUT_PATH}")
    cap.release()
    writer.release()


if __name__ == "__main__":
    main()
