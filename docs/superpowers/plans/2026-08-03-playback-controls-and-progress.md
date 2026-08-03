# Play Button + Determinate Processing Progress — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a synced play/pause button to the dual video player, and replace the processing spinner with a determinate progress bar fed by real frame progress from the worker.

**Architecture:** Frontend play state lives in the Zustand `usePlayerStore` and drives both `ReactPlayer`s. Progress is a `0.0–1.0` fraction: `run_pipeline` reports `frame_idx/total` via an optional callback, the worker writes it to a new `Game.progress` column (throttled to ≥1% steps), `GameOut` exposes it, and the detail page's existing 5s poll threads it into `ProcessingCard`. No WebSocket protocol change.

**Tech Stack:** FastAPI + SQLAlchemy + Alembic, OpenCV, pytest (backend); Next.js + Zustand + react-player, Vitest + React Testing Library (frontend).

## Global Constraints

- `progress` is a float fraction in `[0.0, 1.0]` everywhere (frontend multiplies by 100 for display).
- `run_pipeline`'s `progress_callback` parameter is **optional**; existing callers/tests that call `run_pipeline(input, output)` must keep working unchanged.
- Do **not** change the status WebSocket protocol (`game_status_ws`); progress rides the existing 5s game poll.
- Backend tests: `.venv/bin/pytest`. Frontend tests: `cd Frontend && npm test` (Vitest), matching the patterns in `Frontend/src/__tests__/` (mock `next/navigation`, stub `WebSocket`).
- Alembic head is `9175c6319ad8`; the new migration's `down_revision` is `"9175c6319ad8"`.

---

### Task 1: Backend — `Game.progress` column, schema, migration

**Files:**
- Modify: `Backend/api/models.py`
- Modify: `Backend/api/schemas.py`
- Create: `alembic/versions/b2f1a9c3d7e0_add_game_progress.py`
- Test: `Tests/api/test_game_progress.py`

**Interfaces:**
- Produces: `Game.progress` (Float, nullable); `GameOut.progress: Optional[float]`.

- [ ] **Step 1: Write the failing test**

Create `Tests/api/test_game_progress.py`:

```python
import os
os.environ.setdefault("R2_BUCKET_NAME", "test-bucket")
os.environ.setdefault("R2_ENDPOINT_URL", "https://placeholder.r2.dev")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "x")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "x")

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from Backend.api.database import Base
from Backend.api.models import Game, GameStatus, Team
from Backend.api.schemas import GameOut

engine = create_engine("sqlite:///./test_progress.db", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine)


def _fresh():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)


def test_game_persists_progress():
    _fresh()
    db = Session()
    team = Team(name="T", slug="t-progress")
    db.add(team); db.flush()
    g = Game(team_id=team.id, title="G", status=GameStatus.processing, progress=0.5)
    db.add(g); db.commit(); db.refresh(g)
    gid = g.id
    db.close()

    db2 = Session()
    got = db2.query(Game).filter(Game.id == gid).first()
    assert got.progress == 0.5
    db2.close()


def test_gameout_serializes_progress():
    _fresh()
    db = Session()
    team = Team(name="T", slug="t-progress2")
    db.add(team); db.flush()
    g = Game(team_id=team.id, title="G", status=GameStatus.ready, progress=1.0)
    db.add(g); db.commit(); db.refresh(g)
    out = GameOut.model_validate(g)
    assert out.progress == 1.0
    db.close()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/api/test_game_progress.py -v`
Expected: FAIL — `TypeError: 'progress' is an invalid keyword argument for Game` (column missing).

- [ ] **Step 3: Add the model column**

In `Backend/api/models.py`, in class `Game`, add after the `duration_seconds` line:

```python
    progress = Column(Float, nullable=True)
```

(`Float` is already imported in that file.)

- [ ] **Step 4: Add the schema field**

In `Backend/api/schemas.py`, in `class GameOut`, add after the `duration_seconds` line:

```python
    progress: Optional[float] = None
```

- [ ] **Step 5: Create the migration**

Create `alembic/versions/b2f1a9c3d7e0_add_game_progress.py`:

