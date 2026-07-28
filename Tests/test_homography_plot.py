"""
Run the full pipeline (detect → track → classify → homography) on hudltest.mov
and produce a matplotlib scatter plot of estimated player court positions per team.

Each dot is one player foot-point projected to court coordinates (feet).
Dot transparency shows density — where players spent the most time.

Usage:
    export ROBOFLOW_API_KEY=your_key_here
    cd "AI BASKETBALL DRAWER"
    .venv/bin/python Tests/test_homography_plot.py
"""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cv2
import numpy as np
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.lines import Line2D

from Backend.src.detection import detect_players
from Backend.src.tracking import PlayerTracker
from Backend.src.team_classifier import TeamClassifier
from Backend.src.homography import HomographyEstimator, COURT_WIDTH_FT, COURT_LENGTH_FT

INPUT_PATH  = "Tests/Test Videos/hudltest.mov"
OUTPUT_PATH = "Tests/Test Outputs/homography_court_positions.png"
CALIB_PATH  = "Backend/calibrations/hudltest.json"  # auto-calibration (see auto_calibrate.py)

TEAM_COLORS   = {0: "#2979ff", 1: "#f44336"}
UNKNOWN_COLOR = "#888888"


def draw_court(ax: plt.Axes) -> None:
    ax.set_facecolor("#c8a96e")

    # Outer boundary
    ax.add_patch(patches.Rectangle(
        (0, 0), COURT_WIDTH_FT, COURT_LENGTH_FT,
        linewidth=2, edgecolor="white", facecolor="#c8a96e",
    ))

    # Mid-court line
    ax.plot([0, COURT_WIDTH_FT], [COURT_LENGTH_FT / 2] * 2, "w-", lw=1.5)

    # Center circle (radius 6 ft)
    ax.add_patch(plt.Circle(
        (COURT_WIDTH_FT / 2, COURT_LENGTH_FT / 2), 6,
        color="white", fill=False, lw=1.5,
    ))

    # Both ends: paint, free throw line, basket
    for y_base, sign in [(0, 1), (COURT_LENGTH_FT, -1)]:
        ft_y = y_base + sign * 19          # free throw line y
        paint_left  = COURT_WIDTH_FT / 2 - 8   # 16 ft wide key centred at 25 ft
        paint_right = COURT_WIDTH_FT / 2 + 8

        # Key / paint box
        ax.add_patch(patches.Rectangle(
            (paint_left, y_base), 16, sign * 19,
            linewidth=1.5, edgecolor="white", facecolor="none",
        ))
        # Free throw line
        ax.plot([paint_left, paint_right], [ft_y, ft_y], "w-", lw=1.5)
        # Free throw circle
        ax.add_patch(patches.Arc(
            (COURT_WIDTH_FT / 2, ft_y), 12, 12,
            angle=0, theta1=0, theta2=180,
            color="white", lw=1.5,
        ))
        # Basket (at 5.25 ft from baseline, centred)
        basket_y = y_base + sign * 5.25
        ax.add_patch(plt.Circle(
            (COURT_WIDTH_FT / 2, basket_y), 0.75,
            color="white", fill=False, lw=1.5,
        ))

    ax.set_xlim(-3, COURT_WIDTH_FT + 3)
    ax.set_ylim(-3, COURT_LENGTH_FT + 3)
    ax.set_aspect("equal")
    ax.set_xlabel("Court width (ft)")
    ax.set_ylabel("Court length (ft)")


def main() -> None:
    cap = cv2.VideoCapture(INPUT_PATH)
    if not cap.isOpened():
        sys.exit(f"Cannot open {INPUT_PATH}")

    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps   = cap.get(cv2.CAP_PROP_FPS)

    tracker    = PlayerTracker(frame_rate=fps)
    classifier = TeamClassifier()
    estimator  = HomographyEstimator.from_config(CALIB_PATH, INPUT_PATH)

    # positions[tracker_id] = [(x_ft, y_ft), ...]
    positions: dict[int, list[tuple[float, float]]] = {}
    team_of:   dict[int, int] = {}

    h_frames = 0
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

        estimator.update(frame)

        if estimator.has_homography and tracked:
            feet = np.array(
                [[(td.x1 + td.x2) / 2, td.y2] for td in tracked],
                dtype=np.float32,
            )
            world = estimator.transform(feet)
            if world is not None:
                h_frames += 1
                for td, (wx, wy) in zip(tracked, world):
                    positions.setdefault(td.tracker_id, []).append((float(wx), float(wy)))

        frame_idx += 1
        print(
            f"\r  frame {frame_idx}/{total}  "
            f"detected={len(detections)}  tracked={len(tracked)}  "
            f"H={'OK' if estimator.has_homography else '--'}",
            end="", flush=True,
        )

    print(f"\nDone.  H estimated on {h_frames}/{frame_idx} frames.")
    cap.release()

    if not positions:
        print("No court positions recorded — H was never computed. Check that court lines are visible.")
        return

    # ── Plot ────────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(7, 12))
    draw_court(ax)

    for tid, pts in positions.items():
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        color = TEAM_COLORS.get(team_of.get(tid), UNKNOWN_COLOR)
        ax.scatter(xs, ys, c=color, s=6, alpha=0.25, linewidths=0)

    legend_handles = [
        Line2D([0], [0], marker="o", color="w", markerfacecolor=TEAM_COLORS[0],
               markersize=9, label="Team 0"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=TEAM_COLORS[1],
               markersize=9, label="Team 1"),
        Line2D([0], [0], marker="o", color="w", markerfacecolor=UNKNOWN_COLOR,
               markersize=9, label="Unclassified"),
    ]
    ax.legend(handles=legend_handles, loc="upper right", facecolor="#333333",
              labelcolor="white", framealpha=0.8)
    ax.set_title("Estimated player court positions (all frames)", color="white", pad=10)
    fig.patch.set_facecolor("#333333")
    ax.tick_params(colors="white")
    ax.xaxis.label.set_color("white")
    ax.yaxis.label.set_color("white")
    for spine in ax.spines.values():
        spine.set_edgecolor("white")

    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    plt.savefig(OUTPUT_PATH, dpi=150, bbox_inches="tight", facecolor=fig.get_facecolor())
    print(f"Plot saved to {OUTPUT_PATH}")
    plt.show()


if __name__ == "__main__":
    main()
