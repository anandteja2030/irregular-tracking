import { afterEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AppRoutes } from "../App";
import { ApiHealthProvider } from "../app/ApiHealthProvider";

const HEALTH = { status: "ok", version: "1.0.0", uptime_s: 12 };

const ZONE = {
  id: "vault",
  name: "vault",
  camera: "",
  type: "restricted",
  restricted: true,
  allowed_classes: ["person"],
  allowed_roles: [],
  access_rule: "none",
  dwell_seconds: 5,
  severity: "critical",
  cooldown_seconds: 0,
  entry_rules: { alert: true },
  exit_rules: { alert: true },
  enabled: true,
  description: "Vault door",
  rect: [0.1, 0.1, 0.4, 0.4],
  polygon: [],
  created_ts: null,
  updated_ts: null,
};

function json(body: unknown, status = 200) {
  return Promise.resolve(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}

function renderZones(fetchMock: ReturnType<typeof vi.fn>) {
  vi.stubGlobal("fetch", fetchMock);
  return render(
    <MemoryRouter initialEntries={["/zones"]}>
      <ApiHealthProvider>
        <AppRoutes />
      </ApiHealthProvider>
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("zone control", () => {
  it("lists configured zones and creates a new one", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/health")) return json(HEALTH);
      if (url.endsWith("/zones") && (init?.method ?? "GET") === "GET") {
        return json({ count: 1, zones: [ZONE], active_profile: null });
      }
      if (url.endsWith("/zones") && init?.method === "POST") {
        return json({ zone: { ...ZONE, id: "lobby", name: "lobby" } }, 201);
      }
      return json({});
    });
    renderZones(fetchMock);

    expect(
      await screen.findByRole("heading", {
        level: 1,
        name: "Restricted areas and monitored zones",
      }),
    ).toBeTruthy();
    expect(await screen.findByText("vault")).toBeTruthy();
    expect(document.querySelector(".zone-card__meta")?.textContent).toContain(
      "rect",
    );

    fireEvent.change(screen.getByLabelText("Zone name"), {
      target: { value: "lobby" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Create zone" }));

    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/zones"),
        expect.objectContaining({ method: "POST" }),
      ),
    );
    expect(await screen.findByText("Zone lobby created.")).toBeTruthy();
  });

  it("edits, disables and deletes a zone", async () => {
    const fetchMock = vi.fn((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.endsWith("/health")) return json(HEALTH);
      if (url.endsWith("/zones") && (init?.method ?? "GET") === "GET") {
        return json({ count: 1, zones: [ZONE], active_profile: null });
      }
      if (url.includes("/zones/vault") && init?.method === "PUT") {
        return json({ zone: { ...ZONE, enabled: false } });
      }
      if (url.includes("/zones/vault") && init?.method === "DELETE") {
        return json({ deleted: true, id: "vault" });
      }
      return json({});
    });
    renderZones(fetchMock);

    fireEvent.click(await screen.findByRole("button", { name: "Edit vault" }));
    expect(
      (screen.getByLabelText("Zone name") as HTMLInputElement).value,
    ).toBe("vault");
    fireEvent.click(screen.getByRole("button", { name: "Save zone" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/zones/vault"),
        expect.objectContaining({ method: "PUT" }),
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "Disable vault" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/zones/vault"),
        expect.objectContaining({ method: "PUT" }),
      ),
    );

    fireEvent.click(screen.getByRole("button", { name: "Delete vault" }));
    await waitFor(() =>
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/zones/vault"),
        expect.objectContaining({ method: "DELETE" }),
      ),
    );
  });
});
