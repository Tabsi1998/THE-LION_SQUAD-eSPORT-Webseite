import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Rechnungskonditionen (#370) mit der Sprache der Rechnungs-PDFs (#840): Vorgabe Deutsch (Österreich), die Liste kommt
// vom Server; gespeichert wird mit den drei Konditionen.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { InvoiceTermsPanel } = await import("./InvoiceTermsPanel");

const LANGS = [{ code: "de_AT", label: "Deutsch (Österreich)" }, { code: "de_DE", label: "Deutsch (Deutschland)" }, { code: "", label: "wie in Dolibarr eingestellt" }];

test("die Sprache der PDFs wird mit den Konditionen gespeichert", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  render(<InvoiceTermsPanel terms={{ payment_term_id: 2, payment_mode_id: 2, bank_account_id: 1, complete: true, pdf_lang: "de_AT", pdf_langs: LANGS }} connected={false} busy="" onSave={onSave} />);
  const select = screen.getByTestId("invoice-terms-pdf-lang");
  expect(select).toHaveValue("de_AT");
  expect(screen.getByTestId("invoice-terms-save")).toBeDisabled();
  await user.selectOptions(select, "de_DE");
  await user.click(screen.getByTestId("invoice-terms-save"));
  expect(onSave).toHaveBeenCalledWith({ invoice_payment_term_id: 2, invoice_payment_mode_id: 2, invoice_bank_account_id: 1, invoice_pdf_lang: "de_DE" });
  expect(screen.queryByText(/Erst mit allen drei Angaben/)).toBeNull();
});

// Zahlungs-QR-Code bei Rechnungen (#1244): Einstellung beim Bankkonto, darunter, ob der Code erscheint - und wenn nicht, warum.
const READY = { enabled: true, ready: true, reason: null, reason_text: "", account: { name: "THE LION SQUAD Test", iban: "AT61 •••• •••• •••• 3201", bic: "TESTAT21XXX", label: "Girokonto" } };
const OPTIONS = { available: true, terms: [{ id: 2, code: "30D", label: "30 Tage" }], modes: [{ id: 4, code: "VIR", label: "Banküberweisung" }], accounts: [{ id: 1, code: "", label: "Girokonto" }], suggested: {} };
const TERMS = { payment_term_id: 2, payment_mode_id: 4, bank_account_id: 1, complete: true, payment_qr: true, pdf_lang: "de_AT", pdf_langs: LANGS };

test("Zahlungs-QR-Code: an, Konto lesbar - die Verwaltung sieht, welches Konto im Code steht", async () => {
  apiMock.get.mockResolvedValue({ data: { ...OPTIONS, payment_qr: READY } });
  render(<InvoiceTermsPanel terms={TERMS} connected busy="" onSave={() => {}} />);
  expect(screen.getByRole("checkbox", { name: /Zahlungs-QR-Code bei Rechnungen/ })).toBeChecked();
  const state = await screen.findByText(/Erscheint bei offenen Rechnungen/);
  expect(state.closest("[data-testid='invoice-terms-payment-qr-state']")).toHaveTextContent("THE LION SQUAD Test · AT61 •••• •••• •••• 3201 · TESTAT21XXX");
});

test("Zahlungs-QR-Code: ohne Kontorecht steht der Grund da", async () => {
  apiMock.get.mockResolvedValue({ data: { ...OPTIONS, accounts: null, payment_qr: { enabled: true, ready: false, reason: "forbidden", reason_text: "Dem Website-Benutzer fehlt in Dolibarr das Recht „Bankkonten einsehen“.", account: null } } });
  render(<InvoiceTermsPanel terms={TERMS} connected busy="" onSave={() => {}} />);
  await waitFor(() => expect(screen.getByTestId("invoice-terms-payment-qr-state")).toHaveTextContent("Erscheint gerade nicht – nur „Bezahlen“: Dem Website-Benutzer fehlt in Dolibarr das Recht „Bankkonten einsehen“."));
});

test("Zahlungs-QR-Code: scheitert das Laden, steht ein Grund da statt „Prüfe das Konto …“", async () => {
  apiMock.get.mockRejectedValue(new Error("weg"));
  render(<InvoiceTermsPanel terms={TERMS} connected busy="" onSave={() => {}} />);
  await waitFor(() => expect(screen.getByTestId("invoice-terms-payment-qr-state")).toHaveTextContent("Der Stand ließ sich gerade nicht laden"));
  expect(screen.getByTestId("invoice-terms-payment-qr-state")).not.toHaveTextContent("Prüfe das Konto");
});

