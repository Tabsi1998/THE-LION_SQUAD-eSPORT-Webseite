import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Vorstands-Dashboard (#1694): Kacheln, Kurven mit Tabelle, Finanzen mit Grund, wenn sie fehlen, und das PDF auf Knopfdruck.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));

const { default: AdminBoardDashboardPage } = await import("./AdminBoardDashboardPage");

const TREND = [2022, 2023, 2024, 2025, 2026].map((year, index) => ({
  year, total: 5 + index, new: 1, left: 0, active_members: 2 + index, events: 1, visits: 10 * index, tournaments: 1,
  participations: 3 * index, hours: index + 0.5, shifts: index, helpers: 1,
}));

function view(overrides = {}) {
  return {
    year: 2026, years: [2026, 2025], stand: "16.12.2026", running: true, unknown_exit: 1, unknown_since: 2, filename: "jahresbericht-2026.pdf",
    tiles: { members: 9, members_new: 1, members_left: 0, active_now: 9, active_members: 6, events: 1, visits: 40, tournaments: 1,
             participations: 12, hours: 4.5, shifts: 4, helpers: 1, income: 125025, expenses: 30025, balance: 95000 },
    trend: TREND,
    finance: { status: "ok", text: "", transfers: 1, years: TREND.map((row) => ({ year: row.year, income: 125025, expenses: 30025, balance: 95000 })) },
    ...overrides,
  };
}

function renderPage() {
  return render(<MemoryRouter><AdminBoardDashboardPage /></MemoryRouter>);
}

beforeEach(() => {
  vi.clearAllMocks();
  globalThis.URL.createObjectURL = vi.fn(() => "blob:vorschau");
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.get.mockImplementation((path, options) => {
    if (path.endsWith("vorschau.png") || path.endsWith(".pdf")) return Promise.resolve({ data: new Blob(["x"]) });
    return Promise.resolve({ data: { ...view(), year: options?.params?.jahr || 2026 } });
  });
});

test("Kacheln, Kurven und Tabelle zeigen dieselben Zahlen", async () => {
  renderPage();
  expect(await screen.findByTestId("vorstand-tile-members")).toHaveTextContent("9");
  expect(screen.getByTestId("vorstand-tile-members")).toHaveTextContent("+1 zum Vorjahr");
  expect(screen.getByTestId("vorstand-tile-hours")).toHaveTextContent("4,5");
  expect(screen.getByTestId("vorstand-tile-income")).toHaveTextContent("1.250,25 €");
  expect(screen.getByTestId("vorstand-tile-balance")).toHaveTextContent("+950,00 €");
  expect(within(screen.getByTestId("vorstand-curve-members")).getByRole("img")).toHaveAttribute("aria-label", expect.stringContaining("2026: 9"));
  expect(screen.getByTestId("vorstand-curve-hours-point-2024")).toHaveTextContent("2024: 2,5");
  expect(screen.getByTestId("vorstand-row-2026")).toHaveTextContent("1.250,25 €");
  expect(screen.getByTestId("vorstand-unknown-exit")).toHaveTextContent("1 ehemaliges Mitglied hat kein bekanntes Austrittsdatum");
  expect(screen.getByTestId("vorstand-unknown-since")).toHaveTextContent("2 aktive Mitglieder haben kein bekanntes Eintrittsdatum");
  expect(await screen.findByTestId("vorstand-preview")).toHaveAttribute("src", "blob:vorschau");
});

test("ohne Dolibarr steht der Grund da, keine Null-Beträge", async () => {
  apiMock.get.mockImplementation((path) => {
    if (path.endsWith("vorschau.png")) return Promise.resolve({ data: new Blob(["x"]) });
    return Promise.resolve({ data: view({ finance: { status: "off", text: "Dolibarr ist nicht verbunden - Einnahmen und Ausgaben fehlen.", years: [] },
      tiles: { ...view().tiles, income: null, expenses: null, balance: null } }) });
  });
  renderPage();
  expect(await screen.findByTestId("vorstand-finance-note")).toHaveTextContent("Dolibarr ist nicht verbunden");
  expect(screen.queryByTestId("vorstand-tile-income")).toBeNull();
  expect(screen.queryByTestId("vorstand-curve-income")).toBeNull();
});

test("Jahr wählen lädt neu, PDF lädt den Jahresbericht des Jahres", async () => {
  const user = userEvent.setup();
  renderPage();
  await user.selectOptions(await screen.findByTestId("vorstand-year"), "2025");
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vorstand", { params: { jahr: 2025 } }));
  await user.click(await screen.findByTestId("vorstand-pdf"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vorstand/jahresbericht.pdf", { params: { jahr: 2025 }, responseType: "blob" }));
});

test("ein Fehler beim Laden wird genannt", async () => {
  apiMock.get.mockRejectedValue(new Error("x"));
  renderPage();
  expect(await screen.findByTestId("vorstand-error")).toHaveTextContent("Das Dashboard konnte nicht geladen werden.");
});
