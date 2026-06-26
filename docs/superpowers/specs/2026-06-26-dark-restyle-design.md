# Dark Theme Visual Restyle — Design

**Date:** 2026-06-26
**Status:** Approved

## Context

The frontend was built functional but on a light theme (gray-50 background, white cards, vivid indigo accents). The user provided three concept images in `Frontend/CONCEPT_IMAGES/` (`DASHBOARD_CONCEPT.png`, `DUALPLAYER_CONCEPT.png`, `TEAMS_CONCEPT.png`) showing the desired look: a dark, muted, monochrome aesthetic. This is a **visual restyle only** — no feature/IA changes. Existing behavior (clips, comments, team settings, auth, pipeline) stays exactly as-is; only appearance changes.

Decisions made during brainstorming:
- **Accent treatment:** faithful muted steel-blue (no vivid accent; on-brand with the concepts).
- **Sidebar nav:** match the concept (Dashboard, Upload, Teams, Reports, Explore) but render **Reports** and **Explore** disabled ("Soon"), since those pages don't exist and aren't in scope.
- **Page scope:** all pages + shared components, for a cohesive app-wide dark theme.

## Approach

**Tailwind theme tokens + CSS variables** (chosen over per-element `dark:` variants or ad-hoc classes). Define the palette once as semantic tokens, force dark mode, and replace hardcoded light utility classes across pages/components. One source of truth; easy to tweak.

## 1. Design System / Palette

Semantic tokens (extracted from the concepts), defined as CSS variables in `src/app/globals.css` and mapped to Tailwind color names in `tailwind.config.ts`. Force dark via `<html class="dark">` in the root layout.

| Token | Value | Use |
|---|---|---|
| `bg` | `#141b24` | page background |
| `surface` | `#1b232f` | sidebar, cards, panels |
| `surface-2` | `#222c3a` | hover / elevated |
| `border` | `#2a3645` | hairlines |
| `text` | `#e6ebf1` | primary text (titles thin weight) |
| `muted` | `#8e9bab` | secondary text, labels |
| `subtle` | `#5e6b7b` | disabled nav (Reports/Explore) |
| `accent` | `#6f93b8` | icons, links, primary buttons (steel-blue) |
| `accent-hover` | `#87a8cc` | hover state |

Tailwind usage examples: `bg-bg`, `bg-surface`, `border-border`, `text-text`, `text-muted`, `bg-accent hover:bg-accent-hover`.

## 2. App Shell

**`src/components/layout/Sidebar.tsx`**
- Top: circular basketball logo mark + **"Welcome, User"** (name from Clerk `useUser` first name, fallback "User").
- Nav (muted labels, active = brighter `text` on a subtle `surface-2` pill): **Dashboard · Upload · Teams**. **Reports · Explore** rendered in `subtle`, non-clickable, with a small "Soon" tag.
- Sidebar background `surface`, right hairline `border`. Clerk `UserButton` pinned bottom.

**Header** — add a small shared `PageHeader` component (`src/components/layout/PageHeader.tsx`) that takes a `title` prop and renders one row: large thin title (left) + **🔍 Search My Videos** (styled, non-functional affordance) and **🙂 My Account** (links `/account`) on the right. Each authenticated page renders `<PageHeader title="…" />` at its top (App Router layouts can't read child titles, so it's per-page, not in the layout). The game-detail page passes the game title.

**`src/app/(app)/layout.tsx`** — same flex shell (sidebar + scrollable main) on dark `bg`; does not render the title (pages do, via PageHeader).

## 3. Per-Page Treatment

- **Dashboard** (`(app)/dashboard/page.tsx`): "My Videos" subheading, **"+ New Play"** top-right (→ `/games/upload`), dark `GameCard` grid, muted empty state.
- **Game detail / Dual-player** (`(app)/games/[id]/page.tsx`, `DualPlayer.tsx`): rounded `surface` video frames with Camera/Top-Down labels; centered transport — **Prev ←** / scrubber / **→ Next** flanking the existing `ClipBar` seek bar. Prev/Next are **cosmetic ±10s seek buttons** (no new clip-navigation feature). Comment panel relabeled **"Notes"** (still `CommentThread`, behavior intact).
- **Teams** (`(app)/team/settings/page.tsx`): dark restyle, existing General/Members tabs kept. Members list + invite form styled to echo the concept's "Players" panel (avatar + name + kebab, "+ Invite"). No Scout Reports (out of scope).
- **Clips grid / Clip detail**: dark cards, dark `ReactPlayer` frame, dark `CommentThread`.
- **Upload / Onboarding**: dark forms — inputs `surface`/`border`, accent submit buttons.
- **Landing** (`(public)/page.tsx`): align to new tokens; restyle sign-in CTA.
- **ProcessingCard**: dark card, accent spinner; red retained for failed state.

Two relabels for fidelity, no behavior change: player comment panel reads **"Notes"**; Prev/Next are ±10s seek.

## 4. Components & Clerk Theming

- **GameCard**: `surface` card, `border`, hover → `surface-2`; status pills tuned for dark contrast (ready/processing/uploading/failed).
- **ProcessingCard / ClipBar / CommentThread / forms**: tokens throughout; sliders/inputs/buttons use `accent`; focus rings `accent`.
- **Clerk** (sign-in modal, `UserButton`, `UserProfile`): set `appearance={{ baseTheme: dark }}` from `@clerk/themes` at `ClerkProvider`, with `variables` tuned to the palette. Adds `@clerk/themes` dependency.

## Files Touched

```
Frontend/
  tailwind.config.ts            # add semantic color tokens
  src/app/globals.css           # CSS variables, dark base
  src/app/layout.tsx            # html.dark, ClerkProvider appearance
  src/components/layout/Sidebar.tsx        # concept sidebar
  src/components/layout/PageHeader.tsx     # NEW shared header
  src/app/(app)/layout.tsx                 # dark shell + PageHeader usage
  src/app/(app)/dashboard/page.tsx
  src/app/(app)/games/[id]/page.tsx
  src/app/(app)/games/[id]/clips/page.tsx
  src/app/(app)/games/[id]/clips/[clipId]/page.tsx
  src/app/(app)/games/upload/page.tsx
  src/app/(app)/onboarding/page.tsx
  src/app/(app)/team/settings/page.tsx
  src/app/(app)/account/page.tsx
  src/app/(public)/page.tsx
  src/components/games/GameCard.tsx
  src/components/games/ProcessingCard.tsx
  src/components/games/DualPlayer.tsx       # transport: Prev/Next, frames
  src/components/games/ClipBar.tsx
  src/components/games/CommentThread.tsx    # "Notes" label
```

## Verification

- All 20 Vitest unit tests stay green (they assert text/roles, not colors). Confirm.
- `node node_modules/typescript/bin/tsc --noEmit` clean; production build succeeds.
- Visual: run the app, screenshot Dashboard, Game detail (dual-player), and Teams; compare against the three concept images.

## Out of Scope (explicitly)

- New features/pages: Reports, Explore, Scout Reports, Players-as-first-class, real search, Prev/Next clip navigation.
- Backend changes.
