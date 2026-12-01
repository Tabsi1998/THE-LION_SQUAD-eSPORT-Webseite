import React from "react";
import { AccessibilityInfo, StyleSheet } from "react-native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventParticipants, FOCUS_DELAY_MS, PARTICIPANTS_SHOWN, REVEAL_MOVING } from "./EventParticipants";
import { eventParticipantSummary } from "../lib/eventParticipants";
import type { EventRegistration } from "../types";

// Teilnehmer als Gesichter (#2676, wie ParticipantGrid mit scope „event“ im Web): Bild oder Anfangsbuchstaben, ein gelöschtes
// Konto als neutrales Symbol, „+2 Begleitung“, „Du“, beim Einlass Häkchen und „Fehlt noch“, die Warteliste für sich,
// darüber die Kopfzeile mit den Zahlen - auch ohne öffentliche Liste.

jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("./MediaImage", () => ({
  MediaImage: ({ uri, fallback }: { uri?: string | null; fallback?: React.ReactNode }) => {
    const { createElement } = jest.requireActual("react");
    const { Text } = jest.requireActual("react-native");
    return uri ? createElement(Text, { testID: "avatar" }, uri) : fallback;
  },
}));

const guest = (id: string, status: string, seats = 1, extra: Partial<EventRegistration> = {}): EventRegistration => (
  { id, status, display_name: `Probe ${id}`, user_id: `u-${id}`, seat_count: seats, companion_count: seats - 1, ...extra }
);

test("Kopfzeile mit den Wörtern des Webs - auch ohne öffentliche Liste", async () => {
  const event = { public_phase: { state: "registration_open" }, max_participants: 30, registration_summary: { registered_count: 6, reserved_seats: 8, spots_left: 22, waitlist_count: 1 } };
  await render(<EventParticipants summary={eventParticipantSummary(event, [])} active={[]} waitlist={[]} phase="before" userId="u-1" />);
  const summary = screen.getByTestId("event-participants-summary");
  expect(summary).toHaveTextContent("6 Anmeldungen · 8 Plätze belegt · 22 frei · 1 auf der Warteliste");
  expect(summary.props.accessibilityLabel).toBe("6 Anmeldungen, 8 Plätze belegt, 22 frei, 1 auf der Warteliste");
  // Der Balken ist für den Vorleser versteckt - die Zahlen sagt die Zeile.
  expect(screen.getByTestId("event-participants-summary-bar", { includeHiddenElements: true })).toBeTruthy();
  expect(screen.getByText("Angemeldet")).toBeTruthy();
  expect(screen.queryByTestId("event-participants-grid")).toBeNull();
  expect(screen.queryByTestId("event-waitlist")).toBeNull();
});

test("Gesichter: Bild aus avatar_url, sonst Anfangsbuchstaben; gelöscht neutral; „+2 Begleitung“ und „Du“", async () => {
  const active = [
    guest("a", "registered", 3, { avatar_url: "/uploads/probe-a.webp", display_name: "Paula Berger" }),
    guest("b", "registered", 1, { display_name: "NeonFalke", user_id: "u-me" }),
    guest("c", "registered", 1, { display_name: "Gelöschter User", deleted: true, user_id: null }),
  ];
  await render(<EventParticipants summary={null} active={active} waitlist={[]} phase="before" userId="u-me" />);
  const paula = screen.getByTestId("event-participant-a");
  expect(within(paula).getByTestId("avatar")).toHaveTextContent("/uploads/probe-a.webp");
  expect(screen.getByTestId("event-participant-plus-a")).toHaveTextContent("+2 Begleitung");
  expect(paula.props.accessibilityLabel).toBe("Paula Berger, +2 Begleitung");
  const mine = screen.getByTestId("event-participant-b");
  expect(mine).toHaveTextContent(/NF/);
  expect(within(mine).getByTestId("event-participant-me-b")).toHaveTextContent("Du");
  expect(within(mine).getByTestId("you-corners")).toBeTruthy();
  expect(mine.props.accessibilityLabel).toBe("NeonFalke, du");
  expect(screen.queryByTestId("event-participant-plus-b")).toBeNull();
  // Gelöschtes Konto: kein „GU“, kein Bild - ein neutrales Symbol.
  const gone = screen.getByTestId("event-participant-c");
  expect(within(gone).getByTestId("participant-deleted-c")).toBeTruthy();
  expect(gone).not.toHaveTextContent(/GU/);
  expect(within(gone).queryByTestId("event-participant-me-c")).toBeNull();
  // Vor dem Einlass weder Häkchen noch „Fehlt noch“.
  expect(screen.queryByTestId("event-participant-missing-a")).toBeNull();
});

