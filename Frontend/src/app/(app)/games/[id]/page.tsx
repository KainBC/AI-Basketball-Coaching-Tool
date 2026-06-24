import { auth } from "@clerk/nextjs/server";
import { getGame, getPlaybackUrls } from "@/lib/api";
import ProcessingCard from "@/components/games/ProcessingCard";
import DualPlayer from "@/components/games/DualPlayer";

export default async function GameDetailPage({ params }: { params: { id: string } }) {
  const { getToken } = await auth();
  const token = await getToken();
  if (!token) return null;

  const game = await getGame(token, params.id);
  const apiUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

  if (game.status !== "ready") {
    return (
      <ProcessingCard
        status={game.status as "uploading" | "processing" | "failed"}
        errorMessage={game.error_message}
        gameId={game.id}
        apiUrl={apiUrl}
        token={token}
      />
    );
  }

  const { source_url, output_url } = await getPlaybackUrls(token, game.id);

  return (
    <div>
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-xl font-bold">{game.title}</h1>
      </div>
      <DualPlayer
        sourceUrl={source_url ?? ""}
        outputUrl={output_url}
        gameId={game.id}
      />
    </div>
  );
}
