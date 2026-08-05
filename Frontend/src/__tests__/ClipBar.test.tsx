import { render, screen, fireEvent } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

const mockRef = { current: null } as React.RefObject<null>;

vi.mock("@/lib/api", () => ({
  createClip: vi.fn().mockResolvedValue({ id: "c1", title: "Test", start_time: 10, end_time: 20 }),
}));
vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ getToken: async () => "mock-token" }),
}));
vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({ invalidateQueries: vi.fn() }),
}));

import ClipBar from "@/components/games/ClipBar";

describe("ClipBar", () => {
  it("renders seek bar", () => {
    render(<ClipBar currentTime={30} onSeek={vi.fn()} gameId="g1" sourceRef={mockRef as never} courtRef={mockRef as never} />);
    expect(screen.getByRole("slider")).toBeInTheDocument();
  });

  it("shows clip start button", () => {
    render(<ClipBar currentTime={30} onSeek={vi.fn()} gameId="g1" sourceRef={mockRef as never} courtRef={mockRef as never} />);
    expect(screen.getByText(/clip/i)).toBeInTheDocument();
  });

  it("calls onSeek when slider changes", () => {
    const onSeek = vi.fn();
    render(<ClipBar currentTime={0} onSeek={onSeek} gameId="g1" sourceRef={mockRef as never} courtRef={mockRef as never} />);
    const slider = screen.getByRole("slider");
    fireEvent.change(slider, { target: { value: "45" } });
    expect(onSeek).toHaveBeenCalledWith(45);
  });
});

describe("ClipBar duration", () => {
  it("uses the real duration for the slider max", () => {
    render(<ClipBar currentTime={0} onSeek={vi.fn()} gameId="g1" sourceRef={mockRef as never} courtRef={mockRef as never} duration={30} />);
    expect(screen.getByRole("slider")).toHaveAttribute("max", "30");
  });

  it("falls back to 600 when duration is 0/unset", () => {
    render(<ClipBar currentTime={0} onSeek={vi.fn()} gameId="g1" sourceRef={mockRef as never} courtRef={mockRef as never} duration={0} />);
    expect(screen.getByRole("slider")).toHaveAttribute("max", "600");
  });
});
