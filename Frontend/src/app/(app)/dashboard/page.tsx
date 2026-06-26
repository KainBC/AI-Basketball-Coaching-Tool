"use client";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { listGames } from "@/lib/api";
import GameCard from "@/components/games/GameCard";
import PageHeader from "@/components/layout/PageHeader";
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

  return (
    <div>
      <PageHeader title="Dashboard" />
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg text-text">My Videos</h2>
        <Link href="/games/upload" className="text-sm text-accent hover:text-accent-hover transition-colors">
          + New Play
        </Link>
      </div>
      {isLoading ? (
        <div className="text-muted">Loading games…</div>
      ) : error ? (
        <div className="text-red-300">Could not load games: {(error as Error).message}</div>
      ) : games.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="text-5xl mb-4">🎬</p>
          <p className="font-medium">No games yet — upload your first Hudl clip.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {games.map((g) => <GameCard key={g.id} game={g} />)}
        </div>
      )}
    </div>
  );
}
