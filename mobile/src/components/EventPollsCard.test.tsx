import React from "react";
import { StyleSheet } from "react-native";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventPollsCard } from "./EventPollsCard";

// Abstimmungen am Event (#2612) in der App: wer abstimmen darf, sagt der Server (`can_vote`); die App stimmt über
// dieselbe Route ab wie das Web und zeigt das Ergebnis nur, wenn der Server es mitschickt.

const mockPut = jest.fn();
const mockGet = jest.fn();
jest.mock("../lib/api", () => ({
  api: { put: (...args: unknown[]) => mockPut(...args), get: (...args: unknown[]) => mockGet(...args) },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const OPEN = {
  id: "p1",
  question: "Welche Pizza zum Jahreswechsel?",
  options: [{ code: "margherita", label: "Margherita" }, { code: "salami", label: "Salami" }, { code: "funghi", label: "Funghi" }],
  max_choices: 1,
  multiple: false,
  closes_at: "2099-12-30T17:00:00Z",
  results_visibility: "live",
  voters: "registered",
  status: "open",
  rights: [{ right_id: "user:u1", for: "self", state: "open", choices: [], can_use: true }],
  can_vote: true,
  reason: null,
  reason_text: "",
  result: { counts: [{ code: "margherita", label: "Margherita", count: 2 }, { code: "salami", label: "Salami", count: 1 }, { code: "funghi", label: "Funghi", count: 0 }], valid: 3, winner: "margherita", outcome: "winner" },
  result_hidden: false,
};

beforeEach(() => jest.clearAllMocks());

test("keine Abstimmungen: keine Karte", async () => {
  await render(<EventPollsCard eventId="e1" polls={[]} signedIn onSignIn={jest.fn()} />);
  expect(screen.queryByTestId("event-polls")).toBeNull();
});

test("abstimmen: Antwort wählen, absenden - danach „Deine Stimme“ und „Stimme ändern“", async () => {
  const voted = { ...OPEN, rights: [{ ...OPEN.rights[0], state: "used", choices: ["salami"] }] };
  mockPut.mockResolvedValue({ data: voted });
  await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByText("Abstimmen können alle, die angemeldet sind. Deine Stimme siehst nur du – angezeigt werden nur die Zahlen.")).toBeTruthy();
  expect(screen.getByTestId("event-poll-p1-rule")).toHaveTextContent("Eine Antwort · Ergebnis sofort sichtbar");
  expect(screen.getByTestId("event-poll-p1-status")).toHaveTextContent("Offen");
  // Ohne Wahl kein Absenden.
  expect(screen.getByTestId("event-poll-p1-submit").props.accessibilityState).toMatchObject({ disabled: true });
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-salami"));
  expect(screen.getByTestId("event-poll-p1-option-salami").props.accessibilityState).toMatchObject({ checked: true });
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/events/e1/polls/p1/vote", { choices: ["salami"] }));
  await waitFor(() => expect(screen.getByTestId("event-poll-p1-message")).toHaveTextContent("Danke – deine Stimme ist angekommen."));
  expect(screen.getByTestId("event-poll-p1-own")).toHaveTextContent("Deine Stimme: Salami");
  expect(screen.getByTestId("event-poll-p1-submit")).toHaveTextContent("Stimme ändern");
  expect(screen.getByText("Ändern geht bis zur Frist.")).toBeTruthy();
  expect(screen.getByTestId("event-poll-p1-status")).toHaveTextContent("Abgestimmt");
  // Dieselbe Wahl noch einmal: nichts zu ändern.
  expect(screen.getByTestId("event-poll-p1-submit").props.accessibilityState).toMatchObject({ disabled: true });
});

test("Stand mit Balken: Zahl und Anteil je Antwort, der Gewinner hervorgehoben", async () => {
  await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-poll-p1-result")).toHaveTextContent(/Stand/);
  expect(screen.getByTestId("event-poll-p1-result-valid")).toHaveTextContent("3 Stimmen");
  expect(screen.getByTestId("event-poll-p1-result-margherita")).toHaveTextContent(/2 · 67 %$/);
  expect(screen.getByTestId("event-poll-p1-result-funghi")).toHaveTextContent(/0 · 0 %$/);
  expect(screen.getAllByTestId("poll-bar-winner")).toHaveLength(1);
});

test("mehrere Antworten: bis zur Grenze, nicht mehr", async () => {
  mockPut.mockResolvedValue({ data: OPEN });
  const multi = { ...OPEN, max_choices: 2, multiple: true };
  await render(<EventPollsCard eventId="e1" polls={[multi]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByText("Wähle bis zu 2")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-margherita"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-salami"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-funghi"));
  expect(screen.getByTestId("event-poll-p1-option-funghi").props.accessibilityState).toMatchObject({ checked: false });
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/events/e1/polls/p1/vote", { choices: ["margherita", "salami"] }));
});

test("nicht angemeldet: kein Abstimmen, der Grund vom Server und der Weg zur Anmeldung", async () => {
  const onSignIn = jest.fn();
  const guest = { ...OPEN, rights: [], can_vote: false, reason: "login", reason_text: "Abstimmen können nur Angemeldete – melde dich zuerst an." };
  await render(<EventPollsCard eventId="e1" polls={[guest]} signedIn={false} onSignIn={onSignIn} />);
  expect(screen.queryByTestId("event-poll-p1-submit")).toBeNull();
  expect(screen.getByTestId("event-poll-p1-reason")).toHaveTextContent(/^Abstimmen können nur Angemeldete – melde dich zuerst an\./);
  await fireEvent.press(screen.getByTestId("event-poll-p1-sign-in"));
  expect(onSignIn).toHaveBeenCalledTimes(1);
});

test("Warteliste und nicht für dieses Event angemeldet: der Grund, ohne Anmelde-Knopf", async () => {
  const waitlist = { ...OPEN, rights: [], can_vote: false, reason: "waitlist", reason_text: "Du stehst auf der Warteliste – abstimmen kannst du, sobald du nachrückst." };
  await render(<EventPollsCard eventId="e1" polls={[waitlist]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-poll-p1-reason")).toHaveTextContent(/Warteliste/);
  expect(screen.queryByTestId("event-poll-p1-sign-in")).toBeNull();
  expect(screen.queryByTestId("event-poll-p1-submit")).toBeNull();
});

test("Frist vorbei: beendet, kein Abstimmen, kein Grund - das Ergebnis", async () => {
  const closed = { ...OPEN, status: "closed", closed_at: "2026-11-28T09:00:00Z", can_vote: false, rights: [{ ...OPEN.rights[0], state: "used", choices: ["margherita"], can_use: false }] };
  await render(<EventPollsCard eventId="e1" polls={[closed]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-poll-p1-status")).toHaveTextContent("Beendet");
  expect(screen.getByTestId("event-poll-p1-deadline")).toHaveTextContent(/^Beendet seit /);
  expect(screen.queryByTestId("event-poll-p1-submit")).toBeNull();
  expect(screen.queryByTestId("event-poll-p1-reason")).toBeNull();
  expect(screen.getByTestId("event-poll-p1-own")).toHaveTextContent("Deine Stimme: Margherita");
  expect(screen.getByTestId("event-poll-p1-result")).toHaveTextContent(/Ergebnis/);
});

test("Ergebnis erst nach der Frist: der Satz statt der Zahlen", async () => {
  const hidden = { ...OPEN, results_visibility: "after_close", result: null, result_hidden: true };
  await render(<EventPollsCard eventId="e1" polls={[hidden]} signedIn onSignIn={jest.fn()} />);
  expect(screen.queryByTestId("event-poll-p1-result")).toBeNull();
  expect(screen.getByTestId("event-poll-p1-hidden")).toHaveTextContent(/^Das Ergebnis erscheint nach der Frist \(/);
});

test("Stimme kommt nicht an: der Satz vom Server, die Wahl bleibt", async () => {
  mockPut.mockRejectedValue(new Error("Die Abstimmung ist beendet."));
  await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-funghi"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(screen.getByTestId("event-poll-p1-message")).toHaveTextContent("Die Abstimmung ist beendet."));
  expect(screen.getByTestId("event-poll-p1-option-funghi").props.accessibilityState).toMatchObject({ checked: true });
  expect(screen.queryByTestId("event-poll-p1-own")).toBeNull();
});

test("Begleitung ohne Konto: der Grund nennt das Verknüpfen; mit Begleitpersonen sagt es der Satz oben", async () => {
  const companion = { ...OPEN, voters: "with_companions", rights: [], can_vote: false, reason: "companion_needs_account", reason_text: "Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto." };
  await render(<EventPollsCard eventId="e1" polls={[companion]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByText(/auch ihre Begleitpersonen mit eigenem Konto/)).toBeTruthy();
  expect(screen.getByTestId("event-poll-p1-rule")).toHaveTextContent(/· Auch Begleitpersonen stimmen ab$/);
  expect(screen.getByTestId("event-poll-p1-reason")).toHaveTextContent(/verknüpfe deinen Link/);
  expect(screen.queryByTestId("event-poll-p1-sign-in")).toBeNull();
});

// Eine Abstimmung über die Ort-Pläne (#2613) ist für die App eine ganz normale Abstimmung mit ihren Antworten.
test("Abstimmung über Pläne: normale Antworten, normales Abstimmen", async () => {
  mockPut.mockResolvedValue({ data: OPEN });
  const plans = { ...OPEN, id: "p9", question: "Wo feiern wir?", options: [{ code: "plan-a", label: "Plan A – Terrasse" }, { code: "plan-b", label: "Plan B – Halle" }], result: null, result_hidden: true };
  await render(<EventPollsCard eventId="e1" polls={[plans]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByText("Plan A – Terrasse")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("event-poll-p9-option-plan-b"));
  await fireEvent.press(screen.getByTestId("event-poll-p9-submit"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/events/e1/polls/p9/vote", { choices: ["plan-b"] }));
});

// Das Schild wie im Web (StatusChip): offen ruhig weiß, abgestimmt Cyan, beendet grau.
test("Schild: offen weiß, abgestimmt Cyan, beendet grau", async () => {
  const voted = { ...OPEN, id: "p2", rights: [{ ...OPEN.rights[0], state: "used", choices: ["salami"] }] };
  const closed = { ...OPEN, id: "p3", status: "closed", can_vote: false };
  await render(<EventPollsCard eventId="e1" polls={[OPEN, voted, closed]} signedIn onSignIn={jest.fn()} />);
  const colorOf = (id: string) => StyleSheet.flatten(within(screen.getByTestId(`event-poll-${id}-status`)).getByTestId("status-badge-text").props.style).color;
  expect(colorOf("p1")).toBe("rgba(255, 255, 255, 0.88)");
  expect(colorOf("p2")).toBe("#23AAE1");
  // Grau wie im Web (#1306): die Rolle „muted“ aus docs/category-colors.json.
  expect(colorOf("p3")).toBe("#B4B4BD");
});

// 409 (Frist vorbei, Event abgesagt): einmal den Stand des Servers holen - die Antwortknöpfe verschwinden.
test("409 beim Abstimmen: der Satz bleibt, die Abstimmung lädt einmal neu und ist zu", async () => {
  mockPut.mockRejectedValue(Object.assign(new Error("Die Abstimmung ist beendet."), { response: { status: 409 } }));
  mockGet.mockResolvedValue({ data: { polls: [{ ...OPEN, status: "closed", can_vote: false }] } });
  await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-funghi"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/events/e1/polls"));
  await waitFor(() => expect(screen.queryByTestId("event-poll-p1-submit")).toBeNull());
  expect(mockGet).toHaveBeenCalledTimes(1);
  expect(screen.getByTestId("event-poll-p1-status")).toHaveTextContent("Beendet");
});

test("ein anderer Fehler lädt nicht neu", async () => {
  mockPut.mockRejectedValue(Object.assign(new Error("Netz weg"), { response: { status: 500 } }));
  await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-funghi"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(screen.getByTestId("event-poll-p1-message")).toHaveTextContent("Netz weg"));
  expect(mockGet).not.toHaveBeenCalled();
});

test("mit Zugang aus dem Link: Abstimmen und Neuladen tragen ihn", async () => {
  mockPut.mockRejectedValue(Object.assign(new Error("Zu."), { response: { status: 409 } }));
  mockGet.mockResolvedValue({ data: { polls: [] } });
  await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} access="Zugang_Test-123" />);
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-salami"));
  await fireEvent.press(screen.getByTestId("event-poll-p1-submit"));
  await waitFor(() => expect(mockPut).toHaveBeenCalledWith("/events/e1/polls/p1/vote", { choices: ["salami"] }, { params: { access: "Zugang_Test-123" } }));
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/events/e1/polls", { params: { access: "Zugang_Test-123" } }));
});

test("Nachladen mit neuen Objekten lässt die angetippte Antwort stehen, eine neue eigene Stimme übernimmt sie", async () => {
  const view = await render(<EventPollsCard eventId="e1" polls={[OPEN]} signedIn onSignIn={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("event-poll-p1-option-funghi"));
  // Live-Abstimmung (#1670): Alle paar Sekunden kommt der Stand neu - als neue Objekte mit derselben eigenen Stimme.
  await view.rerender(<EventPollsCard eventId="e1" polls={[structuredClone(OPEN)]} signedIn onSignIn={jest.fn()} />);
  await view.rerender(<EventPollsCard eventId="e1" polls={[structuredClone(OPEN)]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-poll-p1-option-funghi").props.accessibilityState).toMatchObject({ checked: true });
  expect(screen.getByTestId("event-poll-p1-submit").props.accessibilityState).toMatchObject({ disabled: false });
  // Hat die Person inzwischen anderswo abgestimmt, zeigt die Karte diese Stimme.
  const elsewhere = { ...OPEN, rights: [{ ...OPEN.rights[0], state: "used", choices: ["salami"] }] };
  await view.rerender(<EventPollsCard eventId="e1" polls={[elsewhere]} signedIn onSignIn={jest.fn()} />);
  expect(screen.getByTestId("event-poll-p1-option-salami").props.accessibilityState).toMatchObject({ checked: true });
  expect(screen.getByTestId("event-poll-p1-option-funghi").props.accessibilityState).toMatchObject({ checked: false });
});
