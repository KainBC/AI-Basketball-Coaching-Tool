"use client";
import { useState, useRef } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@clerk/nextjs";
import { getUploadUrl, createGame } from "@/lib/api";
import PageHeader from "@/components/layout/PageHeader";

export default function UploadPage() {
  const { getToken } = useAuth();
  const router = useRouter();
  const fileRef = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [progress, setProgress] = useState(0);
  const [stage, setStage] = useState<"idle" | "uploading" | "creating" | "done" | "error">("idle");
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setError(null);
    setStage("uploading");

    try {
      const token = await getToken();
      if (!token) throw new Error("Not signed in");

      // 1. Get presigned PUT URL
      const { url, key } = await getUploadUrl(token, file.name);

      // 2. Upload directly to R2 via XHR (supports progress events)
      await new Promise<void>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.upload.onprogress = (ev) => {
          if (ev.lengthComputable) setProgress(Math.round((ev.loaded / ev.total) * 100));
        };
        xhr.onload = () => (xhr.status < 300 ? resolve() : reject(new Error(`Upload failed: ${xhr.status}`)));
        xhr.onerror = () => reject(new Error("Network error during upload"));
        xhr.open("PUT", url);
        xhr.setRequestHeader("Content-Type", file.type || "video/quicktime");
        xhr.send(file);
      });

      // 3. Create game record + enqueue worker
      setStage("creating");
      const game = await createGame(token, { title, source_video_key: key });
      setStage("done");
      router.push(`/games/${game.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Upload failed");
      setStage("error");
    }
  }

  return (
    <div className="max-w-lg mx-auto mt-8">
      <PageHeader title="Upload game footage" />
      <form onSubmit={handleSubmit} className="space-y-5">
        <div>
          <label className="block text-sm font-medium text-muted mb-1">Game title</label>
          <input
            className="w-full border border-border bg-surface-2 text-text rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-accent"
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="vs Rivals — 2026-06-20"
            required
          />
        </div>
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
        {stage === "uploading" && (
          <div>
            <div className="flex justify-between text-xs text-muted mb-1">
              <span>Uploading…</span><span>{progress}%</span>
            </div>
            <div className="w-full bg-surface-2 rounded-full h-2">
              <div className="bg-accent h-2 rounded-full transition-all" style={{ width: `${progress}%` }} />
            </div>
          </div>
        )}
        {stage === "creating" && <p className="text-sm text-muted">Queueing for processing…</p>}
        {error && <p className="text-sm text-red-300">{error}</p>}
        <button
          type="submit"
          disabled={stage === "uploading" || stage === "creating"}
          className="w-full bg-accent text-white py-2 rounded-lg font-medium hover:bg-accent-hover transition disabled:opacity-50"
        >
          {stage === "uploading" ? `Uploading ${progress}%…` : stage === "creating" ? "Starting…" : "Upload & Process"}
        </button>
      </form>
    </div>
  );
}
