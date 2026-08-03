# Delete Videos (Games) — Design

**Date:** 2026-08-03
**Branch:** `local-keypoint-detection-integration`
**Status:** Approved design, pending implementation plan

## Goal

Let admins delete a video (a `Game`): remove the DB record (cascading its clips
and comments) and the underlying R2 objects (source + processed output), from a
Delete control on the game detail page.

## Key decisions (from brainstorming)

1. **Admins only** — reuse the existing `require_admin` dependency. Games are
   shared team footage with no per-user owner.
2. **Delete R2 files too** (source + output), **best-effort** — a storage-delete
   error must not block the DB delete.
3. **UI: game detail page** — a Delete button with an inline styled confirm,
   then redirect to the dashboard. Gated so only admins see it.

## Backend

**`Backend/api/r2.py`** — add:
- `delete_from_r2(key: str) -> None` — `_client().delete_object(Bucket=..., Key=key)`.

**`Backend/api/routers/games.py`** — add `DELETE /games/{game_id}`:
- `admin: TeamMember = Depends(require_admin)`, `db: Session = Depends(get_db)`.
- Fetch the game; if `None` or `game.team_id != admin.team_id` → **403**
  `{"error": "Game not found", "code": "GAME_NOT_FOUND"}` (matches `get_game`).
- **Best-effort R2 cleanup**: for `key in (game.source_video_key,
  game.output_video_key)` if `key`: `try: delete_from_r2(key) except Exception: pass`
  (never fails the request).
- `db.delete(game); db.commit()` — the `Game.clips` / `Game.comments`
  relationships use `cascade="all, delete-orphan"`, so they are removed too.
- Return `Response(status_code=204)`.

Permission surface (all from existing deps): non-admin members → 403
`ADMIN_REQUIRED` (`require_admin`); non-members → 403 `NOT_A_MEMBER`
(`get_current_team_member`); other-team game → 403 `GAME_NOT_FOUND`.

No new columns, no migration.

## Frontend

**`src/lib/api.ts`**
- Fix `apiFetch`: before `return res.json()`, add
  `if (res.status === 204 || res.headers.get("content-length") === "0") return undefined as T;`
  so no-body responses don't throw. (Also fixes the latent `deleteClip` /
  `deleteComment` cases.)
- Add `deleteGame(token, gameId)` → `apiFetch<void>("/games/${gameId}", { method: "DELETE" }, token)`.

**`src/app/(app)/games/[id]/page.tsx`** — add an admin-gated Delete control:
- Determine admin: `const { userId } = useAuth();` + a `listMembers` query;
  `isAdmin = members?.find(m => m.user_id === userId)?.role === "admin"`.
- A `useMutation` calling `deleteGame`; `onSuccess`: `queryClient.invalidateQueries({ queryKey: ["games"] })`
  then `router.push("/dashboard")`.
- Render (only when `isAdmin`) a small **Delete video** button. Clicking it flips
  an inline confirm state ("Delete this video? — Delete / Cancel", styled with
  the app's red/muted classes, not `window.confirm`). Confirm triggers the
  mutation; while pending show "Deleting…"; on error show the message.
- The control sits on the detail page for both the `ready` (viewing) and
  non-ready (processing/failed) states — pick a shared spot (e.g. next to the
  `PageHeader` / above the player) so a failed/stuck upload can also be removed.

**Placement note:** the page currently early-returns different UIs for
`ready` vs not-ready. To show Delete in both, lift the admin/delete control to
render before those branches (e.g. a small header row with the title + Delete),
or duplicate the button in both branches — the plan will choose the cleaner one
after reading the current JSX.

## Testing

**Backend** (`Tests/api/`)
- Admin delete → 204; game removed; its clips and comments removed (cascade);
  `delete_from_r2` called for both `source_video_key` and `output_video_key`.
- Coach and player members → 403; non-member → 403; game belonging to another
  team → 403 (and not deleted).
- Best-effort: `delete_from_r2` raising → still 204 and game deleted.
- `delete_from_r2` calls `delete_object` with the bucket + key (mock boto3
  client, mirroring `Tests/worker/test_r2_transfer.py`).

**Frontend** (`src/__tests__/`, Vitest + RTL)
- `deleteGame` issues a `DELETE` to `/games/{id}` (mock `apiFetch`/fetch).
- `apiFetch` returns `undefined` (does not throw) for a 204 response.
- Detail page: with an admin member, the Delete button shows; clicking →
  confirm → calls `deleteGame` and pushes `/dashboard` (mock api + `next/navigation`);
  with a non-admin, the button is absent.

## Out of scope
- Bulk delete / delete from the dashboard card (detail page only).
- Soft delete / trash / undo (this is a hard delete).
- Deleting individual clips (already exists).
- Cancelling an in-progress worker job on delete (best-effort R2 + DB delete;
  a running job for a deleted game will fail its final DB write harmlessly).

## Risks
- **In-flight processing**: deleting a game while the worker is mid-run — the
  worker's final `db.commit()` updates a now-deleted row (no-op/harmless) or the
  download/pipeline continues briefly. Acceptable; not worth locking for now.
- **R2 permissions**: the token must allow `s3:DeleteObject`. If not, the
  best-effort catch swallows it and the DB row is still deleted (files orphaned)
  — same failure mode as today, surfaced in worker/API logs.
