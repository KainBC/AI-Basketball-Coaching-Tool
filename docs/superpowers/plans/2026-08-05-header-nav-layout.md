# App Header / Nav Layout Fix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Strip global nav items out of `PageHeader`, put the Clerk account control in a top-right `TopBar` on every page, and add a functional title search to the dashboard only.

**Architecture:** Frontend-only. `PageHeader` becomes a bare title. A new client `TopBar` renders the Clerk `UserButton`, wired into the `(app)` layout; the sidebar's `UserButton` is removed. The dashboard filters its already-loaded games client-side by title.

**Tech Stack:** Next.js (App Router), React, Clerk, react-query, Vitest + React Testing Library.

## Global Constraints

- Frontend only — no backend changes.
- Tests run with `cd Frontend && npx vitest run`; `npx tsc --noEmit` must stay clean.
- Test mocks follow the existing pattern (see `Frontend/src/__tests__/DeleteVideoButton.test.tsx`): mock `@clerk/nextjs`, `next/navigation`, `@/lib/api`; wrap react-query components in a `QueryClientProvider`.
- Branch: `fix/header-nav-layout`. Commit each task there.

---

### Task 1: `PageHeader` → title only

**Files:**
- Modify: `Frontend/src/components/layout/PageHeader.tsx`
- Test: `Frontend/src/__tests__/PageHeader.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/PageHeader.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import PageHeader from "@/components/layout/PageHeader";

describe("PageHeader", () => {
  it("renders the title", () => {
    render(<PageHeader title="Dashboard" />);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });

  it("does not render the global nav items", () => {
    render(<PageHeader title="Upload game footage" />);
    expect(screen.queryByText("Search My Videos")).toBeNull();
    expect(screen.queryByText("My Account")).toBeNull();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/PageHeader.test.tsx`
Expected: FAIL — "Search My Videos" / "My Account" still present.

- [ ] **Step 3: Simplify PageHeader**

Replace the entire contents of `Frontend/src/components/layout/PageHeader.tsx` with:

```tsx
export default function PageHeader({ title }: { title: string }) {
  return <h1 className="text-3xl font-light tracking-tight text-text mb-8">{title}</h1>;
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/PageHeader.test.tsx`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add Frontend/src/components/layout/PageHeader.tsx Frontend/src/__tests__/PageHeader.test.tsx
git commit -m "feat: reduce PageHeader to the title only"
```

---

### Task 2: `TopBar` (top-right account) + layout wiring + sidebar cleanup

**Files:**
- Create: `Frontend/src/components/layout/TopBar.tsx`
- Modify: `Frontend/src/app/(app)/layout.tsx`
- Modify: `Frontend/src/components/layout/Sidebar.tsx`
- Test: `Frontend/src/__tests__/TopBar.test.tsx`
- Test: `Frontend/src/__tests__/Sidebar.test.tsx`

- [ ] **Step 1: Write the failing tests**

Create `Frontend/src/__tests__/TopBar.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({
  UserButton: () => <div data-testid="user-button" />,
}));

import TopBar from "@/components/layout/TopBar";

describe("TopBar", () => {
  it("renders the account control", () => {
    render(<TopBar />);
    expect(screen.getByTestId("user-button")).toBeInTheDocument();
  });
});
```

Create `Frontend/src/__tests__/Sidebar.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/dashboard" }));
vi.mock("@clerk/nextjs", () => ({
  useUser: () => ({ user: { firstName: "Kai" } }),
  UserButton: () => <div data-testid="user-button" />,
}));

import Sidebar from "@/components/layout/Sidebar";

describe("Sidebar", () => {
  it("shows nav links", () => {
    render(<Sidebar />);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Upload")).toBeInTheDocument();
  });

  it("no longer contains the account control (moved to TopBar)", () => {
    render(<Sidebar />);
    expect(screen.queryByTestId("user-button")).toBeNull();
  });
});
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `cd Frontend && npx vitest run src/__tests__/TopBar.test.tsx src/__tests__/Sidebar.test.tsx`
Expected: FAIL — `TopBar` module missing; Sidebar still renders `user-button`.

- [ ] **Step 3: Create TopBar**

Create `Frontend/src/components/layout/TopBar.tsx`:

```tsx
"use client";
import { UserButton } from "@clerk/nextjs";

export default function TopBar() {
  return (
    <div className="flex justify-end items-center h-14 px-8 border-b border-border">
      <UserButton afterSignOutUrl="/" />
    </div>
  );
}
```

- [ ] **Step 4: Wire TopBar into the layout**

In `Frontend/src/app/(app)/layout.tsx`, add the import and restructure `<main>`.

Add with the other imports:

```tsx
import TopBar from "@/components/layout/TopBar";
```

Replace:

```tsx
      <main className="flex-1 overflow-y-auto bg-bg p-8 text-text">{children}</main>
```

with:

```tsx
      <main className="flex-1 overflow-y-auto bg-bg text-text">
        <TopBar />
        <div className="p-8">{children}</div>
      </main>
```

- [ ] **Step 5: Remove the UserButton from the Sidebar**

In `Frontend/src/components/layout/Sidebar.tsx`:

Change the import line
`import { UserButton, useUser } from "@clerk/nextjs";`
to
`import { useUser } from "@clerk/nextjs";`

