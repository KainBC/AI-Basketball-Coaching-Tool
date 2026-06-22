# Frontend Design — AI Basketball Drawer

**Date:** 2026-06-22
**Status:** Approved

## Overview

A multi-team SaaS coaching platform. Coaches upload Hudl game footage, the Python pipeline processes it into a top-down court animation, and coaches watch the synchronized dual-player output, create clips, and share comments with players and staff.

The core user workflow:
1. Upload raw Hudl footage directly to cloud storage
2. Wait for processing (async, background worker)
3. Watch synchronized dual-player (camera + top-down side-by-side)
4. Create frame-accurate clips and anchor comments to moments in the video
5. Share with players and assistant coaches on the same team

---

## 1. System Architecture

```
Browser (Next.js / Vercel)
  │  Auth tokens via Clerk
  │  REST + WebSocket
  ▼
FastAPI service (Railway)
  │  Enqueues jobs
  │  Reads/writes app data
  ├──► PostgreSQL (Railway)        — teams, games, clips, comments
  ├──► Redis (Railway)             — Celery job queue + cache
  └──► Celery worker (Railway)     — runs the Python pipeline
              │  downloads / uploads video
              ▼
        Cloudflare R2              — raw uploads + processed MP4s

Third-party: Clerk (auth + teams + invites + roles)
```

**Upload flow:** The client requests a presigned R2 URL from the API, uploads the file directly to R2 (bypassing the API server), then calls `POST /games` to create the game record and enqueue the Celery job. This avoids routing large video files through the application server.

**Processing flow:** The Celery worker downloads the source video from R2, runs the existing Python pipeline (`detection → tracking → team_classifier → homography → rendering`), uploads the output MP4 back to R2, and updates the game status to `ready`. The pipeline is invoked as a function call, not a subprocess.

**Realtime:** A WebSocket connection on `/games/{id}/status` pushes `job_progress` and `job_failed` events to the browser while processing.

---

## 2. Data Model

```sql
Team
  id, name, slug, created_at
  -- future: organization_id → Organization

TeamMember
  team_id, user_id (Clerk), role: admin | coach | player
  invited_at, accepted_at

Game
  id, team_id, title, recorded_at
  status: uploading | processing | ready | failed
  source_video_key   -- R2 object key
  output_video_key   -- R2 object key
  duration_seconds, error_message, created_at

Clip
  id, game_id, created_by (Clerk user_id)
  title, start_time, end_time  -- floats, seconds
  created_at

Comment
  id, game_id, clip_id (nullable)
  author_id (Clerk user_id), body
  timestamp_ref (nullable float) -- seeks both players to this time on click
  created_at

Reaction
  id, comment_id, user_id, emoji
```

**Key decisions:**
- Clerk owns all user identity — no passwords or emails stored in our DB. `user_id` is always a Clerk user ID string.
- `clip_id` is nullable on Comment: a game-level comment has no clip; a clip comment does.
- `timestamp_ref` is optional on any comment — anchors it to a video moment.
- Clip `start_time`/`end_time` are floats for sub-second/frame-accurate precision.
- Adding an Organization layer later requires one new table and a FK on Team — no other model changes.

---

## 3. Pages & Navigation

**Public:**
```
/                    — landing / marketing, sign up / log in
```

**Authenticated:**
```
/onboarding          — post-signup: create or join a team

/dashboard           — team home: game list, quick stats

/games/upload        — upload flow: file picker → title → submit
/games/[id]          — game detail: ProcessingCard (while pending) or DualPlayer (when ready)
/games/[id]/clips    — grid of all clips for this game
/games/[id]/clips/[clipId]  — single clip player + comment thread

/team/settings       — tabbed: General (name, slug) | Members (list, roles, invites)

/account             — personal settings (Clerk modal)
```

**Layout:** Persistent left sidebar on all authenticated pages — team logo, nav links (Dashboard, Games, Team), user avatar at bottom. Collapses to icon-only on narrow screens.

**Screen priority:** `/games/[id]` is the core screen and receives the most UX investment. Everything else supports it.

**Responsive strategy:** Player view is desktop-first (film review is a desktop workflow). All other pages are fully responsive.

---

## 4. Key Components & Player UI

### `/games/[id]` layout

```
┌─────────────────────────────────────────────────────┐
│  [Camera Feed]          │  [Top-Down Court]          │
│  (original Hudl)        │  (processed animation)     │
│                         │                            │
│  ◀ ▐▐  ▶   0:34 ──────────────────── 12:47   ○ ○  │
│  [Clip]  [Comment here]                              │
└─────────────────────────────────────────────────────┘
│  CLIPS & COMMENTS                           [+ New] │
│  ┌──────────┐  0:12–0:34  Pick and roll             │
│  │ thumbnail│  Coach K · 2h ago  "Watch the help"   │
│  └──────────┘                                        │
└─────────────────────────────────────────────────────┘
```

