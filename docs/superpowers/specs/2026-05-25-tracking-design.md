# tracking.py Design

**Date:** 2026-05-25
**Status:** Approved

## Overview

`tracking.py` wraps the `ByteTrackTracker` from the `trackers` package and gives the pipeline stable player IDs across frames. It accepts raw per-frame detections from `detection.py` and returns the same detections augmented with a persistent `tracker_id`.

## Data Types

```python
@dataclass(frozen=True)
class TrackedDetection:
    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    tracker_id: int
```

Mirrors `PlayerDetection` from `detection.py` with one additional field. Frozen for safety — nothing downstream should mutate a detection.

## Interface

```python
class PlayerTracker:
    def __init__(self, frame_rate: float = 30.0, **kwargs): ...
    def update(self, detections: list[PlayerDetection]) -> list[TrackedDetection]: ...
```

The caller creates one `PlayerTracker` instance per video (passing the actual `frame_rate`) and calls `update()` once per frame. State is fully encapsulated in the instance.

## BYTETrack Configuration

| Parameter | Default | Reason |
|---|---|---|
| `frame_rate` | caller-supplied (58.3 for hudltest) | scales lost-track buffer to real time |
| `track_activation_threshold` | `0.25` | catches partially occluded players |
| `high_conf_det_threshold` | `0.5` | separates reliable vs. marginal detections |
| `lost_track_buffer` | `30` | ~0.5 s at 58 fps — survives a screen |
| `minimum_consecutive_frames` | `2` | filters single-frame noise |
| `minimum_iou_threshold` | `0.1` | generous overlap for fast-moving players |

All parameters are exposed as constructor keyword arguments so they can be tuned without touching internals.

## Internal Logic (`update`)

1. **Empty guard** — if `detections` is empty, pass `sv.Detections.empty()` to the tracker so it can age out lost tracks correctly. Return `[]`.
2. **Convert in** — build `sv.Detections` from `xyxy` and `confidence` numpy arrays.
3. **Track** — call `ByteTrackTracker.update(sv_detections)`.
4. **Convert out** — zip `xyxy`, `confidence`, `tracker_id`; skip rows where `tracker_id == -1` (unconfirmed tracks); return `list[TrackedDetection]`.

## Dependencies

- `trackers==2.4.0` — `ByteTrackTracker` (added to `requirements.txt`)
- `supervision` — `sv.Detections` (already installed)
- `numpy` — array construction (already installed)
- `Backend.src.detection.PlayerDetection` — input type

## What is Out of Scope

- Re-identification using appearance features (BYTETrack is motion-only)
- Team assignment (lives in `team_classifier.py`)
- Referee culling (lives in `player_selector.py`)
- Any per-video state reset beyond instantiating a new `PlayerTracker`
