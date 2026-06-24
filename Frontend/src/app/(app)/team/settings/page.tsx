"use client";
import { useState } from "react";
import { useAuth } from "@clerk/nextjs";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { getTeam, updateTeam, listMembers, sendInvite, updateMemberRole, removeMember } from "@/lib/api";

export default function TeamSettingsPage() {
  const { getToken } = useAuth();
  const qc = useQueryClient();
  const [tab, setTab] = useState<"general" | "members">("general");
  const [name, setName] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("coach");

  useQuery({
    queryKey: ["team"],
    queryFn: async () => { const t = await getTeam(await getToken() ?? ""); setName(t.name); return t; },
  });

  const { data: members = [] } = useQuery({
    queryKey: ["members"],
    queryFn: async () => listMembers(await getToken() ?? ""),
  });

  const saveTeam = useMutation({
    mutationFn: async () => updateTeam(await getToken() ?? "", { name }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["team"] }),
  });

  const invite = useMutation({
    mutationFn: async () => sendInvite(await getToken() ?? "", inviteEmail, inviteRole),
    onSuccess: () => { setInviteEmail(""); qc.invalidateQueries({ queryKey: ["members"] }); },
  });

  const changeRole = useMutation({
    mutationFn: async ({ userId, role }: { userId: string; role: string }) =>
      updateMemberRole(await getToken() ?? "", userId, role),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members"] }),
  });

  const remove = useMutation({
    mutationFn: async (userId: string) => removeMember(await getToken() ?? "", userId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["members"] }),
  });

  return (
    <div className="max-w-2xl">
      <h1 className="text-2xl font-bold mb-6">Team Settings</h1>
      <div className="flex gap-4 border-b border-gray-200 mb-6">
        {(["general", "members"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`pb-2 text-sm font-medium capitalize border-b-2 transition ${
              tab === t ? "border-indigo-600 text-indigo-600" : "border-transparent text-gray-500 hover:text-gray-700"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "general" && (
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 mb-1">Team name</label>
            <input
              className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </div>
          <button
            onClick={() => saveTeam.mutate()}
            disabled={saveTeam.isPending}
            className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50"
          >
            {saveTeam.isPending ? "Saving…" : "Save changes"}
          </button>
        </div>
      )}

      {tab === "members" && (
        <div className="space-y-6">
          <div className="space-y-2">
            {members.map((m) => (
              <div key={m.user_id} className="flex items-center justify-between bg-white border border-gray-200 rounded-lg px-4 py-3">
                <span className="text-sm font-mono text-gray-600">{m.user_id.slice(0, 16)}…</span>
                <div className="flex items-center gap-2">
                  <select
                    value={m.role}
                    onChange={(e) => changeRole.mutate({ userId: m.user_id, role: e.target.value })}
                    className="text-xs border border-gray-200 rounded px-2 py-1"
                  >
                    <option value="admin">admin</option>
                    <option value="coach">coach</option>
                    <option value="player">player</option>
                  </select>
                  <button
                    onClick={() => remove.mutate(m.user_id)}
                    className="text-xs text-red-400 hover:text-red-600"
                  >
                    Remove
                  </button>
                </div>
              </div>
            ))}
          </div>
          <div className="border-t border-gray-100 pt-4 space-y-3">
            <h3 className="text-sm font-semibold">Invite someone</h3>
            <div className="flex gap-2">
              <input
                className="flex-1 border border-gray-300 rounded-lg px-3 py-2 text-sm"
                placeholder="Email address"
                type="email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
              />
              <select
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value)}
                className="border border-gray-300 rounded-lg px-3 py-2 text-sm"
              >
                <option value="coach">Coach</option>
                <option value="player">Player</option>
                <option value="admin">Admin</option>
              </select>
              <button
                onClick={() => invite.mutate()}
                disabled={invite.isPending || inviteEmail.trim() === ""}
                className="px-4 py-2 bg-indigo-600 text-white rounded-lg text-sm font-medium hover:bg-indigo-700 transition disabled:opacity-50"
              >
                {invite.isPending ? "Sending…" : "Invite"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
