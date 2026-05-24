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
pytest Tests/test_detection.py

# Run a single test by name
pytest Tests/test_detection.py::test_player_bbox_output

# Process a video (once main entry point exists)
python Backend/src/main.py --input "Tests/Test Videos/sample.mp4" --output "Tests/Test Outputs/"
```

## Key Dependencies

- **inference** (Roboflow Inference SDK) — remote API calls to YOLOv11 for player detection and court keypoint detection
- **supervision** — BYTETrack multi-object tracker, annotation utilities
- **opencv-python** — homography matrix computation (`cv2.findHomography`, `cv2.perspectiveTransform`), video I/O
- **numpy** — coordinate math, path smoothing
- **scikit-learn** — KMeans clustering for jersey color → team classification

## Architecture

The pipeline is a linear per-frame loop orchestrated by a main script (not yet created):

```
Video frame
  └─► detection.py      — calls Inference SDK (YOLOv11) → player bounding boxes + court keypoints
  └─► tracking.py       — feeds detections into BYTETrack → stable player IDs across frames
  └─► team_classifier.py — clusters jersey colors (KMeans on bbox crops) → assigns each ID to Team A or B
  └─► homography.py     — uses court keypoints to compute H matrix → maps pixel coords to top-down court coords
  └─► rendering.py      — accumulates top-down positions per player, applies path smoothing, renders animation
```

### Module Responsibilities

**`detection.py`** — All Inference SDK calls live here. Runs two models: a player detection model and a court keypoint detection model. Returns structured detection results; no tracking state.

**`tracking.py`** — Wraps BYTETrack. Accepts raw detections per frame and returns detections augmented with persistent player IDs. Handles occlusion and re-identification.

**`team_classifier.py`** — On first appearance of a player ID, crops the jersey region from the frame and extracts dominant color. KMeans (k=2) clusters all seen colors to assign Team A vs Team B dynamically. Jersey color identity persists per ID.

**`homography.py`** — Receives court keypoint detections (corners, elbows, half-court line, etc.) and computes the homography matrix `H` mapping camera-view pixel coordinates to a canonical top-down court coordinate system. `H` is recomputed or stabilized across frames.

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
