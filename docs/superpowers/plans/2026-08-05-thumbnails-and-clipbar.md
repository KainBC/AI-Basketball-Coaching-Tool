# Video Thumbnails + Clip Bar Duration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** (A) Generate a source-frame thumbnail per game during processing and show it on the dashboard card; (B) make the clip scrubber span the real video duration.

**Architecture:** Worker extracts a JPEG frame → R2 → `Game.thumbnail_key`; the API serves a presigned `thumbnail_url`; `GameCard` renders it. `DualPlayer` captures the real duration via `onDuration` and passes it to `ClipBar`.

**Tech Stack:** FastAPI + SQLAlchemy + Alembic, OpenCV, pytest; Next.js + react-player, Vitest + RTL.

## Global Constraints

- Thumbnail generation is **best-effort** — a failure never fails `process_game`.
- `thumbnail_url` is a transient (non-column) attribute set on the ORM object in the router before serialization; games without a `thumbnail_key` get `null`.
- Alembic head is `b2f1a9c3d7e0`; the new migration's `down_revision` is `"b2f1a9c3d7e0"`.
- Backend tests: `.venv/bin/pytest`. Frontend: `cd Frontend && npx vitest run`; keep `tsc --noEmit` clean.
- Branch: `feat/thumbnails-clipbar`.

---

### Task 1: Backend — `thumbnail_key` column, `thumbnail_url` schema, presign-get helper

**Files:**
- Modify: `Backend/api/models.py`, `Backend/api/schemas.py`, `Backend/api/r2.py`
- Create: `alembic/versions/c3d4e5f6a7b8_add_game_thumbnail.py`
- Test: `Tests/api/test_game_thumbnail.py`; append to `Tests/api/test_r2.py`

**Interfaces:**
- Produces: `Game.thumbnail_key` (Float→String, nullable); `GameOut.thumbnail_url: Optional[str]`; `generate_presigned_get_url(key, expires=3600) -> str`.

- [ ] **Step 1: Write the failing tests**

Create `Tests/api/test_game_thumbnail.py`:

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

engine = create_engine("sqlite:///./test_thumb.db", connect_args={"check_same_thread": False})
Session = sessionmaker(bind=engine)


def test_game_persists_thumbnail_key():
    Base.metadata.drop_all(bind=engine); Base.metadata.create_all(bind=engine)
    db = Session()
    t = Team(name="T", slug="t-thumb"); db.add(t); db.flush()
    g = Game(team_id=t.id, title="G", status=GameStatus.ready, thumbnail_key="thumbnails/g.jpg")
    db.add(g); db.commit(); db.refresh(g)
    assert g.thumbnail_key == "thumbnails/g.jpg"
    out = GameOut.model_validate(g)
    assert out.thumbnail_url is None  # transient attr not set → default
    db.close()
```

Append to `Tests/api/test_r2.py`:

```python
def test_generate_presigned_get_url_calls_get_object():
    from unittest.mock import patch, MagicMock
    mock_s3 = MagicMock()
    mock_s3.generate_presigned_url.return_value = "https://signed"
    with patch("Backend.api.r2._client", return_value=mock_s3):
        from Backend.api.r2 import generate_presigned_get_url
        url = generate_presigned_get_url("thumbnails/g.jpg")
    assert url == "https://signed"
    args, kwargs = mock_s3.generate_presigned_url.call_args
    assert args[0] == "get_object"
    assert kwargs["Params"]["Key"] == "thumbnails/g.jpg"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest Tests/api/test_game_thumbnail.py Tests/api/test_r2.py -v`
Expected: FAIL — `thumbnail_key`/`thumbnail_url`/`generate_presigned_get_url` don't exist.

- [ ] **Step 3: Add the column, schema field, helper, migration**

`Backend/api/models.py` — in `class Game`, after the `thumbnail`-less keys (e.g. after `output_video_key`):
```python
    thumbnail_key = Column(String, nullable=True)
