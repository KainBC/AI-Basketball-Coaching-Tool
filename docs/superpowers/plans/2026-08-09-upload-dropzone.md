# Upload Drag-and-Drop + 25s Cap Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the upload screen's plain file input with a square drag-and-drop zone that reads each video's duration and rejects anything over 25 seconds with a clear prompt.

**Architecture:** A `lib/video.ts` helper (`MAX_VIDEO_SECONDS`, `getVideoDuration`), a `VideoDropzone` component (native drag+drop / click-to-browse + duration validation), wired into the upload page in place of the `<input type="file">`. Client-side only.

**Tech Stack:** Next.js (App Router), React, Vitest + React Testing Library.

## Global Constraints

- Frontend only — no backend changes; the R2 upload / `createGame` flow is unchanged.
- `MAX_VIDEO_SECONDS = 25`; a video with duration `> 25` is rejected with
  `"This video is too long — videos must be 25 seconds or less."`; an unreadable
  / non-video file → `"Please select a valid video file."`.
- Tests: `cd Frontend && npx vitest run`; keep `npx tsc --noEmit` clean. Mocks
  follow the existing pattern in `Frontend/src/__tests__/DeleteVideoButton.test.tsx`.
- `getVideoDuration` itself is not unit-tested (jsdom can't decode video); the
  `VideoDropzone` tests mock it.
- Branch: `feat/upload-dropzone`.

---

### Task 1: `lib/video.ts` helper

**Files:**
- Create: `Frontend/src/lib/video.ts`
- Test: `Frontend/src/__tests__/video.test.ts`

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/video.test.ts`:

```ts
import { describe, it, expect } from "vitest";
import { MAX_VIDEO_SECONDS, getVideoDuration } from "@/lib/video";

describe("video helper", () => {
  it("caps at 25 seconds", () => {
    expect(MAX_VIDEO_SECONDS).toBe(25);
  });
  it("exports getVideoDuration", () => {
    expect(typeof getVideoDuration).toBe("function");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/video.test.ts`
Expected: FAIL — module `@/lib/video` not found.

- [ ] **Step 3: Create the helper**

Create `Frontend/src/lib/video.ts`:

```ts
export const MAX_VIDEO_SECONDS = 25;

export function getVideoDuration(file: File): Promise<number> {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const video = document.createElement("video");
    video.preload = "metadata";
    video.onloadedmetadata = () => {
      URL.revokeObjectURL(url);
      resolve(video.duration);
    };
    video.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("Could not read video"));
    };
    video.src = url;
  });
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/video.test.ts`
Expected: PASS (2 tests)

- [ ] **Step 5: Commit**

```bash
git add Frontend/src/lib/video.ts Frontend/src/__tests__/video.test.ts
git commit -m "feat: video duration helper + MAX_VIDEO_SECONDS"
```

---

### Task 2: `VideoDropzone` component

**Files:**
- Create: `Frontend/src/components/games/VideoDropzone.tsx`
- Test: `Frontend/src/__tests__/VideoDropzone.test.tsx`

**Interfaces:**
- Consumes: `getVideoDuration`, `MAX_VIDEO_SECONDS` (Task 1).
- Produces: `VideoDropzone({ onValidFile, onError, fileName, disabled })`.

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/VideoDropzone.test.tsx`:

```tsx
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";

vi.mock("@/lib/video", () => ({
  MAX_VIDEO_SECONDS: 25,
  getVideoDuration: vi.fn(),
}));

import { getVideoDuration } from "@/lib/video";
import VideoDropzone from "@/components/games/VideoDropzone";

const mockDuration = getVideoDuration as unknown as ReturnType<typeof vi.fn>;
const file = () => new File(["x"], "clip.mov", { type: "video/quicktime" });

function selectFile(container: HTMLElement, f: File) {
  const input = container.querySelector('input[type="file"]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [f] } });
}

describe("VideoDropzone", () => {
  beforeEach(() => mockDuration.mockReset());

  it("shows the prompt when empty and the filename when set", () => {
    const { rerender } = render(
      <VideoDropzone fileName={null} onValidFile={() => {}} onError={() => {}} />
    );
    expect(screen.getByText(/drag & drop a video/i)).toBeInTheDocument();
    rerender(<VideoDropzone fileName="clip.mov" onValidFile={() => {}} onError={() => {}} />);
    expect(screen.getByText("clip.mov")).toBeInTheDocument();
  });

  it("accepts a video within the limit", async () => {
    mockDuration.mockResolvedValue(10);
    const onValidFile = vi.fn();
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={onValidFile} onError={onError} />
    );
    const f = file();
    selectFile(container, f);
    await waitFor(() => expect(onValidFile).toHaveBeenCalledWith(f));
    expect(onError).not.toHaveBeenCalled();
  });

  it("rejects a video longer than 25s", async () => {
    mockDuration.mockResolvedValue(30);
    const onValidFile = vi.fn();
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={onValidFile} onError={onError} />
    );
    selectFile(container, file());
    await waitFor(() =>
      expect(onError).toHaveBeenCalledWith("This video is too long — videos must be 25 seconds or less.")
    );
    expect(onValidFile).not.toHaveBeenCalled();
  });

  it("rejects an unreadable file (NaN duration)", async () => {
    mockDuration.mockResolvedValue(NaN);
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={() => {}} onError={onError} />
    );
    selectFile(container, file());
    await waitFor(() => expect(onError).toHaveBeenCalledWith("Please select a valid video file."));
  });

  it("rejects when reading the video throws", async () => {
    mockDuration.mockRejectedValue(new Error("boom"));
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={() => {}} onError={onError} />
    );
    selectFile(container, file());
    await waitFor(() => expect(onError).toHaveBeenCalledWith("Please select a valid video file."));
  });

  it("toggles drag-active styling on drag over", () => {
    render(<VideoDropzone fileName={null} onValidFile={() => {}} onError={() => {}} />);
    const zone = screen.getByTestId("dropzone");
    expect(zone).toHaveAttribute("data-drag-active", "false");
    fireEvent.dragEnter(zone);
    expect(zone).toHaveAttribute("data-drag-active", "true");
    fireEvent.dragLeave(zone);
    expect(zone).toHaveAttribute("data-drag-active", "false");
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/VideoDropzone.test.tsx`
Expected: FAIL — component module missing.

- [ ] **Step 3: Create the component**

Create `Frontend/src/components/games/VideoDropzone.tsx`:

```tsx
"use client";
import { useRef, useState } from "react";
import { getVideoDuration, MAX_VIDEO_SECONDS } from "@/lib/video";

interface Props {
  onValidFile: (file: File) => void;
  onError: (msg: string) => void;
  fileName: string | null;
  disabled?: boolean;
}

export default function VideoDropzone({ onValidFile, onError, fileName, disabled }: Props) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [dragActive, setDragActive] = useState(false);

  async function handleFile(f: File) {
    try {
      const seconds = await getVideoDuration(f);
      if (Number.isNaN(seconds)) {
        onError("Please select a valid video file.");
        return;
      }
      if (seconds > MAX_VIDEO_SECONDS) {
        onError("This video is too long — videos must be 25 seconds or less.");
        return;
      }
      onValidFile(f);
    } catch {
      onError("Please select a valid video file.");
    }
  }

  return (
    <div>
      <div
        data-testid="dropzone"
        data-drag-active={dragActive}
        onClick={() => { if (!disabled) inputRef.current?.click(); }}
        onDragEnter={(e) => { e.preventDefault(); if (!disabled) setDragActive(true); }}
        onDragOver={(e) => { e.preventDefault(); if (!disabled) setDragActive(true); }}
        onDragLeave={(e) => { e.preventDefault(); setDragActive(false); }}
        onDrop={(e) => {
          e.preventDefault();
          setDragActive(false);
          if (disabled) return;
          const f = e.dataTransfer.files?.[0];
          if (f) handleFile(f);
        }}
        className={`aspect-square w-full max-w-xs mx-auto flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed cursor-pointer transition-colors ${
          dragActive ? "border-accent bg-surface-2" : "border-border bg-surface hover:bg-surface-2/50"
        } ${disabled ? "opacity-50 pointer-events-none" : ""}`}
      >
        <span className="text-3xl">🎬</span>
        {fileName ? (
          <span className="text-sm text-text px-3 text-center break-all">{fileName}</span>
        ) : (
          <span className="text-sm text-muted px-3 text-center">Drag &amp; drop a video here, or click to browse</span>
        )}
      </div>
      <input
        ref={inputRef}
        type="file"
        accept="video/*,.mov"
        className="hidden"
        onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
      />
    </div>
  );
}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/VideoDropzone.test.tsx`
Expected: PASS (6 tests)

- [ ] **Step 5: Commit**

```bash
git add Frontend/src/components/games/VideoDropzone.tsx Frontend/src/__tests__/VideoDropzone.test.tsx
git commit -m "feat: VideoDropzone with drag-drop + 25s duration validation"
```

---

### Task 3: Wire VideoDropzone into the upload page

**Files:**
- Modify: `Frontend/src/app/(app)/games/upload/page.tsx`
- Test: `Frontend/src/__tests__/UploadPage.test.tsx`

**Interfaces:**
- Consumes: `VideoDropzone` (Task 2).

- [ ] **Step 1: Write the failing test**

Create `Frontend/src/__tests__/UploadPage.test.tsx`:

```tsx
import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ getToken: async () => "tok" }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

import UploadPage from "@/app/(app)/games/upload/page";

describe("UploadPage", () => {
  it("renders the drag-and-drop zone and no plain file input", () => {
    const { container } = render(<UploadPage />);
    expect(screen.getByText(/drag & drop a video/i)).toBeInTheDocument();
    // the only file input is the hidden one inside the dropzone
    expect(container.querySelectorAll('input[type="file"]').length).toBe(1);
    expect(screen.getByPlaceholderText(/vs Rivals/i)).toBeInTheDocument();
  });
});
```

- [ ] **Step 2: Run test to verify it fails**

Run: `cd Frontend && npx vitest run src/__tests__/UploadPage.test.tsx`
Expected: FAIL — no "drag & drop" text (page still uses the plain input).

- [ ] **Step 3: Wire the dropzone into the page**

In `Frontend/src/app/(app)/games/upload/page.tsx`:

Change the react import (drop `useRef`, keep `useState`):
```tsx
import { useState } from "react";
```

Add the import:
```tsx
import VideoDropzone from "@/components/games/VideoDropzone";
```

Remove the `const fileRef = useRef<HTMLInputElement>(null);` line.

Replace the entire `Video file` block:
```tsx
        <div>
          <label className="block text-sm font-medium text-muted mb-1">Video file (.mov or .mp4)</label>
          <input
            ref={fileRef}
            type="file"
            accept="video/*,.mov"
            className="block w-full text-sm text-muted file:mr-4 file:py-2 file:px-4 file:rounded-lg file:border-0 file:text-sm file:font-semibold file:bg-surface-2 file:text-accent hover:file:bg-surface-2/70"
            onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            required
          />
        </div>
```
with:
```tsx
        <div>
          <label className="block text-sm font-medium text-muted mb-1">Video (25 seconds max)</label>
          <VideoDropzone
            fileName={file?.name ?? null}
            disabled={stage === "uploading" || stage === "creating"}
            onValidFile={(f) => { setFile(f); setError(null); }}
            onError={(msg) => { setFile(null); setError(msg || null); }}
          />
        </div>
```

- [ ] **Step 4: Run test to verify it passes**

Run: `cd Frontend && npx vitest run src/__tests__/UploadPage.test.tsx`
Expected: PASS

- [ ] **Step 5: Typecheck + full suite**

Run: `cd Frontend && npx tsc --noEmit && npx vitest run`
Expected: tsc clean (no unused `useRef`/`fileRef`); all tests pass.

- [ ] **Step 6: Commit**

```bash
git add "Frontend/src/app/(app)/games/upload/page.tsx" Frontend/src/__tests__/UploadPage.test.tsx
git commit -m "feat: use VideoDropzone on the upload page"
```

---

## Notes for the implementer

- The submit button already `disabled`s while uploading/creating and `handleSubmit`
  early-returns when `!file`, so a rejected (too-long/invalid) file — which leaves
  `file` null — cannot be submitted.
- The valid path calls only `onValidFile` (which clears the page error); the
  component does not call `onError("")`, keeping the callbacks single-purpose.
- Remove the now-unused `useRef` import and `fileRef` from the page or tsc will
  flag them.
