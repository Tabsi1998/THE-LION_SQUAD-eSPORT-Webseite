import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { csvFilename } from "@/lib/billing";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// Finanzübersicht (#322, #370, #321): offene Aufträge zeigen den Rechnungstext und nehmen einen
// Zusatz an; angelegte Belege zeigen den Zahlungsstand; Prüffälle werden mit Grund erledigt;
// im Detail wird eine Erstattung festgehalten - nie über das Bezahlte hinaus.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (e, f) => f }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const AdminFinancePage = (await import("./AdminFinancePage")).default;

const OVERVIEW = {
  by_status: { pending: { count: 1, total_cents: 4000 } },
  labels: { pending: "neu", invoiced: "Rechnung angelegt" },
  payment_labels: { partial: "teilweise bezahlt", paid: "bezahlt", open: "offen" },
  open: [{
    id: "o1", kind: "event", source_id: "e1", user_id: "u1", status: "pending", total_cents: 4000, currency: "EUR", total: "40,00 €",
    created_at: "2026-09-22T10:00:00+00:00", source: { name: "Weihnachtsfeier", slug: "weihnachtsfeier", kind: "event" }, person: "Paula",
    invoice_text: ["Kostenbeitrag – Essen und Getränke\nWeihnachtsfeier am 12.12.2026 – 2 Personen (Paula + 1 Begleitperson)"], extra_text: "",
  }],
  invoiced: [{
    id: "o2", kind: "event", source_id: "e1", user_id: "u2", status: "invoiced", total_cents: 4000, currency: "EUR", total: "40,00 €", invoice_ref: "FA2609-0002",
    invoice_status: "validated", payment_state: "partial", payment_label: "teilweise bezahlt", remaining_cents: 3000, paid_cents: 1000, refunded_cents: 0, credited_cents: 0,
    synced_at: "2026-09-23T10:00:00+00:00", source: { name: "Weihnachtsfeier", slug: "weihnachtsfeier", kind: "event" }, person: "Max", booking_state: "cancelled",
  }],
  cases: [{ id: "c1", order_id: "o2", kind: "cancelled_after_invoice", status: "open", label: "Storniert, Beleg existiert", todo: "In Dolibarr entscheiden …",
    source: { name: "Weihnachtsfeier" }, person: "Max", total: "40,00 €", detail: { invoice_ref: "FA2609-0002", paid_cents: 1000, reason: "Anmeldung storniert" } }],
  cases_open: 1,
  summary: null,
  dolibarr: { connected: true, mode: "live", write_capable: true, terms_complete: false, invoice_auto_validate: false },
  tax_profiles: [], price_bases: {},
};

const DETAIL = {
  order: { id: "o2", status: "invoiced", invoice_ref: "FA2609-0002", payment_state: "partial", total: "40,00 €", total_cents: 4000, currency: "EUR", source: { name: "Weihnachtsfeier" }, person: "Max", status_label: "Rechnung angelegt" },
  positions: [{ key: "beitrag", label: "Kostenbeitrag", quantity: 2, total_cents: 4000 }],
  registration: { status: "cancelled", seat_count: 2 },
  cases: [{ id: "c1", kind: "cancelled_after_invoice", status: "open", label: "Storniert, Beleg existiert" }],
  timeline: [
    { at: "2026-09-22T10:00:00+00:00", kind: "order", text: "Auftrag angelegt – 40,00 € (zur Rechnung)" },
    { at: "2026-09-23", kind: "payment", text: "Zahlung 10,00 € (VIR)" },
    { at: "2026-09-23T11:00:00+00:00", kind: "case", text: "Prüffall: Storniert, Beleg existiert" },
  ],
  sums: { paid_cents: 1000, refunded_cents: 0, credited_cents: 0, refundable_cents: 1000 },
  payment_labels: { partial: "teilweise bezahlt" },
};

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: OVERVIEW };
    if (url === "/admin/finance/orders/o2") return { data: DETAIL };
    throw new Error(url);
  });
  apiMock.put.mockResolvedValue({ data: { ok: true } });
  apiMock.post.mockResolvedValue({ data: { ok: true } });
});

