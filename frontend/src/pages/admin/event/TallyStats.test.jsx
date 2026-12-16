import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";

// Statistik der Getränke-Strichliste (#2633): Kennzahlen, Verbrauch, Verlauf je Stunde, je Person und Getränk, CSV.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const { TallyCompare, TallyStats } = await import("./TallyStats");

beforeEach(() => vi.clearAllMocks());

const stats = {
  event: { id: "e1", name: "Silvesterparty" },
  totals: { marks: 4, revoked: 1, total_cents: 1250, guests: 2, peak_label: "21:00", peak_count: 3 },
  drinks: [{ id: "b", name: "Bier", count: 3, total_cents: 1050, share: 75 }, { id: "c", name: "Cola", count: 1, total_cents: 200, share: 25 }],
  hours: [
    { start: "2026-12-31T20:00:00+00:00", label: "21:00", count: 3, drinks: { b: 2, c: 1 } },
    { start: "2026-12-31T21:00:00+00:00", label: "22:00", count: 0, drinks: { b: 0, c: 0 } },
    { start: "2026-12-31T22:00:00+00:00", label: "23:00", count: 1, drinks: { b: 1, c: 0 } },
    { start: "2026-12-31T23:00:00+00:00", label: "00:00", day: "Fr 1. Jänner", count: 2, drinks: { b: 2, c: 0 } },
    { start: "2027-01-01T00:00:00+00:00", label: "01:00", day: "Fr 1. Jänner", count: 0, drinks: { b: 0, c: 0 } },
  ],
  people: [
    { key: "user:m", name: "Max", tag: "", kind: "user", kind_label: "Angemeldet", count: 1, total_cents: 350, redacted: false, drinks: { b: 1, c: 0 } },
    { key: "door:d", name: "Teilnehmer", tag: "", kind: "door", kind_label: "An der Tür", count: 3, total_cents: 900, redacted: true, drinks: { b: 2, c: 1 } },
  ],
};

test("zeigt Kennzahlen, Verbrauch, jede Stunde und je Person die Getränke", async () => {
  apiMock.get.mockResolvedValue({ data: stats });
  await render(<TallyStats eventId="e1" />);
  expect(await screen.findByTestId("tally-stats-total")).toHaveTextContent("12,50 €");
  expect(apiMock.get).toHaveBeenCalledWith("/admin/events/e1/tally/stats");
  expect(screen.getByTestId("tally-stats-peak")).toHaveTextContent("21:00 (3)");
  expect(screen.getByTestId("tally-stats-revoked")).toHaveTextContent("1 Strich zurückgenommen");
  expect(screen.queryByTestId("tally-stats-payments")).toBeNull();
  expect(within(screen.getByTestId("tally-stats-drinks")).getAllByRole("listitem")[0]).toHaveTextContent("Bier3 · 10,50 €");
  expect(within(screen.getByTestId("tally-stats-hours")).getAllByRole("listitem").map((item) => item.textContent)).toEqual(
    ["21:003", "22:000", "23:001", "Fr 1. Jänner00:002", "01:000"]);
  const max = screen.getByTestId("tally-stats-person-user:m");
  expect(within(max).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["1", "–", "1", "3,50 €"]);
  const hidden = screen.getByTestId("tally-stats-person-door:d");
  expect(within(hidden).getByRole("rowheader")).toHaveTextContent("TeilnehmerAn der Tür");
  expect(within(hidden).getByRole("rowheader").className).toContain("italic");
});

test("ohne Striche ein Satz statt leerer Tabellen; CSV holt die gewählte Ansicht", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { ...stats, totals: { marks: 0 }, drinks: [], hours: [], people: [] } });
  await render(<TallyStats eventId="e1" />);
  expect(await screen.findByTestId("tally-stats-empty")).toBeInTheDocument();
  expect(screen.queryByTestId("tally-stats-people")).toBeNull();
  globalThis.URL.createObjectURL = vi.fn(() => "blob:x");
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.get.mockResolvedValueOnce({ data: new Blob(["a"]) });
  await fireEvent.click(screen.getByTestId("tally-stats-export-hours"));
  await waitFor(() => expect(apiMock.get).toHaveBeenLastCalledWith("/admin/events/e1/tally/stats/export", { params: { view: "hours" }, responseType: "blob" }));
});

test("ein Fehler beim Laden steht als Satz da", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 403, data: { detail: "Dafür fehlt dir der Bereich Finanzen." } } });
  await render(<TallyStats eventId="e1" />);
  expect(await screen.findByTestId("tally-stats-failed")).toHaveTextContent("Finanzen");
});

test("Vergleich: je Event Gäste, Striche, je Gast, Summe und die Getränke", async () => {
  apiMock.get.mockResolvedValue({ data: {
    drinks: [{ id: "bier", name: "Bier", count: 3 }],
    events: [{ id: "e1", name: "Silvesterparty", start_date: null, guests: 2, marks: 4, per_guest: 2.5, total_cents: 1250, drinks: { bier: 3 } }],
  } });
  await render(<TallyCompare />);
  const row = await screen.findByTestId("tally-compare-row-e1");
  expect(within(row).getAllByRole("cell").map((cell) => cell.textContent)).toEqual(["2", "4", "2,5", "12,50 €", "3"]);
  expect(within(row).getByRole("rowheader")).toHaveTextContent("ohne Termin");
});

test("Vergleich ohne Events zeigt nichts", async () => {
  apiMock.get.mockResolvedValue({ data: { drinks: [], events: [] } });
  const { container } = await render(<TallyCompare />);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalled());
  expect(container).toBeEmptyDOMElement();
});

test("Zahlungen (#2633, Teil 3): bezahlt, Anzahl, in mehreren Teilen und Stornos", async () => {
  apiMock.get.mockResolvedValue({ data: { ...stats, totals: { ...stats.totals, paid_cents: 900, payments: 3, payments_revoked: 1, split_payers: 1 } } });
  await render(<TallyStats eventId="e1" />);
  expect(await screen.findByTestId("tally-stats-payments")).toHaveTextContent("Bezahlt 9,00 € in 3 Zahlungen · 1 Person in mehreren Teilen · 1 storniert");
});
