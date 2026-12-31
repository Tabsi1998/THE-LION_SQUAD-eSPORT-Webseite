import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { MatchDetailScreen } from "./MatchDetailScreen";
import { expectLateAnswerDiscarded } from "./lateAnswer.testkit";
import { TEST_CLOCK_REAL } from "../../testClock";

// Matchseite der App. Ergebnis melden (#1132): wer selbst im Spiel steht und melden darf, bekommt das Meldeformular -
// online melden die Spieler, die Gegenseite bestätigt mit „Ja, stimmt“. Ohne das Recht kein Formular; die
// Turnierleitung trägt weiter über /result ein. Kein Weg schickt mehr zwei Punktstände an /report.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args), patch: jest.fn() },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
const mockAuth = { user: { id: "u1", username: "neon" } };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
jest.mock("../../live", () => ({ isGuestUser: () => false }));
jest.mock("../../lib/chats", () => ({ markChatRead: jest.fn(async () => undefined) }));
jest.mock("../../lib/cache", () => ({ ...jest.requireActual("../../lib/cache"), invalidateCache: jest.fn(async () => undefined) }));
const mockLiveReload: { current: null | (() => unknown) } = { current: null };
jest.mock("../../realtime/LiveChangesProvider", () => ({ useLiveRefresh: (load: () => unknown) => { mockLiveReload.current = load; } }));
jest.mock("../../components/CommendButton", () => ({ CommendButton: () => null }));
jest.mock("../../components/ChatStickers", () => ({ MessageSticker: () => null, StickerButton: () => null, StickerPicker: () => null }));
jest.mock("react-native-safe-area-context", () => ({ ...jest.requireActual("react-native-safe-area-context"), useSafeAreaInsets: () => ({ top: 0, bottom: 0, left: 0, right: 0 }) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("expo-image-picker", () => ({
  launchImageLibraryAsync: jest.fn(async () => ({ canceled: true, assets: [] })),
  launchCameraAsync: jest.fn(async () => ({ canceled: true, assets: [] })),
  requestCameraPermissionsAsync: jest.fn(async () => ({ granted: true })),
}));
jest.mock("react-native-keyboard-controller", () => {
  const { View } = jest.requireActual("react-native");
  return { KeyboardAvoidingView: View };
});
jest.mock("@react-navigation/native", () => {
  const { useEffect } = jest.requireActual("react");
  return {
    ...jest.requireActual("@react-navigation/native"),
    useFocusEffect: (effect: () => void) => useEffect(() => effect(), [effect]),
    useIsFocused: () => true,
  };
});

const navigation = { navigate: jest.fn() } as never;
const route = { key: "m", name: "MatchDetail", params: { id: "m1" } } as never;

const NEON = { slot: 1, status: "filled", registration_id: "r1", display_name: "NeonFalke" };
const LUNA = { slot: 2, status: "filled", registration_id: "r2", display_name: "LunaByte" };
const PAGE = {
  tournament: { id: "t1", slug: "mk-cup", title: "Mario Kart Cup" },
  match: { id: "m1", match_key: "A", status: "scheduled", round_name: "Halbfinale", slots: [{ slot: 1, registration_id: "r1" }, { slot: 2, registration_id: "r2" }] },
  participants: [NEON, LUNA], matchday_label: "Halbfinale", schedule_proposals: [], collection: "matches_v2",
  can_act: true, can_report_score: true, can_player_report_result: true, can_submit_result: false, can_staff_submit_result: false,
  can_propose_schedule: false, can_manage_schedule: false, can_dispute: false, can_forfeit: false, allows_draw: false,
  event_mode: "online", result_entry_mode: "player_confirmed", schedule_mode: "player_proposal",
  report_state: { status: "open", own_summary: null, proposal: null, proposal_summary: null },
};

const STAFF_ENTRY = {
  id: "m1", kind: "duel", best_of: 1, ranking_mode: "higher_score", allows_draw: false, has_result: false, result: [], advance: {},
  participants: [{ registration_id: "r1", name: "NeonFalke" }, { registration_id: "r2", name: "LunaByte" }],
};

function answer(page: Record<string, unknown>) {
  mockGet.mockImplementation(async (path: string) => {
    if (path === "/matches/m1/page") return { data: page };
    return { data: [] };
  });
}

beforeEach(() => {
  jest.clearAllMocks();
  mockPost.mockResolvedValue({ data: { awaiting_confirmation: true } });
});

test("Spieler melden: Sieger wählen, Spielstand freiwillig - die Platzierungsliste geht an /report", async () => {
  answer(PAGE);
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-report-form")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("match-report-submit"));
  expect(screen.getByTestId("match-report-error")).toHaveTextContent("Gleichstand geht in diesem Spiel nicht – eine Seite muss gewinnen.");
  expect(mockPost).not.toHaveBeenCalled();

  // Große Knöpfe statt Zahlenfeldern (#1157) - der Satz steht vor dem Absenden.
  await fireEvent.press(screen.getByTestId("result-score-r1-plus"));
  await fireEvent.press(screen.getByTestId("result-score-r1-plus"));
  expect(screen.getByTestId("match-report-sentence")).toHaveTextContent("NeonFalke gewinnt 2:0");
  expect(screen.queryByTestId("result-flag-r1")).toBeNull();
  await fireEvent.press(screen.getByTestId("match-report-submit"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/matches/m1/report", {
    results: [{ registration_id: "r1", rank: 1, score: 2 }, { registration_id: "r2", rank: 2, score: 0 }],
    screenshot_url: null, note: null, photo_id: null,
  }));
  expect(mockPost.mock.calls.some(([, body]) => body && "score_a" in (body as object))).toBe(false);
  // Ergebnis eingetragen (#1168): zweimal kurz.
  await waitFor(() => expect(jest.requireMock("expo-haptics").impactAsync).toHaveBeenCalledWith("light"));
});

test("die Gegenseite hat gemeldet (#1159): der Satz, „Stimmt“ schickt genau diese Meldung", async () => {
  const proposal = [{ registration_id: "r2", rank: 1, score: 3 }, { registration_id: "r1", rank: 2, score: 1 }];
  answer({ ...PAGE, report_state: { status: "confirm", own_summary: null, proposal, proposal_summary: "LunaByte gewinnt 3:1.", proposal_text: "LunaByte meldet 3:1 für sich.", proposal_by: "LunaByte", can_confirm: true } });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-report-state")).toBeTruthy());
  expect(screen.getByTestId("match-report-proposal")).toHaveTextContent("LunaByte meldet 3:1 für sich.");
  expect(screen.queryByTestId("match-report-form")).toBeNull();
  await fireEvent.press(screen.getByTestId("match-report-confirm"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/matches/m1/report", { results: proposal, screenshot_url: null, note: null }));
});

test("nach der eigenen Meldung: wartet auf die Gegenseite", async () => {
  answer({ ...PAGE, report_state: { status: "waiting", own_summary: "NeonFalke gewinnt 2:0.", proposal: null, proposal_summary: null } });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Deine Meldung ist da – wartet auf die Gegenseite.")).toBeTruthy());
  expect(screen.getByText("Deine Meldung: NeonFalke gewinnt 2:0.")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("match-report-change"));
  expect(screen.getByTestId("match-report-form")).toBeTruthy();
});

test("ohne Recht kein Formular; die Turnierleitung speichert über /result", async () => {
  answer({ ...PAGE, can_player_report_result: false, can_report_score: false, report_state: null });
  const view = await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Mario Kart Cup")).toBeTruthy());
  expect(screen.queryByTestId("match-report")).toBeNull();
  await view.unmount();

  // Das eine Ergebnis-Fenster (#1370): ein Knopf, große Knöpfe, „Nicht erschienen“ mit einem Tipp, 10 Sekunden Rückgängig.
  mockPost.mockResolvedValue({ data: { held: true, hold: { id: "h1" } } });
  answer({ ...PAGE, can_player_report_result: false, report_state: null, can_staff_submit_result: true, can_submit_result: true, result_entry: STAFF_ENTRY });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-staff-result-open")).toBeTruthy());
  expect(screen.queryByTestId("match-report")).toBeNull();
  await fireEvent.press(screen.getByTestId("match-staff-result-open"));
  await fireEvent.press(screen.getByTestId("result-flag-r2-no_show"));
  await fireEvent.press(screen.getByTestId("result-save"));
  await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/matches/m1/result", {
    results: [{ registration_id: "r1", rank: 1 }, { registration_id: "r2", rank: 2, forfeit: true }], hold: true, reason: null,
  }));
  expect(screen.getByTestId("result-undo-sentence")).toHaveTextContent("NeonFalke gewinnt kampflos, LunaByte ist nicht erschienen");
});

// Dispute (#1134): jeder Teilnehmer in jedem Modus, auch gegen ein eingetragenes Ergebnis - bis zur Frist vom Server.
test("Dispute auch nach dem Ergebnis: mit Frist, der Grund geht an /dispute", async () => {
  // Feste Uhr (#1307): im selben Jahr steht die Frist ohne Jahreszahl.
  jest.useFakeTimers({ now: new Date("2026-05-19T08:00:00Z"), doNotFake: [...TEST_CLOCK_REAL] });
  try {
    const done = {
      ...PAGE, result_entry_mode: "staff_only", can_player_report_result: false, report_state: null,
      match: { ...PAGE.match, status: "completed", results: [{ registration_id: "r1", rank: 1 }, { registration_id: "r2", rank: 2 }] },
      can_dispute: true, dispute_until: "2026-05-23T16:30:00Z",
    };
    mockPost.mockResolvedValue({ data: {} });
    answer(done);
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-dispute")).toBeTruthy());
    expect(screen.getByTestId("match-dispute-hint")).toHaveTextContent(
      /^Die Turnierleitung bekommt sofort Bescheid, prüft und entscheidet\. Möglich bis Sa 23\. Mai · 18:30\.$/,
    );
    // Problem melden (#1158): Grund antippen, kurz beschreiben.
    await fireEvent.changeText(screen.getByTestId("match-dispute-input"), "Falscher Spielstand");
    await fireEvent.press(screen.getByTestId("match-dispute-submit"));
    expect(screen.getByTestId("match-dispute-error")).toHaveTextContent("Bitte antippen, was nicht stimmt.");
    await fireEvent.press(screen.getByTestId("match-dispute-reason-wrong_result"));
    await fireEvent.press(screen.getByTestId("match-dispute-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/matches/m1/dispute", { reason: "Falscher Spielstand", category: "wrong_result", photo_id: null }));
  } finally {
    jest.useRealTimers();
  }
});

test("in Klärung: der Hinweis steht oben, ohne Recht kein Dispute-Feld", async () => {
  answer({ ...PAGE, can_player_report_result: false, report_state: null, match: { ...PAGE.match, status: "disputed" }, in_dispute: true, can_dispute: false });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-in-dispute")).toBeTruthy());
  expect(screen.queryByTestId("match-dispute")).toBeNull();
});

// Aufruf (#1137): Station reserviert - die Matchseite zeigt, wohin es geht und wie lange noch (wie am TV).
test("aufgerufen: Station und Countdown bis „antreten bis“", async () => {
  jest.useFakeTimers({ now: new Date("2026-10-10T12:30:00Z"), doNotFake: ["nextTick", "setImmediate"] });
  try {
    answer({ ...PAGE, call: { called_at: "2026-10-10T12:29:00Z", report_by: "2026-10-10T12:31:30Z", station_text: "Station 3 · Switch 2" } });
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-call")).toBeTruthy());
    expect(screen.getByTestId("match-call-station")).toHaveTextContent("Bitte jetzt zu Station 3 · Switch 2");
    expect(screen.getByText("Antreten bis 14:31")).toBeTruthy();
    expect(screen.getByTestId("match-call-countdown")).toHaveTextContent("noch1:30");
  } finally {
    jest.useRealTimers();
  }
});

// Aufruf (#1168): kommt der Aufruf, während die Seite offen ist, vibriert es dreimal kurz - beim Öffnen nicht (dann hat
// schon die Benachrichtigung vibriert).
test("Aufruf kommt bei offener Seite: dreimal kurz, beim Öffnen still", async () => {
  jest.useFakeTimers({ now: new Date("2026-10-10T12:30:00Z"), doNotFake: ["nextTick", "setImmediate"] });
  try {
    const haptics = jest.requireMock("expo-haptics");
    answer(PAGE);
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-report-form")).toBeTruthy());
    expect((haptics.impactAsync as jest.Mock).mock.calls.filter(([style]) => style === "medium").length).toBe(0);
    answer({ ...PAGE, call: { called_at: "2026-10-10T12:29:00Z", report_by: "2026-10-10T12:31:30Z", station_text: "Station 3" } });
    await act(async () => { await mockLiveReload.current?.(); });
    await waitFor(() => expect(screen.getByTestId("match-call")).toBeTruthy());
    await act(async () => { jest.advanceTimersByTime(400); });
    expect((haptics.impactAsync as jest.Mock).mock.calls.filter(([style]) => style === "medium").length).toBe(3);
  } finally {
    jest.useRealTimers();
  }
});

// Klartext wie auf der Website (#1139): Namen statt „Match A“, „Beendet“ mit Ergebnis, Freilos heißt Freilos.
test("fertiges Spiel: Überschrift mit Namen, „Beendet“ mit Ergebnis, Station im Klartext, keine Terminabstimmung", async () => {
  answer({
    ...PAGE, can_player_report_result: false, report_state: null, can_propose_schedule: true,
    match: { ...PAGE.match, status: "completed", winner_id: "r2", results: [{ registration_id: "r1", rank: 2, score: 1 }, { registration_id: "r2", rank: 1, score: 3 }],
      station_text: "Station A · Switch 2", station_label: "Station A - switch2" },
  });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-headline")).toBeTruthy());
  expect(screen.getByTestId("match-headline")).toHaveTextContent("NeonFalke gegen LunaByte");
  expect(screen.getByTestId("match-key")).toHaveTextContent("Spiel A");
  expect(screen.getByTestId("match-outcome")).toHaveTextContent("LunaByte gewinnt 3:1.");
  expect(screen.getByTestId("match-station")).toHaveTextContent("Station A · Switch 2");
  expect(screen.queryByText(/Station Station/)).toBeNull();
  expect(screen.queryByTestId("match-proposal-at")).toBeNull();
});

test("Freilos statt „Offen“", async () => {
  answer({
    ...PAGE, can_player_report_result: false, report_state: null, can_staff_submit_result: true, can_submit_result: true,
    participants: [NEON, { slot: 2, status: "bye", registration_id: null, display_name: null }],
  });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-headline")).toHaveTextContent("NeonFalke gegen Freilos"));
  expect(screen.queryByText("Offen")).toBeNull();
});

// Teilnehmerliste (#1870): kein Rohwert wie „Filled“ - ein eingecheckter Platz sagt es auf Deutsch.
test("Teilnehmerliste zeigt keinen Rohwert, bekannte Zustände deutsch", async () => {
  answer({ ...PAGE, participants: [NEON, { ...LUNA, status: "checked_in" }] });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-headline")).toHaveTextContent("NeonFalke gegen LunaByte"));
  expect(screen.queryByText(/filled/i)).toBeNull();
  expect(screen.queryByText(/checked/i)).toBeNull();
  expect(screen.getByText("Eingecheckt")).toBeTruthy();
});

// Terminvorschlag zum Antippen (#1139) in Wiener Zeit (#960): Tag wählen, Uhrzeit in Viertelstunden.
test("Terminvorschlag: Tag und Uhrzeit antippen - an den Server geht die Wiener Uhrzeit", async () => {
  jest.useFakeTimers({ now: new Date("2026-05-19T08:00:00Z"), doNotFake: ["nextTick", "setImmediate"] });
  try {
    mockPost.mockResolvedValue({ data: {} });
    answer({ ...PAGE, can_player_report_result: false, report_state: null, can_propose_schedule: true, can_manage_schedule: true,
      match: { ...PAGE.match, scheduled_at: null } });
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-proposal-at")).toBeTruthy());
    await fireEvent.press(screen.getByTestId("match-proposal-at-day-2026-05-21"));
    for (let step = 0; step < 4; step += 1) await fireEvent.press(screen.getByTestId("match-proposal-at-later"));
    expect(screen.getByTestId("match-proposal-at-time")).toHaveTextContent("11:00");
    await fireEvent.press(screen.getByText("Termin vorschlagen"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/matches/m1/schedule-proposals", { scheduled_at: "2026-05-21T09:00:00.000Z", note: null }));
  } finally {
    jest.useRealTimers();
  }
});

describe("Foto vom Ergebnis und „Nur Turnierleitung“ (#1157)", () => {
  test("ein Bild aus der Galerie geht sofort hoch, die Kennung geht mit der Meldung", async () => {
    const picker = jest.requireMock("expo-image-picker") as { launchImageLibraryAsync: jest.Mock };
    picker.launchImageLibraryAsync.mockResolvedValueOnce({ canceled: false, assets: [{ uri: "file:///ergebnis.jpg", mimeType: "image/jpeg", fileName: "ergebnis.jpg" }] });
    mockPost.mockImplementation(async (path: string) => (path === "/matches/m1/proof-photos" ? { data: { id: "p1" } } : { data: { awaiting_confirmation: true } }));
    answer(PAGE);
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-report-form")).toBeTruthy());
    await fireEvent.press(screen.getByTestId("proof-photo-gallery"));
    await waitFor(() => expect(screen.getByTestId("proof-photo-state")).toHaveTextContent("Foto angehängt – sehen nur die Gegenseite und die Turnierleitung."));
    expect(mockPost.mock.calls[0][0]).toBe("/matches/m1/proof-photos");
    await fireEvent.press(screen.getByTestId("result-score-r2-plus"));
    await fireEvent.press(screen.getByTestId("match-report-submit"));
    await waitFor(() => expect(mockPost).toHaveBeenCalledWith("/matches/m1/report", expect.objectContaining({ photo_id: "p1" })));
  });

  test("bei „Nur Turnierleitung“ kein Melde-Knopf, sondern wer das Ergebnis einträgt", async () => {
    answer({ ...PAGE, result_entry_mode: "staff_only", can_player_report_result: false, can_report_score: false, report_state: null, acting_registration_id: "r1" });
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-staff-enters")).toBeTruthy());
    expect(screen.getByText("Das Ergebnis trägt die Turnierleitung ein.")).toBeTruthy();
    expect(screen.queryByTestId("match-report")).toBeNull();
  });
});

describe("Bestätigen mit einem Tipp (#1159)", () => {
  const proposal = [{ registration_id: "r2", rank: 1 }, { registration_id: "r1", rank: 2 }];

  test("„Stimmt nicht“ öffnet „Problem melden“ mit „Falsches Ergebnis“", async () => {
    answer({ ...PAGE, can_dispute: true, report_state: { status: "confirm", proposal, proposal_text: "LunaByte meldet einen Sieg für sich.", can_confirm: true } });
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-report-wrong")).toBeTruthy());
    await fireEvent.press(screen.getByTestId("match-report-wrong"));
    await waitFor(() => expect(screen.getByTestId("match-dispute-reason-wrong_result").props.accessibilityState).toEqual({ selected: true }));
    expect(mockPost).not.toHaveBeenCalled();
  });

  test("Team-Mitglied ohne Leitung sieht die Meldung ohne Knöpfe", async () => {
    answer({ ...PAGE, can_player_report_result: false, can_report_score: false, report_state: { status: "confirm", proposal, proposal_text: "LunaByte meldet einen Sieg für sich.", can_confirm: false } });
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByTestId("match-report-lead-confirms")).toBeTruthy());
    expect(screen.queryByTestId("match-report-confirm")).toBeNull();
  });
});

test("eine verspätete Antwort für das vorige Match wird verworfen (#1000)", async () => {
  answer(PAGE);
  await expectLateAnswerDiscarded({
    mockGet,
    renderFor: (id) => <MatchDetailScreen navigation={navigation} route={{ key: "m", name: "MatchDetail", params: { id } } as never} />,
    newId: "m1",
    oldPrefix: "/matches/alt",
    latePath: "/matches/alt/page",
    oldAnswer: (path) => (path.endsWith("/page") ? { ...PAGE, matchday_label: "Altes Viertelfinale", match: { ...PAGE.match, id: "alt", round_name: "Altes Viertelfinale" } } : []),
    newText: "Halbfinale",
    oldText: "Altes Viertelfinale",
  });
});

// Spieldauer (#1554): der Server nennt die Dauer, die gilt (Spiel, Phase, Turnier oder Spiel-Modus) - auch wenn am
// Spiel selbst keine steht.
test("die Dauer kommt vom Server, auch ohne eigenen Wert am Spiel", async () => {
  answer({ ...PAGE, match: { ...PAGE.match, duration_minutes: null, effective_duration_minutes: 15 } });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  expect(await screen.findByText("15 Min.")).toBeTruthy();
});

// Turniertag (#1169): Das Ergebnis des eigenen Spiels beendet die Pause der Saison-Deko; ein fremdes Spiel ändert nichts.
test("das Ergebnis des eigenen Spiels beendet die Pause der Saison-Deko", async () => {
  const { clearOwnMatches, noteOwnMatches, ownMatchesPaused } = require("../../seasons/matchPause");
  noteOwnMatches([{ id: PAGE.match.id, status: "in_progress" }], "dashboard");
  answer({ ...PAGE, can_player_report_result: false, report_state: null, match: { ...PAGE.match, status: "completed", winner_id: "r2" } });
  await render(<MatchDetailScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("match-headline")).toBeTruthy());
  await waitFor(() => expect(ownMatchesPaused()).toBe(false));
  clearOwnMatches();
});

// Nachzug aus #2201 (#2173): Unbeteiligte bekommen Terminvorschläge ohne `id` - die Liste zeigt sie trotzdem, ohne
// Schlüssel-Warnung von React.
test("Terminvorschläge ohne Kennung (Unbeteiligte): beide stehen da, keine Schlüssel-Warnung", async () => {
  const errors = jest.spyOn(console, "error").mockImplementation(() => undefined);
  try {
    answer({ ...PAGE, can_act: false, can_player_report_result: false, can_report_score: false, report_state: null,
      schedule_proposals: [
        { scheduled_at: "2026-05-21T18:00:00Z", status: "pending", note: "abends" },
        { scheduled_at: "2026-05-22T18:00:00Z", status: "pending", note: "später" },
      ] });
    await render(<MatchDetailScreen navigation={navigation} route={route} />);
    await waitFor(() => expect(screen.getByText(/abends/)).toBeTruthy());
    expect(screen.getByText(/später/)).toBeTruthy();
    const keyWarnings = errors.mock.calls.filter((call) => String(call[0]).includes("unique \"key\""));
    expect(keyWarnings).toEqual([]);
  } finally {
    errors.mockRestore();
  }
});