test("Einlass: Häkchen bei Eingelassenen, „Fehlt noch“ bei den anderen - die Warteliste steht für sich, ohne Schild", async () => {
  const live = { public_phase: { state: "live" }, registration_summary: { admission_active: true, reserved_seats: 8, checked_in_seats: 6, waitlist_count: 1 } };
  const active = [guest("a", "checked_in", 6), guest("b", "registered", 2)];
  await render(<EventParticipants summary={eventParticipantSummary(live, active)} active={active} waitlist={[guest("w", "waitlist")]} phase="checkin" userId={null} />);
  expect(screen.getByTestId("event-participants-summary")).toHaveTextContent("6 von 8 Personen da · 2 fehlen noch · 1 auf der Warteliste");
  expect(screen.getByTestId("event-participant-check-a")).toBeTruthy();
  expect(screen.queryByTestId("event-participant-missing-a")).toBeNull();
  expect(screen.getByTestId("event-participant-missing-b")).toHaveTextContent("FEHLT NOCH");
  expect(screen.getByTestId("event-participant-b").props.accessibilityLabel).toBe("Probe b, +1 Begleitung, Fehlt noch");
  expect(screen.getByTestId("event-participant-a").props.accessibilityLabel).toMatch(/eingecheckt/);
  const waitlist = screen.getByTestId("event-waitlist");
  expect(within(waitlist).getByText("Warteliste")).toBeTruthy();
  expect(within(waitlist).getByTestId("event-waitlist-w")).toHaveTextContent(/Probe w/);
  expect(within(waitlist).queryByTestId("event-waitlist-missing-w")).toBeNull();
});

test("„+N weitere“ deckt den Rest auf und gibt der ersten neuen Kachel den Fokus des Vorlesers", async () => {
  const focus = jest.spyOn(AccessibilityInfo, "sendAccessibilityEvent").mockImplementation(() => undefined);
  const active = Array.from({ length: PARTICIPANTS_SHOWN + 2 }, (_, index) => guest(`p${index}`, "registered"));
  await render(<EventParticipants summary={null} active={active} waitlist={[]} phase="before" userId={null} />);
  expect(screen.getByTestId("event-participant-p11")).toBeTruthy();
  expect(screen.queryByTestId("event-participant-p12")).toBeNull();
  expect(focus).not.toHaveBeenCalled();
  expect(screen.getByTestId("event-participants-grid-more")).toHaveTextContent("+2 weitere");
  await fireEvent.press(screen.getByTestId("event-participants-grid-more"));
  expect(screen.getByTestId("event-participant-p13")).toBeTruthy();
  expect(screen.queryByTestId("event-participants-grid-more")).toBeNull();
  // Wie beim Anker: erst nach einer kurzen Weile, wenn die Kachel steht (Review).
  expect(focus).not.toHaveBeenCalled();
  await waitFor(() => expect(focus).toHaveBeenCalledTimes(1), { timeout: FOCUS_DELAY_MS + 1000 });
  expect(focus.mock.calls[0][1]).toBe("focus");
  focus.mockRestore();
});

// Leistung (Review): Nur die ersten aufgedeckten Kacheln bewegen sich, ruhige Kacheln tragen keinen animierten Stil, und der
// Balken wächst über scaleX statt über die Breite.
test("„+N weitere“ bei vielen: nur die ersten aufgedeckten Kacheln steigen auf, der Rest steht sofort", async () => {
  const active = Array.from({ length: PARTICIPANTS_SHOWN + REVEAL_MOVING + 6 }, (_, index) => guest(`p${index}`, "registered"));
  await render(<EventParticipants summary={null} active={active} waitlist={[]} phase="before" userId={null} />);
  await fireEvent.press(screen.getByTestId("event-participants-grid-more"));
  const moving = active.filter((row) => screen.queryByTestId(`event-participant-rise-${row.id}`)).map((row) => row.id);
  expect(moving).toEqual(active.slice(PARTICIPANTS_SHOWN, PARTICIPANTS_SHOWN + REVEAL_MOVING).map((row) => row.id));
  expect(screen.getByTestId(`event-participant-p${active.length - 1}`)).toBeTruthy();
});

test("ruhige Kacheln und Häkchen ohne animierten Stil; der Balken über scaleX", async () => {
  // eslint-disable-next-line @typescript-eslint/no-require-imports
  const reanimated = require("react-native-reanimated");
  const animated = jest.spyOn(reanimated, "useAnimatedStyle");
  const event = { public_phase: { state: "live" }, max_participants: 10, registration_summary: { admission_active: true, reserved_seats: 8, checked_in_seats: 4 } };
  const active = Array.from({ length: 8 }, (_, index) => guest(`p${index}`, index < 4 ? "checked_in" : "registered"));
  await render(<EventParticipants summary={eventParticipantSummary(event, active)} active={active} waitlist={[]} phase="checkin" userId={null} />);
  // Ein Aufruf: der Balken. Keiner für die acht Kacheln und die vier Häkchen.
  expect(animated).toHaveBeenCalledTimes(1);
  const bar = StyleSheet.flatten(screen.getByTestId("event-participants-summary-bar", { includeHiddenElements: true }).props.style);
  expect(bar.width).toBeUndefined();
  expect(bar.transform).toEqual([{ scaleX: 0 }]);
  expect(bar.transformOrigin).toBe("left");
  animated.mockRestore();
});

test("kann das Gerät den Vorleser-Fokus nicht setzen, geht es ohne weiter", async () => {
  const focus = jest.spyOn(AccessibilityInfo, "sendAccessibilityEvent").mockImplementation(() => {
    throw new Error("kein Fokus");
  });
  const active = Array.from({ length: PARTICIPANTS_SHOWN + 1 }, (_, index) => guest(`p${index}`, "registered"));
  await render(<EventParticipants summary={null} active={active} waitlist={[]} phase="before" userId={null} />);
  await fireEvent.press(screen.getByTestId("event-participants-grid-more"));
  await waitFor(() => expect(focus).toHaveBeenCalledTimes(1), { timeout: FOCUS_DELAY_MS + 1000 });
  expect(screen.getByTestId("event-participant-p12")).toBeTruthy();
  focus.mockRestore();
});
