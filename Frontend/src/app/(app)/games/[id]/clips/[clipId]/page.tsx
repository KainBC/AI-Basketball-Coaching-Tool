"use client";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { getGame, getPlaybackUrls, listClips } from "@/lib/api";
import { usePlayerStore } from "@/store/player";
import CommentThread from "@/components/games/CommentThread";
import ReactPlayerLib from "react-player";

// react-player v2 ships as a ForwardRefExoticComponent; cast to any to avoid prop type mismatch
// eslint-disable-next-line @typescript-eslint/no-explicit-any
const ReactPlayer = ReactPlayerLib as any;

export default function ClipDetailPage({ params }: { params: { id: string; clipId: string } }) {
  const { getToken } = useAuth();
  const seek = usePlayerStore((s) => s.seek);

  const { data: game } = useQuery({
    queryKey: ["game", params.id],
    queryFn: async () => getGame(await getToken() ?? "", params.id),
  });
  const { data: urls } = useQuery({
    queryKey: ["playback", params.id],
    queryFn: async () => getPlaybackUrls(await getToken() ?? "", params.id),
    enabled: game?.status === "ready",
  });
  const { data: clips } = useQuery({
    queryKey: ["clips", params.id],
    queryFn: async () => listClips(await getToken() ?? "", params.id),
  });

  const clip = clips?.find((c) => c.id === params.clipId);
  if (!clip || !urls) return <div className="text-gray-400 p-8">Loading clip…</div>;

  const clippedUrl = `${urls.output_url}#t=${clip.start_time},${clip.end_time}`;

  return (
    <div className="grid grid-cols-3 gap-6 h-[calc(100vh-6rem)]">
      <div className="col-span-2 flex flex-col gap-4">
        <h2 className="font-bold text-lg">{clip.title}</h2>
        <div className="aspect-video bg-black rounded-xl overflow-hidden">
          <ReactPlayer url={clippedUrl} width="100%" height="100%" controls />
        </div>
      </div>
      <div className="overflow-hidden flex flex-col">
        <h3 className="font-semibold mb-3">Comments</h3>
        <div className="flex-1 overflow-hidden">
          <CommentThread gameId={params.id} clipId={params.clipId} onSeek={seek} />
        </div>
      </div>
    </div>
  );
}