```

`Backend/api/schemas.py` — in `GameOut`, add:
```python
    thumbnail_url: Optional[str] = None
```

`Backend/api/r2.py` — append:
```python
def generate_presigned_get_url(key: str, expires: int = 3600) -> str:
    """Return a presigned GET URL for an R2 object."""
    return _client().generate_presigned_url(
        "get_object",
        Params={"Bucket": os.environ["R2_BUCKET_NAME"], "Key": key},
        ExpiresIn=expires,
    )
```

Create `alembic/versions/c3d4e5f6a7b8_add_game_thumbnail.py`:
```python
"""add game thumbnail_key

Revision ID: c3d4e5f6a7b8
Revises: b2f1a9c3d7e0
Create Date: 2026-08-05 00:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = 'c3d4e5f6a7b8'
down_revision: Union[str, Sequence[str], None] = 'b2f1a9c3d7e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('games', sa.Column('thumbnail_key', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('games', 'thumbnail_key')
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest Tests/api/test_game_thumbnail.py Tests/api/test_r2.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add Backend/api/models.py Backend/api/schemas.py Backend/api/r2.py alembic/versions/c3d4e5f6a7b8_add_game_thumbnail.py Tests/api/test_game_thumbnail.py Tests/api/test_r2.py
git commit -m "feat: Game.thumbnail_key + thumbnail_url schema + presigned GET helper"
```

---

### Task 2: Backend — serve `thumbnail_url` from list/get

**Files:**
- Modify: `Backend/api/routers/games.py`
- Test: `Tests/api/test_thumbnail_url.py`

**Interfaces:**
- Consumes: `generate_presigned_get_url` (Task 1), `Game.thumbnail_key`.
- Produces: `list_games`/`get_game` responses carry `thumbnail_url` (presigned or null).

- [ ] **Step 1: Write the failing test**

Create `Tests/api/test_thumbnail_url.py`:

```python
from unittest.mock import patch
from Backend.api.models import Game, GameStatus


def _game(db, team_id, **kw):
    g = Game(team_id=team_id, title="G", status=GameStatus.ready, **kw)
    db.add(g); db.commit(); db.refresh(g)
    return g


def test_list_and_get_include_presigned_thumbnail_url(client, team_with_admin, db):
    g1 = _game(db, team_with_admin.id, thumbnail_key="thumbnails/g1.jpg")
    g2 = _game(db, team_with_admin.id)  # no thumbnail

    with patch("Backend.api.routers.games.generate_presigned_get_url", return_value="https://signed/thumb") as mock:
        list_resp = client.get("/games")
        get_resp = client.get(f"/games/{g1.id}")

    by_id = {g["id"]: g for g in list_resp.json()}
    assert by_id[g1.id]["thumbnail_url"] == "https://signed/thumb"
    assert by_id[g2.id]["thumbnail_url"] is None
    assert get_resp.json()["thumbnail_url"] == "https://signed/thumb"
    mock.assert_any_call("thumbnails/g1.jpg")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/api/test_thumbnail_url.py -v`
Expected: FAIL — `thumbnail_url` is null (router not wiring it).

- [ ] **Step 3: Wire the router**

In `Backend/api/routers/games.py`:

Add to the r2 import:
```python
from Backend.api.r2 import generate_presigned_upload_url, generate_presigned_get_url
```

Add a helper near the top (after the router definition):
```python
def _with_thumbnail_url(game: Game) -> Game:
    game.thumbnail_url = (
        generate_presigned_get_url(game.thumbnail_key) if game.thumbnail_key else None
    )
    return game
```

In `list_games`, replace the `return (...).all()` with:
```python
    games = (
        db.query(Game)
        .filter(Game.team_id == member.team_id)
        .order_by(Game.created_at.desc())
        .all()
    )
    return [_with_thumbnail_url(g) for g in games]
```

In `get_game`, replace `return game` with:
```python
    return _with_thumbnail_url(game)
```

- [ ] **Step 4: Run test + api suite**

Run: `.venv/bin/pytest Tests/api/test_thumbnail_url.py -v && .venv/bin/pytest Tests/api/ -q`
Expected: PASS; no regressions.

- [ ] **Step 5: Commit**

```bash
git add Backend/api/routers/games.py Tests/api/test_thumbnail_url.py
git commit -m "feat: serve presigned thumbnail_url from list/get games"
```

---

### Task 3: Worker — extract + upload thumbnail during processing

**Files:**
- Modify: `Backend/worker/pipeline.py`, `Backend/worker/tasks.py`
- Test: append to `Tests/worker/test_pipeline.py`, `Tests/worker/test_tasks.py`

**Interfaces:**
- Consumes: `synthetic_video`, `mock_detection` fixtures; `upload_to_r2`; `Game.thumbnail_key`.
- Produces: `extract_frame(video_path, out_path, at_seconds=1.0) -> bool`; `process_game` sets `thumbnail_key`.

- [ ] **Step 1: Write the failing tests**

Append to `Tests/worker/test_pipeline.py`:

```python
def test_extract_frame_writes_readable_jpeg(synthetic_video, tmp_path):
    import cv2
    from Backend.worker.pipeline import extract_frame
    out = tmp_path / "thumb.jpg"
    assert extract_frame(synthetic_video, str(out)) is True
    assert out.exists() and out.stat().st_size > 0
    cap = cv2.VideoCapture(str(out)); ok, _ = cap.read(); cap.release()
    assert ok
```

Append to `Tests/worker/test_tasks.py`:

```python
def test_process_game_sets_thumbnail_key(game, synthetic_video, mock_detection):
    import shutil
    keys: list[str] = []

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    def fake_upload(src, key):
        keys.append(key)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2", side_effect=fake_upload),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.thumbnail_key == f"thumbnails/{game.id}.jpg"
    assert f"thumbnails/{game.id}.jpg" in keys


def test_process_game_ready_even_if_thumbnail_fails(game, synthetic_video, mock_detection):
    import shutil

    def fake_download(key, dest):
        shutil.copy(synthetic_video, dest)

    with (
        patch("Backend.worker.tasks.download_from_r2", side_effect=fake_download),
        patch("Backend.worker.tasks.upload_to_r2"),
        patch("Backend.worker.tasks.SessionLocal", return_value=TestSession()),
        patch("Backend.worker.tasks.extract_frame", return_value=False),
    ):
        from Backend.worker.tasks import process_game
        process_game(game.id)

    db = TestSession()
    updated = db.query(Game).filter(Game.id == game.id).first()
    db.close()
    assert updated.status == GameStatus.ready
    assert updated.thumbnail_key is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/pytest Tests/worker/test_pipeline.py::test_extract_frame_writes_readable_jpeg Tests/worker/test_tasks.py::test_process_game_sets_thumbnail_key -v`
Expected: FAIL — `extract_frame` missing / `thumbnail_key` not set.

- [ ] **Step 3: Add `extract_frame` to pipeline.py**

Append to `Backend/worker/pipeline.py`:

```python
def extract_frame(video_path: str, out_path: str, at_seconds: float = 1.0) -> bool:
    """Write a single JPEG frame (~at_seconds in) from video_path. Returns success."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return False
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(fps * at_seconds))
    ok, frame = cap.read()
    if not ok:
        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ok, frame = cap.read()
    cap.release()
    if not ok:
        return False
    return bool(cv2.imwrite(out_path, frame))
