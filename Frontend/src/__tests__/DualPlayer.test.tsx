import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { usePlayerStore } from "@/store/player";

// react-player renders nothing meaningful in jsdom — mock it
vi.mock("react-player", () => ({
  default: ({ url, "data-testid": testId }: { url: string; "data-testid"?: string }) => (
    <div data-testid={testId ?? "player"}>{url}</div>
  ),
}));

// ClipBar uses Clerk + React Query — mock it to isolate DualPlayer
vi.mock("@/components/games/ClipBar", () => ({
  default: () => <div data-testid="clip-bar" />,
}));

import DualPlayer from "@/components/games/DualPlayer";

beforeEach(() => {
  usePlayerStore.setState({ currentTime: 0 });
});

describe("DualPlayer", () => {
  it("renders two players", () => {
    render(<DualPlayer sourceUrl="http://example.com/source.mov" outputUrl="http://example.com/output.mp4" gameId="g1" />);
    expect(screen.getByTestId("camera-player")).toBeInTheDocument();
    expect(screen.getByTestId("court-player")).toBeInTheDocument();
  });

  it("shows both video URLs", () => {
    render(<DualPlayer sourceUrl="http://example.com/source.mov" outputUrl="http://example.com/output.mp4" gameId="g1" />);
    expect(screen.getByText("http://example.com/source.mov")).toBeInTheDocument();
    expect(screen.getByText("http://example.com/output.mp4")).toBeInTheDocument();
  });
});
