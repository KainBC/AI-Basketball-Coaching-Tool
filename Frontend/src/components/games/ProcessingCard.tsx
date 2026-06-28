"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";

interface Props {
  status: "uploading" | "processing" | "failed";
  errorMessage: string | null;
  gameId: string;
  apiUrl: string;
  token: string;
}

const STATUS_LABEL: Record<Props["status"], string> = {
  uploading:  "Uploading…",
  processing: "Processing…",
  failed:     "Processing failed",
};

export default function ProcessingCard({ status, errorMessage, gameId, apiUrl, token }: Props) {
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

  return (
    <div className="rounded-2xl border border-border bg-surface p-8 text-center shadow-sm max-w-md mx-auto mt-16">
      <div className="flex justify-center mb-4">
        {status === "failed" ? (
          <div className="w-10 h-10 rounded-full bg-red-500/20 border-2 border-red-400" />
        ) : (
          <div className="w-10 h-10 rounded-full border-4 border-surface-2 border-t-accent animate-spin" />
        )}
      </div>
      <h2 className="text-lg font-semibold text-text mb-2">{STATUS_LABEL[status]}</h2>
      {status === "failed" && errorMessage && (
        <p className="text-sm text-red-300 mb-4">{errorMessage}</p>
      )}
      {status !== "failed" && (
        <p className="text-sm text-muted">The video is being processed. This usually takes a few minutes.</p>
      )}
    </div>
  );
}
