import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/dashboard" }));
vi.mock("@clerk/nextjs", () => ({
  useUser: () => ({ user: { firstName: "Kai" } }),
  UserButton: () => <div data-testid="user-button" />,
}));

import Sidebar from "@/components/layout/Sidebar";

describe("Sidebar", () => {
  it("shows nav links", () => {
    render(<Sidebar />);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
    expect(screen.getByText("Upload")).toBeInTheDocument();
  });

  it("no longer contains the account control (moved to TopBar)", () => {
    render(<Sidebar />);
    expect(screen.queryByTestId("user-button")).toBeNull();
  });
});
