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
