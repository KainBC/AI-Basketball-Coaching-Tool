import { describe, it, expect, vi, beforeEach } from "vitest";

function res204() {
  return {
    ok: true,
    status: 204,
    headers: { get: () => "0" },
    json: async () => { throw new Error("no body"); },
  };
}

describe("deleteGame / apiFetch 204", () => {
  beforeEach(() => vi.unstubAllGlobals());

  it("does not throw on a 204 response", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => res204()));
    const { deleteGame } = await import("@/lib/api");
    await expect(deleteGame("tok", "g1")).resolves.toBeUndefined();
  });

  it("issues a DELETE to /games/{id}", async () => {
    const fetchMock = vi.fn(async () => res204());
    vi.stubGlobal("fetch", fetchMock);
    const { deleteGame } = await import("@/lib/api");
    await deleteGame("tok", "g1");
    const [url, opts] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(String(url)).toContain("/games/g1");
    expect(opts.method).toBe("DELETE");
  });
});
