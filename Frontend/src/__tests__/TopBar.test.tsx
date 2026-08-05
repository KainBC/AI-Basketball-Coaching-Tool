import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({
  UserButton: () => <div data-testid="user-button" />,
}));

import TopBar from "@/components/layout/TopBar";

describe("TopBar", () => {
  it("renders the account control", () => {
    render(<TopBar />);
    expect(screen.getByTestId("user-button")).toBeInTheDocument();
  });
});
