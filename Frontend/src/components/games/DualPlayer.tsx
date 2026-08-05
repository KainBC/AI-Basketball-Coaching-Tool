"use client";
import { useCallback, useRef, useState } from "react";
import ReactPlayer from "react-player";
import { usePlayerStore } from "@/store/player";
import ClipBar from "./ClipBar";

interface Props {
  sourceUrl: string;
  outputUrl: string;
  gameId: string;
}

// Max tolerated drift (seconds) between the two players before we re-sync the
// follower. Small enough to look synced, large enough to avoid constant
// micro-seeks that would stutter playback.
const SYNC_THRESHOLD = 0.3;

export function driftsBeyond(a: number, b: number, threshold = SYNC_THRESHOLD): boolean {
  return Math.abs(a - b) > threshold;
}

export default function DualPlayer({ sourceUrl, outputUrl, gameId }: Props) {
  const { currentTime, playing, seek, setCurrentTime, togglePlay, setPlaying } = usePlayerStore();
  const sourceRef = useRef<ReactPlayer>(null);
  const courtRef = useRef<ReactPlayer>(null);
  const isSeeking = useRef(false);
  const [duration, setDuration] = useState(0);

  // The source (camera) player is the single master: it drives currentTime and
  // continuously re-syncs the court player. Two independent <video> elements
  // drift during playback, so we correct on every progress tick, not just on
  // explicit seeks. The court player has no onProgress so it never fights the
  // master for currentTime.
  const onSourceProgress = useCallback(({ playedSeconds }: { playedSeconds: number }) => {
    if (isSeeking.current) return;
    setCurrentTime(playedSeconds);
    const courtTime = courtRef.current?.getCurrentTime?.();
    if (typeof courtTime === "number" && driftsBeyond(courtTime, playedSeconds)) {
      courtRef.current?.seekTo(playedSeconds, "seconds");
    }
  }, [setCurrentTime]);

  const handleSeek = useCallback((t: number) => {
    const clamped = Math.max(0, t);
    isSeeking.current = true;
    seek(clamped);
    sourceRef.current?.seekTo(clamped, "seconds");
    courtRef.current?.seekTo(clamped, "seconds");
    setTimeout(() => { isSeeking.current = false; }, 300);
  }, [seek]);

  const sharedProps = {
    width: "100%", height: "100%", controls: false, playing,
    onEnded: () => setPlaying(false), progressInterval: 250,
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-4">
        <div className="relative aspect-video bg-black rounded-xl overflow-hidden border border-border">
          <ReactPlayer ref={sourceRef} url={sourceUrl} data-testid="camera-player" onProgress={onSourceProgress} onDuration={setDuration} {...sharedProps} />
          <div className="absolute top-2 left-2 text-xs bg-black/60 text-text px-2 py-0.5 rounded">Camera</div>
        </div>
        <div className="relative aspect-video bg-black rounded-xl overflow-hidden border border-border">
          <ReactPlayer ref={courtRef} url={outputUrl} data-testid="court-player" {...sharedProps} />
          <div className="absolute top-2 left-2 text-xs bg-black/60 text-text px-2 py-0.5 rounded">Top-Down</div>
        </div>
      </div>

      <div className="flex items-center gap-4">
        <button
          onClick={togglePlay}
          className="flex flex-col items-center text-muted hover:text-accent transition-colors"
          aria-label={playing ? "Pause" : "Play"}
        >
          <span className="text-xl">{playing ? "❚❚" : "►"}</span>
          <span className="text-[10px]">{playing ? "Pause" : "Play"}</span>
        </button>
        <button
          onClick={() => handleSeek(currentTime - 10)}
          className="flex flex-col items-center text-muted hover:text-accent transition-colors"
          aria-label="Back 10 seconds"
        >
          <span className="text-xl">←</span>
          <span className="text-[10px]">Prev</span>
        </button>
        <div className="flex-1">
          <ClipBar currentTime={currentTime} onSeek={handleSeek} gameId={gameId} sourceRef={sourceRef} courtRef={courtRef} duration={duration} />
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
