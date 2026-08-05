"use client";
import { useState } from "react";
import type { RefObject } from "react";
import { useAuth } from "@clerk/nextjs";
import { useQueryClient } from "@tanstack/react-query";
import { createClip } from "@/lib/api";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type PlayerRef = RefObject<any>;

interface Props {
  currentTime: number;
  onSeek: (t: number) => void;
  gameId: string;
  sourceRef: PlayerRef;
  courtRef: PlayerRef;
  duration?: number;
}

export default function ClipBar({ currentTime, onSeek, gameId, duration }: Props) {
  const { getToken } = useAuth();
  const queryClient = useQueryClient();
  const [clipStart, setClipStart] = useState<number | null>(null);
  const [clipTitle, setClipTitle] = useState("");
  const [saving, setSaving] = useState(false);

  const isClipping = clipStart !== null;
  const effective = duration && duration > 0 ? duration : 600;

  async function saveClip() {
    if (clipStart === null || clipTitle.trim() === "") return;
    const end = currentTime;
    if (end <= clipStart) return;
    setSaving(true);
    try {
      const token = await getToken();
      await createClip(token!, gameId, { title: clipTitle.trim(), start_time: clipStart, end_time: end });
      queryClient.invalidateQueries({ queryKey: ["clips", gameId] });
      setClipStart(null);
      setClipTitle("");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="bg-surface rounded-xl border border-border p-3 space-y-2">
      <div className="relative">
        {isClipping && (
          <div
            className="absolute top-1/2 -translate-y-1/2 h-2 bg-accent/40 rounded"
            style={{
              left: `${(clipStart / effective) * 100}%`,
              width: `${((currentTime - clipStart) / effective) * 100}%`,
            }}
          />
        )}
        <input
          type="range"
          role="slider"
          min={0}
          max={effective}
          step={0.25}
          value={currentTime}
          onChange={(e) => onSeek(Number(e.target.value))}
          className="w-full h-2 appearance-none bg-surface-2 rounded cursor-pointer accent-accent relative z-10"
        />
      </div>
      <div className="flex items-center gap-2">
        {!isClipping ? (
          <button
            onClick={() => setClipStart(currentTime)}
            className="text-xs px-3 py-1 bg-surface-2 text-accent rounded-full font-medium hover:bg-surface-2/70 transition"
          >
            Start clip
          </button>
        ) : (
          <>
            <input
              className="flex-1 border border-border bg-surface-2 text-text rounded px-2 py-1 text-xs"
              placeholder="Clip title"
              value={clipTitle}
              onChange={(e) => setClipTitle(e.target.value)}
            />
            <button
              onClick={saveClip}
              disabled={saving || clipTitle.trim() === ""}
              className="text-xs px-3 py-1 bg-accent text-bg rounded-full font-medium hover:bg-accent-hover transition disabled:opacity-50"
            >
              {saving ? "Saving…" : "Save clip"}
            </button>
            <button
              onClick={() => { setClipStart(null); setClipTitle(""); }}
              className="text-xs px-2 py-1 text-muted hover:text-text"
            >
              Cancel
            </button>
          </>
        )}
        <span className="ml-auto text-xs text-muted tabular-nums">
          {Math.floor(currentTime / 60)}:{String(Math.floor(currentTime % 60)).padStart(2, "0")}
        </span>
      </div>
    </div>
  );
}
