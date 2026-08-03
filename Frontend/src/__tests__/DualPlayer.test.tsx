import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import { usePlayerStore } from "@/store/player";

// Unified react-player mock: renders the passed data-testid + url text (for the
// render/URL checks) and exposes data-playing (for the play-button check).
vi.mock("react-player", () => ({
  default: ({ url, playing, "data-testid": testId }: { url: string; playing?: boolean; "data-testid"?: string }) => (
    <div data-testid={testId ?? "player"} data-playing={String(!!playing)}>{url}</div>
  ),
}));
// ClipBar uses Clerk + React Query — mock it to isolate DualPlayer.
vi.mock("@/components/games/ClipBar", () => ({ default: () => <div data-testid="clip-bar" /> }));

import DualPlayer, { driftsBeyond } from "@/components/games/DualPlayer";

describe("driftsBeyond", () => {
  it("is false within the sync threshold", () => {
    expect(driftsBeyond(5.0, 5.2)).toBe(false); // 0.2s
    expect(driftsBeyond(5.0, 5.0)).toBe(false);
    expect(driftsBeyond(5.0, 5.3)).toBe(false); // exactly at 0.3 threshold, not beyond
  });

  it("is true when drift exceeds the threshold", () => {
    expect(driftsBeyond(5.0, 5.5)).toBe(true); // 0.5s
    expect(driftsBeyond(10.0, 2.0)).toBe(true);
  });
});

describe("DualPlayer", () => {
  beforeEach(() => usePlayerStore.setState({ playing: false, currentTime: 0 }));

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

  it("play button toggles playing on both players", () => {
    render(<DualPlayer sourceUrl="s" outputUrl="o" gameId="g1" />);
    const players = () => [screen.getByTestId("camera-player"), screen.getByTestId("court-player")];
    expect(players().every((p) => p.getAttribute("data-playing") === "false")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: /play/i }));

    expect(players().every((p) => p.getAttribute("data-playing") === "true")).toBe(true);
  });
});
