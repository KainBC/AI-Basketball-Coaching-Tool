# App Header / Nav Layout Fix — Design

**Date:** 2026-08-05
**Branch:** `local-keypoint-detection-integration`
**Status:** Approved design, pending implementation plan

## Goal

Fix the app chrome: the "Search My Videos" control should be a real search bar
that appears **only on the dashboard**, and the account control should live in
the **top-right corner** on every page — not floating in the middle of centered
pages like Upload.

## Root cause

`PageHeader` (rendered on every page) hard-codes two global items on its right:
a non-functional `Search My Videos` span and a `My Account` link. On pages that
wrap `PageHeader` in a narrow centered container (e.g. the upload page's
`max-w-lg mx-auto`), the right-aligned account link renders in the middle of the
screen, and the search control shows everywhere.

## Key decisions (from brainstorming)

1. **Dashboard search filters functionally** — client-side filter of the already
   loaded games by title, case-insensitive, live as you type.
2. **Account control = Clerk `UserButton`** (avatar + sign-out) in the top-right
   corner, moved out of the sidebar into a global top bar.

## Changes

**`src/components/layout/PageHeader.tsx`** — reduce to the title only:
```tsx
export default function PageHeader({ title }: { title: string }) {
  return <h1 className="text-3xl font-light tracking-tight text-text mb-8">{title}</h1>;
}
```
Removes the `Search My Videos` span and `My Account` link. Callers that wrap
`PageHeader` in their own flex row (e.g. the game detail page with
`DeleteVideoButton`) keep working — it is now a bare `<h1>`.

**`src/components/layout/TopBar.tsx`** (new, `"use client"`) — a right-aligned bar
with the Clerk `UserButton`:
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

**`src/app/(app)/layout.tsx`** — render `TopBar` above the padded content:
```tsx
<main className="flex-1 overflow-y-auto bg-bg text-text">
  <TopBar />
  <div className="p-8">{children}</div>
</main>
```
(`TopBar` is a client component; the async server layout can render it.)

**`src/components/layout/Sidebar.tsx`** — remove the bottom `UserButton` block
(and the now-unused `UserButton` import). The sidebar becomes nav-only; keep the
"Welcome, {name}" header and `useUser`.

**`src/app/(app)/dashboard/page.tsx`** — add a search box that filters the games:
- Local `const [query, setQuery] = useState("")`.
- `const filtered = games.filter(g => g.title.toLowerCase().includes(query.trim().toLowerCase()))`.
- A styled text input (placeholder "Search my videos…") near the "My Videos"
  heading; render `filtered` instead of `games`.
- Empty states: keep the existing "No games yet" when there are zero games; show
  a "No videos match your search." message when `games.length > 0` but
  `filtered.length === 0`.

No backend changes.

## Testing (Vitest + RTL, `src/__tests__/`)

- **`PageHeader`**: renders the given title; `queryByText("Search My Videos")`
  and `queryByText("My Account")` are both null.
- **`TopBar`**: renders (mock `@clerk/nextjs` `UserButton` as a stub with a
  testid); asserts the account control is present.
- **Dashboard search**: with the games query mocked to a couple of titled games
  (mock `@/lib/api` `listGames` + Clerk `useAuth`, wrap in `QueryClientProvider`):
  all cards show initially; typing a query that matches one title hides the
  other; a non-matching query shows the "No videos match" message.

## Out of scope
- Linking the standalone `/account` page (the `UserButton` dropdown covers
  account management; `/account` stays reachable by URL).
- Server-side / cross-page search, search history, or fuzzy matching.
- Restyling the sidebar beyond removing the moved `UserButton`.

## Risks
- **Dashboard test setup** — needs `QueryClientProvider` + Clerk/`listGames`
  mocks; follow the existing `DeleteVideoButton.test.tsx` pattern.
- **`PageHeader` shape change** — it goes from a flex container to a bare `<h1>`;
  verified the only in-repo caller that composes it (game detail page) already
  wraps it in its own flex, so layout there is unaffected.
