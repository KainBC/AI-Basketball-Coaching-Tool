"use client";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { getGame, getPlaybackUrls } from "@/lib/api";
import ProcessingCard from "@/components/games/ProcessingCard";
import DualPlayer from "@/components/games/DualPlayer";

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

  const { data: urls } = useQuery({
    queryKey: ["playback", params.id],
    queryFn: async () => getPlaybackUrls((await getToken()) ?? "", params.id),
    enabled: game?.status === "ready",
  });

  if (isLoading || !game) {
    return <div className="text-gray-500">Loading game…</div>;
  }

  if (game.status !== "ready") {
    if (!token) return <div className="text-gray-500">Loading…</div>;
    return (
      <ProcessingCard
        status={game.status as "uploading" | "processing" | "failed"}
        errorMessage={game.error_message}
        gameId={game.id}
        apiUrl={API_URL}
        token={token}
      />
    );
  }

  if (!urls) return <div className="text-gray-500">Loading playback…</div>;

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-xl font-bold">{game.title}</h1>
      </div>
      <DualPlayer
        sourceUrl={urls.source_url ?? ""}
        outputUrl={urls.output_url}
        gameId={game.id}
      />
    </div>
  );
}
