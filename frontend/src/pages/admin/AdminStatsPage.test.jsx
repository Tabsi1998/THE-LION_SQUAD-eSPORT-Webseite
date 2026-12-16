import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Statistik (#3090, Teil 1): eigene Zahlen, Sponsoren, Uptime Kuma und Search Console - fehlt eine Quelle, steht es da.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));

const { default: AdminStatsPage } = await import("./AdminStatsPage");

const OWN = {
  members_active: 42, members_new: 3, accounts_total: 1234, accounts_new: 17, tournaments: 2, tournament_registrations: 40,
  registrations_new: 12, app_devices: 30, app_devices_active: 21, app_users: 25, app_by_platform: { android: 26, ios: 4 },
};

function overview(overrides = {}) {
  return {
    range: { start: "2026-11-16", end: "2026-12-15" },
    own: OWN,
    sponsors: { views: 200, clicks: 10, by_source: [{ source: "footer", label: "Fußzeile", views: 0, clicks: 10 }, { source: "event", label: "Event-Seite", views: 200, clicks: 0 }], top: [{ sponsor_id: "s1", name: "Bäckerei", views: 200, clicks: 10 }] },
    uptime_kuma: { status: { source: "uptime_kuma", state: "missing" }, monitors: [] },
    search_console: { status: { source: "search_console", state: "missing" }, summary: { clicks: 0, impressions: 0, ctr: null, position: null }, days: [] },
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: overview() });
  apiMock.post.mockResolvedValue({ data: { sources: {} } });
});

test("Vorstands-Übersicht mit eigenen Zahlen und Sponsoren, fehlende Quellen sagen es", async () => {
  render(<AdminStatsPage />);
  expect(await screen.findByTestId("stats-members")).toHaveTextContent("42");
  expect(screen.getByTestId("stats-members")).toHaveTextContent("3 neu im Zeitraum");
  expect(screen.getByTestId("stats-accounts-new")).toHaveTextContent(/1\s234 aktive Konten/);
  expect(screen.getByTestId("stats-app-active")).toHaveTextContent("21");
  expect(screen.getByTestId("stats-sponsor-clicks")).toHaveTextContent("Klickrate 5,0 %");
  expect(screen.getByTestId("stats-app-ios")).toHaveTextContent("iPhone");
  expect(screen.getByTestId("stats-sponsors-top")).toHaveTextContent("Bäckerei");
  expect(screen.getByTestId("stats-kuma-state")).toHaveTextContent("Nicht eingerichtet");
  expect(screen.getByTestId("stats-kuma-missing")).toHaveTextContent("STATS_UPTIME_KUMA_URL");
  expect(screen.getByTestId("stats-search-missing")).toHaveTextContent("STATS_SEARCH_CONSOLE_SITE");
  expect(screen.getByTestId("stats-uptime")).toHaveTextContent("–");
  expect(screen.getByTestId("stats-search-clicks")).toHaveTextContent("–");
});

test("verbundene Quellen zeigen Dienste, Suche und Suchbegriffe; ein Fehler steht über den alten Zahlen", async () => {
  apiMock.get.mockResolvedValue({ data: overview({
    uptime_kuma: {
      status: { state: "error", message: "Zeitüberschreitung.", detail: { monitors: [{ monitor: "Website", up: true }] } },
      monitors: [{ monitor: "Website", uptime: 0.9951, days: 3 }],
    },
    search_console: {
      status: { state: "ok", ok_at: "2026-12-15T05:05:00+00:00", detail: { top_queries: [{ query: "lion squad", clicks: 8, impressions: 50 }] } },
      summary: { clicks: 10, impressions: 400, ctr: 0.025, position: 10 }, days: [],
    },
  }) });
  render(<AdminStatsPage />);
  expect(await screen.findByTestId("stats-kuma-error")).toHaveTextContent("Zeitüberschreitung.");
  expect(screen.getByTestId("stats-kuma-monitors")).toHaveTextContent("erreichbar");
  expect(screen.getByTestId("stats-kuma-monitors")).toHaveTextContent("99,51 %");
  expect(screen.getByTestId("stats-uptime")).toHaveTextContent("99,51 %");
  expect(screen.getByTestId("stats-search-state")).toHaveTextContent("Verbunden");
  expect(screen.getByTestId("stats-search-ctr")).toHaveTextContent("2,5 %");
  expect(screen.getByTestId("stats-search-position")).toHaveTextContent("10,0");
  expect(screen.getByTestId("stats-search-queries")).toHaveTextContent("lion squad");
  expect(screen.getByTestId("stats-search-clicks")).toHaveTextContent("10");
});

test("Zeitraum wählen fragt den Server neu, Export und Abruf nehmen denselben Zeitraum", async () => {
  const user = userEvent.setup();
  render(<AdminStatsPage />);
  await screen.findByTestId("stats-members");
  await user.click(screen.getByTestId("stats-preset-7"));
  await waitFor(() => expect(apiMock.get).toHaveBeenLastCalledWith("/admin/statistik", { params: expect.objectContaining({ von: expect.any(String), bis: expect.any(String) }) }));
  const { von, bis } = apiMock.get.mock.calls.at(-1)[1].params;
  expect(screen.getByTestId("stats-export")).toHaveAttribute("href", `/api/admin/statistik/export.csv?von=${von}&bis=${bis}`);
  await user.click(screen.getByTestId("stats-refresh"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/statistik/abrufen"));
  expect(await screen.findByTestId("stats-notice")).toHaveTextContent("neu abgeholt");
});

test("scheitert das Laden, sagt die Seite es", async () => {
  apiMock.get.mockRejectedValue(new Error("kaputt"));
  render(<AdminStatsPage />);
  expect(await screen.findByTestId("stats-error")).toHaveTextContent("konnte nicht geladen werden");
});
