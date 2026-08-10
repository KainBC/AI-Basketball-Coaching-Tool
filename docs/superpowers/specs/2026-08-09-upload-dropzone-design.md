# Upload Drag-and-Drop + 25s Cap — Design

**Date:** 2026-08-09
**Branch:** `feat/upload-dropzone`
**Status:** Approved design, pending implementation plan

## Goal

Replace the plain file input on the upload screen with a **square drag-and-drop
zone**, and reject videos longer than **25 seconds** with a clear in-browser
prompt ("This video is too long — videos must be 25 seconds or less.").

## Key decisions (from brainstorming)

- **Client-side only** — duration is read in the browser via a `<video>`
  element; no server-side enforcement.
- **Native drag-and-drop** (HTML5 drag events + a hidden file input for
  click-to-browse); no new dependency.

## Changes

### `Frontend/src/lib/video.ts` (new)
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

### `Frontend/src/components/games/VideoDropzone.tsx` (new, `"use client"`)
- Props: `{ onValidFile: (file: File) => void; onError: (msg: string) => void; fileName: string | null; disabled?: boolean }`.
- Renders a **square** (`aspect-square`), dashed-border area that:
  - highlights while a file is dragged over (local `dragActive` state via
    `onDragEnter`/`onDragOver`/`onDragLeave`/`onDrop`);
  - opens a hidden `<input type="file" accept="video/*,.mov">` on click;
  - shows a prompt ("Drag & drop a video here, or click to browse") when
    `fileName` is null, else the `fileName`.
- On a file selected (drop or input change) — a shared `handleFile(file)`:
  ```ts
  try {
    const seconds = await getVideoDuration(file);
    if (Number.isNaN(seconds)) { onError("Please select a valid video file."); return; }
    if (seconds > MAX_VIDEO_SECONDS) {
      onError("This video is too long — videos must be 25 seconds or less.");
      return;
    }
    onError("");           // clear any prior error
    onValidFile(file);
  } catch {
    onError("Please select a valid video file.");
  }
  ```
- When `disabled`, drag/drop/click are no-ops.

### `Frontend/src/app/(app)/games/upload/page.tsx`
- Replace the `Video file` label + `<input type="file">` block with
  `<VideoDropzone fileName={file?.name ?? null} disabled={stage === "uploading" || stage === "creating"}
   onValidFile={(f) => { setFile(f); setError(null); }} onError={(msg) => { setFile(null); setError(msg || null); }} />`.
- Keep the title field, the upload/create flow, the progress bar, the error
  display (`{error && …}`), and the submit button (already `disabled` while
  uploading/creating; it also no-ops when `!file`).
- Remove the now-unused `fileRef`.

## Testing (Vitest + RTL, `Frontend/src/__tests__/`)

- **`MAX_VIDEO_SECONDS`**: equals `25`.
- **`VideoDropzone`** (mock `@/lib/video` so `getVideoDuration` is a `vi.fn`):
  - renders the prompt when `fileName` is null; renders the filename when set.
  - selecting a file via the hidden input with mocked duration `10` → calls
    `onValidFile` with the file and `onError("")`.
  - mocked duration `30` → calls `onError` with the "too long" message; does
    **not** call `onValidFile`.
  - mocked duration `NaN` (or the promise rejecting) → calls `onError` with the
    "valid video" message.
  - a drag-over event toggles the active styling (e.g. a `data-drag-active`
    attribute or class assertion).

## Out of scope
- Server-side duration enforcement (client-only per decision).
- Trimming/clipping a too-long video, or multi-file upload.
- Changing the R2 upload / `createGame` flow.

## Risks / notes
- **`getVideoDuration` is not unit-tested** — jsdom does not decode video, so the
  real metadata read is verified manually; the threshold/branch logic is fully
  covered via mocking `getVideoDuration` in the `VideoDropzone` tests.
- **Some containers report `Infinity`/`NaN` duration** on first
  `loadedmetadata`; `Number.isNaN` guards the NaN case → treated as an invalid
  file (safe). `Infinity` (rare, streamed) would exceed 25 → rejected as "too
  long"; acceptable.
