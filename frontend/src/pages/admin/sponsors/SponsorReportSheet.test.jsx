import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { runAtTestClock } from "@/testClock";

// Bericht & Verlängerung je Sponsor (#2723): Reiter in der Reihenfolge des PDFs, Haken weg = fehlt im PDF, eigene
// Ergänzungen anlegen und löschen, anderer Zeitraum zählt neu, PDF lädt mit genau dieser Auswahl herunter. Firmen erfunden.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
const downloadMock = vi.fn();
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => (typeof detail === "string" ? detail : "") }));
vi.mock("sonner", () => ({ toast: toastMock }));
vi.mock("@/lib/qrExport", () => ({ downloadBlob: (...args) => downloadMock(...args) }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("@/components/tls/GermanDateField", async (importOriginal) => ({
  ...(await importOriginal()),
  GermanDateField: ({ label, value, onChange, testId, error }) => (
    <label>{label}<input data-testid={testId} value={value || ""} onChange={(e) => onChange(e.target.value)} />{error ? <span role="alert">{error}</span> : null}</label>
  ),
}));

const { SponsorReportSheet } = await import("./SponsorReportSheet");

runAtTestClock();

const DRAFT = {
  period_start: "2026-01-01", period_end: "2026-12-31", excluded: [], auto_numbers: ["members"], numbers: [{ value: "2.400", label: "Besuche im Monat" }],
  current_amount: null, offer_tier: "gold", offer_amount: null, offer_start: "2027-01-01", offer_end: "2027-12-31", upgrade: true, upgrade_amount: null, personal_text: "",
};
const benefits = (count, includes = [], groups = []) => ({ count, includes, groups });
const VIEW = {
  sponsor: { id: "s-gold", name: "Musterbau GmbH", tier: "gold", contract_start: "2026-01-01", contract_end: "2026-12-31", contact_name: "Erika Beispiel", source: "dolibarr", show_on_events: true, is_active: true },
  draft: DRAFT, defaults: DRAFT, saved: false, updated_at: null, last_pdf_at: null,
  proof: {
    start: "2026-01-01", end: "2026-12-31", until: "2026-11-28",
    events: [{ key: "event:e1", id: "e1", name: "Frühjahrs-LAN", day: "2026-03-14" }, { key: "event:e6", id: "e6", name: "Sommerfest", day: "2026-07-01" }],
    tournaments: [{ key: "tournament:t1", id: "t1", name: "Mario Kart Cup", day: "2026-05-02" }],
    rounds: [{ key: "round:t4", id: "t4", name: "Smash Night", day: "2026-06-15", text: "Smash Night: Runden 1 und 2 „präsentiert von“ auf TV und Beamer" }],
    placements: [
      { key: "web:sponsors", group: "web", text: "Sponsorenseite der Website mit Logo und Link" },
      { key: "pdf", group: "pdf", text: "Logo im Fuß der Turnier-PDFs" },
      { key: "tv:moment", group: "tv", text: "Logo im Sponsor-Moment auf TV und Beamer" },
    ],
  },
  items: [{ id: "i1", day: "2026-05-12", event_id: null, event_name: "", text: "Story am 12.05.", in_period: true },
    { id: "i0", day: "2025-10-01", event_id: null, event_name: "", text: "Messe im Vorjahr", in_period: false }],
  numbers: { counted: { members: 42, discord: 0 }, labels: { members: "Mitglieder", discord: "im Discord" } },
  prices: { connected: true, fetched_at: "2026-11-28T09:00:00Z", error: null, by_tier: {} },
  tiers: [
    { key: "bronze", label: "Bronze", amount: 350, ref: "SPO-BRONZE", benefits: benefits(1, [], [{ group: "Website", items: ["Logo auf der Sponsorenseite"] }]) },
    { key: "silver", label: "Silber", amount: 650, ref: "SPO-SILBER", benefits: benefits(2) },
    { key: "gold", label: "Gold", amount: 1000, ref: "SPO-GOLD", benefits: benefits(3, ["Bronze", "Silber"], [{ group: "Website", items: ["Hervorgehobene Logo-Platzierung"] }]) },
    { key: "platinum", label: "Platin", amount: 1500, ref: "SPO-PLATIN", benefits: benefits(4) },
    { key: "main", label: "Hauptsponsor", amount: null, ref: "SPO-INDIVIDUELL", benefits: benefits(0) },
  ],
  club: { name: "Testverein Löwen", address: ["Teststraße 1", "6410 Testdorf"], zvr: "123456789", source: "dolibarr" },
  event_choices: [{ id: "e6", name: "Sommerfest", day: "2026-07-01" }, { id: "e1", name: "Frühjahrs-LAN", day: "2026-03-14" },
    { id: "x2025", name: "Herbst-LAN 2025", day: "2025-11-01" }],
};

function renderSheet(onClose = vi.fn()) {
  render(<SponsorReportSheet sponsor={{ id: "s-gold", name: "Musterbau GmbH" }} onClose={onClose} />);
  return onClose;
}

beforeEach(() => {
  Object.values(apiMock).forEach((fn) => fn.mockReset());
  toastMock.success.mockReset();
  toastMock.error.mockReset();
  downloadMock.mockReset();
  apiMock.get.mockResolvedValue({ data: VIEW });
});

test("Eckdaten aus Sponsor und Dolibarr, Vorgabe-Hinweis, Betrag aus SPO-GOLD", async () => {
  renderSheet();
  expect(await screen.findByTestId("sponsor-report-status")).toHaveTextContent("Noch nicht gespeichert");
  expect(apiMock.get).toHaveBeenCalledWith("/sponsoring/reports/s-gold", undefined);
  const panel = screen.getByRole("tabpanel", { name: "Eckdaten" });
  expect(panel).toHaveTextContent("Gold");
  // Laufzeit mit Jahr, in der Form der Datumsfelder (Wiener „Jänner“).
  expect(panel).toHaveTextContent("1. Jänner 2026 – 31. Dezember 2026");
  expect(panel).toHaveTextContent("Erika Beispiel");
  expect(panel).toHaveTextContent("Stufe, Laufzeit und Kontakt kommen aus Dolibarr.");
  expect(panel).toHaveTextContent("Leer lassen für den Preis der Dolibarr-Leistung SPO-GOLD: 1.000 €.");
  expect(panel).toHaveTextContent("Testverein Löwen");
  expect(panel).toHaveTextContent("Teststraße 1, 6410 Testdorf");
});

test("Haken weg fehlt im PDF; der Download schickt genau diese Auswahl und nimmt den Namen vom Server", async () => {
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-leistungen"));
  const panel = screen.getByRole("tabpanel", { name: "Leistungen" });
  expect(within(panel).getByTestId("sponsor-report-keep-event:e1")).toBeChecked();
  fireEvent.click(within(panel).getByTestId("sponsor-report-keep-event:e1"));
  // PDF-Platz weg: die Turniere hängen daran und sind gesperrt.
  fireEvent.click(within(panel).getByTestId("sponsor-report-keep-pdf"));
  expect(within(panel).getByTestId("sponsor-report-keep-tournament:t1")).toBeDisabled();
  // Außerhalb des Zeitraums: nicht wählbar.
  expect(within(panel).getByTestId("sponsor-report-keep-item:i0")).toBeDisabled();
  expect(within(panel).getByTestId("sponsor-report-item-i0")).toHaveTextContent("außerhalb des Zeitraums");
  expect(screen.getByTestId("sponsor-report-tab-dirty-leistungen")).toBeInTheDocument();

  const blob = new Blob(["%PDF-1.7"], { type: "application/pdf" });
  apiMock.post.mockResolvedValue({ data: blob, headers: { "x-report-filename": "Sponsoring-Musterbau-GmbH-2027.pdf" } });
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  await waitFor(() => expect(downloadMock).toHaveBeenCalledWith(blob, "Sponsoring-Musterbau-GmbH-2027.pdf"));
  const [url, body, options] = apiMock.post.mock.calls.at(-1);
  expect(url).toBe("/sponsoring/reports/s-gold/pdf");
  expect(options).toEqual({ responseType: "blob" });
  expect(body.excluded).toEqual(["event:e1", "pdf"]);
  expect(body.period_start).toBe("2026-01-01");
  expect(toastMock.success).toHaveBeenCalledWith("Sponsoring-Musterbau-GmbH-2027.pdf heruntergeladen. Der Entwurf ist gespeichert.");
  // Mit dem PDF ist der Entwurf gespeichert - kein Punkt mehr am Reiter.
  await waitFor(() => expect(screen.queryByTestId("sponsor-report-tab-dirty-leistungen")).toBeNull());
});

test("Eigene Ergänzung anlegen und löschen", async () => {
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-leistungen"));
  fireEvent.click(screen.getByTestId("sponsor-report-item-save"));
  expect(toastMock.error).toHaveBeenCalledWith("Bitte Datum und Text angeben.");
  expect(apiMock.post).not.toHaveBeenCalled();

  const added = { id: "i2", day: "2026-04-18", event_id: "e1", event_name: "Frühjahrs-LAN", text: "Rollup am Eingang", in_period: false };
  apiMock.post.mockResolvedValue({ data: { items: [...VIEW.items, added], item_id: "i2" } });
  // Event-Auswahl: vorgegeben nur im Zeitraum, mit Suche nach dem Namen.
  const options = () => [...screen.getByTestId("sponsor-report-item-event").querySelectorAll("option")].map((option) => option.value);
  expect(options()).toEqual(["", "e6", "e1"]);
  fireEvent.click(screen.getByTestId("sponsor-report-item-event-period"));
  expect(options()).toEqual(["", "e6", "e1", "x2025"]);
  fireEvent.change(screen.getByTestId("sponsor-report-item-event-search"), { target: { value: "lan" } });
  expect(options()).toEqual(["", "e1", "x2025"]);
  expect(screen.getByTestId("sponsor-report-item-form")).toHaveTextContent("2 Events passen.");
  fireEvent.change(screen.getByTestId("sponsor-report-item-day"), { target: { value: "2026-04-18" } });
  fireEvent.change(screen.getByTestId("sponsor-report-item-event"), { target: { value: "e1" } });
  fireEvent.change(screen.getByTestId("sponsor-report-item-text"), { target: { value: "  Rollup am Eingang " } });
  fireEvent.click(screen.getByTestId("sponsor-report-item-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/sponsoring/reports/s-gold/items", { day: "2026-04-18", event_id: "e1", text: "Rollup am Eingang" }));
  // Im Zeitraum des Formulars - wählbar und angehakt, auch wenn der Server ohne Zeitraum geantwortet hat.
  const row = await screen.findByTestId("sponsor-report-item-i2");
  expect(row).toHaveTextContent("Frühjahrs-LAN · Rollup am Eingang");
  expect(within(row).getByRole("checkbox")).toBeChecked();
  expect(screen.getByTestId("sponsor-report-item-text")).toHaveValue("");

  apiMock.delete.mockResolvedValue({ data: { items: VIEW.items } });
  fireEvent.click(screen.getByTestId("sponsor-report-item-delete-i2"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/sponsoring/reports/s-gold/items/i2"));
  await waitFor(() => expect(screen.queryByTestId("sponsor-report-item-i2")).toBeNull());
});

test("Anderer Zeitraum zählt neu (ohne zu speichern); Ende vor Beginn sperrt Speichern", async () => {
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  apiMock.post.mockResolvedValue({ data: { ...VIEW, proof: { ...VIEW.proof, start: "2026-06-20", since: "2026-01-01", events: [VIEW.proof.events[1]] } } });
  fireEvent.change(screen.getByTestId("sponsor-report-period-start"), { target: { value: "2026-06-20" } });
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/sponsoring/reports/s-gold/preview", expect.objectContaining({ period_start: "2026-06-20" })));
  fireEvent.click(screen.getByTestId("sponsor-report-tab-leistungen"));
  expect(await screen.findByText("Event-Seiten mit Logo (1)")).toBeInTheDocument();
  expect(apiMock.put).not.toHaveBeenCalled();

  // Vor dem Sponsor gewählt: der Hinweis, ab wann wirklich gezählt wird.
  fireEvent.click(screen.getByTestId("sponsor-report-tab-eckdaten"));
  expect(screen.queryByTestId("sponsor-report-since")).toBeNull();
  fireEvent.change(screen.getByTestId("sponsor-report-period-start"), { target: { value: "2025-06-01" } });
  expect(await screen.findByTestId("sponsor-report-since")).toHaveTextContent("Gezählt wird ab 1. Jänner 2026 – davor gab es den Sponsor noch nicht.");
  fireEvent.change(screen.getByTestId("sponsor-report-period-start"), { target: { value: "2026-06-20" } });
  fireEvent.change(screen.getByTestId("sponsor-report-period-end"), { target: { value: "2026-01-01" } });
  expect(screen.getByRole("alert")).toHaveTextContent("Das Ende liegt vor dem Beginn.");
  fireEvent.click(screen.getByTestId("sponsor-report-save"));
  expect(toastMock.error).toHaveBeenCalledWith("Bitte die Zeiträume prüfen: das Ende liegt vor dem Beginn.");
  expect(apiMock.put).not.toHaveBeenCalled();
});

test("Angebot: Stufe, eigener Preis, Upgrade auf die nächste Stufe mit Leistungen, Speichern", async () => {
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-angebot"));
  const panel = screen.getByRole("tabpanel", { name: "Angebot" });
  expect(within(panel).getByTestId("sponsor-report-package")).toHaveTextContent("beinhaltet alle Leistungen aus Bronze & Silber");
  expect(within(panel).getByTestId("sponsor-report-package-price")).toHaveTextContent("1.000 €");
  expect(within(panel).getByTestId("sponsor-report-upgrade-package-price")).toHaveTextContent("1.500 €");
  expect(within(panel).getByTestId("sponsor-report-upgrade").closest("label")).toHaveTextContent("Platin als Upgrade vorschlagen");

  // Kein Betrag („1,000“ – Tausender oder ein Euro?): Hinweis am Feld, Speichern und PDF bleiben gesperrt.
  fireEvent.change(within(panel).getByTestId("sponsor-report-offer-amount"), { target: { value: "1,000" } });
  expect(within(panel).getByTestId("sponsor-report-offer-amount-error")).toHaveTextContent("bitte so schreiben wie 1.000 oder 1.000,50");
  fireEvent.click(screen.getByTestId("sponsor-report-save"));
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  expect(toastMock.error).toHaveBeenCalledWith("Bitte die Beträge prüfen: so schreiben wie 1.000 oder 1.000,50.");
  expect(apiMock.put).not.toHaveBeenCalled();
  expect(apiMock.post).not.toHaveBeenCalled();

  fireEvent.change(within(panel).getByTestId("sponsor-report-offer-amount"), { target: { value: "1.100" } });
  expect(within(panel).queryByTestId("sponsor-report-offer-amount-error")).toBeNull();
  expect(within(panel).getByTestId("sponsor-report-package-price")).toHaveTextContent("1.100 €");
  // Platin hat oben nichts mehr: Hauptsponsor ohne Leistungen und ohne Preis.
  fireEvent.change(within(panel).getByTestId("sponsor-report-offer-tier"), { target: { value: "platinum" } });
  expect(within(panel).getByTestId("sponsor-report-upgrade")).toBeDisabled();
  expect(within(panel).getByTestId("sponsor-report-package")).toHaveTextContent("Für Platin sind unter „Sponsor werden“");
  fireEvent.change(within(panel).getByTestId("sponsor-report-text"), { target: { value: "Danke für ein starkes Jahr!" } });
  expect(screen.getByTestId("sponsor-report-tab-dirty-angebot")).toBeInTheDocument();

  apiMock.put.mockResolvedValue({ data: { ...VIEW, saved: true, updated_at: "2026-11-28T10:00:00Z", draft: { ...DRAFT, offer_tier: "platinum", offer_amount: 1100, personal_text: "Danke für ein starkes Jahr!" } } });
  fireEvent.click(screen.getByTestId("sponsor-report-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  expect(apiMock.put.mock.calls[0][1]).toEqual(expect.objectContaining({ offer_tier: "platinum", offer_amount: 1100, personal_text: "Danke für ein starkes Jahr!", upgrade: true }));
  await waitFor(() => expect(screen.getByTestId("sponsor-report-status")).toHaveTextContent("Entwurf gespeichert"));
  expect(screen.queryByTestId("sponsor-report-tab-dirty-angebot")).toBeNull();
});

test("Laden scheitert: Hinweis und erneut laden", async () => {
  apiMock.get.mockRejectedValueOnce({ response: { data: { detail: "Sponsor nicht gefunden." } } });
  renderSheet();
  expect(await screen.findByTestId("sponsor-report-failed")).toHaveTextContent("Der Bericht konnte nicht geladen werden.");
  expect(toastMock.error).toHaveBeenCalledWith("Sponsor nicht gefunden.");
  fireEvent.click(screen.getByText("Erneut laden"));
  expect(await screen.findByTestId("sponsor-report-status")).toBeInTheDocument();
});

// ---------------------------------------------------------------- Reichweite in Zahlen (#1955)
const REACH = {
  start: "2026-01-01", until: "2026-09-25", has_link: true, on_tv: true,
  clicks: { total: 42, by_source: { home: 30, footer: 12 }, measured_since: "2024-12-01" },
  views: { total: 120, by_source: { "sponsors-page": 100, event: 20 }, measured_since: "2026-06-01" },
  airtime: {
    seconds: 5400, measured_since: "2026-05-02",
    rows: [
      { key: "airtime:t:t1", kind: "tournament", name: "Mario Kart Cup", event: "", day: "2026-05-02", seconds: 2700 },
      { key: "airtime:t:t5", kind: "tournament", name: "Sommer-Cup", event: "Sommerfest", day: "2026-07-01", seconds: 1800 },
      { key: "airtime:e:e6", kind: "event", name: "Sommerfest", event: "", day: "2026-07-01", seconds: 900 },
      { key: "airtime:t:t9", kind: "tournament", name: "Kurz", event: "", day: "2026-08-01", seconds: 30 },
    ],
  },
  previous: { clicks: 20, seconds: null },
};

test("Reichweite: Klicks und Bildzeit je Turnier/Event sehen und per Haken aus dem PDF nehmen", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, proof: { ...VIEW.proof, reach: REACH } } });
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-leistungen"));
  const reach = screen.getByTestId("sponsor-report-reach");
  expect(reach).toHaveTextContent("42 Klicks auf die Website über das Logo");
  expect(reach).toHaveTextContent("Startseite 30 · Fußzeile 12");
  expect(reach).toHaveTextContent("Bildzeit am TV: 1 Std. 30 Min.");
  expect(reach).toHaveTextContent("Sommer-Cup · Sommerfest: 30 Min.");
  // Unter einer Minute steht nichts - wie im PDF.
  expect(reach).not.toHaveTextContent("Kurz");
  expect(reach).toHaveTextContent("Vorjahresvergleich: 20 Klicks");
  expect(reach).toHaveTextContent("Logo 120-mal im Bild (Sponsorenseite, Event-Seiten)");
  expect(reach).toHaveTextContent("Sponsorenseite 100 · Event-Seiten 20");
  fireEvent.click(within(reach).getByTestId("sponsor-report-keep-reach:views"));

  fireEvent.click(within(reach).getByTestId("sponsor-report-keep-airtime:t:t1"));
  expect(reach).toHaveTextContent("Bildzeit am TV: 45 Min.");
  fireEvent.click(within(reach).getByTestId("sponsor-report-keep-reach:airtime"));
  expect(within(reach).getByTestId("sponsor-report-keep-airtime:t:t5")).toBeDisabled();
  fireEvent.click(within(reach).getByTestId("sponsor-report-keep-reach:previous"));

  apiMock.post.mockResolvedValue({ data: new Blob(["%PDF-1.7"], { type: "application/pdf" }), headers: {} });
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  await waitFor(() => expect(downloadMock).toHaveBeenCalled());
  expect(apiMock.post.mock.calls.at(-1)[1].excluded).toEqual(["reach:views", "airtime:t:t1", "reach:airtime", "reach:previous"]);
});

test("Reichweite: der Haken „Klicks“ nimmt die Klicks aus dem PDF - und wieder gesetzt sind sie zurück", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, proof: { ...VIEW.proof, reach: REACH } } });
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-leistungen"));
  const reach = screen.getByTestId("sponsor-report-reach");
  const clicks = within(reach).getByTestId("sponsor-report-keep-reach:clicks");
  expect(clicks).toBeChecked();
  fireEvent.click(clicks);
  expect(clicks).not.toBeChecked();

  apiMock.post.mockResolvedValue({ data: new Blob(["%PDF-1.7"], { type: "application/pdf" }), headers: {} });
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  await waitFor(() => expect(downloadMock).toHaveBeenCalledTimes(1));
  expect(apiMock.post.mock.calls.at(-1)[1].excluded).toEqual(["reach:clicks"]);

  fireEvent.click(clicks);
  expect(clicks).toBeChecked();
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  await waitFor(() => expect(downloadMock).toHaveBeenCalledTimes(2));
  expect(apiMock.post.mock.calls.at(-1)[1].excluded).toEqual([]);
});

