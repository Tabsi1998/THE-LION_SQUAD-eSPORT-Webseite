import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import * as Haptics from "expo-haptics";
import React from "react";
import { Alert } from "react-native";
import { resetVibration, setVibrationOn } from "../lib/vibration";
import { EventTallyCard } from "./EventTallyCard";

// Getränke-Strichliste (#2616) in der App: dieselben Routen wie das Web (POST …/tally/marks mit `tap_id`, …/revoke),
// eigene Summe mit offen/bezahlt, Zurücknehmen nur eigener Handy-Striche, außerhalb des Zeitfensters der Satz des Servers.

const mockPost = jest.fn();
const mockGet = jest.fn();
jest.mock("../lib/api", () => ({
  api: { post: (...args: unknown[]) => mockPost(...args), get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
  resolveMediaUrl: (url: string) => (url ? `https://lionsquad.test${url}` : ""),
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const NOW = new Date("2026-12-31T20:30:00Z");
const COLA = { id: "d1", name: "Cola", price_cents: 250, image_url: "/api/static/uploads/cola.png" };
const BIER = { id: "d2", name: "Bier", price_cents: 350 };
const WEB_MARK = { id: "m2", drink_id: "d1", drink_name: "Cola", price_cents: 250, created_at: "2026-12-31T20:10:00Z", via: "web", via_label: "Handy/Website", can_revoke: true };
const TERMINAL_MARK = { id: "m1", drink_id: "d2", drink_name: "Bier", price_cents: 350, created_at: "2026-12-31T20:00:00Z", via: "terminal", via_label: "Terminal", can_revoke: false };

function guest(marks: unknown[], extra: Record<string, unknown> = {}) {
  const total = (marks as Array<{ price_cents: number }>).reduce((sum, mark) => sum + mark.price_cents, 0);
  return { key: "user:u1", kind: "user", self: true, name: "", count: marks.length, total_cents: total, paid_cents: 0, balance_cents: total, pay_status: total ? "open" : "none", marks, ...extra };
}

function tally(extra: Record<string, unknown> = {}) {
  return {
    enabled: true, status: "open", status_label: "Offen", drinks: [COLA, BIER], window: "open", window_text: "", can_mark: true,
    reason: null, reason_text: "", guests: [guest([])], ...extra,
  };
}

const deferred = () => {
  let resolve!: (value: unknown) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise((ok, fail) => { resolve = ok; reject = fail; });
  return { promise, resolve, reject };
};

beforeEach(async () => {
  jest.clearAllMocks();
  resetVibration();
  await setVibrationOn(true);
});

test("ohne Strichliste: keine Karte", async () => {
  await render(<EventTallyCard eventId="e1" tally={undefined} signedIn onSignIn={jest.fn()} />);
  expect(screen.queryByTestId("event-tally")).toBeNull();
  await render(<EventTallyCard eventId="e1" tally={{ enabled: false }} signedIn onSignIn={jest.fn()} />);
  expect(screen.queryByTestId("event-tally")).toBeNull();
});

test("Getränk tippen: Strich mit Kennung, neue Summe, Bestätigung und ein leichter Stoß", async () => {
  mockPost.mockResolvedValue({ data: { mark: { id: "m9" }, duplicate: false, tally: tally({ guests: [guest([{ ...WEB_MARK, id: "m9" }])] }) } });
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} access="ZUGANG-123" now={NOW} />);
  expect(screen.getByTestId("event-tally-total")).toHaveTextContent("0,00 €");
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Cola eingetragen."));
  const [path, body, config] = mockPost.mock.calls[0];
  expect(path).toBe("/events/e1/tally/marks");
  expect(body.drink_id).toBe("d1");
  expect(body.tap_id).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  // Begleitpersonen-Zugang geht mit wie bei den Abstimmungen.
  expect(config).toEqual({ params: { access: "ZUGANG-123" } });
  expect(screen.getByTestId("event-tally-total")).toHaveTextContent("2,50 €");
  expect(screen.getByTestId("event-tally-sumline")).toHaveTextContent("1 Strich · 2,50 €");
  expect(screen.getByTestId("event-tally-pay")).toHaveTextContent(/^offen$/i);
  expect(screen.getByTestId("event-tally-mark-m9")).toBeTruthy();
  // Die neue Zeile leuchtet auf (Glow mit `active`), die anderen nicht.
  expect(screen.getByTestId("event-tally-mark-glow-m9")).toBeTruthy();
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(1);
});

test("Doppeltipp: der zweite Tipp, solange der erste unterwegs ist, setzt keinen zweiten Strich", async () => {
  const first = deferred();
  mockPost.mockReturnValueOnce(first.promise);
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await fireEvent.press(screen.getByTestId("event-tally-drink-d2"));
  expect(mockPost).toHaveBeenCalledTimes(1);
  await act(async () => { first.resolve({ data: { mark: { id: "m9" }, duplicate: false, tally: tally({ guests: [guest([{ ...WEB_MARK, id: "m9" }])] }) } }); });
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Cola eingetragen."));
});

test("ohne Verbindung: der nächste Versuch schickt dieselbe Kennung - der Server zählt ihn einmal", async () => {
  mockPost.mockRejectedValueOnce(new Error("Network Error"));
  mockPost.mockResolvedValueOnce({ data: { mark: { id: "m9" }, duplicate: true, tally: tally({ guests: [guest([{ ...WEB_MARK, id: "m9" }])] }) } });
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Keine Verbindung – bitte gleich noch einmal tippen."));
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Cola war schon eingetragen."));
  expect(mockPost.mock.calls[1][1].tap_id).toBe(mockPost.mock.calls[0][1].tap_id);
  // Schon eingetragen: kein Aufleuchten, kein Stoß.
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
});

test("Antwort des Servers ist da: der nächste Tipp ist ein neuer Strich mit neuer Kennung", async () => {
  mockPost.mockResolvedValue({ data: { mark: { id: "m9" }, duplicate: false, tally: tally() } });
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(1));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledTimes(2));
  expect(mockPost.mock.calls[1][1].tap_id).not.toBe(mockPost.mock.calls[0][1].tap_id);
});

