# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

AI Basketball Drawer is a coaching tool that ingests Hudl camera footage and outputs a top-down play animation. It detects players, tracks them across frames, classifies them by team, projects camera-angle coordinates to a top-down court view using homography, then renders a smoothed animation.

## Environment Setup

```bash
source .venv/bin/activate        # activate virtualenv (Python 3.11)
pip install -r requirements.txt  # install dependencies
```

## Common Commands

```bash
# Run all tests
pytest Tests/

# Run a single test file
pytest Tests/test_tracking.py

# Run a single test by name
pytest Tests/test_tracking.py::test_confirmed_after_two_frames

# Run the detection visual smoke test (writes annotated video to Tests/Test Outputs/)
python Tests/test_detection.py

# Process a video (once main entry point exists)
python Backend/src/main.py --input "Tests/Test Videos/sample.mp4" --output "Tests/Test Outputs/"
```

## Key Dependencies

- **inference** (Roboflow Inference SDK) — remote API calls to YOLOv11 for player detection and court keypoint detection
- **trackers** — `ByteTrackTracker` for multi-object tracking with stable IDs across frames
- **supervision** — `sv.Detections` data type used as the interface to `ByteTrackTracker`; annotation utilities
- **opencv-python** — homography matrix computation (`cv2.findHomography`, `cv2.perspectiveTransform`), video I/O
- **numpy** — coordinate math, path smoothing
- **scikit-learn** — KMeans clustering for jersey color → team classification

## Architecture

The pipeline is a linear per-frame loop orchestrated by a main script (not yet created):

```
Video frame
  └─► detection.py       — calls Inference SDK (YOLOv11) → player bounding boxes + court keypoints
  └─► tracking.py        — feeds detections into BYTETrack → stable player IDs across frames
  └─► team_classifier.py — clusters jersey colors (KMeans on bbox crops) → assigns each ID to Team A or B
  └─► homography.py      — uses court keypoints to compute H matrix → maps pixel coords to top-down court coords

[after all frames processed]
  └─► player_selector.py — filters to ≤10 players by confidence + consistency; culls referees
  └─► rendering.py       — accumulates top-down positions for selected IDs, smooths paths, renders animation
```

### Module Responsibilities

**`detection.py`** — All Inference SDK calls live here. Runs two models: a player detection model and a court keypoint detection model. Returns structured detection results; no tracking state.

**`tracking.py`** — `PlayerTracker` class wrapping `ByteTrackTracker`. Accepts `list[PlayerDetection]` per frame, returns `list[TrackedDetection]` (same fields plus `tracker_id: int`). Unconfirmed tracks (`tracker_id == -1`) are filtered out. Instantiate once per video with `frame_rate`; call `.update()` each frame.

**`team_classifier.py`** — On first appearance of a player ID, crops the jersey region from the frame and extracts dominant color. KMeans (k=2) clusters all seen colors to assign Team A vs Team B dynamically. Jersey color identity persists per ID.

**`homography.py`** — Receives court keypoint detections (corners, elbows, half-court line, etc.) and computes the homography matrix `H` mapping camera-view pixel coordinates to a canonical top-down court coordinate system. `H` is recomputed or stabilized across frames.

**`player_selector.py`** — Post-processing filter (runs once after all frames). Drops inconsistent tracks, culls referees via the free throw line heuristic, and returns the final list of ≤10 track IDs to render. See "Player Selection Logic" below.

**`rendering.py`** — Builds the output animation. Smooths player paths (e.g., Savitzky-Golay or rolling average) before drawing so markers don't jitter between frames. Renders team-colored dots/markers on a top-down court diagram.

## Directory Structure

```
Backend/src/     — core pipeline modules
APIs/            — API key configs and Inference SDK setup
Frontend/        — future web UI (video upload, side-by-side playback)
Tests/
  Test Videos/   — input clips for manual/automated testing
  Test Outputs/  — rendered animations produced during testing
```

## Data Flow Notes

- Court keypoints must be detected before homography can run; if keypoint confidence is low in a frame, the previous `H` matrix should be reused rather than dropping the frame.
- Player ID → team assignment is a one-time classification per ID, not per-frame, to prevent flickering.
- Path smoothing in `rendering.py` operates on the full accumulated trajectory, so it requires buffering positions before final render (not suitable for pure real-time streaming).

## Player Selection Logic

Before rendering, the set of tracked IDs is filtered down to at most 10 players. This logic lives in a dedicated `player_selector.py` module and runs after all frames have been processed.

**Step 1 — Drop inconsistent tracks.** Any track whose detection confidence has high variance across frames is discarded. Confidence should be stable for a real player; high variance indicates a false positive or a briefly misidentified object.

**Step 2 — Select top 10 by average confidence.** From the remaining consistent tracks, up to 10 with the highest mean confidence are rendered. If 10 or fewer consistent tracks remain, all are rendered.

**Step 3 — Referee culling (only when >10 consistent tracks remain).** Basketball has 10 players; a count above 10 means the model detected a referee as a player. Referees tend to have lower detection confidence than players (the model is trained on jerseys, not referee uniforms). To cull:
1. Take the 3 tracks with the lowest average confidence.
2. Compute each track's average court position (x, y) across all frames.
3. Of those 3, **keep the one whose average position is closest to either free throw line**; discard the other two.
4. If more than 10 tracks still remain after one culling pass, fall back to taking the top 10 by average confidence.

The free throw line heuristic exploits the fact that referees roam the full court while players concentrate near the paint and free throw lines. A low-confidence track that consistently appears near the free throw line is more likely a player than a referee.
