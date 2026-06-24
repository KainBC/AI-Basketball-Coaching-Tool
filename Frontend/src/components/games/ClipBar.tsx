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
}

const DURATION = 600; // fallback duration in seconds

export default function ClipBar({ currentTime, onSeek, gameId }: Props) {
  const { getToken } = useAuth();
  const queryClient = useQueryClient();
  const [clipStart, setClipStart] = useState<number | null>(null);
  const [clipTitle, setClipTitle] = useState("");
  const [saving, setSaving] = useState(false);

  const isClipping = clipStart !== null;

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
    <div className="bg-white rounded-xl border border-gray-200 p-3 space-y-2">
      <div className="relative">
        {isClipping && (
          <div
            className="absolute top-1/2 -translate-y-1/2 h-2 bg-indigo-200 rounded"
            style={{
              left: `${(clipStart / DURATION) * 100}%`,
              width: `${((currentTime - clipStart) / DURATION) * 100}%`,
            }}
          />
        )}
        <input
          type="range"
          role="slider"
          min={0}
          max={DURATION}
          step={0.25}
          value={currentTime}
          onChange={(e) => onSeek(Number(e.target.value))}
          className="w-full h-2 appearance-none bg-gray-200 rounded cursor-pointer accent-indigo-600 relative z-10"
        />
      </div>
      <div className="flex items-center gap-2">
        {!isClipping ? (
          <button
            onClick={() => setClipStart(currentTime)}
            className="text-xs px-3 py-1 bg-indigo-100 text-indigo-700 rounded-full font-medium hover:bg-indigo-200 transition"
          >
            ✂ Start clip
          </button>
        ) : (
          <>
            <input
              className="flex-1 border border-gray-300 rounded px-2 py-1 text-xs"
              placeholder="Clip title"
              value={clipTitle}
              onChange={(e) => setClipTitle(e.target.value)}
            />
            <button
              onClick={saveClip}
              disabled={saving || clipTitle.trim() === ""}
              className="text-xs px-3 py-1 bg-indigo-600 text-white rounded-full font-medium hover:bg-indigo-700 transition disabled:opacity-50"
            >
              {saving ? "Saving…" : "Save clip"}
            </button>
            <button
              onClick={() => { setClipStart(null); setClipTitle(""); }}
              className="text-xs px-2 py-1 text-gray-400 hover:text-gray-600"
            >
              Cancel
            </button>
          </>
        )}
        <span className="ml-auto text-xs text-gray-400 tabular-nums">
          {Math.floor(currentTime / 60)}:{String(Math.floor(currentTime % 60)).padStart(2, "0")}
        </span>
      </div>
    </div>
  );
}