```python
"""add game progress

Revision ID: b2f1a9c3d7e0
Revises: 9175c6319ad8
Create Date: 2026-08-03 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'b2f1a9c3d7e0'
down_revision: Union[str, Sequence[str], None] = '9175c6319ad8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('games', sa.Column('progress', sa.Float(), nullable=True))


def downgrade() -> None:
    op.drop_column('games', 'progress')
```

- [ ] **Step 6: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/api/test_game_progress.py -v`
Expected: PASS (2 tests)

- [ ] **Step 7: Commit**

```bash
git add Backend/api/models.py Backend/api/schemas.py alembic/versions/b2f1a9c3d7e0_add_game_progress.py Tests/api/test_game_progress.py
git commit -m "feat: add Game.progress column, schema field, and migration"
```

---

### Task 2: Backend — `run_pipeline` progress callback

**Files:**
- Modify: `Backend/worker/pipeline.py`
- Test: `Tests/worker/test_pipeline.py`

**Interfaces:**
- Consumes: `synthetic_video`, `mock_detection` fixtures (existing, `Tests/worker/conftest.py`).
- Produces: `run_pipeline(input_path, output_path, progress_callback=None)` calling `progress_callback(fraction)` per frame.

- [ ] **Step 1: Write the failing test**

Append to `Tests/worker/test_pipeline.py`:

```python
def test_run_pipeline_reports_progress(synthetic_video, mock_detection, tmp_path):
    from Backend.worker.pipeline import run_pipeline

    calls: list[float] = []
    out = tmp_path / "out.mp4"
    run_pipeline(synthetic_video, str(out), progress_callback=calls.append)

    assert calls, "progress_callback was never called"
    assert all(0.0 <= f <= 1.0 for f in calls)
    assert calls == sorted(calls)          # monotonically non-decreasing
    assert calls[-1] >= 0.8                # reaches (near) completion
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/worker/test_pipeline.py::test_run_pipeline_reports_progress -v`
Expected: FAIL — `TypeError: run_pipeline() got an unexpected keyword argument 'progress_callback'`

- [ ] **Step 3: Add the callback to run_pipeline**

In `Backend/worker/pipeline.py`:

Change the imports line to include `Callable`:

```python
from __future__ import annotations

from typing import Callable
```

(Add the `from typing import Callable` import near the top, after `from __future__ import annotations`.)

Change the signature:

```python
def run_pipeline(
    input_path: str,
    output_path: str,
    progress_callback: "Callable[[float], None] | None" = None,
) -> None:
```

Read total frames — after the existing `fps = cap.get(cv2.CAP_PROP_FPS)` line, add:

```python
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
```

Add a frame counter and the callback inside the loop. Replace the loop's tail
(the `writer.write(np.hstack([cam_panel, court_panel]))` line) with:

```python
        writer.write(np.hstack([cam_panel, court_panel]))

        frame_idx += 1
        if progress_callback is not None and total > 0:
            progress_callback(min(frame_idx / total, 1.0))
```

And initialize the counter just before the `while True:` loop:

```python
    frame_idx = 0
    while True:
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest Tests/worker/test_pipeline.py -v`
Expected: PASS (all three tests, including the existing `test_run_pipeline_produces_output` which calls `run_pipeline` without a callback — back-compat).

- [ ] **Step 5: Commit**

```bash
git add Backend/worker/pipeline.py Tests/worker/test_pipeline.py
git commit -m "feat: run_pipeline reports frame progress via optional callback"
```

---

### Task 3: Backend — worker writes throttled progress

**Files:**
- Modify: `Backend/worker/tasks.py`
- Test: `Tests/worker/test_tasks.py`

**Interfaces:**
- Consumes: `run_pipeline(..., progress_callback=...)` (Task 2); `Game.progress` (Task 1); `synthetic_video`, `mock_detection` fixtures.
- Produces: `_should_write_progress(fraction, last_written, step=0.01) -> bool`; `process_game` writes `game.progress` (0.0 at start, throttled during, 1.0 on ready).

- [ ] **Step 1: Write the failing test**

Append to `Tests/worker/test_tasks.py`:

```python
def test_should_write_progress_throttles():
    from Backend.worker.tasks import _should_write_progress
    assert _should_write_progress(0.02, 0.0) is True      # >= 1% step
    assert _should_write_progress(0.005, 0.0) is False     # < 1% step
    assert _should_write_progress(1.0, 0.999) is True      # always write completion


