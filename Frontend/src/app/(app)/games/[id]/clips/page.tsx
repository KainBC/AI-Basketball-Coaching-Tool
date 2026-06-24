import { auth } from "@clerk/nextjs/server";
import { listClips } from "@/lib/api";
import Link from "next/link";

export default async function ClipsPage({ params }: { params: { id: string } }) {
  const { getToken } = await auth();
  const token = await getToken();
  if (!token) return null;
  const clips = await listClips(token, params.id);

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-xl font-bold">Clips</h1>
        <Link href={`/games/${params.id}`} className="text-sm text-indigo-600 hover:underline">← Back to game</Link>
      </div>
      {clips.length === 0 ? (
        <div className="text-center py-16 text-gray-400">
          <p className="text-4xl mb-4">✂</p>
          <p>No clips yet — open the game and drag the clip bar to create one.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {clips.map((clip) => (
            <Link
              key={clip.id}
              href={`/games/${params.id}/clips/${clip.id}`}
              className="block rounded-xl border border-gray-200 bg-white p-4 hover:shadow-md transition"
            >
              <h3 className="font-semibold text-gray-900 mb-1">{clip.title}</h3>
              <p className="text-xs text-gray-500">
                {Math.floor(clip.start_time / 60)}:{String(Math.floor(clip.start_time % 60)).padStart(2, "0")}
                {" – "}
                {Math.floor(clip.end_time / 60)}:{String(Math.floor(clip.end_time % 60)).padStart(2, "0")}
              </p>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
