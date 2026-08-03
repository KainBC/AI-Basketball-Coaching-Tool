"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

interface Props {
  status: "uploading" | "processing" | "failed";
  errorMessage: string | null;
  gameId: string;
  apiUrl: string;
  token: string;
  progress?: number | null;
}

const STATUS_LABEL: Record<Props["status"], string> = {
  uploading:  "Uploading…",
  processing: "Processing…",
  failed:     "Processing failed",
};

export default function ProcessingCard({ status, errorMessage, gameId, apiUrl, token, progress }: Props) {
  const router = useRouter();

  useEffect(() => {
    if (status === "failed") return;
    const wsBase = apiUrl.replace(/^http/, "ws");
    const ws = new WebSocket(`${wsBase}/games/${gameId}/status?token=${encodeURIComponent(token)}`);
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data) as { type: string };
      if (msg.type === "job_complete") {
        router.refresh();
      }
    };
    return () => ws.close();
  }, [gameId, apiUrl, token, status, router]);

  const showBar = status === "processing" && typeof progress === "number" && progress > 0;
  const pct = Math.min(100, Math.round((progress ?? 0) * 100));

  return (
    <div className="rounded-2xl border border-border bg-surface p-8 text-center shadow-sm max-w-md mx-auto mt-16">
      <div className="flex justify-center mb-4">
        {status === "failed" ? (
          <div className="w-10 h-10 rounded-full bg-red-500/20 border-2 border-red-400" />
        ) : showBar ? null : (
          <div className="w-10 h-10 rounded-full border-4 border-surface-2 border-t-accent animate-spin" />
        )}
      </div>
      <h2 className="text-lg font-semibold text-text mb-2">{STATUS_LABEL[status]}</h2>
      {showBar && (
        <div className="mt-4">
          <div className="flex justify-end text-xs text-muted mb-1">
            <span>{pct}%</span>
          </div>
          <div className="w-full bg-surface-2 rounded-full h-2">
            <div
              data-testid="progress-fill"
              className="bg-accent h-2 rounded-full transition-all"
              style={{ width: `${pct}%` }}
            />
          </div>
        </div>
      )}
      {status === "failed" && errorMessage && (
        <p className="text-sm text-red-300 mb-4">{errorMessage}</p>
      )}
      {status !== "failed" && !showBar && (
        <p className="text-sm text-muted">The video is being processed. This usually takes a few minutes.</p>
      )}
    </div>
  );
}
