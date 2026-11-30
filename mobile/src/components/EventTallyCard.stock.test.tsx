import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import React from "react";
import { stockHint } from "../lib/eventTally";
import { EventTallyCard } from "./EventTallyCard";

// Bestand der Strichliste (#2655) in der App - wie im Web (TallyStock, EventTally): ab 5 Stück „Nur noch X“, bei 0 der
// schräge Stempel „Ausverkauft“, die Kachel nimmt dann keinen Tipp. Ohne die Felder (älterer Server) bleibt alles wie bisher.

const mockPost = jest.fn();
const mockGet = jest.fn();
jest.mock("../lib/api", () => ({
  api: { post: (...args: unknown[]) => mockPost(...args), get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  resolveMediaUrl: (url: string) => (url ? `https://lionsquad.test${url}` : ""),
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const COLA = { id: "d1", name: "Cola", price_cents: 250 };
const BIER = { id: "d2", name: "Bier", price_cents: 350 };
const guest = { key: "user:u1", kind: "user", self: true, name: "", count: 0, total_cents: 0, paid_cents: 0, balance_cents: 0, pay_status: "none", marks: [] };
const tally = (drinks: unknown[], extra: Record<string, unknown> = {}) => ({
  enabled: true, status: "open", status_label: "Offen", drinks, window: "open", window_text: "", can_mark: true, reason: null, reason_text: "", guests: [guest], ...extra,
});

beforeEach(() => jest.clearAllMocks());

test("Bestand in Worten: ausverkauft, nur noch X, sonst nichts - Unsinn zählt nicht", () => {
  expect(stockHint({ sold_out: true, stock_left: 0 })).toEqual({ soldOut: true, left: 0, label: "Ausverkauft" });
  expect(stockHint({ stock_left: 3 })).toEqual({ soldOut: false, left: 3, label: "Nur noch 3" });
  expect(stockHint({})).toEqual({ soldOut: false, left: null, label: "" });
  expect(stockHint({ stock_left: null })).toEqual({ soldOut: false, left: null, label: "" });
  expect(stockHint({ stock_left: 0 })).toEqual({ soldOut: false, left: null, label: "" });
  expect(stockHint({ stock_left: 2.5 })).toEqual({ soldOut: false, left: null, label: "" });
  expect(stockHint(null)).toEqual({ soldOut: false, left: null, label: "" });
});

test("ausverkauft: Stempel, keine Taste, Bedienhilfe „Cola, ausverkauft“ - ein Tipp setzt keinen Strich", async () => {
  await render(<EventTallyCard eventId="e1" tally={tally([{ ...COLA, sold_out: true, stock_left: 0 }, BIER])} signedIn onSignIn={jest.fn()} />);
  const tile = screen.getByTestId("event-tally-drink-d1");
  expect(tile.props.accessibilityLabel).toBe("Cola, ausverkauft");
  expect(tile.props.accessibilityState).toMatchObject({ disabled: true });
  expect(screen.getByTestId("event-tally-drink-stamp-d1", { includeHiddenElements: true })).toHaveTextContent("AUSVERKAUFT");
  expect(screen.queryByRole("button", { name: /Cola/ })).toBeNull();
  await fireEvent.press(tile);
  expect(mockPost).not.toHaveBeenCalled();
  // Das andere Getränk bleibt tippbar, ohne Stempel.
  expect(screen.getByRole("button", { name: "Bier, 3,50 € – Strich setzen" })).toBeTruthy();
  expect(screen.queryByTestId("event-tally-drink-stamp-d2", { includeHiddenElements: true })).toBeNull();
});

test("wenige da: „Nur noch 3“ unter dem Namen, die Kachel bleibt tippbar", async () => {
  await render(<EventTallyCard eventId="e1" tally={tally([{ ...COLA, stock_left: 3 }, BIER])} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-tally-drink-left-d1")).toHaveTextContent("Nur noch 3");
  // Der knappe Bestand wird mit vorgelesen.
  expect(screen.getByRole("button", { name: "Cola, 2,50 €, Nur noch 3 – Strich setzen" })).toBeTruthy();
  expect(screen.getByRole("button", { name: "Bier, 3,50 € – Strich setzen" })).toBeTruthy();
  expect(screen.queryByTestId("event-tally-drink-left-d2")).toBeNull();
});

test("ohne Bestand-Felder (älterer Server): kein Hinweis, kein Stempel, alles tippbar", async () => {
  await render(<EventTallyCard eventId="e1" tally={tally([COLA, BIER])} signedIn onSignIn={jest.fn()} />);
  expect(screen.queryByTestId("event-tally-drink-left-d1")).toBeNull();
  expect(screen.queryByTestId("event-tally-drink-stamp-d1", { includeHiddenElements: true })).toBeNull();
  expect(screen.getByRole("button", { name: "Cola, 2,50 € – Strich setzen" })).toBeTruthy();
});

test("ausverkauft auch zum Lesen (ohne Anmeldung): Stempel und Bedienhilfe", async () => {
  await render(<EventTallyCard eventId="e1" tally={tally([{ ...COLA, sold_out: true }], { can_mark: false, reason: "login", reason_text: "Melde dich an." })} signedIn={false} onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-tally-drink-d1").props.accessibilityLabel).toBe("Cola, ausverkauft");
  expect(screen.getByTestId("event-tally-drink-stamp-d1", { includeHiddenElements: true })).toBeTruthy();
});

test("in der Zwischenzeit ausverkauft (409): Satz des Servers, dann der neue Stand mit Stempel", async () => {
  mockPost.mockRejectedValueOnce({ response: { status: 409, data: { detail: "Cola ist ausverkauft." } } });
  mockGet.mockResolvedValueOnce({ data: tally([{ ...COLA, sold_out: true, stock_left: 0 }, BIER]) });
  await render(<EventTallyCard eventId="e1" tally={tally([{ ...COLA, stock_left: 1 }, BIER])} signedIn onSignIn={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-drink-stamp-d1", { includeHiddenElements: true })).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/events/e1/tally", undefined);
  expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Cola ist ausverkauft.");
  expect(screen.queryByTestId("event-tally-drink-left-d1")).toBeNull();
});
