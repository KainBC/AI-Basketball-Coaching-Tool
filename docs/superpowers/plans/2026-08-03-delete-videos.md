# Delete Videos (Games) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let admins delete a video (`Game`) — DB record (cascading clips + comments) and its R2 objects (source + output) — from an admin-gated Delete control on the game detail page.

**Architecture:** New `delete_from_r2` helper + `DELETE /games/{id}` endpoint (admin-only, best-effort R2 cleanup, cascade delete, 204). Frontend: fix `apiFetch` to tolerate 204, add `deleteGame`, and an admin-gated `DeleteVideoButton` with inline confirm on the detail page.

**Tech Stack:** FastAPI + SQLAlchemy (backend), pytest; Next.js + react-query + Clerk (frontend), Vitest + RTL.

## Global Constraints

- **Admins only** — reuse `require_admin` from `Backend/api/deps.py`. Also verify the game is in the admin's team; otherwise 403 `{"error": "Game not found", "code": "GAME_NOT_FOUND"}` (matching `get_game`).
- **R2 deletion is best-effort** — wrap each `delete_from_r2` call in `try/except Exception: pass`; never fail the request on a storage error.
- DB cascade (`Game.clips` / `Game.comments` are `cascade="all, delete-orphan"`) handles clips + comments — do not delete them manually.
- The endpoint returns **204** (`Response(status_code=204)`), no body.
- Backend tests: `.venv/bin/pytest`. Frontend tests: `cd Frontend && npx vitest run`. Backend API tests use the fixtures in `Tests/api/conftest.py` (`client`, `team_with_admin`, `game`, `db`; auth is overridden to `TEST_USER_ID = "user_test_abc123"`, who is admin in `team_with_admin`).

---

### Task 1: Backend — `delete_from_r2` helper

**Files:**
- Modify: `Backend/api/r2.py`
- Test: `Tests/api/test_r2.py`

**Interfaces:**
- Produces: `delete_from_r2(key: str) -> None`.

- [ ] **Step 1: Write the failing test**

Create `Tests/api/test_r2.py`:

```python
import os
from unittest.mock import patch, MagicMock

os.environ.setdefault("R2_BUCKET_NAME", "test-bucket")
os.environ.setdefault("R2_ENDPOINT_URL", "https://placeholder.r2.dev")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "x")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "x")


def test_delete_from_r2_calls_delete_object():
    mock_s3 = MagicMock()
    with patch("Backend.api.r2._client", return_value=mock_s3):
        from Backend.api.r2 import delete_from_r2
        delete_from_r2("uploads/raw/abc.mov")
    mock_s3.delete_object.assert_called_once_with(
        Bucket=os.environ["R2_BUCKET_NAME"], Key="uploads/raw/abc.mov"
    )
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/api/test_r2.py -v`
Expected: FAIL — `ImportError: cannot import name 'delete_from_r2'`

- [ ] **Step 3: Add the helper**

Append to `Backend/api/r2.py`:

```python
def delete_from_r2(key: str) -> None:
    """Delete an object from R2. Raises on failure (callers may treat as best-effort)."""
    _client().delete_object(Bucket=os.environ["R2_BUCKET_NAME"], Key=key)
```

- [ ] **Step 4: Run test to verify it passes**

Run: `.venv/bin/pytest Tests/api/test_r2.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add Backend/api/r2.py Tests/api/test_r2.py
git commit -m "feat: add delete_from_r2 helper"
```

---

### Task 2: Backend — `DELETE /games/{id}` endpoint

**Files:**
- Modify: `Backend/api/routers/games.py`
- Test: `Tests/api/test_delete_game.py`

**Interfaces:**
- Consumes: `require_admin` (deps), `delete_from_r2` (Task 1).
- Produces: `DELETE /games/{game_id}` → 204 (admin) / 403.

- [ ] **Step 1: Write the failing test**

Create `Tests/api/test_delete_game.py`:

