import type {
  Team, TeamMember, Game, Clip, Comment, PlaybackUrls, UploadUrlResponse,
} from "./types";

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function apiFetch<T = unknown>(
  path: string,
  options: RequestInit = {},
  token?: string,
): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...options.headers,
    },
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({})) as { error?: string };
    throw new Error(err.error ?? `HTTP ${res.status}`);
  }
  if (res.status === 204 || res.headers.get("content-length") === "0") {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

// ── Team ──────────────────────────────────────────────────────────────────────

export const getTeam = (token: string) =>
  apiFetch<Team>("/team", {}, token);

export const createTeam = (token: string, body: { name: string; slug: string }) =>
  apiFetch<Team>("/teams", { method: "POST", body: JSON.stringify(body) }, token);

export const updateTeam = (token: string, body: { name?: string; slug?: string }) =>
  apiFetch<Team>("/team", { method: "PATCH", body: JSON.stringify(body) }, token);

export const listMembers = (token: string) =>
  apiFetch<TeamMember[]>("/team/members", {}, token);

export const updateMemberRole = (token: string, userId: string, role: string) =>
  apiFetch<TeamMember>(`/team/members/${userId}`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  }, token);

export const removeMember = (token: string, userId: string) =>
  apiFetch<void>(`/team/members/${userId}`, { method: "DELETE" }, token);

export const sendInvite = (token: string, email: string, role: string) =>
  apiFetch<{ status: string }>("/team/invites", {
    method: "POST",
    body: JSON.stringify({ email, role }),
  }, token);

// ── Games ─────────────────────────────────────────────────────────────────────

export const listGames = (token: string) =>
  apiFetch<Game[]>("/games", {}, token);

export const getGame = (token: string, gameId: string) =>
  apiFetch<Game>(`/games/${gameId}`, {}, token);

export const getUploadUrl = (token: string, filename: string) =>
  apiFetch<UploadUrlResponse>("/games/upload-url", {
    method: "POST",
    body: JSON.stringify({ filename }),
  }, token);

export const createGame = (
  token: string,
  body: { title: string; source_video_key: string; recorded_at?: string },
) => apiFetch<Game>("/games", { method: "POST", body: JSON.stringify(body) }, token);

export const getPlaybackUrls = (token: string, gameId: string) =>
  apiFetch<PlaybackUrls>(`/games/${gameId}/playback-url`, {}, token);

export const deleteGame = (token: string, gameId: string) =>
  apiFetch<void>(`/games/${gameId}`, { method: "DELETE" }, token);

// ── Clips ─────────────────────────────────────────────────────────────────────

export const listClips = (token: string, gameId: string) =>
  apiFetch<Clip[]>(`/games/${gameId}/clips`, {}, token);

export const createClip = (
  token: string,
  gameId: string,
  body: { title: string; start_time: number; end_time: number },
) => apiFetch<Clip>(`/games/${gameId}/clips`, {
  method: "POST",
  body: JSON.stringify(body),
}, token);

export const deleteClip = (token: string, clipId: string) =>
  apiFetch<void>(`/clips/${clipId}`, { method: "DELETE" }, token);

// ── Comments ──────────────────────────────────────────────────────────────────

export const listComments = (token: string, gameId: string) =>
  apiFetch<Comment[]>(`/games/${gameId}/comments`, {}, token);

export const createComment = (
  token: string,
  gameId: string,
  body: { body: string; clip_id?: string; timestamp_ref?: number },
) => apiFetch<Comment>(`/games/${gameId}/comments`, {
  method: "POST",
  body: JSON.stringify(body),
}, token);

export const deleteComment = (token: string, commentId: string) =>
  apiFetch<void>(`/comments/${commentId}`, { method: "DELETE" }, token);

export const toggleReaction = (token: string, commentId: string, emoji: string) =>
  apiFetch<Comment>(`/comments/${commentId}/reactions`, {
    method: "POST",
    body: JSON.stringify({ emoji }),
  }, token);
