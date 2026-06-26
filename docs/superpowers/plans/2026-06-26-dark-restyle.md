# Dark Theme Visual Restyle Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Restyle the entire Next.js frontend to the dark, muted steel-blue aesthetic from `Frontend/CONCEPT_IMAGES/`, with no feature or behavior changes.

**Architecture:** Define a semantic dark palette once as CSS variables + Tailwind tokens, force dark mode, then replace hardcoded light utility classes (`bg-gray-50`, `bg-white`, `text-gray-900`, `indigo-*`) with tokens across all pages and components. Theme Clerk via `@clerk/themes`.

**Tech Stack:** Next.js 14 (App Router), Tailwind CSS, @clerk/nextjs, @clerk/themes

---

## Working notes (environment)

- Run all commands from `Frontend/`: `cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"`.
- **Node 26 breaks the scaffold's `.bin` shims.** Use direct paths: tests `npm test` works, but typecheck must run as `node node_modules/typescript/bin/tsc --noEmit`, and the dev server as `node node_modules/next/dist/bin/next dev`. Do NOT use `npx`.
- Do NOT run `npm run build` for routine checks (needs Clerk keys); use `tsc --noEmit` + `npm test`.
- The 20 existing Vitest tests assert on text/roles, not colors, so they must stay green through every task — that is the regression guard.

## The Restyle Key (apply consistently in every page/component task)

When a task says "apply the Restyle Key", replace classes by this mapping:

| Old (light) | New (token) |
|---|---|
| `bg-gray-50` | `bg-bg` |
| `bg-white` | `bg-surface` |
| `bg-gray-50`/`bg-gray-100` (thumbnails, inactive) | `bg-surface-2` |
| `border-gray-200`, `border-gray-300`, `border-gray-100` | `border-border` |
| `text-gray-900` | `text-text` |
| `text-gray-700`, `text-gray-600`, `text-gray-500`, `text-gray-400` | `text-muted` |
| `bg-indigo-600 hover:bg-indigo-700` (primary button) | `bg-accent hover:bg-accent-hover text-white` |
| `text-indigo-600`, `text-indigo-700` | `text-accent` |
| `bg-indigo-50`, `bg-indigo-100` (active pill / chips) | `bg-surface-2` |
| `border-indigo-600` (active tab underline) | `border-accent` |
| `accent-indigo-600` (range slider) | `accent-accent` |
| `focus:ring-indigo-500` | `focus:ring-accent` |
| `bg-red-100 text-red-700` (failed pill) | `bg-red-500/15 text-red-300` |
| `bg-green-100 text-green-700` (ready) | `bg-emerald-500/15 text-emerald-300` |
| `bg-yellow-100 text-yellow-700` (processing) | `bg-amber-500/15 text-amber-300` |
| `bg-blue-100 text-blue-700` (uploading) | `bg-sky-500/15 text-sky-300` |

Page titles use thin weight: `text-3xl font-light tracking-tight text-text`.

---

## Task 1: Palette Tokens + Force Dark

**Files:**
- Modify: `src/app/globals.css`
- Modify: `tailwind.config.ts`
- Modify: `src/app/layout.tsx`

- [ ] **Step 1: Replace `src/app/globals.css` entirely**

```css
@tailwind base;
@tailwind components;
@tailwind utilities;

:root {
  --bg: #141b24;
  --surface: #1b232f;
  --surface-2: #222c3a;
  --border: #2a3645;
  --text: #e6ebf1;
  --muted: #8e9bab;
  --subtle: #5e6b7b;
  --accent: #6f93b8;
  --accent-hover: #87a8cc;
}

body {
  color: var(--text);
  background: var(--bg);
  font-family: Inter, Arial, Helvetica, sans-serif;
}

@layer utilities {
  .text-balance { text-wrap: balance; }
}
```

- [ ] **Step 2: Replace the `colors` block in `tailwind.config.ts`**

Replace the `theme.extend.colors` object with:

```ts
      colors: {
        bg: "var(--bg)",
        surface: "var(--surface)",
        "surface-2": "var(--surface-2)",
        border: "var(--border)",
        text: "var(--text)",
        muted: "var(--muted)",
        subtle: "var(--subtle)",
        accent: "var(--accent)",
        "accent-hover": "var(--accent-hover)",
      },
```

- [ ] **Step 3: Force dark in `src/app/layout.tsx`**

Change `<html lang="en">` to `<html lang="en" className="dark">`. (No other change in this task.)