```python
from datetime import datetime, timezone
from unittest.mock import patch

from Backend.api.models import Game, GameStatus, Clip, Comment, Team, TeamMember, TeamRole

TEST_USER_ID = "user_test_abc123"


def _make_game(db, team_id, **kw):
    g = Game(team_id=team_id, title="G", status=GameStatus.ready, **kw)
    db.add(g); db.commit(); db.refresh(g)
    return g


def _team_where_user_is(db, role: TeamRole) -> Team:
    t = Team(name=f"T-{role.value}", slug=f"t-{role.value}")
    db.add(t); db.flush()
    db.add(TeamMember(team_id=t.id, user_id=TEST_USER_ID, role=role,
                      accepted_at=datetime.now(timezone.utc)))
    db.commit(); db.refresh(t)
    return t


def test_admin_deletes_game_cascades_and_removes_r2(client, team_with_admin, db):
    g = _make_game(db, team_with_admin.id,
                   source_video_key="uploads/raw/g.mov",
                   output_video_key="outputs/g/animation.mp4")
    db.add(Clip(game_id=g.id, created_by="u", title="c", start_time=0, end_time=1))
    db.add(Comment(game_id=g.id, author_id="u", body="hi"))
    db.commit()
    gid = g.id

    with patch("Backend.api.routers.games.delete_from_r2") as mock_del:
        resp = client.delete(f"/games/{gid}")

    assert resp.status_code == 204
    mock_del.assert_any_call("uploads/raw/g.mov")
    mock_del.assert_any_call("outputs/g/animation.mp4")
    assert db.query(Game).filter(Game.id == gid).first() is None
    assert db.query(Clip).filter(Clip.game_id == gid).count() == 0
    assert db.query(Comment).filter(Comment.game_id == gid).count() == 0


def test_delete_is_best_effort_on_r2_error(client, team_with_admin, db):
    g = _make_game(db, team_with_admin.id, source_video_key="uploads/raw/g.mov")
    gid = g.id
    with patch("Backend.api.routers.games.delete_from_r2", side_effect=Exception("boom")):
        resp = client.delete(f"/games/{gid}")
    assert resp.status_code == 204
    assert db.query(Game).filter(Game.id == gid).first() is None


def test_coach_cannot_delete(client, db):
    t = _team_where_user_is(db, TeamRole.coach)
    g = _make_game(db, t.id)
    resp = client.delete(f"/games/{g.id}")
    assert resp.status_code == 403
    assert db.query(Game).filter(Game.id == g.id).first() is not None


def test_player_cannot_delete(client, db):
    t = _team_where_user_is(db, TeamRole.player)
    g = _make_game(db, t.id)
    resp = client.delete(f"/games/{g.id}")
    assert resp.status_code == 403


def test_non_member_cannot_delete(client, team_with_admin, db):
    from Backend.api.auth import get_current_user_id
    from Backend.api.main import app
    g = _make_game(db, team_with_admin.id)
    app.dependency_overrides[get_current_user_id] = lambda: "user_stranger"
    try:
        resp = client.delete(f"/games/{g.id}")
    finally:
        app.dependency_overrides[get_current_user_id] = lambda: TEST_USER_ID
    assert resp.status_code == 403
    assert db.query(Game).filter(Game.id == g.id).first() is not None


def test_admin_cannot_delete_other_teams_game(client, team_with_admin, db):
    other = Team(name="Other", slug="other-team"); db.add(other); db.flush(); db.commit()
    g = _make_game(db, other.id)
    resp = client.delete(f"/games/{g.id}")
    assert resp.status_code == 403
    assert db.query(Game).filter(Game.id == g.id).first() is not None
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/pytest Tests/api/test_delete_game.py -v`
Expected: FAIL — 405 Method Not Allowed / 404 (no DELETE route yet).

- [ ] **Step 3: Add the endpoint**

In `Backend/api/routers/games.py`:

Add `Response` to the fastapi import:

```python
from fastapi import APIRouter, Depends, HTTPException, Response, WebSocket, WebSocketDisconnect
```

Add `require_admin` to the deps import:

```python
from Backend.api.deps import get_current_team_member, require_admin
```

Add `delete_from_r2` to the r2 import:

```python
from Backend.api.r2 import generate_presigned_upload_url, delete_from_r2
```

Add the endpoint (e.g. after `get_game`):

```python
@router.delete("/{game_id}", status_code=204)
def delete_game(
    game_id: str,
    admin: TeamMember = Depends(require_admin),
    db: Session = Depends(get_db),
):
    game = db.query(Game).filter(Game.id == game_id).first()
    if game is None or game.team_id != admin.team_id:
        raise HTTPException(
            status_code=403,
            detail={"error": "Game not found", "code": "GAME_NOT_FOUND"},
        )
    # Best-effort R2 cleanup — never fail the delete on a storage error.
    for key in (game.source_video_key, game.output_video_key):
        if key:
            try:
                delete_from_r2(key)
            except Exception:
                pass
    db.delete(game)  # cascades clips + comments
    db.commit()
    return Response(status_code=204)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest Tests/api/test_delete_game.py -v`
Expected: PASS (6 tests)

- [ ] **Step 5: Run the api suite for no regressions**

