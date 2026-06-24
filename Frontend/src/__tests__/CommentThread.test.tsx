import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import type { Comment } from "@/lib/types";

vi.mock("@clerk/nextjs", () => ({
  useAuth: () => ({ getToken: async () => "mock-token" }),
}));
vi.mock("@tanstack/react-query", () => ({
  useQueryClient: () => ({ invalidateQueries: vi.fn() }),
  useQuery: () => ({ data: [] as Comment[], isLoading: false }),
  useMutation: () => ({ mutate: vi.fn(), isPending: false }),
}));
vi.mock("@/lib/api", () => ({
  listComments: vi.fn(),
  createComment: vi.fn().mockResolvedValue({}),
  toggleReaction: vi.fn().mockResolvedValue({}),
  deleteComment: vi.fn().mockResolvedValue(undefined),
}));

import CommentThread from "@/components/games/CommentThread";

describe("CommentThread", () => {
  it("renders post comment form", () => {
    render(<CommentThread gameId="g1" clipId={null} onSeek={vi.fn()} />);
    expect(screen.getByPlaceholderText(/add a comment/i)).toBeInTheDocument();
  });

  it("renders empty state when no comments", () => {
    render(<CommentThread gameId="g1" clipId={null} onSeek={vi.fn()} />);
    expect(screen.getByText(/no comments yet/i)).toBeInTheDocument();
  });
});