### Component inventory

**`DualPlayer`**
Two `<video>` elements sharing a single time state via a custom sync hook. Scrubbing either one moves both. Built on `react-player` with Cloudflare Stream for adaptive bitrate delivery. Exposes `currentTime` and `seek(t)` to sibling components via Zustand.

**`ClipBar`**
Range selector overlaid on the seek bar. Click-drag defines start/end times, then user names and saves. Persisted as `(start_time, end_time)` floats via `POST /games/{id}/clips`.

**`CommentThread`**
Right panel (desktop) / bottom sheet (mobile). Comments with a `timestamp_ref` are clickable — clicking seeks both players to that time. Supports emoji reactions. Threaded per game or per clip.

**`ProcessingCard`**
Shown while `status !== ready`. Subscribes to the WebSocket for `job_progress` events, renders a progress bar. On `job_failed`, shows the error message and a retry button that re-enqueues the job.

**`GameCard`**
Used on `/dashboard` — shows a thumbnail (Cloudflare Stream auto-generates one from the output video), title, date, status pill, and a quick-action menu (rename, delete).

### State management

- **Zustand** — player time state shared across `DualPlayer`, `ClipBar`, and `CommentThread`
- **React Query** — all server state (games, clips, comments, team members); handles caching, refetching, and optimistic updates

---

## 5. API Contract

All routes require a valid Clerk JWT. Middleware validates the token and attaches the `team_id` to the request context. Users can only access resources belonging to their team.

### Games

```
POST   /games/upload-url          → { url, key } presigned R2 upload URL
POST   /games                     → create Game record, enqueue Celery job
GET    /games                     → list games for caller's team
GET    /games/{id}                → game detail + current status
WS     /games/{id}/status         → live job_progress / job_failed events
```

### Clips

```
POST   /games/{id}/clips          → create clip { title, start_time, end_time }
GET    /games/{id}/clips          → list clips for game
DELETE /clips/{id}                → owner or team admin only
```

### Comments

```
POST   /games/{id}/comments       → { body, clip_id?, timestamp_ref? }
GET    /games/{id}/comments       → all comments for game (includes clip comments)
DELETE /comments/{id}             → author or team admin only
POST   /comments/{id}/reactions   → toggle emoji reaction
```

### Team

```
GET    /team                      → team detail
PATCH  /team                      → update name/slug (admin only)
POST   /team/invites              → send invite via Clerk
GET    /team/members              → list with roles
PATCH  /team/members/{userId}     → change role (admin only)
DELETE /team/members/{userId}     → remove member (admin only)
```

### Error format

All errors return `{"error": "human-readable message", "code": "MACHINE_CODE"}`. Stack traces are never exposed to the client.

---

## 6. Error Handling

| Failure point | Behavior |
|---|---|
| R2 upload fails (client) | Inline error on upload form; user retries without re-filling |
| Celery job exception | Worker writes `error_message`, sets status `failed`, pushes `job_failed` WS event. UI shows message + retry button |
| WebSocket disconnect | Client reconnects with exponential backoff; polls `GET /games/{id}` as fallback |
| API auth failure | 401 → Clerk redirects to sign-in |
| Clip/comment on wrong team resource | 403, never 404 (avoids leaking resource existence) |

---

## 7. Testing Strategy

**Backend (pytest)**
- FastAPI routes via `TestClient` with a fixture database (SQLite in tests, Postgres in prod)
- Celery worker entrypoint tested with the pipeline mocked — verifies job lifecycle (enqueue → progress events → status update)
- Existing pipeline tests (`test_tracking.py`, `test_team_classifier.py`, etc.) continue to run unchanged

**Frontend (Vitest + React Testing Library)**
- Unit tests for `DualPlayer` sync hook, `ClipBar` range logic, `CommentThread` timestamp seek
- Integration tests for the upload flow form

**E2E (Playwright)**
- Upload → processing → player loads
- Create and delete a clip
- Post a comment with a timestamp, click it, verify both players seek

**Not tested against real external services:** Roboflow API is mocked in all tests. R2 upload uses a local mock in CI.

---

## 8. Tech Stack Summary

| Layer | Choice |
|---|---|
| Frontend framework | Next.js (App Router) |
| Frontend hosting | Vercel |
| Auth | Clerk |
| Video player | react-player + Cloudflare Stream |
| Client state | Zustand (player time) + React Query (server data) |
| API | FastAPI |
| Job queue | Celery + Redis |
| Database | PostgreSQL |
| Object storage | Cloudflare R2 |
| Backend hosting | Railway |
| Frontend tests | Vitest + React Testing Library + Playwright |
| Backend tests | pytest |
