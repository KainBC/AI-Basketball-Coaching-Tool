import { render, screen } from "@testing-library/react";
import { describe, it, expect } from "vitest";
import PageHeader from "@/components/layout/PageHeader";

describe("PageHeader", () => {
  it("renders the title", () => {
    render(<PageHeader title="Dashboard" />);
    expect(screen.getByText("Dashboard")).toBeInTheDocument();
  });

  it("does not render the global nav items", () => {
    render(<PageHeader title="Upload game footage" />);
    expect(screen.queryByText("Search My Videos")).toBeNull();
    expect(screen.queryByText("My Account")).toBeNull();
  });
});
