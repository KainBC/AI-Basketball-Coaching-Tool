import { describe, it, expect, beforeEach } from "vitest";
import { usePlayerStore } from "@/store/player";

describe("player store", () => {
  beforeEach(() => usePlayerStore.setState({ playing: false, currentTime: 0 }));

  it("togglePlay flips playing", () => {
    expect(usePlayerStore.getState().playing).toBe(false);
    usePlayerStore.getState().togglePlay();
    expect(usePlayerStore.getState().playing).toBe(true);
    usePlayerStore.getState().togglePlay();
    expect(usePlayerStore.getState().playing).toBe(false);
  });

  it("setPlaying sets playing", () => {
    usePlayerStore.getState().setPlaying(true);
    expect(usePlayerStore.getState().playing).toBe(true);
  });
});