def test_process_game_sets_progress_to_one(game, synthetic_video, mock_detection):
    import shutil

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2"),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.progress == 1.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/worker/test_tasks.py::test_should_write_progress_throttles -v`
Expected: FAIL — `ImportError: cannot import name '_should_write_progress'`

- [ ] **Step 3: Implement throttled progress writes**

In `Backend/worker/tasks.py`, add the helper near the top (after the imports):

```python
def _should_write_progress(fraction: float, last_written: float, step: float = 0.01) -> bool:
    """Write progress only on completion or after a >= step increase."""
    return fraction >= 1.0 or (fraction - last_written) >= step
```

In `process_game`, after `game.status = GameStatus.processing` and its
`db.commit()`, also initialize progress:

```python
        game.status = GameStatus.processing
        game.progress = 0.0
        db.commit()
```

Replace the `run_pipeline(input_path, output_path)` call with a throttled callback:

```python
        # Process (report progress into the DB, throttled to >= 1% steps)
        last = {"v": -1.0}

        def on_progress(fraction: float) -> None:
            if not _should_write_progress(fraction, last["v"]):
                return
            last["v"] = fraction
            g = db.query(Game).filter(Game.id == game_id).first()
            if g is not None:
                g.progress = fraction
                db.commit()

        run_pipeline(input_path, output_path, progress_callback=on_progress)
```

In the "Mark ready" block, set progress to 1.0 alongside status:

```python
        game = db.query(Game).filter(Game.id == game_id).first()
        game.output_video_key = output_key
        game.progress = 1.0
        game.status = GameStatus.ready
        db.commit()
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest Tests/worker/ -v`
Expected: PASS (all worker tests, including the two new ones).

- [ ] **Step 5: Commit**

```bash
git add Backend/worker/tasks.py Tests/worker/test_tasks.py
git commit -m "feat: worker writes throttled processing progress to Game.progress"
```

---

### Task 4: Frontend — play/pause button

**Files:**
- Modify: `Frontend/src/store/player.ts`
- Modify: `Frontend/src/components/games/DualPlayer.tsx`
- Test: `Frontend/src/__tests__/player-store.test.ts`
- Test: `Frontend/src/__tests__/DualPlayer.test.tsx`

**Interfaces:**
- Produces: `usePlayerStore` gains `playing`, `setPlaying`, `togglePlay`; `DualPlayer` renders a play/pause button and passes `playing` to both players.

- [ ] **Step 1: Write the failing tests**

Create `Frontend/src/__tests__/player-store.test.ts`:

```ts
import { describe, it, expect, beforeEach } from "vitest";
import { usePlayerStore } from "@/store/player";

describe("player store", () => {
  beforeEach(() => usePlayerStore.setState({ playing: false, currentTime: 0 }));

  it("togglePlay flips playing", () => {
    expect(usePlayerStore.getState().playing).toBe(false);
    usePlayerStore.getState().togglePlay();
    expect(usePlayerStore.getState().playing).toBe(true);
    usePlayerStore.getState().togglePlay();
    expect(usePlayerStore.getState().playing).toBe(false);
  });

  it("setPlaying sets playing", () => {
    usePlayerStore.getState().setPlaying(true);
    expect(usePlayerStore.getState().playing).toBe(true);
  });
});
```

Create `Frontend/src/__tests__/DualPlayer.test.tsx`:

```tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import DualPlayer from "@/components/games/DualPlayer";
import { usePlayerStore } from "@/store/player";

vi.mock("react-player", () => ({
  default: (props: { playing?: boolean }) => (
    <div data-testid="rp" data-playing={String(!!props.playing)} />
  ),
}));
vi.mock("@/components/games/ClipBar", () => ({ default: () => <div data-testid="clipbar" /> }));

describe("DualPlayer", () => {
  beforeEach(() => usePlayerStore.setState({ playing: false, currentTime: 0 }));

  it("play button toggles playing on both players", () => {
    render(<DualPlayer sourceUrl="s" outputUrl="o" gameId="g1" />);
    expect(screen.getAllByTestId("rp")).toHaveLength(2);
    expect(screen.getAllByTestId("rp").every((p) => p.getAttribute("data-playing") === "false")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: /play/i }));

    expect(screen.getAllByTestId("rp").every((p) => p.getAttribute("data-playing") === "true")).toBe(true);
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd Frontend && npm test -- player-store DualPlayer`
Expected: FAIL — store has no `playing`/`togglePlay`; DualPlayer has no play button.

- [ ] **Step 3: Extend the player store**

Replace `Frontend/src/store/player.ts` with:

```ts
import { create } from "zustand";

interface PlayerState {
  currentTime: number;
  playing: boolean;
  seek: (t: number) => void;
  setCurrentTime: (t: number) => void;
  setPlaying: (b: boolean) => void;
  togglePlay: () => void;
}

export const usePlayerStore = create<PlayerState>((set) => ({
  currentTime: 0,
  playing: false,
  seek: (t) => set({ currentTime: t }),
  setCurrentTime: (t) => set({ currentTime: t }),
  setPlaying: (b) => set({ playing: b }),
  togglePlay: () => set((s) => ({ playing: !s.playing })),
}));
```

- [ ] **Step 4: Add play state + button to DualPlayer**

In `Frontend/src/components/games/DualPlayer.tsx`:

Change the store destructure line:

```tsx
  const { currentTime, playing, seek, setCurrentTime, togglePlay, setPlaying } = usePlayerStore();
```

Change `sharedProps` to pass `playing` and reset on end:

```tsx
  const sharedProps = {
    width: "100%", height: "100%", controls: false, playing,
    onProgress, onEnded: () => setPlaying(false), progressInterval: 250,
  };
```

In the control-bar row (`<div className="flex items-center gap-4">`), add the
play/pause button as the FIRST child, before the "Back 10 seconds" button:

```tsx
        <button
          onClick={togglePlay}
          className="flex flex-col items-center text-muted hover:text-accent transition-colors"
          aria-label={playing ? "Pause" : "Play"}
        >
          <span className="text-xl">{playing ? "❚❚" : "►"}</span>
          <span className="text-[10px]">{playing ? "Pause" : "Play"}</span>
        </button>
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `cd Frontend && npm test -- player-store DualPlayer`
Expected: PASS.

- [ ] **Step 6: Commit**

```bash
git add Frontend/src/store/player.ts Frontend/src/components/games/DualPlayer.tsx Frontend/src/__tests__/player-store.test.ts Frontend/src/__tests__/DualPlayer.test.tsx
git commit -m "feat: add synced play/pause button to dual player"
```

---

### Task 5: Frontend — determinate progress bar

**Files:**
- Modify: `Frontend/src/lib/types.ts`
- Modify: `Frontend/src/components/games/ProcessingCard.tsx`
- Modify: `Frontend/src/app/(app)/games/[id]/page.tsx`
- Test: `Frontend/src/__tests__/ProcessingCard.test.tsx`

**Interfaces:**
- Consumes: `GameOut.progress` (Task 1) surfaced as `Game.progress`.
- Produces: `ProcessingCard` accepts `progress?: number | null` and renders a determinate bar.

- [ ] **Step 1: Write the failing tests**

Append to `Frontend/src/__tests__/ProcessingCard.test.tsx` (inside the existing `describe`):

```tsx
  it("shows a determinate progress bar when processing with progress", () => {
    render(<ProcessingCard status="processing" errorMessage={null} gameId="g1" apiUrl="http://localhost:8000" token="tok" progress={0.42} />);
    expect(screen.getByText("42%")).toBeInTheDocument();
    expect(screen.getByTestId("progress-fill")).toHaveStyle({ width: "42%" });
  });

  it("shows spinner (no percent) when processing without progress", () => {
    render(<ProcessingCard status="processing" errorMessage={null} gameId="g1" apiUrl="http://localhost:8000" token="tok" progress={null} />);
    expect(screen.queryByTestId("progress-fill")).not.toBeInTheDocument();
  });
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd Frontend && npm test -- ProcessingCard`
Expected: FAIL — no `progress-fill` element / no `42%` text.

- [ ] **Step 3: Add `progress` to the Game type**

In `Frontend/src/lib/types.ts`, in `interface Game`, add after the `duration_seconds` line:

```ts
  progress: number | null;
