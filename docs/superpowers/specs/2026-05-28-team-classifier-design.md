# team_classifier.py Design

**Date:** 2026-05-28
**Status:** Approved

## Overview

`team_classifier.py` assigns each tracked player ID to Team 0 or Team 1 by extracting the dominant jersey colour from their first detected frame crop and clustering all observed colours with KMeans (k=2). Classification is one-time per ID and persists; no per-frame reclassification.

## Interface

```python
class TeamClassifier:
    def observe(self, tracker_id: int, frame: np.ndarray, detection: TrackedDetection) -> None:
        """Record jersey colour for a new tracker ID. No-op if ID already seen."""

    def get_team(self, tracker_id: int) -> int | None:
        """Return 0 or 1 once KMeans has run (≥2 IDs seen), else None."""
```

The caller checks whether an ID is new (not yet passed to `observe()`), calls `observe()` once, then queries `get_team()` at any time. Consistent with the `PlayerTracker` pattern.

## Internal State

| Field | Type | Purpose |
|---|---|---|
| `_colours` | `dict[int, np.ndarray]` | tracker_id → dominant BGR colour `(3,)` |
| `_teams` | `dict[int, int]` | tracker_id → 0 or 1 after KMeans runs |
| `_fitted` | `bool` | Whether KMeans has been run at least once |

## Jersey Colour Extraction

Given a `TrackedDetection` (x1, y1, x2, y2) and the raw BGR frame:

```
w = x2 - x1
h = y2 - y1

crop_x1 = x1 + w * 0.1
crop_x2 = x2 - w * 0.1     # inner 80% width — drops arm edges
crop_y1 = y1
crop_y2 = y1 + h * 0.5     # top half — jersey/torso, avoids shorts and shoes
```

All coordinates are clamped to frame bounds before slicing. If the resulting crop is empty or degenerate (zero width or height after clamping), `observe()` skips recording — the ID stays permanently unclassified (`get_team()` returns `None`).

The crop is resized to **32×32 px**, reshaped to `(1024, 3)`, and `KMeans(n_clusters=1)` extracts the single dominant colour stored as a `(3,)` BGR array.

## Clustering and Back-fill

After every `observe()` call that adds a new colour:

1. If `len(_colours) < 2`: skip — not enough data to cluster yet.
2. Stack all stored colours into shape `(N, 3)`.
3. Run `KMeans(n_clusters=2, n_init=10, random_state=0)`.
4. Write each ID's label (0 or 1) into `_teams`.
5. Set `_fitted = True`.

Re-running KMeans on every new ID is cheap (N ≤ ~20 unique players per video). All previously unclassified IDs are back-filled immediately after each cluster update. Team labels 0 and 1 are arbitrary — rendering assigns meaning to them.

## `get_team()` Behaviour

| Condition | Returns |
|---|---|
| ID never passed to `observe()` | `None` |
| ID observed but `len(_colours) < 2` | `None` |
| ID observed and KMeans has run | `0` or `1` |

## Dependencies

- `scikit-learn==1.8.0` — `KMeans` (already installed)
- `numpy` — array construction (already installed)
- `opencv-python` — frame slicing and resize (already installed)
- `Backend.src.tracking.TrackedDetection` — input type

## What is Out of Scope

- Per-frame reclassification (assignment is locked after first `observe()`)
- Referee detection or exclusion (handled by `player_selector.py`)
- More than 2 teams
- Appearance-based re-identification across lost tracks