test("Reichweite: ohne Messung der Satz des Servers statt einer Null", async () => {
  const empty = { ...REACH, clicks: { total: 0, by_source: {}, measured_since: null }, airtime: { seconds: 0, rows: [], measured_since: null }, previous: null };
  const notes = ["Klicks auf dein Logo zählen wir erst seit Kurzem – für diesen Zeitraum gibt es noch keine Zahl."];
  apiMock.get.mockResolvedValue({ data: { ...VIEW, proof: { ...VIEW.proof, reach: empty }, document: { ...(VIEW.document || {}), proof: { reach: { notes } } } } });
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-leistungen"));
  const reach = screen.getByTestId("sponsor-report-reach");
  expect(reach).toHaveTextContent(notes[0]);
  expect(reach).not.toHaveTextContent("0 Klicks");
});

// Reichweite des Vereins (#3122): Sätze vom Server unter „Zahlen“, per Haken aus dem PDF - ohne Zahlen ein klarer Satz.
test("Reichweite des Vereins: Zeilen sehen und per Haken aus dem PDF nehmen", async () => {
  const clubReach = [
    { key: "club:search", text: "Unsere Website erschien 2.400-mal in den Google-Suchergebnissen, 100 Besuche kamen von dort." },
    { key: "club:tournaments", text: "2 Turniere des Vereins mit zusammen 30 Anmeldungen." },
  ];
  apiMock.get.mockResolvedValue({ data: { ...VIEW, club_reach: clubReach } });
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-zahlen"));
  const club = screen.getByTestId("sponsor-report-club-reach");
  expect(club).toHaveTextContent("2.400-mal in den Google-Suchergebnissen");
  fireEvent.click(within(club).getByTestId("sponsor-report-keep-club:search"));
  expect(screen.getByTestId("sponsor-report-tab-dirty-zahlen")).toBeInTheDocument();
  expect(screen.queryByTestId("sponsor-report-tab-dirty-leistungen")).toBeNull();

  apiMock.post.mockResolvedValue({ data: new Blob(["%PDF-1.7"], { type: "application/pdf" }), headers: {} });
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  await waitFor(() => expect(downloadMock).toHaveBeenCalled());
  expect(apiMock.post.mock.calls.at(-1)[1].excluded).toEqual(["club:search"]);
});