```

- [ ] **Step 4: Render the bar in ProcessingCard**

In `Frontend/src/components/games/ProcessingCard.tsx`:

Add `progress` to the `Props` interface:

```tsx
interface Props {
  status: "uploading" | "processing" | "failed";
  errorMessage: string | null;
  gameId: string;
  apiUrl: string;
  token: string;
  progress?: number | null;
}
```

Change the function signature to destructure it:

```tsx
export default function ProcessingCard({ status, errorMessage, gameId, apiUrl, token, progress }: Props) {
```

Just before the `return (`, compute bar state:

```tsx
  const showBar = status === "processing" && typeof progress === "number" && progress > 0;
  const pct = Math.min(100, Math.round((progress ?? 0) * 100));
```

Change the spinner block so it hides the spinner when the bar shows:

```tsx
      <div className="flex justify-center mb-4">
        {status === "failed" ? (
          <div className="w-10 h-10 rounded-full bg-red-500/20 border-2 border-red-400" />
        ) : showBar ? null : (
          <div className="w-10 h-10 rounded-full border-4 border-surface-2 border-t-accent animate-spin" />
        )}
      </div>
```

After the `<h2>…</h2>` heading line, add the bar:

```tsx
      {showBar && (
        <div className="mt-4">
          <div className="flex justify-end text-xs text-muted mb-1">
            <span>{pct}%</span>
          </div>
          <div className="w-full bg-surface-2 rounded-full h-2">
            <div
              data-testid="progress-fill"
              className="bg-accent h-2 rounded-full transition-all"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      )}
```

Change the trailing "being processed" helper text so it only shows without the bar:

```tsx
      {status !== "failed" && !showBar && (
        <p className="text-sm text-muted">The video is being processed. This usually takes a few minutes.</p>
      )}
```

- [ ] **Step 5: Pass progress from the page**

In `Frontend/src/app/(app)/games/[id]/page.tsx`, add the `progress` prop to the
`<ProcessingCard …/>` element:

```tsx
      <ProcessingCard
        status={game.status as "uploading" | "processing" | "failed"}
        errorMessage={game.error_message}
        gameId={game.id}
        apiUrl={API_URL}
        token={token}
        progress={game.progress}
      />
```

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd Frontend && npm test -- ProcessingCard`
Expected: PASS (existing 3 tests + 2 new).

- [ ] **Step 7: Run the full frontend + backend suites**

Run: `cd Frontend && npm test` then `cd .. && .venv/bin/pytest Tests/ -q`
Expected: all pass.

- [ ] **Step 8: Commit**

```bash
git add Frontend/src/lib/types.ts Frontend/src/components/games/ProcessingCard.tsx "Frontend/src/app/(app)/games/[id]/page.tsx" Frontend/src/__tests__/ProcessingCard.test.tsx
git commit -m "feat: determinate processing progress bar in ProcessingCard"
```

---

### Task 6: Apply the migration (manual, local DB)

Not CI — mutates the local `basketball.db`.

- [ ] **Step 1: Apply**

Run: `.venv/bin/alembic upgrade head`
Expected: applies `b2f1a9c3d7e0`, adding `games.progress`. (New processing runs then populate it; existing rows read `NULL` → frontend falls back to the spinner for those.)

---

## Notes for the implementer

- `progress` is a `0.0–1.0` fraction end to end; only the display multiplies by 100.
- Keep `run_pipeline`'s `progress_callback` optional — the Task 2 back-compat test and the existing `test_run_pipeline_produces_output` call it with no callback.
- Frontend tests mock `react-player` and `ClipBar` (heavy/third-party) and reset `usePlayerStore` state in `beforeEach`.
- Do not touch `game_status_ws` — progress travels on the existing 5s game poll.
