import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";

// Meine Rechnungen (#296): offen oben, Archiv unten, PDF im Betrachter, Bezahlen fragt den Server
// im Moment des Klicks – und bei Ausfall bleibt der letzte Stand ohne Bezahlen-Knopf.

const apiMock = { get: vi.fn(), post: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, API: "/api", formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/DocumentViewer", () => ({ DocumentViewer: ({ path, title, onClose }) => <div data-testid="viewer">{title} · {path}<button type="button" onClick={onClose}>zu</button></div> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("sonner", () => ({ toast: toastMock }));

const MyInvoicesPage = (await import("./MyInvoicesPage")).default;

const DATA = {
  connected: true, available: true, currency: "EUR", as_of: "2026-09-21T10:00:00+00:00",
  summary: { count: 3, open_count: 1, open_total: 60, overdue_count: 1 },
  invoices: [
    { key: "d-31", ref: "FA-31", type: "standard", type_label: "Rechnung", status: "overdue", status_label: "überfällig", date: "2026-08-01", due_date: "2026-08-15", total: 60, remaining: 60, overdue: true, is_fee: true, can_pay: true },
    { key: "d-30", ref: "FA-30", type: "standard", type_label: "Rechnung", status: "paid", status_label: "bezahlt", date: "2025-08-01", total: 60, remaining: 0, is_fee: true, can_pay: false },
    { key: "d-29", ref: "AV-29", type: "credit_note", type_label: "Gutschrift", status: "paid", status_label: "bezahlt", date: "2025-02-01", total: -10, remaining: 0, is_fee: false, can_pay: false },
  ],
};

// Die geteilte Anfrage (#2059) merkt sich Antworten kurz - jeder Test fragt frisch.
const { gemeinsamVergessen } = await import("@/lib/gemeinsamLaden");

beforeEach(() => {
  gemeinsamVergessen();
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: DATA });
});

const renderPage = () => render(<MemoryRouter><MyInvoicesPage /></MemoryRouter>);

test("offen oben mit Bezahlen, Archiv unten ohne; Ansehen öffnet den Betrachter mit dem eigenen Beleg", async () => {
  const user = userEvent.setup();
  renderPage();
  expect(await screen.findByTestId("invoices-summary")).toHaveTextContent("1 offener Beleg über");
  expect(screen.getByTestId("invoice-pay-d-31")).toBeInTheDocument();
  expect(screen.queryByTestId("invoice-pay-d-30")).toBeNull();
  expect(screen.getByTestId("invoice-d-29")).toHaveTextContent("Gutschrift");
  await user.click(screen.getByTestId("invoice-view-d-31"));
  expect(screen.getByTestId("viewer")).toHaveTextContent("Rechnung FA-31 · /account/invoices/d-31/pdf");
});

test("„Stimmt etwas nicht?“ führt zum Kontaktformular mit Thema Rechnung (#2131)", async () => {
  renderPage();
  const link = await screen.findByTestId("invoices-contact");
  const url = new URL(link.getAttribute("href"), "https://example.test");
  expect(url.pathname).toBe("/contact");
  expect(url.searchParams.get("topic")).toBe("invoice");
  expect(url.searchParams.get("subject")).toBe("Frage zu meiner Rechnung");
});

test("Bezahlen fragt den Server und folgt seinem Ziel; ein 409 wird erklärt", async () => {
  const user = userEvent.setup();
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  apiMock.post.mockResolvedValueOnce({ data: { url: "https://erp.example.test/public/payment/x" } });
  renderPage();
  await user.click(await screen.findByTestId("invoice-pay-d-31"));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("https://erp.example.test/public/payment/x"));
  expect(apiMock.post).toHaveBeenCalledWith("/account/invoices/d-31/pay");

  apiMock.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: "Dieser Beleg lässt sich nicht (mehr) online bezahlen." } } });
  await user.click(screen.getByTestId("invoice-pay-d-31"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Dieser Beleg lässt sich nicht (mehr) online bezahlen."));
  vi.unstubAllGlobals();
});

