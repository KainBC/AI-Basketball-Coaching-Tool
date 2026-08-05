"use client";
import { useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useQuery } from "@tanstack/react-query";
import { listGames } from "@/lib/api";
import GameCard from "@/components/games/GameCard";
import PageHeader from "@/components/layout/PageHeader";
import Link from "next/link";

export default function DashboardPage() {
  const { getToken } = useAuth();
  const [query, setQuery] = useState("");

  const { data: games = [], isLoading, error } = useQuery({
    queryKey: ["games"],
    queryFn: async () => {
      const token = await getToken();
      return listGames(token!);
    },
  });

  const filtered = games.filter((g) =>
    g.title.toLowerCase().includes(query.trim().toLowerCase())
  );

  return (
    <div>
      <PageHeader title="Dashboard" />
      <div className="flex items-center justify-between gap-4 mb-4">
        <h2 className="text-lg text-text">My Videos</h2>
        <div className="flex items-center gap-3">
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search my videos…"
            aria-label="Search my videos"
            className="border border-border bg-surface-2 text-text rounded-lg px-3 py-1.5 text-sm w-56 focus:outline-none focus:ring-2 focus:ring-accent"
          />
          <Link
            href="/games/upload"
            className="text-sm text-accent hover:text-accent-hover transition-colors whitespace-nowrap"
          >
            + New Play
          </Link>
        </div>
      </div>
      {isLoading ? (
        <div className="text-muted">Loading games…</div>
      ) : error ? (
        <div className="text-red-300">Could not load games: {(error as Error).message}</div>
      ) : games.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="font-medium">No games yet — upload your first Hudl clip.</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="text-center py-16 text-muted">
          <p className="font-medium">No videos match your search.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {filtered.map((game) => <GameCard key={game.id} game={game} />)}
        </div>
      )}
    </div>
  );
}
