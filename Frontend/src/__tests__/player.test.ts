import { describe, it, expect, beforeEach } from "vitest";
import { usePlayerStore } from "@/store/player";

beforeEach(() => {
  usePlayerStore.setState({ currentTime: 0 });
});

describe("usePlayerStore", () => {
  it("starts at time 0", () => {
    expect(usePlayerStore.getState().currentTime).toBe(0);
  });

  it("seek updates currentTime", () => {
    usePlayerStore.getState().seek(42.5);
    expect(usePlayerStore.getState().currentTime).toBe(42.5);
  });

  it("setCurrentTime updates currentTime", () => {
    usePlayerStore.getState().setCurrentTime(10.0);
    expect(usePlayerStore.getState().currentTime).toBe(10.0);
  });
});