```

- [ ] **Step 4: Wire thumbnail into process_game**

In `Backend/worker/tasks.py`:

Add `extract_frame` to the pipeline import:
```python
from Backend.worker.pipeline import run_pipeline, extract_frame
```

Add `thumbnail_path` to the temp vars at the top of `process_game`:
```python
    input_path: str | None = None
    output_path: str | None = None
    thumbnail_path: str | None = None
```

After the `download_from_r2(game.source_video_key, input_path)` line, add best-effort
thumbnail extraction:
```python
        # Best-effort thumbnail from a source frame (never fails the job)
        thumbnail_key: str | None = None
        try:
            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tf:
                thumbnail_path = tf.name
            if extract_frame(input_path, thumbnail_path):
                thumbnail_key = f"thumbnails/{game_id}.jpg"
                upload_to_r2(thumbnail_path, thumbnail_key)
        except Exception:
            thumbnail_key = None
```

In the "Mark ready" block, set the key when present:
```python
        game.output_video_key = output_key
        if thumbnail_key:
            game.thumbnail_key = thumbnail_key
        game.progress = 1.0
        game.status = GameStatus.ready
        db.commit()
```

In the `finally` cleanup loop, include the thumbnail temp file:
```python
        for path in filter(None, [input_path, output_path, thumbnail_path]):
