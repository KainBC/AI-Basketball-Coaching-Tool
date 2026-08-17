# Court-Only Output Video — Design

**Date:** 2026-08-16
**Branch:** `feat/court-only-output`
**Status:** Approved design, pending implementation plan

## Goal

In the dual player, the left pane shows the raw footage and the right pane shows
**only** the top-down court animation — not the annotated (bounding-box) camera
film glued to the animation.

## Problem

`DualPlayer` is already correct: it renders `sourceUrl` (raw) on the left and
`outputUrl` on the right. The defect is upstream. `Backend/worker/pipeline.py`
writes a **composite** output video:

```python
cam_panel   = _annotate(frame, tracked, team_of)          # boxes + track IDs
court_panel = _draw_court(world_pts, estimator.H_age)
court_panel = cv2.resize(court_panel, (panel_w, fh), ...)
writer.write(np.hstack([cam_panel, court_panel]))         # camera | court
```

So the "Top-Down" pane plays annotated-film-plus-animation. The fix is to write
only the court panel.

## Key decisions (from brainstorming)

- **Rotate the court to landscape.** The court canvas is portrait
  (`_CW`×`_CH` = 440×792, baskets top/bottom). Rotated 90° clockwise it is
  **792×440** (aspect 1.80), which fills the player's `aspect-video` pane
  (1.778) with a hairline letterbox and matches how coaching top-downs are
  drawn. Rotation direction is arbitrary — which basket lands on which side
  already depends on the camera end.
- **No upscaling.** Write at the native rotated canvas size (792×440) rather
  than scaling to source height; upscaling a 440px-wide canvas only adds blur.
  Both dimensions are even, which `avc1` requires.
- **Existing games are left alone.** Their stored output is the old composite.
  Only new uploads get court-only output; no backfill or reprocess path.
- **Delete `_annotate()`.** It becomes unused (nothing in `Backend/` or
  `Tests/` references it) and is recoverable from git history.
- **Keep the `H_age` overlay for now.** The `H_age=N` / `H: live` text
  `_draw_court` stamps on the canvas is the only signal that homography is
  tracking. It is now full-pane and coach-facing, so it is a candidate for
  removal before real users see it — but out of scope here.

## Changes

### `Backend/worker/pipeline.py`

Output geometry — replace the composite sizing:

```python
scale   = fh / _CH          # delete
panel_w = int(_CW * scale)  # delete
out_w   = fw + panel_w      # delete

writer = cv2.VideoWriter(
    output_path, cv2.VideoWriter_fourcc(*"avc1"), fps, (_CH, _CW),
)   # rotated court: 792 wide x 440 tall
```

Both `fw` and `fh` become unused once `scale`/`panel_w`/`out_w` and the
`cv2.resize(court_panel, (panel_w, fh))` call are gone — delete both reads.
`fps` and `total` are still needed (writer frame rate, progress callback).

Per-frame write — replace the composite write:

```python
writer.write(_draw_court(world_pts, estimator.H_age))
```

`_draw_court` owns the rotation: it plots positions on the portrait canvas,
rotates to landscape, and *then* stamps the `H_age` label. Rotating in the
caller instead would leave the label running sideways up the edge, since it is
baked into the canvas before rotation.

Delete the `_annotate()` function and its call site.

The loop still writes **exactly one output frame per source frame** at the
source `fps`, so the court video stays frame-aligned with the raw footage and
`DualPlayer`'s drift-correction sync keeps working unchanged.

Update the `run_pipeline` docstring: it writes the top-down animation, no
longer a "side-by-side" one.

### Frontend

**No changes.** `DualPlayer.tsx` already renders raw left / output right with
the "Camera" and "Top-Down" labels, and its `aspect-video` pane fits 792×440.

## Testing

`Tests/worker/test_pipeline.py` currently asserts only that frames exist, which
would pass with the composite still glued on. Add to
`test_run_pipeline_produces_output` (or a sibling test using the same
`synthetic_video` + `mock_detection` fixtures):

- Read the written video's frame size via
  `cap.get(cv2.CAP_PROP_FRAME_WIDTH/HEIGHT)` and assert **792×440**.
- Assert the width is **not** `synthetic_video`'s width + a panel — i.e. the
  frame width is independent of the source frame width, which is what pins
  "no camera panel is attached".

Existing tests (`test_run_pipeline_reports_progress`,
`test_extract_frame_writes_readable_jpeg`, `test_run_pipeline_is_callable`)
must still pass unchanged.

## Out of scope

- Regenerating output for already-processed games.
- Removing the `H_age` debug overlay from the court canvas.
- Any change to detection, tracking, team classification, or homography.
- Preserving the annotated camera view anywhere in the product (a toggle, a
  third pane, a separate artifact). It is dropped.

## Risks / notes

- **The annotated view was the visual debugging aid** for detection/tracking
  quality; after this change nothing renders boxes. `Tests/test_detection.py`
  still writes an annotated smoke-test video, so the capability is not lost
  from the repo, just from the product output.
- **Court size is fixed at 792×440** regardless of source resolution. On a
  1080p source the right pane is lower-resolution than the left. Acceptable —
  the court is flat vector-style graphics, and raising `_SCALE` later would
  increase it without changing this design.
