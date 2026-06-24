import Link from "next/link";
import type { Game } from "@/lib/types";

const STATUS_STYLES: Record<Game["status"], string> = {
  ready:      "bg-green-100 text-green-700",
  processing: "bg-yellow-100 text-yellow-700",
  uploading:  "bg-blue-100 text-blue-700",
  failed:     "bg-red-100 text-red-700",
};

export default function GameCard({ game }: { game: Game }) {
  return (
    <Link href={`/games/${game.id}`} className="block rounded-xl border border-gray-200 bg-white p-4 shadow-sm hover:shadow-md transition">
      <div className="aspect-video bg-gray-100 rounded-lg mb-3 flex items-center justify-center text-4xl">
        🏀
      </div>
      <h3 className="font-semibold text-gray-900 truncate">{game.title}</h3>
      <div className="mt-2 flex items-center justify-between">
        <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${STATUS_STYLES[game.status]}`}>
          {game.status}
        </span>
        <span className="text-xs text-gray-400">
          {new Date(game.created_at).toLocaleDateString()}
        </span>
      </div>
    </Link>
  );
}