- [ ] **Step 4: Verify no stale `background`/`foreground` token usage**

The old config exposed `bg-background`/`text-foreground`; this task removes them. Confirm nothing references them:

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
grep -rnE "bg-background|text-foreground" src/ || echo "CLEAN"
```
Expected: `CLEAN`. (If any hits, convert them: `bg-background`→`bg-bg`, `text-foreground`→`text-text`.)

- [ ] **Step 5: Verify tests + typecheck**

```bash
npm test 2>&1 | tail -4
node node_modules/typescript/bin/tsc --noEmit
```
Expected: `20 passed`; tsc prints nothing (exit 0).

- [ ] **Step 6: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add Frontend/src/app/globals.css Frontend/tailwind.config.ts Frontend/src/app/layout.tsx
git commit -m "feat(ui): add dark palette tokens and force dark mode"
```

---

## Task 2: Clerk Dark Theme

**Files:**
- Modify: `src/app/layout.tsx`

- [ ] **Step 1: Install @clerk/themes**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm install @clerk/themes
```

- [ ] **Step 2: Apply the dark base theme + palette variables to ClerkProvider**

Replace `src/app/layout.tsx` entirely:

```tsx
import type { Metadata } from "next";
import { Inter } from "next/font/google";
import { ClerkProvider } from "@clerk/nextjs";
import { dark } from "@clerk/themes";
import QueryProvider from "@/components/layout/QueryProvider";
import "./globals.css";

const inter = Inter({ subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Basketball Drawer",
  description: "AI-powered basketball play visualizer",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <ClerkProvider
      appearance={{
        baseTheme: dark,
        variables: {
          colorBackground: "#1b232f",
          colorPrimary: "#6f93b8",
          colorText: "#e6ebf1",
          colorInputBackground: "#222c3a",
          colorInputText: "#e6ebf1",
        },
      }}
    >
      <html lang="en" className="dark">
        <body className={inter.className}>
          <QueryProvider>{children}</QueryProvider>
        </body>
      </html>
    </ClerkProvider>
  );
}
```

- [ ] **Step 3: Verify**

```bash
npm test 2>&1 | tail -4
node node_modules/typescript/bin/tsc --noEmit
```
Expected: `20 passed`; tsc exit 0.

- [ ] **Step 4: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add Frontend/src/app/layout.tsx Frontend/package.json Frontend/package-lock.json
git commit -m "feat(ui): apply Clerk dark base theme"
```

---

## Task 3: PageHeader Component

**Files:**
- Create: `src/components/layout/PageHeader.tsx`

- [ ] **Step 1: Create `src/components/layout/PageHeader.tsx`**

```tsx
import Link from "next/link";

export default function PageHeader({ title }: { title: string }) {
  return (
    <div className="flex items-center justify-between mb-8">
      <h1 className="text-3xl font-light tracking-tight text-text">{title}</h1>
      <div className="flex items-center gap-6 text-muted text-sm">
        <span className="flex items-center gap-2 cursor-default select-none">
          <span aria-hidden>🔍</span> Search My Videos
        </span>
        <Link href="/account" className="flex items-center gap-2 hover:text-accent transition-colors">
          <span aria-hidden>🙂</span> My Account
        </Link>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Verify typecheck**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
node node_modules/typescript/bin/tsc --noEmit
```
Expected: exit 0.

- [ ] **Step 3: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add Frontend/src/components/layout/PageHeader.tsx
git commit -m "feat(ui): add shared PageHeader with search/account cluster"
```

---

## Task 4: Sidebar (concept layout)

**Files:**
- Modify: `src/components/layout/Sidebar.tsx`

- [ ] **Step 1: Replace `src/components/layout/Sidebar.tsx` entirely**

```tsx
"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { UserButton, useUser } from "@clerk/nextjs";

const NAV = [
  { href: "/dashboard", label: "Dashboard" },
  { href: "/games/upload", label: "Upload" },
  { href: "/team/settings", label: "Teams" },
];

const DISABLED = ["Reports", "Explore"];