test("bei Ausfall steht der letzte Stand da, Bezahlen ist weg", async () => {
  apiMock.get.mockResolvedValue({ data: { ...DATA, available: false, reason_text: "Dolibarr ist nicht erreichbar", invoices: DATA.invoices.map((row) => ({ ...row, can_pay: false })) } });
  renderPage();
  expect(await screen.findByTestId("invoices-outage")).toHaveTextContent("nicht erreichbar");
  expect(screen.getByTestId("invoice-d-31")).toBeInTheDocument();
  expect(screen.queryByTestId("invoice-pay-d-31")).toBeNull();
});

test("ohne Zuordnung eine Erklärung statt einer leeren Seite", async () => {
  apiMock.get.mockResolvedValue({ data: { connected: false, available: true, invoices: [], summary: { count: 0 }, currency: "EUR" } });
  renderPage();
  expect(await screen.findByTestId("invoices-summary")).toHaveTextContent("noch keine Rechnungen zu deinem Konto");
});

test("Quelle am Beleg, Filter nach Quelle und Stand (#320) - der Weg zurück kommt von „Mein Bereich“ (#2059)", async () => {
  const user = userEvent.setup();
  const event = { key: "d-501", ref: "FA2609-0501", type: "standard", type_label: "Rechnung", status: "open", status_label: "offen", date: "2026-09-01", total: 40, remaining: 40, is_fee: false, can_pay: false, source: "event", source_label: "Weihnachtsfeier", booking: { name: "Weihnachtsfeier", date: "12.12.2026", seats: 2, companions: 1, team: "", players: 0 } };
  apiMock.get.mockResolvedValue({ data: { ...DATA, member: false, sources: { club: 3, event: 1 }, invoices: [...DATA.invoices.map((row) => ({ ...row, source: "club" })), event] } });
  renderPage();
  expect(await screen.findByTestId("invoice-source-d-501")).toHaveTextContent("Weihnachtsfeier · 12.12.2026 · 2 Personen");
  expect(screen.queryByTestId("invoice-source-d-31")).toBeNull();

  await user.click(screen.getByTestId("invoices-source-event"));
  expect(screen.queryByTestId("invoice-d-31")).toBeNull();
  expect(screen.getByTestId("invoice-d-501")).toBeInTheDocument();

  await user.click(screen.getByTestId("invoices-source-all"));
  await user.click(screen.getByTestId("invoices-state-paid"));
  expect(screen.queryByTestId("invoice-d-501")).toBeNull();
  expect(screen.getByTestId("invoice-d-30")).toBeInTheDocument();
  expect(screen.getByTestId("invoice-d-29")).toBeInTheDocument();
});

function Where() {
  const location = useLocation();
  return <div data-testid="where">{location.search}</div>;
}

test("aus „Deine Rechnung ist da“ (#841): der genannte Beleg öffnet sich gleich – einmal; beim Schließen ist der Zusatz weg", async () => {
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={["/account/invoices?invoice=d-31"]}><MyInvoicesPage /><Where /></MemoryRouter>);
  expect(await screen.findByTestId("viewer")).toHaveTextContent("Rechnung FA-31 · /account/invoices/d-31/pdf");
  expect(screen.getByTestId("where").textContent).toBe("?invoice=d-31");
  await user.click(screen.getByRole("button", { name: "zu" }));
  expect(screen.queryByTestId("viewer")).toBeNull();
  expect(screen.getByTestId("where").textContent).toBe("");
});

// Zahlungs-QR-Code (#1244): Überweisungsangaben je offener Rechnung - Kopieren und QR für die Banking-App.
const TRANSFER = { name: "THE LION SQUAD Test", iban: "AT611904300234573201", bic: "TESTAT21XXX", amount: 60, currency: "EUR", reference: "FA-31" };
const WITH_QR = { ...DATA, payment_qr: true, invoices: DATA.invoices.map((row) => (row.key === "d-31" ? { ...row, transfer: TRANSFER } : row)) };

test("eingeschaltet: offene Rechnung mit Angaben zum Kopieren und QR-Code samt Alternativtext; „Bezahlen“ bleibt", async () => {
  apiMock.get.mockResolvedValue({ data: WITH_QR });
  renderPage();
  const box = await screen.findByTestId("invoice-transfer-d-31");
  expect(box).toHaveTextContent("THE LION SQUAD Test");
  expect(box).toHaveTextContent("AT61 1904 3002 3457 3201");
  expect(box).toHaveTextContent("TESTAT21XXX");
  expect(box).toHaveTextContent("60,00 €");
  expect(box).toHaveTextContent("FA-31");
  const qr = screen.getByRole("img", { name: /Zahlungs-QR-Code/ });
  expect(qr).toHaveAccessibleName(expect.stringContaining("IBAN: AT61 1904 3002 3457 3201"));
  expect(qr).toHaveAccessibleName(expect.stringContaining("Verwendungszweck: FA-31"));
  expect(qr.querySelector("svg")).not.toBeNull();
  expect(screen.getByTestId("invoice-pay-d-31")).toBeInTheDocument();
  expect(screen.queryByTestId("invoice-transfer-d-30")).toBeNull();
});