// Export vom Server (#2131): vollständig, mit Zeitraum - nicht mehr aus dem, was die Liste gerade geladen hat.
test("der CSV-Knopf holt die Datei vom Server, mit Zeitraum; ein Zeitraum verkehrt herum sperrt ihn", async () => {
  const url = vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:x");
  vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {});
  vi.spyOn(window.HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
  const file = new Blob(["a"]);
  apiMock.get.mockImplementation(async (path) => {
    if (path === "/admin/finance/overview") return { data: { ...OVERVIEW, invoiced_total: 1234 } };
    if (path === "/admin/finance/export.csv") return { data: file, headers: { "x-export-rows": "1234" } };
    throw new Error(path);
  });
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  // Die Liste sagt, wie viele sie zeigt.
  expect(await screen.findByTestId("finance-invoiced-count")).toHaveTextContent(/1 von 1[.,\s ]?234 Rechnungen/);
  expect(screen.getByTestId("finance-invoiced-count")).toHaveTextContent("Vollständig ist der CSV-Export");

  const from = screen.getByTestId("finance-export-from");
  const to = screen.getByTestId("finance-export-to");
  await user.type(from, "2027-02-01");
  await user.type(to, "2027-01-01");
  expect(screen.getByTestId("finance-csv")).toBeDisabled();
  expect(screen.getByTestId("finance-export-hint")).toHaveTextContent("beginnt nach seinem Ende");
  await user.clear(from);
  await user.type(from, "2026-01-01");
  await user.click(screen.getByTestId("finance-csv"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/finance/export.csv", { params: { from: "2026-01-01", to: "2027-01-01" }, responseType: "blob" }));
  await waitFor(() => expect(url).toHaveBeenCalledWith(file));
  vi.restoreAllMocks();
});

const REDUCED = {
  id: "o5", kind: "event", source_id: "e1", user_id: "u5", status: "invoiced", total_cents: 4000, currency: "EUR", total: "40,00 €", invoice_ref: "FA2609-0005",
  invoice_status: "paid", paid: true, payment_state: "paid_reduced", payment_label: "bezahlt mit Abzug", remaining_cents: 2000, waived_cents: 2000, paid_cents: 2000, refunded_cents: 0, credited_cents: 0,
  close_code: "other", close_reason: "Sonstiger Grund", close_note: "<img src=x onerror=alert(1)> Begleitperson kam nicht",
  synced_at: "2026-09-23T10:00:00+00:00", source: { name: "Weihnachtsfeier", slug: "weihnachtsfeier", kind: "event" }, person: "Rita",
};

test("bezahlt mit Abzug (#2226): kein offener Betrag, sondern erlassen - mit Grund und Anmerkung als reiner Text", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: { ...OVERVIEW, open: [], cases: [], cases_open: 0, invoiced: [REDUCED, { ...REDUCED, id: "o6", close_code: undefined, close_reason: null, close_note: undefined }] } };
    if (url === "/admin/finance/orders/o5") return { data: { ...DETAIL, order: { ...REDUCED, status_label: "Rechnung angelegt" }, cases: [], sums: { paid_cents: 2000, refunded_cents: 0, credited_cents: 0, waived_cents: 2000, refundable_cents: 2000 }, payment_labels: { paid_reduced: "bezahlt mit Abzug" } } };
    throw new Error(url);
  });
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const line = await screen.findByTestId("finance-payment-o5");
  expect(line).toHaveTextContent("Bezahlt mit Abzug · 20,00 € erlassen");
  expect(line).not.toHaveTextContent("offen");
  const close = screen.getByTestId("finance-close-o5");
  expect(close).toHaveTextContent("Sonstiger Grund");
  expect(close).toHaveTextContent("<img src=x onerror=alert(1)> Begleitperson kam nicht");
  expect(close.querySelector("img")).toBeNull();
  // Fehlen Grund und Anmerkung in Dolibarrs Antwort: bezahlt mit Abzug ohne Grund, kein Fehler.
  expect(screen.getByTestId("finance-payment-o6")).toHaveTextContent("Bezahlt mit Abzug · 20,00 € erlassen");
  expect(screen.queryByTestId("finance-close-o6")).toBeNull();

  await user.click(screen.getByTestId("finance-detail-o5"));
  const detail = await screen.findByTestId("finance-detail");
  expect(within(detail).getByTestId("finance-detail-sums")).toHaveTextContent("erlassen 20,00 €");
  expect(within(detail).getByTestId("finance-close-o5")).toHaveTextContent("Begleitperson kam nicht");
});

