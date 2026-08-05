import Link from "next/link";
import type { Game } from "@/lib/types";

const STATUS_STYLES: Record<Game["status"], string> = {
  ready:      "bg-emerald-500/15 text-emerald-300",
  processing: "bg-amber-500/15 text-amber-300",
  uploading:  "bg-sky-500/15 text-sky-300",
  failed:     "bg-red-500/15 text-red-300",
};

export default function GameCard({ game }: { game: Game }) {
  return (
    <Link href={`/games/${game.id}`} className="block rounded-xl border border-border bg-surface p-4 transition hover:bg-surface-2">
      {game.thumbnail_url ? (
        <img src={game.thumbnail_url} alt="Game thumbnail" className="aspect-video w-full object-cover rounded-lg mb-3" />
      ) : (
        <div className="aspect-video bg-surface-2 rounded-lg mb-3" />
      )}
      <h3 className="font-medium text-text truncate">{game.title}</h3>
      <div className="mt-2 flex items-center justify-between">
        <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${STATUS_STYLES[game.status]}`}>
          {game.status}
        </span>
        <span className="text-xs text-muted">{new Date(game.created_at).toLocaleDateString()}</span>
      </div>
    </Link>
  );
}