```

- [ ] **Step 5: Run worker tests**

Run: `.venv/bin/pytest Tests/worker/ -q`
Expected: PASS (all, including the two new tests and the unchanged existing E2E).

- [ ] **Step 6: Commit**

```bash
git add Backend/worker/pipeline.py Backend/worker/tasks.py Tests/worker/test_pipeline.py Tests/worker/test_tasks.py
git commit -m "feat: extract + upload a source-frame thumbnail during processing"
```

---

### Task 4: Frontend — render thumbnail on GameCard

**Files:**
- Modify: `Frontend/src/lib/types.ts`, `Frontend/src/components/games/GameCard.tsx`, `Frontend/src/__tests__/GameCard.test.tsx`

**Interfaces:**
- Consumes: `GameOut.thumbnail_url` (Task 1) as `Game.thumbnail_url`.

- [ ] **Step 1: Write the failing test**

Append inside the existing `describe("GameCard", ...)` block in
`Frontend/src/__tests__/GameCard.test.tsx`:

```tsx
  it("renders the thumbnail image when present", () => {
    render(<GameCard game={{ ...baseGame, thumbnail_url: "https://signed/thumb.jpg" }} />);
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "https://signed/thumb.jpg");
  });

  it("renders no image when there is no thumbnail", () => {
    render(<GameCard game={{ ...baseGame, thumbnail_url: null }} />);
    expect(screen.queryByRole("img")).toBeNull();
  });
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/GameCard.test.tsx`
Expected: FAIL — GameCard renders no `<img>`; and/or tsc/type error (`thumbnail_url` missing on `baseGame`).

- [ ] **Step 3: Add `thumbnail_url` to the Game type + baseGame**

In `Frontend/src/lib/types.ts`, in `interface Game`, add after `output_video_key`:
```ts
  thumbnail_url: string | null;
```

In `Frontend/src/__tests__/GameCard.test.tsx`, add `thumbnail_url: null,` to the
`baseGame` object literal (after `output_video_key`).

- [ ] **Step 4: Render the thumbnail in GameCard**

In `Frontend/src/components/games/GameCard.tsx`, replace:
```tsx
      <div className="aspect-video bg-surface-2 rounded-lg mb-3" />
```
with:
```tsx
      {game.thumbnail_url ? (
        <img src={game.thumbnail_url} alt="" className="aspect-video w-full object-cover rounded-lg mb-3" />
      ) : (
        <div className="aspect-video bg-surface-2 rounded-lg mb-3" />
      )}