test("Wieder angemeldet (#2250): der Prüffall nennt Grund und den in Dolibarr gutgeschriebenen Betrag, ohne Gutschrift keinen", async () => {
  const rebooked = { id: "c5", order_id: "o2", kind: "rebooked_after_invoice", status: "open", label: "Wieder angemeldet, Beleg gilt weiter",
    todo: "In Dolibarr nichts gutschreiben und nichts erstatten …", source: { name: "Weihnachtsfeier" }, person: "Max", total: "40,00 €",
    detail: { invoice_ref: "FA2609-0002", reason: "Nach der Rückkehr in Dolibarr gutgeschrieben", credited_cents: 2000 } };
  const fresh = { ...rebooked, id: "c6", detail: { invoice_ref: "FA2609-0002", reason: "Nach Storno selbst neu angemeldet", invoiced_cents: 4000, new_total_cents: 4000, credited_cents: 0 } };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: { ...OVERVIEW, cases: [rebooked, fresh], cases_open: 2 } };
    throw new Error(url);
  });
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const facts = await screen.findByTestId("finance-case-facts-c5");
  expect(facts).toHaveTextContent(/gutgeschrieben 20,00\s€/);
  expect(facts).toHaveTextContent("Nach der Rückkehr in Dolibarr gutgeschrieben");
  expect(screen.getByTestId("finance-case-c5")).toHaveTextContent("Wieder angemeldet, Beleg gilt weiter");
  expect(screen.getByTestId("finance-case-facts-c6")).not.toHaveTextContent(/gutgeschrieben \d/);
});

test("gelöschter Entwurf (#2226): neu abrechnen oder „Keine neue Rechnung“, statt einer internen Kennung ein Satz", async () => {
  const removed = { id: "o7", kind: "event", source_id: "ev-interne-kennung", user_id: "u7", status: "held", total_cents: 2000, currency: "EUR", total: "20,00 €", created_at: "2026-09-22T10:00:00+00:00",
    source: { name: "Angebot nicht mehr vorhanden", slug: null, kind: "event" }, person: "Tom", note: "Entwurf (PROV7) wurde in Dolibarr gelöscht.", removed_invoices: [{ invoice_ref: "(PROV7)", at: "2026-09-23T10:00:00+00:00" }] };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: { ...OVERVIEW, open: [removed, { ...removed, id: "o8", removed_invoices: undefined, source: null, note: "" }], invoiced: [], cases: [], cases_open: 0 } };
    throw new Error(url);
  });
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const row = await screen.findByTestId("finance-order-o7");
  expect(row).toHaveTextContent("Angebot nicht mehr vorhanden");
  expect(row).not.toHaveTextContent("ev-interne-kennung");
  expect(screen.getByTestId("finance-order-o8")).not.toHaveTextContent("ev-interne-kennung");
  expect(screen.getByTestId("finance-release-o7")).toBeInTheDocument();
  expect(screen.queryByTestId("finance-dismiss-o8")).toBeNull();
  await user.click(screen.getByTestId("finance-dismiss-o7"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/finance/orders/o7/dismiss"));
});

test("Prüffälle: Umschalter zeigt die erledigten mit Grund, wer und wann (#2131)", async () => {
  apiMock.get.mockImplementation(async (path, options) => {
    if (path === "/admin/finance/overview") return { data: { ...OVERVIEW, cases_resolved: 1 } };
    if (path === "/admin/finance/cases") {
      expect(options.params.status).toBe("resolved");
      return { data: { total: 1, cases: [{ id: "c9", order_id: "o2", status: "resolved", label: "Überzahlung", source: { name: "Weihnachtsfeier" }, person: "Max", total: "40,00 €",
        resolved_at: "2026-09-24T10:00:00+00:00", resolved_by_name: "Kim Kassa", resolution: "20 € überwiesen", detail: {} }] } };
    }
    throw new Error(path);
  });
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  expect(await screen.findByTestId("finance-case-c1")).toBeInTheDocument();
  expect(screen.getByTestId("finance-cases-open")).toHaveTextContent("Offen · 1");
  await user.click(screen.getByTestId("finance-cases-resolved"));
  const row = await screen.findByTestId("finance-resolved-c9");
  expect(row).toHaveTextContent("von Kim Kassa: 20 € überwiesen");
  expect(row).toHaveTextContent("Do 24. September · 12:00");
  expect(screen.queryByTestId("finance-case-c1")).toBeNull();
});

