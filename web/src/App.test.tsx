import { fireEvent, render, screen } from "@testing-library/react";
import App from "./App";
import report from "../public/data/report.json";

afterEach(() => vi.restoreAllMocks());

describe("console", () => {
  it("loads, then shows the chart, scoreboard, launches and claims", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(report)));
    render(<App />);
    expect(screen.getByRole("status")).toBeTruthy();
    expect(await screen.findByRole("group", { name: "Answer engine" })).toBeTruthy();
    expect(screen.getByText(/Claims: 16 of 17 held/)).toBeTruthy();
    expect(screen.getAllByText(/placebo/).length).toBeGreaterThan(0);
    const second = screen.getAllByRole("button")[1];
    fireEvent.click(second);
    expect(second.getAttribute("aria-pressed")).toBe("true");
  });

  it("says what to do when results are missing", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("x", { status: 404 }));
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/returned 404/);
  });
});