test("Fenster zu, während die Seite offen ist (409): Satz des Servers, dann der neue Stand ohne Knöpfe", async () => {
  const closedText = "Die Strichliste ist am Handy und am Terminal zu – zwölf Stunden nach dem Ende. Korrekturen macht die Verwaltung.";
  mockPost.mockRejectedValueOnce({ response: { status: 409, data: { detail: closedText } } });
  mockGet.mockResolvedValueOnce({ data: tally({ window: "after", window_text: closedText, can_mark: false }) });
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-window")).toHaveTextContent(closedText));
  expect(mockGet).toHaveBeenCalledWith("/events/e1/tally", undefined);
  expect(screen.getByTestId("event-tally-message")).toHaveTextContent(closedText);
  expect(screen.queryByRole("button", { name: /Strich setzen/ })).toBeNull();
});

test("außerhalb des Zeitfensters: Getränke zum Lesen, der Satz zum Fenster, kein Strich", async () => {
  const before = "Die Strichliste öffnet am 31.12. um 18:00 – zwei Stunden vor Beginn.";
  await render(<EventTallyCard eventId="e1" tally={tally({ window: "before", window_text: before, can_mark: false })} signedIn onSignIn={jest.fn()} now={NOW} />);
  expect(screen.getByTestId("event-tally-window")).toHaveTextContent(before);
  expect(screen.queryByRole("button", { name: /Strich setzen/ })).toBeNull();
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  expect(mockPost).not.toHaveBeenCalled();
});

test("nicht angemeldet: Getränke lesen, Grund und „Anmelden“ - keine Summe", async () => {
  const onSignIn = jest.fn();
  const reason = "Striche setzen können nur Angemeldete – melde dich zuerst an.";
  await render(<EventTallyCard eventId="e1" tally={tally({ can_mark: false, reason: "login", reason_text: reason, guests: [] })} signedIn={false} onSignIn={onSignIn} now={NOW} />);
  expect(screen.getByText(reason)).toBeTruthy();
  expect(screen.queryByTestId("event-tally-own")).toBeNull();
  await fireEvent.press(screen.getByTestId("event-tally-sign-in"));
  expect(onSignIn).toHaveBeenCalledTimes(1);
});

