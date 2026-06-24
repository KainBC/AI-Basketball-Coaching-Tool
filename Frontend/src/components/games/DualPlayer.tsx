"use client";
import { useCallback, useRef } from "react";
import ReactPlayerLib from "react-player";
import { usePlayerStore } from "@/store/player";
import ClipBar from "./ClipBar";

// react-player v2 ships as a ForwardRefExoticComponent; cast to any to avoid ref type mismatch
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const ReactPlayer = ReactPlayerLib as any;

interface Props {
  sourceUrl: string;
  outputUrl: string;
  gameId: string;
}

export default function DualPlayer({ sourceUrl, outputUrl, gameId }: Props) {
  const { currentTime, seek, setCurrentTime } = usePlayerStore();
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const sourceRef = useRef<any>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const courtRef  = useRef<any>(null);
  const isSeeking = useRef(false);

  const onProgress = useCallback(({ playedSeconds }: { playedSeconds: number }) => {
    if (!isSeeking.current) setCurrentTime(playedSeconds);
  }, [setCurrentTime]);

  const handleSeek = useCallback((t: number) => {
    isSeeking.current = true;
    seek(t);
    sourceRef.current?.seekTo(t, "seconds");
    courtRef.current?.seekTo(t, "seconds");
    setTimeout(() => { isSeeking.current = false; }, 300);
  }, [seek]);

  const sharedProps = {
    width: "100%",
    height: "100%",
    controls: false,
    onProgress,
    progressInterval: 250,
  };

  return (
    <div className="flex flex-col gap-3">
      <div className="grid grid-cols-2 gap-3">
        <div className="relative aspect-video bg-black rounded-xl overflow-hidden">
          <ReactPlayer ref={sourceRef} url={sourceUrl} data-testid="camera-player" {...sharedProps} />
          <div className="absolute top-2 left-2 text-xs bg-black/60 text-white px-2 py-0.5 rounded">Camera</div>
        </div>
        <div className="relative aspect-video bg-black rounded-xl overflow-hidden">
          <ReactPlayer ref={courtRef} url={outputUrl} data-testid="court-player" {...sharedProps} />
          <div className="absolute top-2 left-2 text-xs bg-black/60 text-white px-2 py-0.5 rounded">Top-Down</div>
        </div>
      </div>
      <ClipBar
        currentTime={currentTime}
        onSeek={handleSeek}
        gameId={gameId}
        sourceRef={sourceRef}
        courtRef={courtRef}
      />
    </div>
  );
}
