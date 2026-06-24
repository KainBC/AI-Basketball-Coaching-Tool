"use client";
import { useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { listComments, createComment, toggleReaction, deleteComment } from "@/lib/api";
import type { Comment } from "@/lib/types";

interface Props {
  gameId: string;
  clipId: string | null;
  onSeek: (t: number) => void;
}

function fmt(secs: number) {
  return `${Math.floor(secs / 60)}:${String(Math.floor(secs % 60)).padStart(2, "0")}`;
}

export default function CommentThread({ gameId, clipId, onSeek }: Props) {
  const { getToken } = useAuth();
  const queryClient = useQueryClient();
  const [body, setBody] = useState("");
  const [pinTime, setPinTime] = useState<number | null>(null);

  const { data: comments = [], isLoading } = useQuery<Comment[]>({
    queryKey: ["comments", gameId, clipId],
    queryFn: async () => listComments(await getToken() ?? "", gameId),
  });

  const addComment = useMutation({
    mutationFn: async () => {
      const token = await getToken();
      return createComment(token!, gameId, {
        body: body.trim(),
        clip_id: clipId ?? undefined,
        timestamp_ref: pinTime ?? undefined,
      });
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["comments", gameId] });
      setBody("");
      setPinTime(null);
    },
  });

  const react = useMutation({
    mutationFn: async ({ commentId, emoji }: { commentId: string; emoji: string }) => {
      const token = await getToken();
      return toggleReaction(token!, commentId, emoji);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["comments", gameId] }),
  });

  const remove = useMutation({
    mutationFn: async (commentId: string) => {
      const token = await getToken();
      return deleteComment(token!, commentId);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["comments", gameId] }),
  });

  return (
    <div className="flex flex-col h-full">
      <div className="flex-1 overflow-y-auto space-y-3 mb-3">
        {isLoading && <p className="text-sm text-gray-400">Loading…</p>}
        {!isLoading && comments.length === 0 && (
          <p className="text-sm text-gray-400 text-center py-8">No comments yet.</p>
        )}
        {comments.map((c) => (
          <div key={c.id} className="bg-white rounded-xl border border-gray-100 p-3 text-sm">
            <p className="text-gray-800">{c.body}</p>
            <div className="flex items-center gap-2 mt-2 flex-wrap">
              {c.timestamp_ref != null && (
                <button
                  onClick={() => onSeek(c.timestamp_ref!)}
                  className="text-xs text-indigo-600 font-mono hover:underline"
                >
                  ▶ {fmt(c.timestamp_ref)}
                </button>
              )}
              {["🔥", "👍", "💡"].map((emoji) => {
                const count = c.reactions.filter((r) => r.emoji === emoji).length;
                return (
                  <button
                    key={emoji}
                    onClick={() => react.mutate({ commentId: c.id, emoji })}
                    className={`text-xs px-2 py-0.5 rounded-full border transition ${
                      count > 0 ? "border-indigo-300 bg-indigo-50" : "border-gray-200 hover:border-gray-300"
                    }`}
                  >
                    {emoji}{count > 0 ? ` ${count}` : ""}
                  </button>
                );
              })}
              <button
                onClick={() => remove.mutate(c.id)}
                className="ml-auto text-xs text-gray-300 hover:text-red-400"
              >
                ✕
              </button>
            </div>
          </div>
        ))}
      </div>

      <div className="border-t border-gray-100 pt-3 space-y-2">
        {pinTime != null && (
          <div className="flex items-center gap-2 text-xs text-indigo-600">
            <span>📍 Pinned to {fmt(pinTime)}</span>
            <button onClick={() => setPinTime(null)} className="text-gray-400 hover:text-gray-600">✕</button>
          </div>
        )}
        <textarea
          className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500"
          rows={2}
          placeholder="Add a comment… (@ timestamp to pin)"
          value={body}
          onChange={(e) => setBody(e.target.value)}
        />
        <div className="flex gap-2">
          <button
            onClick={() => addComment.mutate()}
            disabled={body.trim() === "" || addComment.isPending}
            className="flex-1 bg-indigo-600 text-white py-1.5 rounded-lg text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50"
          >
            {addComment.isPending ? "Posting…" : "Post"}
          </button>
        </div>
      </div>
    </div>
  );
}
