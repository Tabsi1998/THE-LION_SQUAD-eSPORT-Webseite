import { render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Strichlisten für die Kasse (#2616): Finanzen allein kommt hier hinein - alle Events mit Strichliste und ihre Summen.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/pages/admin/event/EventTallyPanel", () => ({ EventTallyPanel: ({ eventId }) => <div data-testid="panel">{eventId}</div> }));

const { default: AdminTalliesPage } = await import("./AdminTalliesPage");

beforeEach(() => vi.clearAllMocks());

function show(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/admin/strichlisten" element={<AdminTalliesPage />} />
        <Route path="/admin/strichlisten/:id" element={<AdminTalliesPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

test("die Übersicht nennt je Event Gesamt und offen und führt zur Kasse des Events", async () => {
  apiMock.get.mockResolvedValue({ data: { can_manage: false, events: [
    { id: "e1", name: "Silvesterparty", start_date: "2026-12-31T16:00:00Z", closed: false, total_cents: 3950, paid_cents: 2550, open_cents: 1400, marks: 12 },
  ] } });
  show("/admin/strichlisten");
  const row = await screen.findByTestId("tallies-row-e1");
  expect(row).toHaveTextContent("Silvesterparty");
  expect(row).toHaveTextContent("Gesamt 39,50 €");
  expect(row).toHaveTextContent("offen 14,00 €");
  expect(row).toHaveAttribute("href", "/admin/strichlisten/e1");
});

test("ohne Strichliste ein Satz; je Event die Verwaltung", async () => {
  apiMock.get.mockResolvedValue({ data: { events: [] } });
  show("/admin/strichlisten");
  expect(await screen.findByTestId("tallies-empty")).toBeInTheDocument();
  show("/admin/strichlisten/e1");
  expect(screen.getByTestId("panel")).toHaveTextContent("e1");
});

test("Lagerbuchungen (#2655): offene und fehlgeschlagene stehen in der Zeile - ohne nichts", async () => {
  apiMock.get.mockResolvedValue({ data: { events: [
    { id: "e1", name: "Silvesterparty", closed: false, total_cents: 700, open_cents: 700, marks: 2, stock_pending: 2, stock_failed: 1 },
    { id: "e2", name: "Sommerfest", closed: true, total_cents: 0, open_cents: 0, marks: 0, stock_pending: 0, stock_failed: 0 },
  ] } });
  show("/admin/strichlisten");
  expect(await screen.findByTestId("tallies-stock-e1")).toHaveTextContent("Lager: 2 offen · 1 fehlgeschlagen");
  expect(screen.queryByTestId("tallies-stock-e2")).toBeNull();
});
