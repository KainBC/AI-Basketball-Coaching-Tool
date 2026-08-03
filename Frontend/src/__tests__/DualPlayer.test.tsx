import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, beforeEach, vi } from "vitest";
import DualPlayer from "@/components/games/DualPlayer";
import { usePlayerStore } from "@/store/player";

vi.mock("react-player", () => ({
  default: (props: { playing?: boolean }) => (
    <div data-testid="rp" data-playing={String(!!props.playing)} />
  ),
}));
vi.mock("@/components/games/ClipBar", () => ({ default: () => <div data-testid="clipbar" /> }));

describe("DualPlayer", () => {
  beforeEach(() => usePlayerStore.setState({ playing: false, currentTime: 0 }));

  it("play button toggles playing on both players", () => {
    render(<DualPlayer sourceUrl="s" outputUrl="o" gameId="g1" />);
    expect(screen.getAllByTestId("rp")).toHaveLength(2);
    expect(screen.getAllByTestId("rp").every((p) => p.getAttribute("data-playing") === "false")).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: /play/i }));

    expect(screen.getAllByTestId("rp").every((p) => p.getAttribute("data-playing") === "true")).toBe(true);
  });
});
