# Play Button + Determinate Processing Progress — Design

**Date:** 2026-08-03
**Branch:** `local-keypoint-detection-integration`
**Status:** Approved design, pending implementation plan

## Goal

Two viewing-screen improvements:
1. **Play button** — the dual video player currently can't be played at all
   (both `ReactPlayer`s use `controls: false` and never receive a `playing`
   prop). Add a play/pause control that drives both players in sync.
2. **Determinate processing progress** — replace the indefinite spinner shown
   while a game is processing with a real progress bar ("Processing… 42%") fed
   by actual frame progress from the worker.

## Key decisions (from brainstorming)

- Play state lives in the shared `usePlayerStore` (Zustand) so both players and
  future controls stay in sync.
- Progress is **determinate**, sourced from real frame counts in `run_pipeline`.
- Progress reaches the frontend via the **existing 5s game poll** (the detail
  page already refetches the game while not ready) — no WebSocket protocol
  change. The status WebSocket keeps its current job (instant completion signal).

## Feature A — Play button (frontend only)

**`Frontend/src/store/player.ts`** — extend `PlayerState`:
- `playing: boolean` (default `false`)
- `setPlaying: (b: boolean) => void`
- `togglePlay: () => void`

**`Frontend/src/components/games/DualPlayer.tsx`**:
- Read `playing`, `togglePlay`, `setPlaying` from the store.
- Pass `playing={playing}` to **both** `ReactPlayer`s (Camera + Top-Down).
- Add `onEnded={() => setPlaying(false)}` to both.
- Add a play/pause toggle button at the **left of the control bar** (the
  existing `flex items-center gap-4` row with Prev / ClipBar / Next), showing a
  play glyph when paused and pause glyph when playing, with an `aria-label`
  that flips between "Play" and "Pause".

No backend involvement.

## Feature B — Determinate progress (backend + frontend)

### Backend

**`Backend/api/models.py`** — add to `Game`:
- `progress = Column(Float, nullable=True)` — fraction 0.0–1.0.

**Alembic migration** (`alembic/versions/`) — new revision, `down_revision =
"9175c6319ad8"`, `op.add_column("games", sa.Column("progress", sa.Float(),
nullable=True))` with a matching `downgrade` dropping the column.

**`Backend/worker/pipeline.py`** — `run_pipeline(input_path, output_path,
progress_callback: Callable[[float], None] | None = None)`:
- Read `total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))` once.
- After writing each frame, if `total > 0` and `progress_callback` is set, call
  `progress_callback(min(frame_idx / total, 1.0))`.
- When `total <= 0`, never call the callback (progress stays unknown → frontend
  falls back to the spinner). Existing behavior otherwise unchanged; the
  parameter is optional so current callers/tests keep working.

**`Backend/worker/tasks.py`** — in `process_game`:
- Set `game.progress = 0.0` when moving to `processing`.
- Pass a throttled callback to `run_pipeline`: it writes `game.progress` and
  commits only when the fraction has increased by ≥ 0.01 since the last write
  (bounding DB writes to ~100 per job). The callback uses the task's session.
- Set `game.progress = 1.0` alongside `status = ready`.
- On failure, leave `progress` as-is (status → failed already surfaces the error).

**`Backend/api/schemas.py`** — add `progress: Optional[float] = None` to
`GameOut`.

### Frontend

**`Frontend/src/lib/types.ts`** — add `progress: number | null` to `Game`.

**`Frontend/src/app/(app)/games/[id]/page.tsx`** — pass `progress={game.progress}`
to `ProcessingCard`. (The page already refetches the game every 5s while not
ready, so progress updates on that cadence.)

**`Frontend/src/components/games/ProcessingCard.tsx`**:
- Accept a `progress: number | null` prop.
- When `status === "processing"` and `progress` is a number > 0: render a
  determinate bar filled to `progress * 100%` with a "Processing… {round(pct)}%"
  label, instead of the spinner.
- Otherwise (uploading, or processing with unknown/0 progress): keep the current
  spinner + label.
- `failed` state unchanged. The WebSocket `job_complete` handling is unchanged.

## Testing

**Backend**
- Migration: upgrading a fresh DB yields a `games.progress` column (or assert the
  model/`GameOut` round-trips a `progress` value through a session).
- `run_pipeline` progress: with the synthetic-video + `mock_detection` fixtures,
  a recording `progress_callback` receives monotonically non-decreasing fractions
  in `[0, 1]` ending at ~1.0. With no callback, it still runs (back-compat).
- `process_game` end-to-end (existing fake-R2 + real-pipeline test extended, or a
  sibling): after success `game.progress == 1.0`; the throttled callback advances
  progress above 0 during the run.
- `GameOut` serializes `progress`.

**Frontend** (vitest + RTL, matching `Frontend/src/__tests__/`)
- `ProcessingCard` with `status="processing"` + `progress=0.42` renders a bar and
  "42%"; with `progress=null` renders the spinner (no percentage text).
- `DualPlayer` play button toggles `playing` and both players receive the updated
  `playing` prop; store `togglePlay` flips `playing`.

## Out of scope
- WebSocket protocol changes (progress rides the existing 5s poll).
- Per-player independent play controls, playback speed, volume, fullscreen.
- Backfilling `progress` for already-processed games (nullable; old rows read null).
- `duration_seconds` population (unrelated existing gap).

## Risks
- **Unreliable `CAP_PROP_FRAME_COUNT`** on some containers → `total <= 0`; handled
  by falling back to the spinner (no fake bar).
- **5s progress granularity** — acceptable for a multi-minute render; the bar
  steps rather than glides. (A WebSocket push could smooth it later.)
- **DB write volume** — bounded by the ≥1% throttle to ~100 commits per job.
