import { describe, it, expect, vi, beforeEach } from "vitest";

// Mock fetch globally
const mockFetch = vi.fn();
vi.stubGlobal("fetch", mockFetch);

beforeEach(() => {
  mockFetch.mockReset();
});

describe("apiFetch", () => {
  it("throws with error message on non-ok response", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: false,
      json: async () => ({ error: "Not a member of any team", code: "NOT_A_MEMBER" }),
    });
    const { apiFetch } = await import("@/lib/api");
    await expect(apiFetch("/team", {}, "tok")).rejects.toThrow("Not a member of any team");
  });

  it("returns parsed JSON on ok response", async () => {
    mockFetch.mockResolvedValueOnce({
      ok: true,
      json: async () => ({ id: "t1", name: "Wildcats", slug: "wildcats", created_at: "2026-01-01T00:00:00Z" }),
    });
    const { apiFetch } = await import("@/lib/api");
    const result = await apiFetch("/team", {}, "tok");
    expect((result as { name: string }).name).toBe("Wildcats");
  });
});