test("der Verlauf zeigt Wiener Uhr, ein reiner Tag bleibt ohne Uhrzeit, der Anmeldestand in Worten (#2131)", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: OVERVIEW };
    if (url === "/admin/finance/orders/o2") return { data: { ...DETAIL, registration: { status: "cancelled", status_label: "storniert" } } };
    throw new Error(url);
  });
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await user.click(await screen.findByTestId("finance-detail-o2"));
  const detail = await screen.findByTestId("finance-detail");
  expect(detail).toHaveTextContent("Anmeldung storniert");
  const times = within(detail).getAllByTestId("finance-timeline-at").map((node) => node.textContent);
  expect(times[0]).toMatch(/12:00/);   // 10:00 UTC im September
  expect(times[1]).toBe("Mi 23. September");
  expect(times[1]).not.toMatch(/:/);
});

test("der Rechnungstext steht am Auftrag, ein Zusatz geht an den Server, fehlende Konditionen werden genannt", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  expect(await screen.findByTestId("finance-terms-hint")).toHaveTextContent("Rechnungskonditionen");
  await user.click(screen.getByTestId("finance-text-o1").querySelector("summary"));
  expect(screen.getByTestId("finance-text-line-o1-0")).toHaveTextContent("2 Personen (Paula + 1 Begleitperson)");

  const save = screen.getByTestId("finance-text-save-o1");
  expect(save).toBeDisabled();
  await user.type(screen.getByLabelText("Zusatztext für die Rechnung"), "inkl. Essen und Getränke");
  await user.click(save);
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/finance/orders/o1/text", { extra_text: "inkl. Essen und Getränke" }));
});

test("mit vollständigen Konditionen gibt es keinen Hinweis", async () => {
  apiMock.get.mockResolvedValue({ data: { ...OVERVIEW, dolibarr: { ...OVERVIEW.dolibarr, terms_complete: true } } });
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  expect(await screen.findByTestId("finance-order-o1")).toBeInTheDocument();
  expect(screen.queryByTestId("finance-terms-hint")).not.toBeInTheDocument();
});

test("angelegte Belege zeigen den Zahlungsstand aus Dolibarr, ein Prüffall wird nur mit Grund erledigt", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  expect(await screen.findByTestId("finance-payment-o2")).toHaveTextContent("Teilweise bezahlt · 30,00 € offen");
  // Zahlungsstand als Schild (#1377): das Wort vom Server, die Art aus lib/statusKinds.js - kein Rohwert.
  expect(screen.getByTestId("finance-payment-o2").querySelector(".tls-status-chip")).toHaveAttribute("data-kind", "waiting");
  expect(screen.getByTestId("finance-payment-o2")).not.toHaveTextContent("partial");
  expect(screen.getByTestId("finance-invoice-o2")).toHaveTextContent("Buchung storniert");
  expect(screen.getByTestId("finance-cases-count")).toHaveTextContent("1");

  const item = screen.getByTestId("finance-case-c1");
  expect(item).toHaveTextContent("Storniert, Beleg existiert");
  expect(screen.getByTestId("finance-case-facts-c1")).toHaveTextContent("Beleg FA2609-0002 · bezahlt 10,00 €");
  const resolve = screen.getByTestId("finance-case-resolve-c1");
  expect(resolve).toBeDisabled();
  await user.type(screen.getByTestId("finance-case-reason-c1"), "Gutschrift GA2026-0003 angelegt");
  await user.click(resolve);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/finance/cases/c1/resolve", { reason: "Gutschrift GA2026-0003 angelegt" }));
});

