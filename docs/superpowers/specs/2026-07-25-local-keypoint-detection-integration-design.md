# Local Court Keypoint Detection Integration — Design

**Date:** 2026-07-25 (updated 2026-07-26)
**Branch:** `local-keypoint-detection-integration`
**Status:** Implemented and empirically verified. **Decision A1 (multi-frame
warp-and-aggregate) was reversed after verification** — see the 2026-07-26
addendum at the bottom.

## Goal

Automate the court-calibration step. Today a human clicks court landmarks
(`calibrate_click.py` locally, or the frontend `KeypointSelector`) to produce a
calibration JSON that the homography stack consumes. This work replaces that
manual step with a **court-keypoint-detection model run locally** on the video,
producing the **same calibration JSON**. Everything downstream stays untouched,
and manual clicking remains available as a fallback.

Reference: Roboflow notebook
"basketball-ai-how-to-detect-track-and-identify-basketball-players".

## Scope

**In scope**
- A local court-keypoint detector wrapping the notebook's public Roboflow court
  model via `inference.get_model(...)` (runs on this machine, not the remote API).
- A CLI that samples N frames, aggregates keypoints robustly across camera
  motion, maps them to the named court landmarks, and writes the existing
  calibration JSON format.
- Empirical verification that the model→landmark mapping and orientation are
  correct.

**Out of scope**
- Any change to `solve_h_ref`, `HomographyEstimator`, `CameraTracker`, or the
  calibration JSON schema.
- Replacing manual calibration (it stays as a fallback).
- Player detection (`detection.py`) — unchanged; still the remote workflow API.
- Per-frame court keypoint tracking at render time (calibration is one-time).

## Key decisions (from brainstorming)

1. **Automate calibration only** — feed detected keypoints into the existing
   `solve_h_ref`; do not adopt the notebook's `ViewTransformer`/court config.
2. **Notebook's public Roboflow court model**, loaded with `inference.get_model`
   so inference runs **locally** (weights downloaded once; API key needed only
   to fetch them).
3. ~~**Aggregate over N frames** with a per-landmark median of high-confidence
   detections (not a single frame).~~ **REVERSED 2026-07-26** → single best
   frame (see addendum). Verification showed cross-frame aggregation degrades,
   not improves, the result on panning footage.
4. **Write the same `anchors` calibration JSON** as `calibrate_click.py` — a
   drop-in replacement; the homography stack is not modified.
5. ~~**A1 — warp back to the reference frame** before aggregating, using the
   existing `CameraTracker`, so camera panning between sampled frames does not
   corrupt the median.~~ **REVERSED 2026-07-26** — the ORB warp itself drifts on
   this footage (~400px error at center), which is what corrupted the anchors.
   No cross-frame warp is used; `CameraTracker` is no longer part of the
   calibration path (it remains in the runtime homography stack, unchanged).
6. **Static index→name mapping with empirical verification** — a fixed lookup
   from the model's vertex ordering to the 11 named landmarks, verified by
   overlaying mapped landmarks on a real test clip before trusting it.

## Architecture

> **Superseded 2026-07-26:** the warp/median flow shown below was replaced by
> single-best-frame selection. See the addendum for the implemented design; the
> diagram here is retained as the original proposal.

```
video ─► auto_calibrate.py (CLI)
           │
           ├─ court_keypoints.py: detect_court_keypoints(frame)
           │     └─ local Roboflow model (inference.get_model) ─► raw vertices
           │     └─ map vertices ─► COURT_LANDMARKS names + confidence
           │
           ├─ pick reference frame (--frame, default 0)
           ├─ sample N frames (--frames / --stride)
           ├─ for each sampled frame: CameraTracker ─► warp keypoints into
           │     reference-frame pixel coords  (decision A1)
           ├─ per landmark: median of warped high-confidence detections
           ├─ require >= 4 surviving landmarks (else fail loudly)
           └─ write anchors JSON  ─► identical format to calibrate_click
                                        │
HomographyEstimator.from_config ◄───────┘   (unchanged)
```