test("nicht für dieses Event angemeldet: der Grund ohne Anmelde-Knopf", async () => {
  const reason = "Striche setzen können nur Angemeldete dieses Events.";
  await render(<EventTallyCard eventId="e1" tally={tally({ can_mark: false, reason: "not_registered", reason_text: reason, guests: [] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  expect(screen.getByTestId("event-tally-reason")).toHaveTextContent(reason);
  expect(screen.queryByTestId("event-tally-sign-in")).toBeNull();
});

test("zurücknehmen: nur eigene Handy-Striche, nach Rückfrage; Terminal-Striche nur mit Hinweis", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation((_title, _message, buttons) => { buttons?.[1]?.onPress?.(); });
  mockPost.mockResolvedValue({ data: { ok: true, tally: tally({ guests: [guest([TERMINAL_MARK])] }) } });
  await render(<EventTallyCard eventId="e1" tally={tally({ guests: [guest([WEB_MARK, TERMINAL_MARK])] })} signedIn onSignIn={jest.fn()} access="ZUGANG-123" now={NOW} />);
  expect(screen.queryByTestId("event-tally-revoke-m1")).toBeNull();
  expect(screen.getByTestId("event-tally-revoke-hint")).toHaveTextContent("Striche vom Terminal und von der Verwaltung korrigiert die Verwaltung.");
  await fireEvent.press(screen.getByTestId("event-tally-revoke-m2"));
  expect(alert.mock.calls[0][0]).toBe("Strich zurücknehmen?");
  expect(alert.mock.calls[0][1]).toMatch(/^Cola \(2,50 €\)/);
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Strich zurückgenommen."));
  expect(mockPost).toHaveBeenCalledWith("/events/e1/tally/marks/m2/revoke", {}, { params: { access: "ZUGANG-123" } });
  expect(screen.queryByTestId("event-tally-mark-m2")).toBeNull();
  expect(screen.getByTestId("event-tally-total")).toHaveTextContent("3,50 €");
  alert.mockRestore();
});

test("zurücknehmen abbrechen: nichts passiert", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation(() => {});
  await render(<EventTallyCard eventId="e1" tally={tally({ guests: [guest([WEB_MARK])] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-revoke-m2"));
  expect(alert).toHaveBeenCalledTimes(1);
  expect(mockPost).not.toHaveBeenCalled();
  alert.mockRestore();
});

test("fremden Strich zurücknehmen (403): der Satz des Servers, die Liste bleibt", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation((_title, _message, buttons) => { buttons?.[1]?.onPress?.(); });
  mockPost.mockRejectedValueOnce({ response: { status: 403, data: { detail: "Zurücknehmen kannst du nur deine eigenen Striche." } } });
  await render(<EventTallyCard eventId="e1" tally={tally({ guests: [guest([WEB_MARK])] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-revoke-m2"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Zurücknehmen kannst du nur deine eigenen Striche."));
  expect(screen.getByTestId("event-tally-mark-m2")).toBeTruthy();
  expect(mockGet).not.toHaveBeenCalled();
  alert.mockRestore();
});

test("zu alter Strich (Fenster vorbei, 409): Satz des Servers und der neue Stand ohne Zurücknehmen", async () => {
  const alert = jest.spyOn(Alert, "alert").mockImplementation((_title, _message, buttons) => { buttons?.[1]?.onPress?.(); });
  const closedText = "Die Strichliste ist am Handy und am Terminal zu – zwölf Stunden nach dem Ende. Korrekturen macht die Verwaltung.";
  mockPost.mockRejectedValueOnce({ response: { status: 409, data: { detail: closedText } } });
  mockGet.mockResolvedValueOnce({ data: tally({ window: "after", window_text: closedText, can_mark: false, guests: [guest([{ ...WEB_MARK, can_revoke: false }])] }) });
  await render(<EventTallyCard eventId="e1" tally={tally({ guests: [guest([WEB_MARK])] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-revoke-m2"));
  await waitFor(() => expect(screen.queryByTestId("event-tally-revoke-m2")).toBeNull());
  expect(screen.getByTestId("event-tally-message")).toHaveTextContent(closedText);
  alert.mockRestore();
});

test("abgeschlossen und bezahlt: Schilder und Satz, keine Knöpfe", async () => {
  const paid = guest([{ ...WEB_MARK, can_revoke: false }], { paid_cents: 250, balance_cents: 0, pay_status: "paid" });
  await render(<EventTallyCard eventId="e1" tally={tally({ status: "closed", can_mark: false, window: "after", window_text: "zu", guests: [paid] })} signedIn onSignIn={jest.fn()} now={NOW} />);
  expect(screen.getByTestId("event-tally-status")).toHaveTextContent(/^abgeschlossen$/i);
  expect(screen.getByTestId("event-tally-pay")).toHaveTextContent(/^bezahlt$/i);
  expect(screen.getByTestId("event-tally-sumline")).toHaveTextContent("1 Strich · 2,50 € · bezahlt 2,50 €");
  expect(screen.getByTestId("event-tally-closed")).toBeTruthy();
  // Abgeschlossen: der Satz zum Fenster fällt weg, der Abschluss sagt alles.
  expect(screen.queryByTestId("event-tally-window")).toBeNull();
  expect(screen.queryByTestId("event-tally-revoke-m2")).toBeNull();
});

test("Bilder (#2634): mit Bild das Bild, ohne Bild ein Glas - fehlende Felder brechen nichts", async () => {
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} now={NOW} />);
  // Cola hat ein Bild, Bier nicht.
  expect(screen.getAllByTestId("media-image-shell")).toHaveLength(1);
  expect(screen.getAllByTestId("event-tally-glass").length).toBeGreaterThanOrEqual(1);
});

test("Schalter „Vibration“ aus: der Strich kommt an, aber ohne Stoß", async () => {
  await setVibrationOn(false);
  mockPost.mockResolvedValue({ data: { mark: { id: "m9" }, duplicate: false, tally: tally({ guests: [guest([{ ...WEB_MARK, id: "m9" }])] }) } });
  await render(<EventTallyCard eventId="e1" tally={tally()} signedIn onSignIn={jest.fn()} now={NOW} />);
  await fireEvent.press(screen.getByTestId("event-tally-drink-d1"));
  await waitFor(() => expect(screen.getByTestId("event-tally-message")).toHaveTextContent("Cola eingetragen."));
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
});
