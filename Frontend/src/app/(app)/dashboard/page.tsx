"use client";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { listGames } from "@/lib/api";
import GameCard from "@/components/games/GameCard";
import Link from "next/link";

export default function DashboardPage() {
  const { getToken } = useAuth();

  const { data: games = [], isLoading, error } = useQuery({
    queryKey: ["games"],
    queryFn: async () => {
      const token = await getToken();
      return listGames(token!);
    },
  });

  if (isLoading) return <div className="text-gray-500">Loading games…</div>;
  if (error) return <div className="text-red-600">Could not load games: {(error as Error).message}</div>;

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">Dashboard</h1>
        <Link
          href="/games/upload"
          className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition"
        >
          + Upload game
        </Link>
      </div>
      {games.length === 0 ? (
        <div className="text-center py-16 text-gray-400">
          <p className="text-5xl mb-4">🎬</p>
          <p className="font-medium">No games yet — upload your first Hudl clip.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {games.map((g) => <GameCard key={g.id} game={g} />)}
        </div>
      )}
    </div>
  );
}
