"use client";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { getGame, getPlaybackUrls } from "@/lib/api";
import ProcessingCard from "@/components/games/ProcessingCard";
import DualPlayer from "@/components/games/DualPlayer";
import PageHeader from "@/components/layout/PageHeader";
import DeleteVideoButton from "@/components/games/DeleteVideoButton";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export default function GameDetailPage({ params }: { params: { id: string } }) {
  const { getToken } = useAuth();
  const [token, setToken] = useState<string | null>(null);

  useEffect(() => {
    getToken().then((t) => setToken(t));
  }, [getToken]);

  const { data: game, isLoading } = useQuery({
    queryKey: ["game", params.id],
    queryFn: async () => getGame((await getToken()) ?? "", params.id),
    refetchInterval: (q) => (q.state.data?.status === "ready" ? false : 5000),
  });

  // Fetch the presigned playback URLs ONCE and keep them stable for the session.
  // Each fetch mints a new signed URL; if the URL prop changes, react-player
  // reloads the <video> and rewinds to 0 (e.g. on window refocus). Disabling
  // refetches keeps the URL — and thus playback position — stable. Presigned
  // URLs are valid for 1h, which covers a viewing session.
  const { data: urls } = useQuery({
    queryKey: ["playback", params.id],
    queryFn: async () => getPlaybackUrls((await getToken()) ?? "", params.id),
    enabled: game?.status === "ready",
    staleTime: Infinity,
    gcTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnMount: false,
    refetchOnReconnect: false,
  });

  if (isLoading || !game) {
    return <div className="text-muted">Loading game…</div>;
  }

  if (game.status !== "ready") {
    if (!token) return <div className="text-muted">Loading…</div>;
    return (
      <div>
        <div className="flex justify-end mb-3">
          <DeleteVideoButton gameId={game.id} />
        </div>
        <ProcessingCard
          status={game.status as "uploading" | "processing" | "failed"}
          errorMessage={game.error_message}
          gameId={game.id}
          apiUrl={API_URL}
          token={token}
          progress={game.progress}
        />
      </div>
    );
  }

  if (!urls) return <div className="text-muted">Loading playback…</div>;

  return (
    <div>
      <div className="flex items-center justify-between">
        <PageHeader title={game.title} />
        <DeleteVideoButton gameId={game.id} />
      </div>
      <DualPlayer
        sourceUrl={urls.source_url ?? ""}
        outputUrl={urls.output_url}
        gameId={game.id}
      />
    </div>
  );
}
