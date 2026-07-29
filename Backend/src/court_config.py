"""Basketball court geometry and named landmark coordinates.

Coordinate system (feet):
  x: 0 = left sideline  -> 50 = right sideline
  y: 0 = near baseline  -> 94 = far baseline
NBA-spec: 16 ft paint (edges at x=17, x=33), free-throw line 19 ft from each
baseline, half-court at y=47 -- matches the renderer's drawn court.
"""
from __future__ import annotations

COURT_WIDTH_FT = 50.0
COURT_LENGTH_FT = 94.0

COURT_LANDMARKS: dict[str, tuple[float, float]] = {
    "near_baseline_left":  (0.0, 0.0),
    "near_baseline_right": (50.0, 0.0),
    "near_ft_left":        (17.0, 19.0),
    "near_ft_right":       (33.0, 19.0),
    "left_sideline_half":  (0.0, 47.0),
    "right_sideline_half": (50.0, 47.0),
    "center":              (25.0, 47.0),
    "far_ft_left":         (17.0, 75.0),
    "far_ft_right":        (33.0, 75.0),
    "far_baseline_left":   (0.0, 94.0),
    "far_baseline_right":  (50.0, 94.0),
}

# Full 33-vertex court model, index-aligned with the court-keypoint model's
# output (roboflow `sports` NBA CourtConfiguration.vertices). Transposed from the
# sports frame (x=length, y=width) into our frame (x=width 0-50, y=length 0-94)
# and converted cm->ft (ROUND_CEILING to 0.01). The 11 indices that coincide with
# COURT_LANDMARKS agree with court_keypoints.LANDMARK_BY_VERTEX.
COURT_VERTICES: list[tuple[float, float]] = [
    (0.00, 0.00),    # 00 near_baseline_left
    (2.99, 0.00),    # 01
    (17.00, 0.00),   # 02
    (33.01, 0.00),   # 03
    (47.02, 0.00),   # 04
    (50.00, 0.00),   # 05 near_baseline_right
    (25.00, 5.25),   # 06 near rim
    (2.99, 13.92),   # 07
    (47.02, 13.92),  # 08
    (17.00, 19.00),  # 09 near_ft_left
    (25.00, 19.00),  # 10 near ft center
    (33.01, 19.00),  # 11 near_ft_right
    (0.00, 27.40),   # 12
    (25.00, 29.01),  # 13 near 3pt apex
    (50.00, 27.40),  # 14
    (0.00, 46.99),   # 15 left_sideline_half
    (25.00, 46.99),  # 16 center
    (50.00, 46.99),  # 17 right_sideline_half
    (0.00, 66.61),   # 18
    (25.00, 65.00),  # 19 far 3pt apex
    (50.00, 66.61),  # 20
    (17.00, 75.00),  # 21 far_ft_left
    (25.00, 75.00),  # 22 far ft center
    (33.01, 75.00),  # 23 far_ft_right
    (2.99, 80.09),   # 24
    (47.02, 80.09),  # 25
    (25.00, 88.75),  # 26 far rim
    (0.00, 94.00),   # 27 far_baseline_left
    (2.99, 94.00),   # 28
    (17.00, 94.00),  # 29
    (33.01, 94.00),  # 30
    (47.02, 94.00),  # 31
    (50.00, 94.00),  # 32 far_baseline_right
]