test("Zahlungs-QR-Code: ausschalten speichert sofort, danach wird der Stand neu gelesen", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  apiMock.get.mockResolvedValue({ data: { ...OPTIONS, payment_qr: READY } });
  const { rerender } = render(<InvoiceTermsPanel terms={TERMS} connected busy="" onSave={onSave} />);
  await screen.findByText(/Erscheint bei offenen Rechnungen/);
  await user.click(screen.getByRole("checkbox", { name: /Zahlungs-QR-Code bei Rechnungen/ }));
  expect(onSave).toHaveBeenCalledWith({ invoice_payment_qr: false }, "Zahlungs-QR-Code ausgeschaltet – offene Rechnungen zeigen nur „Bezahlen“.");
  apiMock.get.mockResolvedValue({ data: { ...OPTIONS, payment_qr: { enabled: false, ready: false, reason: "off", reason_text: "Ausgeschaltet – bei offenen Rechnungen gibt es nur „Bezahlen“.", account: null } } });
  rerender(<InvoiceTermsPanel terms={{ ...TERMS, payment_qr: false }} connected busy="" onSave={onSave} />);
  await waitFor(() => expect(screen.getByTestId("invoice-terms-payment-qr-state")).toHaveTextContent("Ausgeschaltet"));
  expect(apiMock.get).toHaveBeenCalledTimes(2);
  expect(screen.getByRole("checkbox", { name: /Zahlungs-QR-Code bei Rechnungen/ })).not.toBeChecked();
});

test("ohne Liste vom Server steht Deutsch (Österreich) zur Wahl", () => {
  render(<InvoiceTermsPanel terms={{ complete: false }} connected={false} busy="" onSave={() => {}} />);
  expect(screen.getByTestId("invoice-terms-pdf-lang")).toHaveValue("de_AT");
  expect(screen.getByTestId("invoice-terms-pdf-lang")).toHaveTextContent("Deutsch (Österreich)");
});

test("solange die Listen laden, steht ein gesperrtes Auswahlfeld da - kein Feld für die Nummer, das danach getauscht wird", async () => {
  let resolveOptions;
  apiMock.get.mockImplementation(() => new Promise((resolve) => { resolveOptions = resolve; }));
  const user = userEvent.setup();
  render(<InvoiceTermsPanel terms={{ complete: false }} connected busy="" onSave={() => {}} />);
  const pending = screen.getByTestId("invoice-terms-payment_term_id");
  expect(pending.tagName).toBe("SELECT");
  expect(pending).toBeDisabled();
  resolveOptions({ data: { available: true, terms: [{ id: 2, code: "30D", label: "30 Tage" }], modes: [{ id: 4, code: "VIR", label: "Banküberweisung" }], accounts: null, suggested: {} } });
  await waitFor(() => expect(screen.getByTestId("invoice-terms-payment_term_id")).toBeEnabled());
  await user.selectOptions(screen.getByTestId("invoice-terms-payment_term_id"), "2");
  expect(screen.getByTestId("invoice-terms-payment_term_id")).toHaveValue("2");
  // Kontenliste nicht lesbar: erst jetzt das Feld für die Nummer von Hand.
  expect(screen.getByTestId("invoice-terms-bank_account_id").tagName).toBe("INPUT");
});

// Zahlungsziel Shop (#1717): eigenes Feld, gespeichert nur, wenn es sich geändert hat - das Ziel der Events bleibt.
test("Zahlungsziel Shop wird getrennt gespeichert", async () => {
  const user = userEvent.setup();
  const onSave = vi.fn();
  apiMock.get.mockResolvedValue({ data: { ...OPTIONS, terms: [{ id: 2, code: "30D", label: "30 Tage" }, { id: 7, code: "14D", label: "14 Tage" }], payment_qr: READY } });
  render(<InvoiceTermsPanel terms={TERMS} connected busy="" onSave={onSave} />);
  await screen.findAllByRole("option", { name: "14 Tage (14D)" });
  await user.selectOptions(screen.getByTestId("invoice-terms-shop_payment_term_id"), "7");
  expect(screen.getByTestId("invoice-terms-shop_payment_term_id")).toHaveValue("7");
  await user.click(screen.getByTestId("invoice-terms-save"));
  expect(onSave).toHaveBeenCalledWith({ invoice_payment_term_id: 2, invoice_payment_mode_id: 4, invoice_bank_account_id: 1, invoice_shop_payment_term_id: 7, invoice_pdf_lang: "de_AT" });
});