export default function Sidebar() {
  const pathname = usePathname();
  const { user } = useUser();
  const name = user?.firstName ?? "User";

  return (
    <aside className="flex flex-col w-56 shrink-0 h-screen border-r border-border bg-surface px-3 py-5">
      <div className="flex flex-col items-center gap-2 mb-8">
        <div className="w-12 h-12 rounded-full border-2 border-accent flex items-center justify-center text-2xl">🏀</div>
        <span className="text-xs text-muted">Welcome, {name}</span>
      </div>
      <nav className="flex-1 space-y-1">
        {NAV.map(({ href, label }) => (
          <Link
            key={href}
            href={href}
            className={`block px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
              pathname.startsWith(href)
                ? "bg-surface-2 text-text"
                : "text-muted hover:text-text hover:bg-surface-2/60"
            }`}
          >
            {label}
          </Link>
        ))}
        {DISABLED.map((label) => (
          <div
            key={label}
            className="flex items-center justify-between px-3 py-2 rounded-lg text-sm font-medium text-subtle cursor-not-allowed select-none"
            aria-disabled="true"
          >
            {label}
            <span className="text-[10px] uppercase tracking-wide text-subtle/70 border border-border rounded px-1">Soon</span>
          </div>
        ))}
      </nav>
      <div className="px-2 pt-4 border-t border-border">
        <UserButton signOutUrl="/" />
      </div>
    </aside>
  );
}
```

- [ ] **Step 2: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm test 2>&1 | tail -4
node node_modules/typescript/bin/tsc --noEmit
```
Expected: `20 passed`; tsc exit 0.

- [ ] **Step 3: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add Frontend/src/components/layout/Sidebar.tsx
git commit -m "feat(ui): restyle sidebar to concept (logo, welcome, disabled nav)"
```

---

## Task 5: App Shell Layout

**Files:**
- Modify: `src/app/(app)/layout.tsx`

- [ ] **Step 1: Update the `<main>` background in `src/app/(app)/layout.tsx`**

Change the wrapper/main classes to dark tokens. The file should read:

```tsx
import { auth } from "@clerk/nextjs/server";
import { redirect } from "next/navigation";
import Sidebar from "@/components/layout/Sidebar";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  const { userId } = await auth();
  if (!userId) redirect("/");
  return (
    <div className="flex h-screen overflow-hidden bg-bg">
      <Sidebar />
      <main className="flex-1 overflow-y-auto bg-bg p-8 text-text">{children}</main>
    </div>
  );
}
```

- [ ] **Step 2: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
node node_modules/typescript/bin/tsc --noEmit
```
Expected: exit 0.

- [ ] **Step 3: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add "Frontend/src/app/(app)/layout.tsx"
git commit -m "feat(ui): dark app shell background"
```

---

## Task 6: Dashboard + GameCard

**Files:**
- Modify: `src/app/(app)/dashboard/page.tsx`
- Modify: `src/components/games/GameCard.tsx`

- [ ] **Step 1: Replace `src/components/games/GameCard.tsx` entirely**

```tsx
import Link from "next/link";
import type { Game } from "@/lib/types";

const STATUS_STYLES: Record<Game["status"], string> = {
  ready:      "bg-emerald-500/15 text-emerald-300",
  processing: "bg-amber-500/15 text-amber-300",
  uploading:  "bg-sky-500/15 text-sky-300",
  failed:     "bg-red-500/15 text-red-300",
};

