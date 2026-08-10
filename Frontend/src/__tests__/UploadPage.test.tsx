import { render, screen } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";

vi.mock("@clerk/nextjs", () => ({ useAuth: () => ({ getToken: async () => "tok" }) }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

import UploadPage from "@/app/(app)/games/upload/page";

describe("UploadPage", () => {
  it("renders the drag-and-drop zone and no plain file input", () => {
    const { container } = render(<UploadPage />);
    expect(screen.getByText(/drag & drop a video/i)).toBeInTheDocument();
    // the only file input is the hidden one inside the dropzone
    expect(container.querySelectorAll('input[type="file"]').length).toBe(1);
    expect(screen.getByPlaceholderText(/vs Rivals/i)).toBeInTheDocument();
  });
});
