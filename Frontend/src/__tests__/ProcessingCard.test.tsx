import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import ProcessingCard from "@/components/games/ProcessingCard";

// Mock next/navigation so useRouter() doesn't throw outside App Router
vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: vi.fn() }),
}));

// jsdom has no WebSocket — stub it so the useEffect doesn't crash
vi.stubGlobal("WebSocket", class {
  onmessage: ((ev: { data: string }) => void) | null = null;
  close() {}
} as unknown);

describe("ProcessingCard", () => {
  it("shows processing status", () => {
    render(<ProcessingCard status="processing" errorMessage={null} gameId="g1" apiUrl="http://localhost:8000" token="tok" />);
    expect(screen.getByText(/processing/i)).toBeInTheDocument();
  });

  it("shows error message when status is failed", () => {
    render(<ProcessingCard status="failed" errorMessage="Pipeline crashed" gameId="g1" apiUrl="http://localhost:8000" token="tok" />);
    expect(screen.getByText("Pipeline crashed")).toBeInTheDocument();
  });

  it("shows uploading status", () => {
    render(<ProcessingCard status="uploading" errorMessage={null} gameId="g1" apiUrl="http://localhost:8000" token="tok" />);
    expect(screen.getByText(/uploading/i)).toBeInTheDocument();
  });

  it("shows a determinate progress bar when processing with progress", () => {
    render(<ProcessingCard status="processing" errorMessage={null} gameId="g1" apiUrl="http://localhost:8000" token="tok" progress={0.42} />);
    expect(screen.getByText("42%")).toBeInTheDocument();
    expect(screen.getByTestId("progress-fill")).toHaveStyle({ width: "42%" });
  });

  it("shows spinner (no percent) when processing without progress", () => {
    render(<ProcessingCard status="processing" errorMessage={null} gameId="g1" apiUrl="http://localhost:8000" token="tok" progress={null} />);
    expect(screen.queryByTestId("progress-fill")).not.toBeInTheDocument();
  });
});
