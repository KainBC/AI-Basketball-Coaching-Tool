import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import GameCard from "@/components/games/GameCard";
import type { Game } from "@/lib/types";

const baseGame: Game = {
  id: "g1",
  team_id: "t1",
  title: "vs Lakers",
  status: "ready",
  source_video_key: "uploads/raw/g.mov",
  output_video_key: "outputs/g1/animation.mp4",
  thumbnail_url: null,
  duration_seconds: 720,
  progress: null,
  error_message: null,
  recorded_at: null,
  created_at: "2026-06-20T10:00:00Z",
};

describe("GameCard", () => {
  it("renders game title", () => {
    render(<GameCard game={baseGame} />);
    expect(screen.getByText("vs Lakers")).toBeInTheDocument();
  });

  it("shows ready status pill", () => {
    render(<GameCard game={baseGame} />);
    expect(screen.getByText("ready")).toBeInTheDocument();
  });

  it("shows failed status pill for failed game", () => {
    render(<GameCard game={{ ...baseGame, status: "failed", error_message: "Pipeline crashed" }} />);
    expect(screen.getByText("failed")).toBeInTheDocument();
  });

  it("shows processing status pill for processing game", () => {
    render(<GameCard game={{ ...baseGame, status: "processing" }} />);
    expect(screen.getByText("processing")).toBeInTheDocument();
  });

  it("renders the thumbnail image when present", () => {
    render(<GameCard game={{ ...baseGame, thumbnail_url: "https://signed/thumb.jpg" }} />);
    const img = screen.getByRole("img");
    expect(img).toHaveAttribute("src", "https://signed/thumb.jpg");
  });

  it("renders no image when there is no thumbnail", () => {
    render(<GameCard game={{ ...baseGame, thumbnail_url: null }} />);
    expect(screen.queryByRole("img")).toBeNull();
  });
});