```

- [ ] **Step 5: Run test + tsc**

Run: `cd Frontend && npx vitest run src/__tests__/GameCard.test.tsx && npx tsc --noEmit`
Expected: PASS; tsc clean.

- [ ] **Step 6: Commit**

```bash
git add Frontend/src/lib/types.ts Frontend/src/components/games/GameCard.tsx Frontend/src/__tests__/GameCard.test.tsx
git commit -m "feat: render video thumbnail on GameCard"
```

---

### Task 5: Frontend — clip bar spans real duration

**Files:**
- Modify: `Frontend/src/components/games/DualPlayer.tsx`, `Frontend/src/components/games/ClipBar.tsx`
- Test: `Frontend/src/__tests__/ClipBar.test.tsx`

**Interfaces:**
- Produces: `ClipBar` accepts `duration?: number`; `DualPlayer` captures + passes it.

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/ClipBar.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi } from "vitest";
import { createRef } from "react";

vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ getToken: async () => "tok" }) }));

import ClipBar from "@/components/games/ClipBar";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const common = { currentTime: 0, onSeek: () => {}, gameId: "g1", sourceRef: createRef(), courtRef: createRef() };

describe("ClipBar duration", () => {
  it("uses the real duration for the slider max", () => {
    wrap(<ClipBar {...common} duration={30} />);
    expect(screen.getByRole("slider")).toHaveAttribute("max", "30");
  });

  it("falls back to 600 when duration is 0/unset", () => {
    wrap(<ClipBar {...common} duration={0} />);
    expect(screen.getByRole("slider")).toHaveAttribute("max", "600");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/ClipBar.test.tsx`
Expected: FAIL — slider `max` is always 600 (no `duration` prop).

- [ ] **Step 3: Add `duration` to ClipBar**

In `Frontend/src/components/games/ClipBar.tsx`:

Add `duration?: number;` to the `Props` interface (after `courtRef`).

Change the signature to destructure it:
```tsx
export default function ClipBar({ currentTime, onSeek, gameId, duration }: Props) {
```

Just after the `const isClipping = clipStart !== null;` line (or before the
`return`), add:
```tsx
  const effective = duration && duration > 0 ? duration : 600;
```

Replace the three `DURATION` usages with `effective`:
- `left: \`${(clipStart / effective) * 100}%\``
- `width: \`${((currentTime - clipStart) / effective) * 100}%\``
- `max={effective}`

Remove the now-unused `const DURATION = 600;` line.

- [ ] **Step 4: Wire DualPlayer to capture + pass duration**

In `Frontend/src/components/games/DualPlayer.tsx`:

Add `useState` to the react import if not present, and a duration state near the
other hooks:
```tsx
  const [duration, setDuration] = useState(0);
```
(Ensure `useState` is imported from `react`.)

Add `onDuration={setDuration}` to the **source** `ReactPlayer` (the one with
`ref={sourceRef}` / `onProgress={onSourceProgress}`).

Pass `duration` to `ClipBar`:
```tsx
          <ClipBar currentTime={currentTime} onSeek={handleSeek} gameId={gameId} sourceRef={sourceRef} courtRef={courtRef} duration={duration} />
```

- [ ] **Step 5: Run test + tsc + full suite**

Run: `cd Frontend && npx vitest run src/__tests__/ClipBar.test.tsx && npx tsc --noEmit && npx vitest run`
Expected: PASS; tsc clean; full suite green.

- [ ] **Step 6: Commit**

```bash
git add Frontend/src/components/games/DualPlayer.tsx Frontend/src/components/games/ClipBar.tsx Frontend/src/__tests__/ClipBar.test.tsx
git commit -m "feat: clip bar scales to the real video duration"
```

---

### Task 6: Apply the migration (manual, local DB)

Not CI — mutates local `basketball.db`.

- [ ] **Step 1: Apply**

Run: `.venv/bin/alembic upgrade head`
Expected: applies `c3d4e5f6a7b8`, adding `games.thumbnail_key`. (New processing runs populate it; existing rows read `NULL` → the card shows the placeholder.)

---

## Notes for the implementer

- Thumbnail extraction is best-effort — the `try/except` around it and the
  conditional `thumbnail_key` set must never let a thumbnail problem fail the job.
- `thumbnail_url` is set as a transient attribute on the ORM object in the router;
  it is not a DB column. `GameOut` reads it via `from_attributes`.
- `ClipBar` reads live `duration` from react-player's `onDuration`; the model's
  `duration_seconds` is intentionally not used (it is never populated).
- Keep `600` only as the pre-load fallback in `ClipBar`.
