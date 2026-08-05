import { render, screen, fireEvent } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, it, expect, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ getToken: async () => "tok" }) }));

const g = (id: string, title: string) => ({
  id, team_id: "t", title, status: "ready",
  source_video_key: null, output_video_key: null, duration_seconds: null,
  progress: null, error_message: null, recorded_at: null,
  created_at: "2026-01-01T00:00:00Z",
});

vi.mock("@/lib/api", () => ({
  listGames: vi.fn(async () => [g("1", "vs Lakers"), g("2", "vs Bulls")]),
}));

import DashboardPage from "@/app/(app)/dashboard/page";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}>{ui}</QueryClientProvider>);
}

describe("Dashboard search", () => {
  it("filters games by title as you type", async () => {
    wrap(<DashboardPage />);
    expect(await screen.findByText("vs Lakers")).toBeInTheDocument();
    expect(screen.getByText("vs Bulls")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Search my videos"), { target: { value: "lak" } });

    expect(screen.getByText("vs Lakers")).toBeInTheDocument();
    expect(screen.queryByText("vs Bulls")).toBeNull();
  });

  it("shows a no-match message when nothing matches", async () => {
    wrap(<DashboardPage />);
    await screen.findByText("vs Lakers");
    fireEvent.change(screen.getByLabelText("Search my videos"), { target: { value: "zzz" } });
    expect(screen.getByText("No videos match your search.")).toBeInTheDocument();
  });
});
