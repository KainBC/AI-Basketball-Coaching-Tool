import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi, beforeEach } from "vitest";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ userId: "user_admin", getToken: async () => "tok" }),
}));
vi.mock("@/lib/api", () => ({
  listMembers: vi.fn(),
  deleteGame: vi.fn(async () => undefined),
}));

import { listMembers, deleteGame } from "@/lib/api";
import DeleteVideoButton from "@/components/games/DeleteVideoButton";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

const admin = [{ id: "m1", team_id: "t", user_id: "user_admin", role: "admin" }];
const player = [{ id: "m1", team_id: "t", user_id: "user_admin", role: "player" }];

describe("DeleteVideoButton", () => {
  beforeEach(() => {
    push.mockClear();
    (deleteGame as unknown as ReturnType<typeof vi.fn>).mockClear();
  });

  it("lets an admin confirm-delete and redirects to the dashboard", async () => {
    (listMembers as unknown as ReturnType<typeof vi.fn>).mockResolvedValue(admin);
    wrap(<DeleteVideoButton gameId="g1" />);

    fireEvent.click(await screen.findByRole("button", { name: /delete video/i }));
    fireEvent.click(screen.getByRole("button", { name: /^delete$/i }));

    await waitFor(() => expect(deleteGame).toHaveBeenCalledWith("tok", "g1"));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/dashboard"));
  });

  it("renders nothing for a non-admin", async () => {
    (listMembers as unknown as ReturnType<typeof vi.fn>).mockResolvedValue(player);
    wrap(<DeleteVideoButton gameId="g1" />);
    // give the members query a tick to resolve
    await waitFor(() => expect(listMembers).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: /delete video/i })).toBeNull();
  });
});
