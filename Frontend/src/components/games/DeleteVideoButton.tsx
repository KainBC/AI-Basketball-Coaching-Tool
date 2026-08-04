"use client";
import { useState } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@clerk/nextjs";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listMembers, deleteGame } from "@/lib/api";

export default function DeleteVideoButton({ gameId }: { gameId: string }) {
  const { userId, getToken } = useAuth();
  const router = useRouter();
  const qc = useQueryClient();
  const [confirming, setConfirming] = useState(false);

  const { data: members } = useQuery({
    queryKey: ["members"],
    queryFn: async () => listMembers((await getToken()) ?? ""),
  });
  const isAdmin = !!members?.some((m) => m.user_id === userId && m.role === "admin");

  const del = useMutation({
    mutationFn: async () => deleteGame((await getToken()) ?? "", gameId),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["games"] });
      router.push("/dashboard");
    },
  });

  if (!isAdmin) return null;

  if (!confirming) {
    return (
      <button
        onClick={() => setConfirming(true)}
        className="text-sm text-red-300 hover:text-red-200 transition-colors"
      >
        Delete video
      </button>
    );
  }

  return (
    <div className="flex items-center gap-2 text-sm">
      <span className="text-muted">Delete this video?</span>
      <button
        onClick={() => del.mutate()}
        disabled={del.isPending}
        className="px-2 py-1 rounded bg-red-500/80 text-white hover:bg-red-500 transition disabled:opacity-50"
      >
        {del.isPending ? "Deleting…" : "Delete"}
      </button>
      <button
        onClick={() => setConfirming(false)}
        className="px-2 py-1 rounded text-muted hover:text-text"
      >
        Cancel
      </button>
      {del.isError && <span className="text-red-300">{(del.error as Error).message}</span>}
    </div>
  );
}
