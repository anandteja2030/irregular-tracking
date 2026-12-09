import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";
import { ApiHealthProvider } from "../app/ApiHealthProvider";

const HEALTH = { status: "ok", version: "1.0.0", uptime_s: 1234 };

const PURGED = {
  sessions: 2,
  events: 120,
  tracks: 4,
  points: 40,
  calibration: 1,
  labels: 0,
  runs: 2,
  artifacts: 3,
  uploads: 1,
  live_cancelled: 0,
};

function json(body: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

function baseFetch(options: { sessionTotal?: number; reset?: () => Promise<Response> } = {}) {
  const fetchMock = vi.fn((input: RequestInfo | URL) => {
    const url = String(input);
    if (url.endsWith("/health")) return json(HEALTH);
    if (url.includes("/jobs")) return json({ total: 0, count: 0, jobs: [] });
    if (url.includes("/sessions")) {
      return json({
        total: options.sessionTotal ?? 3,
        count: 0,
        limit: 100,
        offset: 0,
        sessions: [],
      });
    }
    if (url.endsWith("/admin/reset")) {
      return options.reset ? options.reset() : json({ purged: PURGED });
    }
    return json({});
  });
  return fetchMock;
}

function renderSettings(fetchMock: ReturnType<typeof vi.fn>) {
  vi.stubGlobal("fetch", fetchMock);
  return render(
    <MemoryRouter initialEntries={["/settings"]}>
      <ApiHealthProvider>
        <AppRoutes />
      </ApiHealthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("system settings", () => {
  it("shows only the clear-all-tracked-data section", async () => {
    renderSettings(baseFetch());

    expect(await screen.findByRole("heading", { level: 1, name: "System Settings" })).toBeTruthy();
    expect(await screen.findByText("Clear all tracked data")).toBeTruthy();
    await waitFor(() => expect(screen.getByText("3")).toBeTruthy());

    // The configuration editor, runtime health and storage panels are gone.
    expect(screen.queryByText("Runtime health")).toBeNull();
    expect(screen.queryByText("Engine configuration")).toBeNull();
    expect(screen.queryByText("Environment & storage")).toBeNull();
    expect(screen.queryByText("Upload & job limits")).toBeNull();
    expect(screen.queryByLabelText("Max age")).toBeNull();
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();

    // The end-to-end architecture reference sits at the bottom of the page.
    expect(screen.getByRole("heading", { name: "System architecture" })).toBeTruthy();
    expect(screen.getByText("Select detector")).toBeTruthy();
    expect(screen.getByText("YOLOv4-tiny")).toBeTruthy();
    expect(screen.getByText("HSV + contours")).toBeTruthy();
    expect(screen.getByText(/Normal \/ Suspicious \/ Irregular/)).toBeTruthy();
    expect(screen.getByText("React dashboard")).toBeTruthy();
  });

  it("requires confirmation, then reports exactly what the API purged", async () => {
    const fetchMock = baseFetch();
    renderSettings(fetchMock);

    fireEvent.click(await screen.findByRole("button", { name: "Clear all data" }));
    expect(screen.getByText(/Erase every persisted session and all retained media/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Yes, erase everything" }));

    expect(await screen.findByText(/Purge complete/)).toBeTruthy();
    expect(screen.getByText(/120 observations/)).toBeTruthy();
    expect(screen.getByText(/3 retained artifact sets/)).toBeTruthy();

    const resetCall = (fetchMock.mock.calls as [RequestInfo | URL, RequestInit?][]).find(([input]) =>
      String(input).endsWith("/admin/reset"),
    );
    expect(resetCall?.[1]?.method).toBe("POST");
    expect(screen.queryByRole("button", { name: "Yes, erase everything" })).toBeNull();
  });

  it("lets a pending purge be cancelled without calling the API", async () => {
    const fetchMock = baseFetch();
    renderSettings(fetchMock);

    fireEvent.click(await screen.findByRole("button", { name: "Clear all data" }));
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.queryByText(/Erase every persisted session and all retained media/)).toBeNull();
    const resetCalls = (fetchMock.mock.calls as [RequestInfo | URL, RequestInit?][]).filter(
      ([input]) => String(input).endsWith("/admin/reset"),
    );
    expect(resetCalls).toHaveLength(0);
    expect(screen.queryByText(/Purge complete/)).toBeNull();
  });

  it("surfaces a failed purge instead of claiming the store was cleared", async () => {
    renderSettings(
      baseFetch({ reset: () => json({ error: { code: "internal", message: "Store busy." } }, 500) }),
    );

    fireEvent.click(await screen.findByRole("button", { name: "Clear all data" }));
    fireEvent.click(screen.getByRole("button", { name: "Yes, erase everything" }));

    expect(await screen.findByText(/The purge failed/)).toBeTruthy();
    expect(screen.queryByText(/Purge complete/)).toBeNull();
  });
});