test("im Detail stehen Verlauf und Summen, eine Erstattung geht nur bis zum Bezahlten und kann den Prüffall erledigen", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await user.click(await screen.findByTestId("finance-detail-o2"));
  const detail = await screen.findByTestId("finance-detail");
  expect(within(detail).getByTestId("finance-detail-timeline")).toHaveTextContent("Zahlung 10,00 € (VIR)");
  expect(within(detail).getByTestId("finance-detail-sums")).toHaveTextContent("noch erstattbar 10,00 €");

  const save = within(detail).getByTestId("finance-refund-save");
  await user.type(within(detail).getByLabelText("Erstattungsbetrag in Euro"), "20");
  await user.type(within(detail).getByLabelText("Grund der Rückzahlung"), "Begleitperson entfallen");
  expect(save).toBeDisabled();
  await user.clear(within(detail).getByLabelText("Erstattungsbetrag in Euro"));
  await user.type(within(detail).getByLabelText("Erstattungsbetrag in Euro"), "10,00");
  await user.type(within(detail).getByLabelText("Referenz der Rückzahlung"), "Überweisung 24.09.");
  await user.selectOptions(within(detail).getByLabelText("Prüffall damit erledigen"), "c1");
  expect(save).toBeEnabled();
  await user.click(save);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/finance/orders/o2/refunds", expect.objectContaining({ amount_cents: 1000, reference: "Überweisung 24.09.", reason: "Begleitperson entfallen", case_id: "c1" })));

  await user.click(within(detail).getByTestId("finance-resync"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/finance/orders/o2/resync"));
});

test("eine Erstattung, die nochmals abgeschickt wird, trägt dieselbe Kennung - eine neue Eingabe eine neue (#1034)", async () => {
  const user = userEvent.setup();
  apiMock.post.mockRejectedValueOnce(new Error("Netz weg"));
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await user.click(await screen.findByTestId("finance-detail-o2"));
  const detail = await screen.findByTestId("finance-detail");
  const save = within(detail).getByTestId("finance-refund-save");
  await user.type(within(detail).getByLabelText("Erstattungsbetrag in Euro"), "5");
  await user.type(within(detail).getByLabelText("Grund der Rückzahlung"), "Begleitperson entfallen");

  await user.click(save);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(1));
  await user.click(save);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(2));
  const [first, again] = apiMock.post.mock.calls.map(([, payload]) => payload);
  expect(first.request_id).toBeTruthy();
  expect(again).toEqual(first);
  await waitFor(() => expect(within(detail).getByLabelText("Erstattungsbetrag in Euro")).toHaveValue(""));

  await user.type(within(detail).getByLabelText("Erstattungsbetrag in Euro"), "5");
  await user.type(within(detail).getByLabelText("Grund der Rückzahlung"), "Begleitperson entfallen");
  await user.click(save);
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(3));
  expect(apiMock.post.mock.calls[2][1].request_id).not.toBe(first.request_id);
});

test("Gutschrift-Entwurf bei Abmeldung (#843): Schalter in Finanzen, der Prüffall nennt den Entwurf", async () => {
  const user = userEvent.setup();
  const withDraft = {
    ...OVERVIEW,
    dolibarr: { ...OVERVIEW.dolibarr, credit_note_draft_on_cancel: false },
    cases: [{ ...OVERVIEW.cases[0], detail: { ...OVERVIEW.cases[0].detail, credit_note: "Gutschrift-Entwurf (PROV12) über den ganzen Betrag liegt in Dolibarr bereit – prüfen (Teilbetrag?) und freigeben.", credit_note_ref: "(PROV12)" } }],
  };
  apiMock.get.mockImplementation(async (url) => (url === "/admin/finance/overview" ? { data: withDraft } : { data: DETAIL }));
  apiMock.put.mockResolvedValue({ data: { credit_note_draft_on_cancel: true, dropped: 0 } });
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const toggle = await screen.findByTestId("finance-credit-draft-toggle");
  expect(toggle).not.toBeChecked();
  expect(screen.getByTestId("finance-credit-draft")).toHaveTextContent("die Website gibt nie frei");
  await user.click(toggle);
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/finance/settings", { credit_note_draft_on_cancel: true }));
  expect(screen.getByTestId("finance-case-facts-c1")).toHaveTextContent("Gutschrift-Entwurf (PROV12) über den ganzen Betrag liegt in Dolibarr bereit");
});

