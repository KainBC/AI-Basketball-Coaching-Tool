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

const STATUS_ICON: Record<Props["status"], string> = {
  uploading:  "⬆",
  processing: "⚙",
  failed:     "✕",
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
    <div className="rounded-2xl border border-gray-200 bg-white p-8 text-center shadow-sm max-w-md mx-auto mt-16">
      <div className={`text-5xl mb-4 ${status === "failed" ? "text-red-500" : "animate-spin inline-block"}`}>
        {STATUS_ICON[status]}
      </div>
      <h2 className="text-lg font-semibold text-gray-900 mb-2">{STATUS_LABEL[status]}</h2>
      {status === "failed" && errorMessage && (
        <p className="text-sm text-red-600 mb-4">{errorMessage}</p>
      )}
      {status !== "failed" && (
        <p className="text-sm text-gray-500">The video is being processed. This usually takes a few minutes.</p>
      )}
    </div>
  );
}
