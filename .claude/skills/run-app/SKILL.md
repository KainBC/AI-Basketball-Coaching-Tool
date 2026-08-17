---
name: run-app
description: Use when asked to run, start, launch, or screenshot the AI Basketball Drawer app locally ("run the localhost", "start the app", "is it working in the browser") — launches the FastAPI backend and the Next.js frontend together and drives them to a rendered page. Verified 2026-07-26.
---

# Run AI Basketball Drawer locally

The app is **two services** that must both run:

- **Backend** — FastAPI (`Backend/api/main.py`, app object `Backend.api.main:app`) on `http://localhost:8000`, served with the project virtualenv's uvicorn.
- **Frontend** — Next.js 14 (`Frontend/`) on `http://localhost:3000`. It calls the backend via `NEXT_PUBLIC_API_URL` (set to `http://localhost:8000` in `Frontend/.env.local`).

Start the backend first (the frontend fetches from it), then the frontend.

## 1. Backend (port 8000)

From the repo root, using the project venv (Python 3.11):

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
.venv/bin/uvicorn Backend.api.main:app --host 127.0.0.1 --port 8000
```

Launch it as a tracked background process (not with a trailing `&` — that
orphans it). Smoke-test until it answers:

```bash
for i in $(seq 1 20); do curl -sf http://127.0.0.1:8000/health && break; sleep 0.5; done
# expect: {"status":"ok"}
```

Notes:
- Uses the SQLite DB already in the repo (`basketball.db`); no migration/seed step needed to boot.
- A `target=None is deprecated` FutureWarning prints on startup — harmless.
- CORS is open (`allow_origins=["*"]`), so the frontend origin works out of the box.

## 2. Frontend (port 3000)

Node is available (`node -v` → v26.x) and deps are already installed
(`Frontend/node_modules` present, incl. `next`). Requires
`Frontend/.env.local` (Clerk keys + `NEXT_PUBLIC_API_URL`); it already exists.

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
node_modules/.bin/next dev
```

Launch as a tracked background process. It's ready when the log shows
`✓ Ready in …` / `Local: http://localhost:3000`. Smoke-test:

```bash
curl -s -o /dev/null -w "HTTP %{http_code}\n" http://localhost:3000/   # expect HTTP 200
```

## 3. Drive it — screenshot the rendered page

Playwright + chromium are already installed under `Frontend/node_modules`.
The driver script **must live inside `Frontend/`** so its bare `import` of
`playwright` resolves against `Frontend/node_modules` (a script in `$TMPDIR`
fails with `ERR_MODULE_NOT_FOUND`).

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
cat > .shot.mjs <<'JS'
import { chromium } from 'playwright';
const b = await chromium.launch();
const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
const resp = await p.goto('http://localhost:3000/', { waitUntil: 'networkidle', timeout: 30000 });
await p.waitForTimeout(1500);
console.log('status', resp && resp.status(), '| url', p.url(), '| title', JSON.stringify(await p.title()));
await p.screenshot({ path: '/tmp/bball_home.png' });
await b.close();
JS
node .shot.mjs; rm -f .shot.mjs
```

Then **look at** `/tmp/bball_home.png`. Expected: a dark landing page titled
**"Basketball Drawer"**, tagline "AI-powered top-down play visualizer for
coaching staff", and a **"Sign in to get started"** button.

## Auth gate

The app uses **Clerk** (test keys in `.env.local`). The landing page renders
without auth, but everything past it requires signing in — an unauthenticated
screenshot legitimately shows only the landing/sign-in screen. To exercise
authenticated routes you need real Clerk sign-in in a live browser.

## Stopping

- Frontend: stop the tracked background task.
- Backend: `pkill -f "uvicorn Backend.api.main"`.
