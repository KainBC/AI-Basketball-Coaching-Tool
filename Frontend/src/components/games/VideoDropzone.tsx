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
        role="button"
        tabIndex={disabled ? -1 : 0}
        onClick={() => { if (!disabled) inputRef.current?.click(); }}
        onKeyDown={(e) => { if (!disabled && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); inputRef.current?.click(); } }}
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
        onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); e.target.value = ""; }}
      />
    </div>
  );
}