test("Reichweite des Vereins: ohne Zahlen ein Satz statt einer Null", async () => {
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  fireEvent.click(screen.getByTestId("sponsor-report-tab-zahlen"));
  expect(screen.getByTestId("sponsor-report-club-reach")).toHaveTextContent("noch keine Zahlen zur Reichweite des Vereins");
});

test("Nur Auskunft: ohne Betrag und Angebot, so geht es ans PDF", async () => {
  renderSheet();
  await screen.findByTestId("sponsor-report-status");
  const panel = screen.getByRole("tabpanel", { name: "Eckdaten" });
  expect(within(panel).getByTestId("sponsor-report-current-amount")).toBeInTheDocument();
  fireEvent.click(within(panel).getByTestId("sponsor-report-info-only"));
  expect(within(panel).queryByTestId("sponsor-report-current-amount")).toBeNull();
  expect(screen.getByTestId("sponsor-report-tab-dirty-eckdaten")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("sponsor-report-tab-angebot"));
  const offer = screen.getByRole("tabpanel", { name: "Angebot" });
  expect(offer).toHaveTextContent("Nur Auskunft: Im PDF steht kein Angebot.");
  expect(within(offer).queryByTestId("sponsor-report-offer-tier")).toBeNull();

  apiMock.post.mockResolvedValue({ data: new Blob(["%PDF-1.7"], { type: "application/pdf" }), headers: {} });
  fireEvent.click(screen.getByTestId("sponsor-report-download"));
  await waitFor(() => expect(downloadMock).toHaveBeenCalled());
  expect(apiMock.post.mock.calls.at(-1)[1].info_only).toBe(true);
});
