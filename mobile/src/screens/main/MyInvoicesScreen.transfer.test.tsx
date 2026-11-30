import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { MyInvoicesScreen } from "./MyInvoicesScreen";

// Zahlungsangaben (#1244) in der App - wie im Web (InvoiceTransfer): bei offenen Rechnungen mit `transfer` die Zeilen
// zum Kopieren, der Code nur aufgeklappt für ein zweites Gerät. Ohne `payment_qr` oder ohne `transfer` bleibt alles wie
// bisher. Testdaten synthetisch.

const mockGet = jest.fn();
const mockCopy = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("../../lib/memberDocuments", () => ({ openInvoice: jest.fn() }));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1" }, accessToken: "tok-1" }) }));
jest.mock("../../realtime/LiveChangesProvider", () => ({ useLiveRefresh: () => {} }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("expo-clipboard", () => ({ setStringAsync: (...args: unknown[]) => mockCopy(...args) }));

const navigation = { navigate: jest.fn() } as never;
const route = { key: "i", name: "MyInvoices" } as never;

const TRANSFER = { name: "THE LION SQUAD Test", iban: "AT611904300234573201", bic: "TESTAT21XXX", amount: 15, currency: "EUR", reference: "FA2609-0501" };
const OPEN = {
  key: "d-501", ref: "FA2609-0501", type: "standard", type_label: "Rechnung", date: "2026-09-01", total: 40, remaining: 15, status: "open",
  status_label: "offen", overdue: false, is_fee: false, can_pay: false, source: "event", source_label: "Weihnachtsfeier", booking: null, transfer: TRANSFER,
};
const PAID = { ...OPEN, key: "d-601", ref: "FA-601", status: "paid", status_label: "bezahlt", remaining: 0, transfer: undefined };
const DATA = {
  connected: true, available: true, currency: "EUR", member: false, payment_qr: true, sources: { event: 2 },
  summary: { count: 2, open_count: 1, open_total: 15, overdue_count: 0 }, invoices: [OPEN, PAID],
};

beforeEach(() => {
  jest.clearAllMocks();
  mockCopy.mockResolvedValue(true);
});

async function open(data: Record<string, unknown> = DATA) {
  mockGet.mockResolvedValue({ data });
  await render(<MyInvoicesScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("invoice-d-501")).toBeTruthy());
}

test("offene Rechnung mit Angaben: Empfänger, IBAN, BIC, Betrag, Verwendungszweck - je Zeile kopieren", async () => {
  await open();
  const box = within(screen.getByTestId("invoice-transfer-d-501"));
  expect(box.getByTestId("invoice-transfer-d-501-iban")).toHaveTextContent("AT61 1904 3002 3457 3201");
  expect(box.getByTestId("invoice-transfer-d-501-bic")).toHaveTextContent("TESTAT21XXX");
  expect(box.getByTestId("invoice-transfer-d-501-amount")).toHaveTextContent("15,00 €");
  expect(box.getByTestId("invoice-transfer-d-501-reference")).toHaveTextContent("FA2609-0501");
  expect(box.getByTestId("invoice-transfer-d-501-name")).toHaveTextContent("THE LION SQUAD Test");
  await fireEvent.press(screen.getByTestId("invoice-copy-d-501-iban"));
  await waitFor(() => expect(mockCopy).toHaveBeenCalledWith("AT611904300234573201"));
  await waitFor(() => expect(screen.getByTestId("invoice-copy-d-501-iban")).toHaveTextContent("Kopiert"));
  await fireEvent.press(screen.getByTestId("invoice-copy-d-501-amount"));
  await waitFor(() => expect(mockCopy).toHaveBeenCalledWith("15,00"));
  expect(screen.getByTestId("invoice-copy-d-501-iban")).toHaveTextContent("Kopieren");
  // Die bezahlte Rechnung hat keine Angaben.
  expect(screen.queryByTestId("invoice-transfer-d-601")).toBeNull();
  expect(screen.getByTestId("invoices-pay-hint")).toHaveTextContent(/die Angaben stehen bei der Rechnung zum Kopieren/);
  // Tippen auf die Rechnung öffnet weiter das PDF - die Kopierknöpfe liegen nicht darin.
  expect(within(screen.getByTestId("invoice-d-501")).queryByTestId("invoice-copy-d-501-iban")).toBeNull();
});

test("der Code ist zu und klappt für ein zweites Gerät auf", async () => {
  await open();
  expect(screen.queryByTestId("invoice-qr-d-501")).toBeNull();
  const toggle = screen.getByTestId("invoice-qr-toggle-d-501");
  expect(toggle).toHaveTextContent("QR-Code für ein zweites Gerät");
  expect(toggle.props.accessibilityState).toMatchObject({ expanded: false });
  await fireEvent.press(toggle);
  expect(screen.getByTestId("invoice-qr-d-501")).toHaveTextContent(/„Zahlen mit Code“/);
  expect(screen.getByLabelText(/^Zahlungs-QR-Code für die Banking-App – Empfänger: THE LION SQUAD Test, IBAN: AT61/)).toBeTruthy();
  await fireEvent.press(toggle);
  expect(screen.queryByTestId("invoice-qr-d-501")).toBeNull();
});

test("Kopieren scheitert: ein Satz statt Stille", async () => {
  mockCopy.mockRejectedValue(new Error("nope"));
  await open();
  await fireEvent.press(screen.getByTestId("invoice-copy-d-501-reference"));
  await waitFor(() => expect(screen.getByTestId("invoice-copy-failed-d-501")).toHaveTextContent(/Kopieren hat nicht geklappt/));
});

test("ohne `transfer` keine Angaben und kein Code - der alte Hinweis bleibt", async () => {
  await open({ ...DATA, invoices: [{ ...OPEN, transfer: undefined }] });
  expect(screen.queryByTestId("invoice-transfer-d-501")).toBeNull();
  expect(screen.queryByTestId("invoice-qr-toggle-d-501")).toBeNull();
  expect(screen.getByTestId("invoices-pay-hint")).toHaveTextContent(/Bankverbindung und Verwendungszweck stehen auf der Rechnung/);
});

test("Zahlungs-QR ausgeschaltet (`payment_qr` fehlt): keine Angaben, auch wenn ein `transfer` mitkäme", async () => {
  await open({ ...DATA, payment_qr: false });
  expect(screen.queryByTestId("invoice-transfer-d-501")).toBeNull();
});

test("Angaben, die nicht ins Code-Format passen: Kopier-Zeilen ja, Code nein", async () => {
  await open({ ...DATA, invoices: [{ ...OPEN, transfer: { ...TRANSFER, iban: "AT61" } }] });
  expect(screen.getByTestId("invoice-transfer-d-501")).toBeTruthy();
  expect(screen.queryByTestId("invoice-qr-toggle-d-501")).toBeNull();
});
