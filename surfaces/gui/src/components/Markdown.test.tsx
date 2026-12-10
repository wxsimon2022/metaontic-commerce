import { afterEach, describe, expect, it, vi } from "vitest";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Markdown, OPEN_ARTIFACT_EVENT, OPEN_BOARD_EVENT } from "./Markdown";
import { readArtifact } from "../api";

vi.mock("../api", () => ({ readArtifact: vi.fn() }));

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

// §34 (UX-016): [Title](artifact:path) renders as a chip that opens the artifact viewer via
// a window event; ordinary links keep the open-externally treatment.
describe("Markdown artifact links", () => {
  it("renders an artifact: link as a chip and dispatches the open event with the path", () => {
    const seen: string[] = [];
    const listener = (e: Event) => seen.push((e as CustomEvent).detail.path);
    window.addEventListener(OPEN_ARTIFACT_EVENT, listener);

    render(<Markdown text="Done — [Semiconductor dashboard](artifact:reports/semi.html)" />);
    const chip = screen.getByTestId("artifact-chip");
    expect(chip.textContent).toContain("Semiconductor dashboard");
    expect(chip.textContent).toContain("semi.html"); // filename shown under the title
    fireEvent.click(chip);
    expect(seen).toEqual(["reports/semi.html"]);

    window.removeEventListener(OPEN_ARTIFACT_EVENT, listener);
  });

  it("ordinary links stay external and never become chips", () => {
    const { container } = render(<Markdown text="see [the docs](https://example.com)" />);
    expect(screen.queryByTestId("artifact-chip")).toBeNull();
    const a = container.querySelector("a")!;
    expect(a.getAttribute("target")).toBe("_blank");
    expect(a.getAttribute("href")).toBe("https://example.com");
  });

  it("chip title falls back to the filename when the link text is empty", () => {
    vi.spyOn(window, "dispatchEvent");
    render(<Markdown text="[](artifact:out/report.pdf)" />);
    expect(screen.getByTestId("artifact-chip").textContent).toContain("report.pdf");
  });

  it("dispatches a decoded Unicode filename", () => {
    const seen: string[] = [];
    const listener = (e: Event) => seen.push((e as CustomEvent).detail.path);
    window.addEventListener(OPEN_ARTIFACT_EVENT, listener);

    render(<Markdown text="[News](artifact:%E6%96%B0%E9%97%BB%E6%91%98%E8%A6%81.md)" />);
    fireEvent.click(screen.getByTestId("artifact-chip"));
    expect(seen).toEqual(["新闻摘要.md"]);

    window.removeEventListener(OPEN_ARTIFACT_EVENT, listener);
  });

  it("shows an image artifact inline without requiring a click", async () => {
    vi.mocked(readArtifact).mockResolvedValue({
      ok: true,
      path: "poster/out/poster.png",
      kind: "image",
      data_url: "data:image/png;base64,AAAA",
    });
    const seen: string[] = [];
    const listener = (e: Event) => seen.push((e as CustomEvent).detail.path);
    window.addEventListener(OPEN_ARTIFACT_EVENT, listener);

    render(
      <Markdown
        text="[Poster](artifact:poster/out/poster.png)"
        sessionId="session-1"
      />,
    );

    const preview = await screen.findByTestId("inline-artifact-image");
    const image = preview.querySelector("img")!;
    expect(image.getAttribute("src")).toBe("data:image/png;base64,AAAA");
    expect(screen.queryByTestId("artifact-chip")).toBeNull();
    fireEvent.click(preview.querySelector("button")!);
    expect(seen).toEqual(["poster/out/poster.png"]);

    window.removeEventListener(OPEN_ARTIFACT_EVENT, listener);
  });

  it("keeps non-image artifacts as chips even when a session is available", () => {
    render(<Markdown text="[Report](artifact:out/report.pdf)" sessionId="session-1" />);
    expect(screen.getByTestId("artifact-chip").textContent).toContain("report.pdf");
    expect(readArtifact).not.toHaveBeenCalled();
  });

  it("keeps an inline image mounted across parent re-renders", async () => {
    vi.mocked(readArtifact).mockResolvedValue({
      ok: true,
      path: "poster/out/stable.png",
      kind: "image",
      data_url: "data:image/png;base64,BBBB",
    });
    const { rerender } = render(
      <Markdown text="![Poster](artifact:poster/out/stable.png)" sessionId="session-stable" />,
    );
    const first = await screen.findByTestId("inline-artifact-image");
    expect(first.querySelector("img")?.getAttribute("src")).toBe("data:image/png;base64,BBBB");

    rerender(
      <Markdown text="![Poster](artifact:poster/out/stable.png)" sessionId="session-stable" />,
    );

    expect(screen.getByTestId("inline-artifact-image")).toBe(first);
    expect(readArtifact).toHaveBeenCalledTimes(1);
  });

  // Seventeenth pass: the lead's one-time board mention — [Board · 5 items](board:)
  // renders as an inline pill that opens the drawer on its Board section.
  it("renders a board: link as a pill and dispatches the open-board event", () => {
    let fired = 0;
    const listener = () => fired++;
    window.addEventListener(OPEN_BOARD_EVENT, listener);

    render(<Markdown text="Plan approved — [Board · 5 items](board:) if you want to watch." />);
    const chip = screen.getByTestId("board-chip");
    expect(chip.textContent).toContain("Board · 5 items");
    fireEvent.click(chip);
    expect(fired).toBe(1);

    window.removeEventListener(OPEN_BOARD_EVENT, listener);
  });
});