test("ohne Schreibzugriff kein Schalter für Gutschrift-Entwürfe", async () => {
  apiMock.get.mockImplementation(async (url) => (url === "/admin/finance/overview" ? { data: { ...OVERVIEW, dolibarr: { ...OVERVIEW.dolibarr, write_capable: false } } } : { data: DETAIL }));
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await screen.findByTestId("finance-dolibarr");
  expect(screen.queryByTestId("finance-credit-draft")).toBeNull();
});

test("Filter gehen als Abfrage an den Server, „Alles abgleichen“ ruft den Abgleich", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await screen.findByTestId("finance-order-o1");
  await user.selectOptions(screen.getByTestId("finance-filter-kind"), "tournament");
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/finance/overview", { params: { kind: "tournament" } }));
  await user.click(screen.getByTestId("finance-reconcile"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/finance/reconcile"));
});

test("Rechnungs-PDF (#840): Belege ohne bestätigtes PDF werden nachgezogen, der Grund steht am Auftrag", async () => {
  const { toast } = await import("sonner");
  const user = userEvent.setup();
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: { ...OVERVIEW, pdfs: { unconfirmed: 3, failed: 1 } } };
    if (url === "/admin/finance/orders/o2") return { data: { ...DETAIL, order: { ...DETAIL.order, pdf_missing: true, pdf_error_text: "Dem Website-Benutzer fehlt in Dolibarr das Recht „Rechnungen erstellen/bearbeiten“." } } };
    throw new Error(url);
  });
  apiMock.post.mockResolvedValue({ data: { summary: "2 PDFs erzeugt, 1 hatte schon eins." } });
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const row = await screen.findByTestId("finance-pdfs");
  expect(row).toHaveTextContent("3 freigegebene Belege ohne bestätigtes PDF – bei 1 ist das Erzeugen gescheitert");
  await user.click(screen.getByTestId("finance-pdfs-build"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/finance/pdfs/build-missing"));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("2 PDFs erzeugt, 1 hatte schon eins."));

  await user.click(await screen.findByTestId("finance-detail-o2"));
  expect(await screen.findByTestId("finance-detail-pdf-missing")).toHaveTextContent("PDF fehlt: Dem Website-Benutzer fehlt in Dolibarr das Recht „Rechnungen erstellen/bearbeiten“.");
});

test("ohne offene PDFs gibt es keinen Knopf", async () => {
  apiMock.get.mockImplementation(async (url) => (url === "/admin/finance/overview" ? { data: { ...OVERVIEW, pdfs: { unconfirmed: 0, failed: 0 } } } : { data: DETAIL }));
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await screen.findByTestId("finance-order-o1");
  expect(screen.queryByTestId("finance-pdfs")).toBeNull();
});