Remove the entire trailing block:

```tsx
      <div className="px-2 pt-4 border-t border-border">
        <UserButton afterSignOutUrl="/" />
      </div>
```

(Leave the `</nav>` and `</aside>` closing tags intact.)

- [ ] **Step 6: Run tests to verify they pass**

Run: `cd Frontend && npx vitest run src/__tests__/TopBar.test.tsx src/__tests__/Sidebar.test.tsx`
Expected: PASS (3 tests)

- [ ] **Step 7: Commit**

```bash
git add Frontend/src/components/layout/TopBar.tsx "Frontend/src/app/(app)/layout.tsx" Frontend/src/components/layout/Sidebar.tsx Frontend/src/__tests__/TopBar.test.tsx Frontend/src/__tests__/Sidebar.test.tsx
git commit -m "feat: move account control to a top-right TopBar; sidebar nav-only"
```

---

### Task 3: Dashboard title search

**Files:**
- Modify: `Frontend/src/app/(app)/dashboard/page.tsx`
- Test: `Frontend/src/__tests__/DashboardSearch.test.tsx`

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/DashboardSearch.test.tsx`:

```tsx
import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ getToken: async () => "tok" }) }));

const g = (id: string, title: string) => ({
  id, team_id: "t", title, status: "ready",
  source_video_key: null, output_video_key: null, duration_seconds: null,
  progress: null, error_message: null, recorded_at: null,
  created_at: "2026-01-01T00:00:00Z",
});

vi.mock("@/lib/api", () => ({
  listGames: vi.fn(async () => [g("1", "vs Lakers"), g("2", "vs Bulls")]),
}));

import DashboardPage from "@/app/(app)/dashboard/page";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Dashboard search", () => {
  it("filters games by title as you type", async () => {
    wrap(<DashboardPage />);
    expect(await screen.findByText("vs Lakers")).toBeInTheDocument();
    expect(screen.getByText("vs Bulls")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Search my videos"), { target: { value: "lak" } });

    expect(screen.getByText("vs Lakers")).toBeInTheDocument();
    expect(screen.queryByText("vs Bulls")).toBeNull();
  });

  it("shows a no-match message when nothing matches", async () => {
    wrap(<DashboardPage />);
    await screen.findByText("vs Lakers");
    fireEvent.change(screen.getByLabelText("Search my videos"), { target: { value: "zzz" } });
    expect(screen.getByText("No videos match your search.")).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/DashboardSearch.test.tsx`
Expected: FAIL — no search input (`getByLabelText` throws).

- [ ] **Step 3: Add search to the dashboard**

Replace the entire contents of `Frontend/src/app/(app)/dashboard/page.tsx` with:

```tsx
"use client";
import { useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { listGames } from "@/lib/api";
import GameCard from "@/components/games/GameCard";
import PageHeader from "@/components/layout/PageHeader";
import Link from "next/link";

export default function DashboardPage() {
  const { getToken } = useAuth();
  const [query, setQuery] = useState("");

  const { data: games = [], isLoading, error } = useQuery({
    queryKey: ["games"],
    queryFn: async () => {
      const token = await getToken();
      return listGames(token!);
    },
  });

  const filtered = games.filter((g) =>
    g.title.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <div>
      <PageHeader title="Dashboard" />
      <div className="flex items-center justify-between gap-4 mb-4">
        <h2 className="text-lg text-text">My Videos</h2>
        <div className="flex items-center gap-3">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search my videos…"
            aria-label="Search my videos"
            className="border border-border bg-surface-2 text-text rounded-lg px-3 py-1.5 text-sm w-56 focus:outline-none focus:ring-2 focus:ring-accent"
          />
          <Link
            href="/games/upload"
            className="text-sm text-accent hover:text-accent-hover transition-colors whitespace-nowrap"
          >
            + New Play
          </Link>
        </div>
      </div>
      {isLoading ? (
        <div className="text-muted">Loading games…</div>
      ) : error ? (
        <div className="text-red-300">Could not load games: {(error as Error).message}</div>
      ) : games.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="font-medium">No games yet — upload your first Hudl clip.</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="font-medium">No videos match your search.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {filtered.map((game) => <GameCard key={game.id} game={game} />)}
        </div>
      )}
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/DashboardSearch.test.tsx`
Expected: PASS (2 tests)

- [ ] **Step 5: Typecheck + full frontend suite**

Run: `cd Frontend && npx tsc --noEmit && npx vitest run`
Expected: tsc clean; all tests pass.

- [ ] **Step 6: Commit**

```bash
git add "Frontend/src/app/(app)/dashboard/page.tsx" Frontend/src/__tests__/DashboardSearch.test.tsx
git commit -m "feat: functional title search on the dashboard"
```

---

## Notes for the implementer

- `PageHeader` is now a bare `<h1>`; its only composing caller (the game detail page's `flex` row with `DeleteVideoButton`) still lays out correctly.
- `TopBar` is a client component; the async server `(app)/layout.tsx` can render it directly.
- The dashboard search is pure client-side filtering of the already-fetched games — no query-key changes, no backend calls.
- Keep the existing "No games yet" empty state (zero games) distinct from the new "No videos match your search." state (games exist but filtered out).
