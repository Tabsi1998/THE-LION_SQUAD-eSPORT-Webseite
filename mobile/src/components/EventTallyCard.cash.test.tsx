import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import React from "react";
import { Alert } from "react-native";
import { resetVibration } from "../lib/vibration";
import { EventTallyCard } from "./EventTallyCard";

// Selbst einzahlen (#3317) in der App - dieselben Routen wie das Web: POST …/tally/payments mit Betrag und `tap_id`,
// …/payments/{id}/revoke zum Zurücknehmen. Passend, feste Beträge, eigener Betrag; mehr als offen wird Guthaben.

const mockPost = jest.fn();
const mockGet = jest.fn();
jest.mock("../lib/api", () => ({
  api: { post: (...args: unknown[]) => mockPost(...args), get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  resolveMediaUrl: (url: string) => (url ? `https://lionsquad.test${url}` : ""),
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const NOW = new Date("2026-12-31T21:00:00Z");
const BIER = { id: "d2", name: "Bier", price_cents: 350 };
const MARK = { id: "m1", drink_id: "d2", drink_name: "Bier", price_cents: 350, created_at: "2026-12-31T20:00:00Z", via: "web", via_label: "Handy/Website", can_revoke: true };
const OWN_PAY = { id: "p2", cents: 350, payout: false, paid_at: "2026-12-31T20:50:00Z", via_label: "Handy/Website", can_revoke: true };
const TERMINAL_PAY = { id: "p1", cents: 500, payout: false, paid_at: "2026-12-31T20:40:00Z", via_label: "Terminal", can_revoke: false };

function guest(paid: number, payments: unknown[] = []) {
  const total = 350;
  return {
    key: "user:u1", kind: "user", self: true, name: "", count: 1, total_cents: total, paid_cents: paid,
    balance_cents: Math.max(0, total - paid), overpaid_cents: Math.max(0, paid - total),
    pay_status: paid >= total ? "paid" : "open", marks: [MARK], payments,
  };
}

function tally(extra: Record<string, unknown> = {}) {
  return {
    enabled: true, status: "open", drinks: [BIER], window: "open", window_text: "", can_mark: true,
    reason: null, reason_text: "", guests: [guest(0)], ...extra,
  };
}

async function open(raw = tally()) {
  await render(<EventTallyCard eventId="e1" tally={raw} signedIn onSignIn={jest.fn()} now={NOW} />);
  expect(screen.queryByTestId("event-tally-pay-in")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-tally-cash-open"));
}

beforeEach(() => {
  jest.clearAllMocks();
  resetVibration();
});

test("passend eintragen: der offene Betrag geht mit Kennung an den Server, danach steht „Bezahlt“ und die Zahlung", async () => {
  mockPost.mockResolvedValue({ data: { duplicate: false, tally: tally({ guests: [guest(350, [OWN_PAY])] }) } });
  await open();
  expect(screen.getByTestId("event-tally-pay-in-exact")).toHaveTextContent("3,50 €Passend – alles, was offen ist");
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-exact"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("3,50 € eingetragen, danke!"));
  const [path, body] = mockPost.mock.calls[0];
  expect(path).toBe("/events/e1/tally/payments");
  expect(body.cents).toBe(350);
  expect(body.tap_id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  expect(screen.getByTestId("event-tally-pay")).toHaveTextContent(/^Bezahlt$/i);
  expect(screen.getByTestId("event-tally-payment-p2")).toHaveTextContent(/3,50 € bezahlt\s*heute 21:50 · Handy\/Website/);
  // Nichts mehr offen: „Passend“ verschwindet, die festen Beträge bleiben für Guthaben.
  expect(screen.queryByTestId("event-tally-pay-in-exact")).toBeNull();
  expect(screen.getByTestId("event-tally-pay-in-1000")).toBeTruthy();
});

test("fester Betrag über dem Offenen wird Guthaben", async () => {
  mockPost.mockResolvedValue({ data: { tally: tally({ guests: [guest(1000, [{ ...OWN_PAY, cents: 1000 }])] }) } });
  await open();
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-1000"));
  await waitFor(() => expect(screen.getByTestId("event-tally-pay")).toHaveTextContent(/^Guthaben$/i));
  expect(mockPost.mock.calls[0][1].cents).toBe(1000);
  expect(screen.getByTestId("event-tally-sumline")).toHaveTextContent(/Guthaben 6,50 €$/);
});

test("eigener Betrag: Unsinn sperrt den Knopf mit Hinweis, „7,50“ bucht 750 Cent und leert das Feld", async () => {
  mockPost.mockResolvedValue({ data: { tally: tally({ guests: [guest(750, [{ ...OWN_PAY, cents: 750 }])] }) } });
  await open();
  await fireEvent.changeText(screen.getByTestId("event-tally-pay-in-own"), "600");
  expect(screen.getByTestId("event-tally-pay-in-own-hint")).toHaveTextContent(/höchstens 500 €/);
  expect(screen.getByTestId("event-tally-pay-in-own-pay").props.accessibilityState.disabled).toBe(true);
  await fireEvent.changeText(screen.getByTestId("event-tally-pay-in-own"), "7,50");
  expect(screen.queryByTestId("event-tally-pay-in-own-hint")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-own-pay"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("7,50 € eingetragen, danke!"));
  expect(mockPost.mock.calls[0][1].cents).toBe(750);
  expect(screen.getByTestId("event-tally-pay-in-own").props.value).toBe("");
});

test("ohne Antwort bleibt die Kennung: derselbe Betrag noch einmal zählt einmal; eine Absage gibt sie frei", async () => {
  mockPost.mockRejectedValueOnce(new Error("Network Error"));
  await open();
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-500"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent(/^Keine Verbindung/));
  mockPost.mockResolvedValueOnce({ data: { duplicate: true, tally: tally({ guests: [guest(500, [{ ...OWN_PAY, cents: 500 }])] }) } });
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-500"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("5,00 € waren schon eingetragen."));
  expect(mockPost.mock.calls[1][1].tap_id).toBe(mockPost.mock.calls[0][1].tap_id);

  mockPost.mockRejectedValueOnce({ response: { status: 400, data: { detail: "Betrag: über 0 und höchstens 500 € auf einmal." } } });
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-2000"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent(/höchstens 500 €/));
  mockPost.mockResolvedValueOnce({ data: {} });
  await fireEvent.press(screen.getByTestId("event-tally-pay-in-2000"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(4));
  expect(mockPost.mock.calls[3][1].tap_id).not.toBe(mockPost.mock.calls[2][1].tap_id);
});

test("vertippt: eigene Handy-Zahlung nach Rückfrage zurücknehmen, Terminal-Zahlung nicht", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation((_title, _text, buttons) => {
    buttons?.find((button) => button.text === "Zurücknehmen")?.onPress?.();
  });
  mockPost.mockResolvedValue({ data: { ok: true, tally: tally({ guests: [guest(500, [TERMINAL_PAY])] }) } });
  await render(<EventTallyCard eventId="e1" tally={tally({ guests: [guest(850, [OWN_PAY, TERMINAL_PAY])] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  expect(screen.queryByTestId("event-tally-payment-revoke-p1")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-tally-payment-revoke-p2"));
  expect(alert.mock.calls[0][0]).toBe("Zahlung zurücknehmen?");
  expect(alert.mock.calls[0][1]).toContain("Nimm das Geld auch wieder aus der Kassa.");
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Zahlung zurückgenommen."));
  expect(mockPost).toHaveBeenCalledWith("/events/e1/tally/payments/p2/revoke", {}, undefined);
  expect(screen.queryByTestId("event-tally-payment-p2")).toBeNull();
  expect(screen.getByTestId("event-tally-payment-p1")).toBeTruthy();
  alert.mockRestore();
});

test("wer nicht buchen darf, sieht kein Einzahlen – die Zahlungen bleiben sichtbar", async () => {
  await render(<EventTallyCard eventId="e1" tally={tally({ status: "closed", can_mark: false, guests: [guest(350, [{ ...OWN_PAY, can_revoke: false }])] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  expect(screen.queryByTestId("event-tally-cash")).toBeNull();
  expect(screen.getByTestId("event-tally-payment-p2")).toBeTruthy();
  expect(screen.queryByTestId("event-tally-payment-revoke-p2")).toBeNull();
});
