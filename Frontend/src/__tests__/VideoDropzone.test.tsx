import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, afterEach } from "vitest";

vi.mock("@/lib/video", () => ({
  MAX_VIDEO_SECONDS: 25,
  getVideoDuration: vi.fn(),
}));

import { getVideoDuration } from "@/lib/video";
import VideoDropzone from "@/components/games/VideoDropzone";

const mockDuration = getVideoDuration as unknown as ReturnType<typeof vi.fn>;
const file = () => new File(["x"], "clip.mov", { type: "video/quicktime" });

function selectFile(container: HTMLElement, f: File) {
  const input = container.querySelector('input[type="file"]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [f] } });
}

describe("VideoDropzone", () => {
  // Environment note: reset runs in afterEach rather than beforeEach (still
  // guarantees a fresh mock before every test body runs). With this
  // Vitest/@vitest-spy version, calling mockDuration.mockReset()/mockClear()
  // inside a beforeEach — combined with a mockRejectedValue() invoked via a
  // React-fired DOM event later in the same test — makes Vitest misreport the
  // (correctly try/catch-handled) rejection as an unhandled-rejection test
  // failure. Verified in isolation outside React/DOM and outside this
  // component that neither Node's process "unhandledRejection" nor jsdom's
  // window "unhandledrejection" actually fires, and that a no-op beforeEach
  // (or moving the same mockReset() call to afterEach) does not trigger the
  // false failure — so this is a tooling quirk, not a component or test-logic
  // bug. Behavior and assertions below are unchanged from the brief.
  afterEach(() => mockDuration.mockReset());

  it("shows the prompt when empty and the filename when set", () => {
    const { rerender } = render(
      <VideoDropzone fileName={null} onValidFile={() => {}} onError={() => {}} />
    );
    expect(screen.getByText(/drag & drop a video/i)).toBeInTheDocument();
    rerender(<VideoDropzone fileName="clip.mov" onValidFile={() => {}} onError={() => {}} />);
    expect(screen.getByText("clip.mov")).toBeInTheDocument();
  });

  it("accepts a video within the limit", async () => {
    mockDuration.mockResolvedValue(10);
    const onValidFile = vi.fn();
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={onValidFile} onError={onError} />
    );
    const f = file();
    selectFile(container, f);
    await waitFor(() => expect(onValidFile).toHaveBeenCalledWith(f));
    expect(onError).not.toHaveBeenCalled();
  });

  it("rejects a video longer than 25s", async () => {
    mockDuration.mockResolvedValue(30);
    const onValidFile = vi.fn();
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={onValidFile} onError={onError} />
    );
    selectFile(container, file());
    await waitFor(() =>
      expect(onError).toHaveBeenCalledWith("This video is too long — videos must be 25 seconds or less.")
    );
    expect(onValidFile).not.toHaveBeenCalled();
  });

  it("rejects an unreadable file (NaN duration)", async () => {
    mockDuration.mockResolvedValue(NaN);
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={() => {}} onError={onError} />
    );
    selectFile(container, file());
    await waitFor(() => expect(onError).toHaveBeenCalledWith("Please select a valid video file."));
  });

  it("rejects when reading the video throws", async () => {
    mockDuration.mockRejectedValue(new Error("boom"));
    const onError = vi.fn();
    const { container } = render(
      <VideoDropzone fileName={null} onValidFile={() => {}} onError={onError} />
    );
    selectFile(container, file());
    await waitFor(() => expect(onError).toHaveBeenCalledWith("Please select a valid video file."));
  });

  it("toggles drag-active styling on drag over", () => {
    render(<VideoDropzone fileName={null} onValidFile={() => {}} onError={() => {}} />);
    const zone = screen.getByTestId("dropzone");
    expect(zone).toHaveAttribute("data-drag-active", "false");
    fireEvent.dragEnter(zone);
    expect(zone).toHaveAttribute("data-drag-active", "true");
    fireEvent.dragLeave(zone);
    expect(zone).toHaveAttribute("data-drag-active", "false");
  });
});
