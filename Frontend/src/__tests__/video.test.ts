import { describe, it, expect } from "vitest";
import { MAX_VIDEO_SECONDS, getVideoDuration } from "@/lib/video";

describe("video helper", () => {
  it("caps at 25 seconds", () => {
    expect(MAX_VIDEO_SECONDS).toBe(25);
  });
  it("exports getVideoDuration", () => {
    expect(typeof getVideoDuration).toBe("function");
  });
});
