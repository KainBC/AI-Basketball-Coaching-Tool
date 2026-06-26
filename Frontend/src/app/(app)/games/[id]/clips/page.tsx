import { auth } from "@clerk/nextjs/server";
import { listClips } from "@/lib/api";
import Link from "next/link";
import PageHeader from "@/components/layout/PageHeader";

export default async function ClipsPage({ params }: { params: { id: string } }) {
  const { getToken } = await auth();
  const token = await getToken();
  if (!token) return null;
  const clips = await listClips(token, params.id);

  return (
    <div>
      <PageHeader title="Clips" />
      <Link href={`/games/${params.id}`} className="text-sm text-accent hover:text-accent-hover">← Back to game</Link>
      {clips.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="text-4xl mb-4">✂</p>
          <p>No clips yet — open the game and drag the clip bar to create one.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {clips.map((clip) => (
            <Link
              key={clip.id}
              href={`/games/${params.id}/clips/${clip.id}`}
              className="block rounded-xl border border-border bg-surface p-4 hover:bg-surface-2 transition"
            >
              <h3 className="font-semibold text-text mb-1">{clip.title}</h3>
              <p className="text-xs text-muted">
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