Run: `.venv/bin/pytest Tests/api/ -q`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add Backend/api/routers/games.py Tests/api/test_delete_game.py
git commit -m "feat: DELETE /games/{id} (admin-only, cascade + best-effort R2)"
```

---

### Task 3: Frontend — `apiFetch` 204 fix + `deleteGame`

**Files:**
- Modify: `Frontend/src/lib/api.ts`
- Test: `Frontend/src/__tests__/deleteGame.test.ts`

**Interfaces:**
- Produces: `deleteGame(token, gameId) -> Promise<void>`; `apiFetch` tolerates 204.

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/deleteGame.test.ts`:

```ts
import { describe, it, expect, vi, beforeEach } from "vitest";

function res204() {
  return {
    ok: true,
    status: 204,
    headers: { get: () => "0" },
    json: async () => { throw new Error("no body"); },
  };
}

describe("deleteGame / apiFetch 204", () => {
  beforeEach(() => vi.unstubAllGlobals());

  it("does not throw on a 204 response", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => res204()));
    const { deleteGame } = await import("@/lib/api");
    await expect(deleteGame("tok", "g1")).resolves.toBeUndefined();
  });

  it("issues a DELETE to /games/{id}", async () => {
    const fetchMock = vi.fn(async () => res204());
    vi.stubGlobal("fetch", fetchMock);
    const { deleteGame } = await import("@/lib/api");
    await deleteGame("tok", "g1");
    const [url, opts] = fetchMock.mock.calls[0];
    expect(String(url)).toContain("/games/g1");
    expect(opts.method).toBe("DELETE");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/deleteGame.test.ts`
Expected: FAIL — `deleteGame` not exported / throws on 204.

- [ ] **Step 3: Fix apiFetch and add deleteGame**

In `Frontend/src/lib/api.ts`, change the tail of `apiFetch` from:

```ts
  if (!res.ok) {
    const err = await res.json().catch(() => ({})) as { error?: string };
    throw new Error(err.error ?? `HTTP ${res.status}`);
  }
  return res.json() as Promise<T>;
```

to:

```ts
  if (!res.ok) {
    const err = await res.json().catch(() => ({})) as { error?: string };
    throw new Error(err.error ?? `HTTP ${res.status}`);
  }
  if (res.status === 204 || res.headers.get("content-length") === "0") {
    return undefined as T;
  }
  return res.json() as Promise<T>;
```

Add near the other game exports:

```ts
export const deleteGame = (token: string, gameId: string) =>
  apiFetch<void>(`/games/${gameId}`, { method: "DELETE" }, token);
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/deleteGame.test.ts`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add Frontend/src/lib/api.ts Frontend/src/__tests__/deleteGame.test.ts
git commit -m "feat: deleteGame client + tolerate 204 responses in apiFetch"
```

---

### Task 4: Frontend — `DeleteVideoButton` + detail page wiring

**Files:**
- Create: `Frontend/src/components/games/DeleteVideoButton.tsx`
- Modify: `Frontend/src/app/(app)/games/[id]/page.tsx`
- Test: `Frontend/src/__tests__/DeleteVideoButton.test.tsx`

**Interfaces:**
- Consumes: `deleteGame`, `listMembers` (api); `useAuth` (Clerk); react-query.
- Produces: `DeleteVideoButton({ gameId })` — admin-gated inline-confirm delete.

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/DeleteVideoButton.test.tsx`:

```tsx
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ userId: "user_admin", getToken: async () => "tok" }),
}));
vi.mock("@/lib/api", () => ({
  listMembers: vi.fn(),
  deleteGame: vi.fn(async () => undefined),
}));

import { listMembers, deleteGame } from "@/lib/api";
import DeleteVideoButton from "@/components/games/DeleteVideoButton";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const admin = [{ id: "m1", team_id: "t", user_id: "user_admin", role: "admin" }];
const player = [{ id: "m1", team_id: "t", user_id: "user_admin", role: "player" }];

describe("DeleteVideoButton", () => {
  beforeEach(() => {
    push.mockClear();
    (deleteGame as unknown as ReturnType<typeof vi.fn>).mockClear();
  });

  it("lets an admin confirm-delete and redirects to the dashboard", async () => {
    (listMembers as unknown as ReturnType<typeof vi.fn>).mockResolvedValue(admin);
    wrap(<DeleteVideoButton gameId="g1" />);

    fireEvent.click(await screen.findByRole("button", { name: /delete video/i }));
    fireEvent.click(screen.getByRole("button", { name: /^delete$/i }));

    await waitFor(() => expect(deleteGame).toHaveBeenCalledWith("tok", "g1"));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/dashboard"));
  });

  it("renders nothing for a non-admin", async () => {
    (listMembers as unknown as ReturnType<typeof vi.fn>).mockResolvedValue(player);
    wrap(<DeleteVideoButton gameId="g1" />);
    // give the members query a tick to resolve
    await waitFor(() => expect(listMembers).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /delete video/i })).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/DeleteVideoButton.test.tsx`