### New files

**`Backend/src/court_keypoints.py`** — isolates all local-inference calls, the
way `detection.py` isolates the remote SDK.
- Lazy singleton model loader (mirror of `detection._get_client`): load the
  Roboflow court model once via `inference.get_model(COURT_MODEL_ID, api_key=...)`,
  reading `ROBOFLOW_API_KEY` from the environment.
- `COURT_MODEL_ID` constant — pinned to the notebook's court-keypoint model
  (exact ID confirmed from the notebook's constants during implementation).
- `LANDMARK_BY_VERTEX: dict[int, str]` — static map from the model's vertex
  index to a `COURT_LANDMARKS` name. Only vertices that correspond to one of the
  11 named landmarks are mapped; the rest are ignored.
- `@dataclass(frozen=True) CourtKeypoint`: `landmark: str`, `x: float`,
  `y: float`, `confidence: float`.
- `detect_court_keypoints(frame: np.ndarray) -> list[CourtKeypoint]` — run the
  model on one BGR frame, translate raw keypoint output into mapped
  `CourtKeypoint`s. No aggregation, no frame I/O, no tracking state.

**`Backend/src/auto_calibrate.py`** — CLI mirror of `calibrate_click.py`.
- Args: `--video` (required), `--out` (required), `--frame` (reference frame
  index, default 0), `--frames` (number of frames to sample, default e.g. 15),
  `--stride` (spacing between sampled frames, default e.g. 5),
  `--min-confidence` (default e.g. 0.5).
- Read the reference frame; build a `CameraTracker` on its grayscale.
- For each sampled frame: run `detect_court_keypoints`, keep detections with
  `confidence >= min_confidence`, compute the warp back to the reference frame
  via `CameraTracker.track`, apply it to the kept keypoints (skip a frame whose
  warp is `None`).
- Group warped keypoints by landmark; take the component-wise median per
  landmark.
- If fewer than 4 landmarks survive, exit non-zero with a clear message telling
  the user to fall back to `calibrate_click.py`. Never write a partial config.
- Write `{video, reference_frame_index, anchors:[{landmark, px:[x,y]}]}` — byte
  compatible with what `HomographyEstimator.from_config` / `solve_h_ref` expect.

### Unchanged

`calibrate.py` (`load_calibration`, `solve_h_ref`), `homography.py`,
`camera_tracker.py`, `court_config.py`, `detection.py`.

## Data flow notes

- Calibration is one-time per video, matching today's flow; the reference frame
  index is recorded in the config so the homography stack reads the same frame.
- All aggregated anchor pixel coordinates live in the **reference frame's**
  coordinate space (decision A1), which is exactly what `solve_h_ref` assumes.
- A sampled frame is silently skipped when `CameraTracker` cannot register it
  (too weak a match); this is the same robustness posture the runtime homography
  already takes.

## Error handling

- Missing `ROBOFLOW_API_KEY` → `EnvironmentError` at model load (same pattern as
  `detection.py`).
- Unreadable video / frame index → clear `RuntimeError`/exit, as in
  `calibrate.py`/`calibrate_click.py`.
- Fewer than 4 surviving landmarks → non-zero exit, explicit message, no file
  written.
- Every sampled frame failing to register → treated as "fewer than 4 landmarks"
  (nothing aggregated) and fails loudly.

## Testing

> **Superseded 2026-07-26:** the warp/aggregate unit tests below were replaced
> by `select_calibration_frame` tests (richest-frame selection, confidence
> filtering, end-of-video stop, solvable output, <4 fails loudly). See the
> addendum. The empirical-verification approach is unchanged.

Pure logic is unit-tested with the model mocked; the model itself is verified
empirically.

- **Mapping + aggregation (unit, model mocked):**
  - Median aggregation returns the component-wise median per landmark across
    fed detections.
  - Detections below `min_confidence` are excluded.
  - Warp-to-reference is applied before aggregation (feed keypoints from a
    synthetically translated frame + a known warp; assert they collapse to the
    reference position).
  - Fewer than 4 surviving landmarks → raises / exits non-zero, writes nothing.
  - Output JSON is schema-compatible: `load_calibration` + `solve_h_ref`
    consume it and return a valid `H`.
- **`detect_court_keypoints` translation (unit, SDK response mocked):** a fake
  raw model response maps to the expected `CourtKeypoint` list; unmapped
  vertices are dropped.
- **Empirical verification (manual, part of the plan, not CI):** run
  `auto_calibrate.py` on a real clip in `Tests/Test Videos/`, overlay the mapped
  landmarks and the resulting court outline (reuse `HomographyEstimator.debug_frame`)
  on the reference frame, and confirm the court is not mirrored/rotated and lands
  on the real court. This is the gate that validates `LANDMARK_BY_VERTEX` and the
  orientation before the mapping is trusted.

## Dependencies

- Add the full **`inference`** package to `requirements.txt` (pulls in
  torch/onnx; heavier than the current `inference-sdk`). First run downloads the
  court model weights.

## Risks

- **Vertex ordering / orientation mismatch** — the model's canonical court frame
  vs `court_config.py`'s orientation (left basket = y0, bench sideline = x0). A
  mirrored/rotated homography is the failure mode; the empirical verification
  step is the guard.
- **Partial-court framing** — Hudl half-court views may never confidently expose
  far-side keypoints. Mitigated by the ≥4-landmark requirement and loud failure
  with a manual-calibration fallback.
- **Exact model ID/schema** — confirmed from the notebook's constants during
  implementation; `COURT_MODEL_ID` and `LANDMARK_BY_VERTEX` are the two values
  that depend on it.

---

## Addendum — 2026-07-26: verification results & A1 reversal

Empirical verification (Task 5) was run against `Tests/Test Videos/hudltest.mov`
on Apple Silicon. Findings:

1. **Local runtime fix (Apple Silicon).** `inference_models` wraps ONNX
   preprocessing in `torch.cuda.stream(None)`, which torch 2.12 does not treat
   as a no-op: `StreamContext.__init__` eagerly resolves the current device
   index, dispatches to the MPS accelerator, and calls the nonexistent
   `torch.mps.current_device()`, raising `AttributeError`. Fixed with a guarded
   shim inside `court_keypoints._get_model` (`_ensure_mps_stream_compat`) that
   defines the missing accessor (single MPS device, index 0). No effect on the
   offline test path or on machines where the attribute exists.

2. **Orientation verified correct.** The `LANDMARK_BY_VERTEX` mapping is not
   mirrored/rotated: the two high-confidence anchors `center` (25,47) and
   `left_sideline_half` (0,47) confirm the far/bench sideline is x=0 (top of
   frame) and the near sideline is x=50 (bottom), matching `court_config`.

3. **Decision A1 reversed → single best frame.** Warping detections from
   several frames back to a reference frame via the ORB `CameraTracker` drifted
   badly on this panning footage: the aggregated `center` anchor landed ~400px
   from its true single-frame detection, producing a loose homography. This clip
   confidently exposes ≥4 landmarks in individual frames whenever the camera
   frames a basket, so a single frame needs no warp and calibrates more cleanly.

   **New approach (implemented):** `select_calibration_frame` scans the sampled
   frames and picks the one with the most landmarks above `min_confidence`; that
   frame's landmarks become the anchors, and its index is recorded as
   `reference_frame_index`. `_warp_keypoints`, `_aggregate`, and the
   `CameraTracker` dependency were removed from `auto_calibrate.py`.

4. **Known limitation (not a code defect).** On this camera setup the confident
   landmarks cluster on the far half of the court (court-x 0–33); no confident
   anchor lands near the near sideline (x=50), so the homography extrapolates
   there and draws the near sideline too high. This is a model/footage
   limitation. Possible future work: a keypoint model or footage that exposes
   near-court lines, or per-frame homography at render time (the notebook's
   approach) rather than one-time calibration.