test("ausgeschaltet oder ohne lesbares Konto: nur „Bezahlen“, kein QR-Code, nichts zum Kopieren", async () => {
  apiMock.get.mockResolvedValue({ data: { ...DATA, payment_qr: false } });
  renderPage();
  expect(await screen.findByTestId("invoice-pay-d-31")).toBeInTheDocument();
  expect(screen.queryByTestId("invoice-transfer-d-31")).toBeNull();
  expect(screen.queryByRole("img", { name: /Zahlungs-QR-Code/ })).toBeNull();
});

test("„Kopieren“ legt den Wert ohne Leerzeichen ab und meldet es – sichtbar und für Screenreader", async () => {
  const user = userEvent.setup();
  const writeText = vi.spyOn(navigator.clipboard, "writeText");
  apiMock.get.mockResolvedValue({ data: WITH_QR });
  renderPage();
  const button = await screen.findByRole("button", { name: "IBAN kopieren" });
  await user.click(button);
  expect(writeText).toHaveBeenCalledWith("AT611904300234573201");
  expect(button).toHaveTextContent("Kopiert");
  expect(screen.getByTestId("invoice-copy-status-d-31")).toHaveTextContent("IBAN kopiert");
  await user.click(screen.getByRole("button", { name: "Betrag kopieren" }));
  expect(writeText).toHaveBeenLastCalledWith("60,00");
});

test("die Ansage leert sich mit dem Haken – eine zweite Kopie wird wieder angesagt", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    apiMock.get.mockResolvedValue({ data: WITH_QR });
    renderPage();
    const button = await screen.findByRole("button", { name: "IBAN kopieren" });
    await user.click(button);
    const status = screen.getByTestId("invoice-copy-status-d-31");
    expect(status).toHaveTextContent("IBAN kopiert");
    act(() => { vi.advanceTimersByTime(2000); });
    expect(status).toBeEmptyDOMElement();
    expect(button).toHaveTextContent("Kopieren");
    await user.click(button);
    expect(status).toHaveTextContent("IBAN kopiert");
  } finally {
    vi.useRealTimers();
  }
});

test("geht Kopieren nicht, sagt die Seite es", async () => {
  const user = userEvent.setup();
  vi.spyOn(navigator.clipboard, "writeText").mockRejectedValue(new Error("nein"));
  apiMock.get.mockResolvedValue({ data: WITH_QR });
  renderPage();
  await user.click(await screen.findByRole("button", { name: "Verwendungszweck kopieren" }));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Kopieren hat nicht geklappt – bitte den Wert markieren und kopieren."));
});

test("am Handy ist der QR-Code aufklappbar (zum Scannen mit einem zweiten Gerät)", async () => {
  const user = userEvent.setup();
  apiMock.get.mockResolvedValue({ data: WITH_QR });
  renderPage();
  const toggle = await screen.findByTestId("invoice-qr-toggle-d-31");
  expect(toggle).toHaveAttribute("aria-expanded", "false");
  const panel = document.getElementById(toggle.getAttribute("aria-controls"));
  expect(panel.className).toMatch(/(^|\s)hidden(\s|$)/);
  await user.click(toggle);
  expect(toggle).toHaveAttribute("aria-expanded", "true");
  expect(panel.className).not.toMatch(/(^|\s)hidden(\s|$)/);
});

test("ein unbekannter Beleg im Link öffnet nichts – die Liste steht wie immer da", async () => {
  render(<MemoryRouter initialEntries={["/account/invoices?invoice=d-999"]}><MyInvoicesPage /></MemoryRouter>);
  expect(await screen.findByTestId("invoice-d-31")).toBeInTheDocument();
  expect(screen.queryByTestId("viewer")).toBeNull();
});