export default function GameCard({ game }: { game: Game }) {
  return (
    <Link href={`/games/${game.id}`} className="block rounded-xl border border-border bg-surface p-4 transition hover:bg-surface-2">
      <div className="aspect-video bg-surface-2 rounded-lg mb-3 flex items-center justify-center text-4xl">🏀</div>
      <h3 className="font-medium text-text truncate">{game.title}</h3>
      <div className="mt-2 flex items-center justify-between">
        <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${STATUS_STYLES[game.status]}`}>
          {game.status}
        </span>
        <span className="text-xs text-muted">{new Date(game.created_at).toLocaleDateString()}</span>
      </div>
    </Link>
  );
}
```

- [ ] **Step 2: Update `src/app/(app)/dashboard/page.tsx`**

Replace the component body's returned JSX so it uses `PageHeader`, a "My Videos" subheading, "+ New Play", and dark tokens. Keep the `useQuery`/`useAuth` logic unchanged. The full file:

```tsx
"use client";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { listGames } from "@/lib/api";
import GameCard from "@/components/games/GameCard";
import PageHeader from "@/components/layout/PageHeader";
import Link from "next/link";

export default function DashboardPage() {
  const { getToken } = useAuth();

  const { data: games = [], isLoading, error } = useQuery({
    queryKey: ["games"],
    queryFn: async () => {
      const token = await getToken();
      return listGames(token!);
    },
  });

  return (
    <div>
      <PageHeader title="Dashboard" />
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg text-text">My Videos</h2>
        <Link href="/games/upload" className="text-sm text-accent hover:text-accent-hover transition-colors">
          + New Play
        </Link>
      </div>
      {isLoading ? (
        <div className="text-muted">Loading games…</div>
      ) : error ? (
        <div className="text-red-300">Could not load games: {(error as Error).message}</div>
      ) : games.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="text-5xl mb-4">🎬</p>
          <p className="font-medium">No games yet — upload your first Hudl clip.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {games.map((g) => <GameCard key={g.id} game={g} />)}
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 3: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm test 2>&1 | tail -4
node node_modules/typescript/bin/tsc --noEmit
```
Expected: `20 passed` (GameCard tests still pass — they check title + status text); tsc exit 0.

- [ ] **Step 4: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add "Frontend/src/app/(app)/dashboard/page.tsx" Frontend/src/components/games/GameCard.tsx
git commit -m "feat(ui): restyle dashboard + GameCard to dark concept"
```

---

## Task 7: DualPlayer + Game Detail (transport, frames)

**Files:**
- Modify: `src/components/games/DualPlayer.tsx`
- Modify: `src/app/(app)/games/[id]/page.tsx`

- [ ] **Step 1: Replace `src/components/games/DualPlayer.tsx` entirely**

Adds Prev/Next cosmetic ±10s seek buttons around the existing `ClipBar`; keeps the sync logic. The DualPlayer test mocks `react-player` and `./ClipBar` and checks for `camera-player`/`court-player` testids + URLs — both preserved.

```tsx
"use client";
import { useCallback, useRef } from "react";
import ReactPlayer from "react-player";
import { usePlayerStore } from "@/store/player";
import ClipBar from "./ClipBar";

interface Props {
  sourceUrl: string;
  outputUrl: string;
  gameId: string;
}

export default function DualPlayer({ sourceUrl, outputUrl, gameId }: Props) {
  const { currentTime, seek, setCurrentTime } = usePlayerStore();
  const sourceRef = useRef<ReactPlayer>(null);
  const courtRef = useRef<ReactPlayer>(null);
  const isSeeking = useRef(false);

  const onProgress = useCallback(({ playedSeconds }: { playedSeconds: number }) => {
    if (!isSeeking.current) setCurrentTime(playedSeconds);
  }, [setCurrentTime]);

  const handleSeek = useCallback((t: number) => {
    const clamped = Math.max(0, t);
    isSeeking.current = true;
    seek(clamped);
    sourceRef.current?.seekTo(clamped, "seconds");
    courtRef.current?.seekTo(clamped, "seconds");
    setTimeout(() => { isSeeking.current = false; }, 300);
  }, [seek]);

  const sharedProps = { width: "100%", height: "100%", controls: false, onProgress, progressInterval: 250 };

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-4">
        <div className="relative aspect-video bg-black rounded-xl overflow-hidden border border-border">
          <ReactPlayer ref={sourceRef} url={sourceUrl} data-testid="camera-player" {...sharedProps} />
          <div className="absolute top-2 left-2 text-xs bg-black/60 text-text px-2 py-0.5 rounded">Camera</div>
        </div>
        <div className="relative aspect-video bg-black rounded-xl overflow-hidden border border-border">
          <ReactPlayer ref={courtRef} url={outputUrl} data-testid="court-player" {...sharedProps} />
          <div className="absolute top-2 left-2 text-xs bg-black/60 text-text px-2 py-0.5 rounded">Top-Down</div>
        </div>
      </div>

      <div className="flex items-center gap-4">
        <button
          onClick={() => handleSeek(currentTime - 10)}
          className="flex flex-col items-center text-muted hover:text-accent transition-colors"
          aria-label="Back 10 seconds"
        >
          <span className="text-xl">←</span>
          <span className="text-[10px]">Prev</span>
        </button>
        <div className="flex-1">
          <ClipBar currentTime={currentTime} onSeek={handleSeek} gameId={gameId} sourceRef={sourceRef} courtRef={courtRef} />
        </div>
        <button
          onClick={() => handleSeek(currentTime + 10)}
          className="flex flex-col items-center text-muted hover:text-accent transition-colors"
          aria-label="Forward 10 seconds"
        >
          <span className="text-xl">→</span>
          <span className="text-[10px]">Next</span>
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: Update game detail header in `src/app/(app)/games/[id]/page.tsx`**

Keep all the client-side fetch logic (from the prior fix). Only change the "ready" branch's wrapper to use `PageHeader` for the title and dark text on loading states. Replace the loading/return blocks:

- Add import: `import PageHeader from "@/components/layout/PageHeader";`
- Change the three loading `divs` text color from `text-gray-500`/`text-gray-400` to `text-muted`.
- Replace the final ready `return` block with:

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

- [ ] **Step 3: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm test -- DualPlayer.test.tsx 2>&1 | tail -4
npm test 2>&1 | tail -4
node node_modules/typescript/bin/tsc --noEmit
```
Expected: DualPlayer 2 passed; full `20 passed`; tsc exit 0.

- [ ] **Step 4: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add Frontend/src/components/games/DualPlayer.tsx "Frontend/src/app/(app)/games/[id]/page.tsx"
git commit -m "feat(ui): dark dual-player with Prev/Next transport"
```

---

## Task 8: ClipBar + CommentThread ("Notes")

**Files:**
- Modify: `src/components/games/ClipBar.tsx`
- Modify: `src/components/games/CommentThread.tsx`

- [ ] **Step 1: Apply the Restyle Key to `src/components/games/ClipBar.tsx`**

Replace these specific classes (keep all logic/structure):
- container `bg-white rounded-xl border border-gray-200 p-3 space-y-2` → `bg-surface rounded-xl border border-border p-3 space-y-2`
- clip-range highlight `bg-indigo-200` → `bg-accent/40`
- range input `bg-gray-200 ... accent-indigo-600` → `bg-surface-2 ... accent-accent`
- "Start clip" button `bg-indigo-100 text-indigo-700 hover:bg-indigo-200` → `bg-surface-2 text-accent hover:bg-surface-2/70`
- title input `border-gray-300` → `border-border bg-surface-2 text-text`
- "Save clip" button `bg-indigo-600 text-white hover:bg-indigo-700` → `bg-accent text-white hover:bg-accent-hover`
- Cancel button `text-gray-400 hover:text-gray-600` → `text-muted hover:text-text`
- timecode `text-gray-400` → `text-muted`

- [ ] **Step 2: Restyle `src/components/games/CommentThread.tsx` and relabel to "Notes"**

Apply the Restyle Key, plus:
- The empty-state text stays "No comments yet." (the CommentThread test asserts `/no comments yet/i` — do NOT change it).
- Comment cards `bg-white rounded-xl border border-gray-100` → `bg-surface rounded-xl border border-border`, body `text-gray-800` → `text-text`.
- timestamp button `text-indigo-600` → `text-accent`.
- reaction buttons active `border-indigo-300 bg-indigo-50` → `border-accent/50 bg-surface-2`; inactive `border-gray-200 hover:border-gray-300` → `border-border hover:border-muted`.
- delete `text-gray-300 hover:text-red-400` → `text-subtle hover:text-red-300`.
- post form border `border-gray-100` → `border-border`; textarea `border-gray-300 ... focus:ring-indigo-500` → `border-border bg-surface-2 text-text focus:ring-accent`; Post button `bg-indigo-600 ... hover:bg-indigo-700` → `bg-accent hover:bg-accent-hover`.
- pin label `text-indigo-600` → `text-accent`.

The clip-detail page (Task 9) renders the "Notes" heading above this; CommentThread itself keeps the placeholder `Add a comment… (@ timestamp to pin)` (the test asserts `/add a comment/i`).

- [ ] **Step 3: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm test -- ClipBar.test.tsx CommentThread.test.tsx 2>&1 | tail -5
node node_modules/typescript/bin/tsc --noEmit
```
Expected: ClipBar 3 + CommentThread 2 pass; tsc exit 0.

- [ ] **Step 4: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add Frontend/src/components/games/ClipBar.tsx Frontend/src/components/games/CommentThread.tsx
git commit -m "feat(ui): dark ClipBar and CommentThread"
```

---

## Task 9: Clips Grid + Clip Detail (Notes panel)

**Files:**
- Modify: `src/app/(app)/games/[id]/clips/page.tsx`
- Modify: `src/app/(app)/games/[id]/clips/[clipId]/page.tsx`

- [ ] **Step 1: Apply the Restyle Key to `clips/page.tsx`**

- Wrap the title with `PageHeader` (add import `import PageHeader from "@/components/layout/PageHeader";`) using `title="Clips"`; remove the old `<h1>` and keep the "← Back to game" link styled `text-accent hover:text-accent-hover`.
- Empty state `text-gray-400` → `text-muted`.
- Clip cards `border-gray-200 bg-white hover:shadow-md` → `border-border bg-surface hover:bg-surface-2`; title `text-gray-900` → `text-text`; times `text-gray-500` → `text-muted`.

- [ ] **Step 2: Restyle `clips/[clipId]/page.tsx` and add the "Notes" heading**

Apply the Restyle Key; keep all `useQuery`/logic. Specific changes:
- loading text `text-gray-400` → `text-muted`.
- player frame wrapper `bg-black rounded-xl` → keep `bg-black rounded-xl border border-border`.
- The right column heading currently `<h3 className="font-semibold mb-3">Comments</h3>` → `<h3 className="font-semibold mb-3 text-text">Notes</h3>`.
- clip title `<h2 className="font-bold text-lg">` → add `text-text`.

- [ ] **Step 3: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
node node_modules/typescript/bin/tsc --noEmit
npm test 2>&1 | tail -4
```
Expected: tsc exit 0; `20 passed`.

- [ ] **Step 4: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add "Frontend/src/app/(app)/games/[id]/clips/page.tsx" "Frontend/src/app/(app)/games/[id]/clips/[clipId]/page.tsx"
git commit -m "feat(ui): dark clips grid and clip detail with Notes heading"
```

---

## Task 10: Upload + Onboarding Forms

**Files:**
- Modify: `src/app/(app)/games/upload/page.tsx`
- Modify: `src/app/(app)/onboarding/page.tsx`

- [ ] **Step 1: Apply the Restyle Key to `games/upload/page.tsx`**

- Add `PageHeader` (import it) with `title="Upload game footage"`, remove the old `<h1>`.
- Labels `text-gray-700` → `text-muted`; text inputs `border-gray-300 ... focus:ring-indigo-500` → `border-border bg-surface-2 text-text focus:ring-accent`.
- file input `file:bg-indigo-50 file:text-indigo-700 hover:file:bg-indigo-100` → `file:bg-surface-2 file:text-accent hover:file:bg-surface-2/70`; surrounding text `text-gray-500` → `text-muted`.
- progress track `bg-gray-100` → `bg-surface-2`; bar `bg-indigo-600` → `bg-accent`; "Queueing…" text `text-gray-500` → `text-muted`.
- submit button `bg-indigo-600 ... hover:bg-indigo-700` → `bg-accent hover:bg-accent-hover`.
- error `text-red-600` → `text-red-300`.

- [ ] **Step 2: Apply the Restyle Key to `onboarding/page.tsx`**

- Title `<h1>` → keep but `text-2xl font-light text-text` (this page has no sidebar header from PageHeader — onboarding is a standalone create-team screen; keep its own `<h1>Set up your team</h1>` styled `text-2xl font-light text-text`).
- labels `text-gray-700` → `text-muted`; inputs `border-gray-300 ... focus:ring-indigo-500` → `border-border bg-surface-2 text-text focus:ring-accent`.
- error `text-red-600` → `text-red-300`.
- button `bg-indigo-600 ... hover:bg-indigo-700` → `bg-accent hover:bg-accent-hover`.

- [ ] **Step 3: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
node node_modules/typescript/bin/tsc --noEmit
```
Expected: exit 0.

- [ ] **Step 4: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add "Frontend/src/app/(app)/games/upload/page.tsx" "Frontend/src/app/(app)/onboarding/page.tsx"
git commit -m "feat(ui): dark upload and onboarding forms"
```

---

## Task 11: Team Settings + Account + Landing + ProcessingCard

**Files:**
- Modify: `src/app/(app)/team/settings/page.tsx`
- Modify: `src/app/(app)/account/page.tsx`
- Modify: `src/app/(public)/page.tsx`
- Modify: `src/components/games/ProcessingCard.tsx`

- [ ] **Step 1: Apply the Restyle Key to `team/settings/page.tsx`**

- Add `PageHeader` with `title="Teams"` (import it), remove the old `<h1>`.
- Tabs: active `border-indigo-600 text-indigo-600` → `border-accent text-accent`; inactive `border-transparent text-gray-500 hover:text-gray-700` → `border-transparent text-muted hover:text-text`; tab container border `border-gray-200` → `border-border`.
- General: label `text-gray-700` → `text-muted`; input `border-gray-300` → `border-border bg-surface-2 text-text`; save button → `bg-accent hover:bg-accent-hover`.
- Members rows `bg-white border-gray-200` → `bg-surface border-border`; user id `text-gray-600` → `text-muted`; role `<select>` `border-gray-200` → `border-border bg-surface-2 text-text`; Remove `text-red-400 hover:text-red-600` → `text-red-300 hover:text-red-200`.
- Invite section border `border-gray-100` → `border-border`; heading `text-text`; email input + role select `border-gray-300` → `border-border bg-surface-2 text-text`; Invite button → `bg-accent hover:bg-accent-hover`.

- [ ] **Step 2: Restyle `account/page.tsx`**

```tsx
import { UserProfile } from "@clerk/nextjs";
import PageHeader from "@/components/layout/PageHeader";

export default function AccountPage() {
  return (
    <div>
      <PageHeader title="Account" />
      <UserProfile />
    </div>
  );
}
```

- [ ] **Step 3: Restyle `(public)/page.tsx` (landing) to tokens**

Replace the hardcoded dark grays with tokens. Keep `SignInButton`/`SignedIn`/`SignedOut` logic:
- outer `bg-gray-900 text-white` → `bg-bg text-text`
- subtitle `text-gray-400` → `text-muted`
- both buttons `bg-indigo-600 hover:bg-indigo-700` → `bg-accent hover:bg-accent-hover`

- [ ] **Step 4: Apply the Restyle Key to `ProcessingCard.tsx`**

- card `border-gray-200 bg-white` → `border-border bg-surface`
- heading `text-gray-900` → `text-text`
- failed error `text-red-600` → `text-red-300`
- body text `text-gray-500` → `text-muted`
- The `animate-spin` icon: keep; non-failed icon color → add `text-accent`.

- [ ] **Step 5: Verify**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm test 2>&1 | tail -4
node node_modules/typescript/bin/tsc --noEmit
```
Expected: `20 passed`; tsc exit 0.

- [ ] **Step 6: Commit**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add "Frontend/src/app/(app)/team/settings/page.tsx" "Frontend/src/app/(app)/account/page.tsx" "Frontend/src/app/(public)/page.tsx" Frontend/src/components/games/ProcessingCard.tsx
git commit -m "feat(ui): dark team settings, account, landing, processing card"
```

---

## Task 12: Full Verification + Visual Check

**Files:** none (verification only)

- [ ] **Step 1: Full unit suite + typecheck**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
npm test 2>&1 | tail -5
node node_modules/typescript/bin/tsc --noEmit
```
Expected: `20 passed`; tsc exit 0.

- [ ] **Step 2: Confirm no leftover light classes remain**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER/Frontend"
grep -rnE "bg-white|bg-gray-50|bg-gray-100|text-gray-[4-9]00|indigo-" src/ || echo "CLEAN: no light/indigo classes left"
```
Expected: `CLEAN: no light/indigo classes left` (any hits should be reviewed and converted).

- [ ] **Step 3: Visual check against concepts**

Ensure dev stack is running (API :8000, frontend :3000 via `node node_modules/next/dist/bin/next dev`). Use the established Playwright pattern (persistent profile `/tmp/bb-profile`, force a fresh Clerk token, `waitUntil: "domcontentloaded"`) to screenshot:
- `/dashboard` → compare to `DASHBOARD_CONCEPT.png`
- `/games/<a ready game id>` → compare to `DUALPLAYER_CONCEPT.png`
- `/team/settings` → compare to `TEAMS_CONCEPT.png`

Confirm: dark `bg`, sidebar with logo + "Welcome, …" + disabled Reports/Explore, thin titles, steel-blue accents, search/account header.

- [ ] **Step 4: Final commit (if any tweaks made during visual check)**

```bash
cd "/Users/kaincorkeron/AI BASKETBALL DRAWER"
git add -A Frontend/
git commit -m "feat(ui): dark restyle visual polish"
```

---

## Verification (definition of done)

- 20 Vitest unit tests green throughout.
- `tsc --noEmit` clean; production build succeeds.
- No `bg-white` / `bg-gray-*` / `indigo-*` classes remain in `src/`.
- Dashboard, dual-player, and Teams visually match the concept images (dark, muted steel-blue, concept sidebar + header).
- No behavior change: clips, comments, upload, auth, pipeline all work as before.