Expected: FAIL — module `DeleteVideoButton` not found.

- [ ] **Step 3: Create the component**

Create `Frontend/src/components/games/DeleteVideoButton.tsx`:

```tsx
"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@clerk/nextjs";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listMembers, deleteGame } from "@/lib/api";

export default function DeleteVideoButton({ gameId }: { gameId: string }) {
  const { userId, getToken } = useAuth();
  const router = useRouter();
  const qc = useQueryClient();
  const [confirming, setConfirming] = useState(false);

  const { data: members } = useQuery({
    queryKey: ["members"],
    queryFn: async () => listMembers((await getToken()) ?? ""),
  });
  const isAdmin = !!members?.some((m) => m.user_id === userId && m.role === "admin");

  const del = useMutation({
    mutationFn: async () => deleteGame((await getToken()) ?? "", gameId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["games"] });
      router.push("/dashboard");
    },
  });

  if (!isAdmin) return null;

  if (!confirming) {
    return (
      <button
        onClick={() => setConfirming(true)}
        className="text-sm text-red-300 hover:text-red-200 transition-colors"
      >
        Delete video
      </button>
    );
  }

  return (
    <div className="flex items-center gap-2 text-sm">
      <span className="text-muted">Delete this video?</span>
      <button
        onClick={() => del.mutate()}
        disabled={del.isPending}
        className="px-2 py-1 rounded bg-red-500/80 text-white hover:bg-red-500 transition disabled:opacity-50"
      >
        {del.isPending ? "Deleting…" : "Delete"}
      </button>
      <button
        onClick={() => setConfirming(false)}
        className="px-2 py-1 rounded text-muted hover:text-text"
      >
        Cancel
      </button>
      {del.isError && <span className="text-red-300">{(del.error as Error).message}</span>}
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/DeleteVideoButton.test.tsx`
Expected: PASS (2 tests)

- [ ] **Step 5: Wire into the detail page**

In `Frontend/src/app/(app)/games/[id]/page.tsx`:

Add the import (with the other imports):

```tsx
import DeleteVideoButton from "@/components/games/DeleteVideoButton";
```

In the **not-ready** branch, wrap the `ProcessingCard` return with a delete row.
Replace:

```tsx
    return (
      <ProcessingCard
        status={game.status as "uploading" | "processing" | "failed"}
        errorMessage={game.error_message}
        gameId={game.id}
        apiUrl={API_URL}
        token={token}
        progress={game.progress}
      />
    );
```

with:

```tsx
    return (
      <div>
        <div className="flex justify-end mb-3">
          <DeleteVideoButton gameId={game.id} />
        </div>
        <ProcessingCard
          status={game.status as "uploading" | "processing" | "failed"}
          errorMessage={game.error_message}
          gameId={game.id}
          apiUrl={API_URL}
          token={token}
          progress={game.progress}
        />
      </div>
    );
```

In the **ready** branch, put the button next to the header. Replace:

```tsx
  return (
    <div>
      <PageHeader title={game.title} />
      <DualPlayer
        sourceUrl={urls.source_url ?? ""}
        outputUrl={urls.output_url}
        gameId={game.id}
      />
    </div>
  );
```

with:

```tsx
  return (
    <div>
      <div className="flex items-center justify-between">
        <PageHeader title={game.title} />
        <DeleteVideoButton gameId={game.id} />
      </div>
      <DualPlayer
        sourceUrl={urls.source_url ?? ""}
        outputUrl={urls.output_url}
        gameId={game.id}
      />
    </div>
  );
```

- [ ] **Step 6: Typecheck + full frontend suite**

Run: `cd Frontend && npx tsc --noEmit && npx vitest run`
Expected: tsc clean; all tests pass.

- [ ] **Step 7: Commit**

```bash
git add Frontend/src/components/games/DeleteVideoButton.tsx "Frontend/src/app/(app)/games/[id]/page.tsx" Frontend/src/__tests__/DeleteVideoButton.test.tsx
git commit -m "feat: admin-gated delete video button on game detail page"
```

---

## Notes for the implementer

- The endpoint is admin-only via `require_admin`; the team check (`game.team_id != admin.team_id`) returns the same 403 shape as `get_game`. Non-admin members hit 403 before any R2 call.
- R2 deletion must stay best-effort (`try/except`), so a missing `s3:DeleteObject` permission never blocks removing the DB row.
- The frontend `DeleteVideoButton` self-gates on admin (via `listMembers` + Clerk `userId`) and renders `null` otherwise; it appears in both the ready and processing/failed detail views.
- Do not touch the status WebSocket, the upload flow, or clip/comment deletion.