test("wo Belege hängen (#842): drei Knöpfe mit Zahl, ein Klick fragt nur diese ab, Beleg in Dolibarr, Export mit Blick im Namen", async () => {
  const user = userEvent.setup();
  const attention = { attention: { overdue: 2, pdf_missing: 1, draft_old: 0 }, attention_labels: { pdf_missing: "PDF fehlt", draft_old: "Entwurf seit mehr als 7 Tagen", overdue: "überfällig" } };
  const linked = { ...OVERVIEW.invoiced[0], dolibarr_url: "https://erp.example.test/compta/facture/card.php?facid=2" };
  apiMock.get.mockImplementation(async (url) => (url === "/admin/finance/overview" ? { data: { ...OVERVIEW, ...attention, invoiced: [linked] } } : { data: DETAIL }));
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const bar = await screen.findByTestId("finance-attention");
  expect(within(bar).getByTestId("finance-attention-overdue")).toHaveTextContent("Überfällig · 2");
  expect(within(bar).getByTestId("finance-attention-pdf_missing")).toHaveTextContent("PDF fehlt · 1");
  expect(within(bar).getByTestId("finance-attention-draft_old")).toHaveTextContent("Entwurf seit mehr als 7 Tagen · 0");
  expect(screen.queryByTestId("finance-attention-ok")).toBeNull();
  const link = screen.getByTestId("finance-dolibarr-o2");
  expect(link).toHaveAttribute("href", "https://erp.example.test/compta/facture/card.php?facid=2");
  expect(link).toHaveAttribute("target", "_blank");

  await user.click(screen.getByTestId("finance-attention-overdue"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/finance/overview", { params: { attention: "overdue" } }));
  expect(screen.getByTestId("finance-attention-overdue")).toHaveAttribute("aria-pressed", "true");
  expect(csvFilename(new Date("2026-10-03T12:00:00Z"), "overdue")).toBe("abrechnung-überfällig-2026-10-03.csv");
  await user.click(screen.getByTestId("finance-attention-overdue"));
  await waitFor(() => expect(apiMock.get).toHaveBeenLastCalledWith("/admin/finance/overview", { params: {} }));
});

test("ohne Treffer steht „alles in Ordnung“; aus der Tageszentrale kommt der Blick über die Adresse", async () => {
  apiMock.get.mockImplementation(async (url) => (url === "/admin/finance/overview"
    ? { data: { ...OVERVIEW, invoiced: [], attention: { overdue: 0, pdf_missing: 0, draft_old: 0 }, attention_labels: { pdf_missing: "PDF fehlt", draft_old: "Entwurf seit mehr als 7 Tagen", overdue: "überfällig" } } }
    : { data: DETAIL }));
  render(<MemoryRouter initialEntries={["/admin/finance?attention=overdue"]}><AdminFinancePage /></MemoryRouter>);
  expect(await screen.findByTestId("finance-attention-ok")).toHaveTextContent("Alles in Ordnung");
  expect(apiMock.get).toHaveBeenCalledWith("/admin/finance/overview", { params: { attention: "overdue" } });
  expect(screen.getByTestId("finance-attention-empty")).toHaveTextContent("Kein Beleg in dieser Auswahl.");
});

// Rechnungsangaben (#1358): der Hinweis „fehlen noch“ führt in den eigenen Reiter - nicht mehr nach Dolibarr.
test("der Hinweis auf fehlende Konditionen öffnet den Reiter Rechnungsangaben", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/finance/overview") return { data: OVERVIEW };
    if (url === "/admin/finance/invoice-details") return { data: { connected: true, write_capable: true, tax_rates: {}, tax_confirmed: null, invoice_auto_validate: false, terms: { complete: false, pdf_langs: [] } } };
    if (url === "/admin/finance/invoice-options") return { data: { available: false, terms: null, modes: null, accounts: null, suggested: {} } };
    throw new Error(url);
  });
  const user = userEvent.setup();
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  const hint = await screen.findByTestId("finance-terms-hint");
  expect(hint).not.toHaveTextContent("Schreibzugriff eintragen");
  await user.click(screen.getByTestId("finance-terms-hint-link"));
  expect(await screen.findByTestId("invoice-details")).toBeInTheDocument();
  expect(screen.getByTestId("finance-tab-rechnungsangaben")).toHaveAttribute("aria-selected", "true");
  expect(screen.queryByTestId("finance-summary")).toBeNull();
});

// #990: am Handy werden die Tabellen nicht abgeschnitten - sie liegen in einer Fläche, die seitlich scrollt (Wischen
// oder Tastatur), mit Namen für Screenreader. Ob es wirklich überläuft, misst der Browser-Test bei 390 px.
test("die Tabellen liegen in einer seitlich scrollbaren, bedienbaren Fläche statt abgeschnitten", async () => {
  render(<MemoryRouter><AdminFinancePage /></MemoryRouter>);
  await screen.findByTestId("finance-order-o1");
  await screen.findByTestId("finance-invoice-o2");
  for (const [testId, name, row] of [["finance-open-scroll", "Offene Rechnungsaufträge", "finance-order-o1"], ["finance-invoiced-scroll", "Angelegte Rechnungen", "finance-invoice-o2"]]) {
    const region = screen.getByTestId(testId);
    expect(region).toHaveAttribute("role", "region");
    expect(region).toHaveAccessibleName(name);
    expect(region).toHaveAttribute("tabindex", "0");
    expect(region.className).toContain("tls-swipe");
    expect(region.className).not.toContain("overflow-hidden");
    expect(within(region).getByTestId(row)).toBeInTheDocument();
    expect(region.querySelector("table").className).toMatch(/min-w-(\d+|\[)/);
  }
});
