import { act, render, screen, within } from "@testing-library/react";
import { ParticipantGrid } from "@/components/tls/tournament/ParticipantGrid";
import { participantDeviation, participantPhase, participantSummary, participantSummaryText, sortParticipants } from "@/lib/participantGrid";

test("Reihenfolge: Setzplatz bzw. Anmeldung - „Fehlt noch“ bleibt an seinem Platz, nur Warteliste, Abgelehnte und Abgemeldete am Ende", () => {
  const rows = [
    player("w", "waitlist", { created_at: "2026-11-01T10:00:00Z" }),
    player("p5", "approved", { seed: 5 }),
    player("p12", "checked_in", { seed: 12 }),
    player("x", "rejected"),
    player("p1", "checked_in", { seed: 1 }),
    player("c", "cancelled"),
    player("late", "pending", { created_at: "2026-11-03T10:00:00Z" }),
    player("early", "checked_in", { created_at: "2026-11-02T10:00:00Z" }),
  ];
  expect(sortParticipants(rows).map((row) => row.id)).toEqual(["p1", "p5", "p12", "early", "late", "w", "x", "c"]);
  // Im Raster: #5 mit „Fehlt noch“ steht zwischen #1 und #12, nicht nach den Eingecheckten.
  render(<ParticipantGrid registrations={sortParticipants(rows)} tournament={CHECK_IN} user={null} />);
  const order = [...screen.getByTestId("tournament-participants-list").children].map((card) => card.dataset.testid.replace("tournament-participant-", ""));
  expect(order.slice(0, 3)).toEqual(["p1", "p5", "p12"]);
  expect(screen.getByTestId("participant-missing-p5")).toHaveTextContent("Fehlt noch");
  // Nach dem Ende zählt der Endplatz zuerst; ohne Endplatz geht es nach Setzplatz weiter.
  expect(sortParticipants(rows, new Map([["p12", 1], ["early", 2]])).slice(0, 4).map((row) => row.id)).toEqual(["p12", "early", "p1", "p5"]);
});

// Teilnehmer als Gesichter (#1330): Kopfzeile zählt richtig, eingecheckt heißt Häkchen statt Schild, nur Abweichungen
// tragen ein Schild, deine Kachel trägt die Ecken-Klammern, Teams zeigen Logo oder Platzhalter und „N Spieler“.
// Testdaten ohne echte Namen und ohne echte Bilder.

const CHECK_IN = { id: "t1", status: "check_in", max_participants: 16, team_mode: "solo" };
const BEFORE = { id: "t1", status: "registration_open", max_participants: 16, team_mode: "solo" };
const LIVE = { id: "t1", status: "live", started: true, max_participants: 16, team_mode: "solo" };

function player(id, status, extra = {}) {
  return { id, status, display_name: `Probe ${id}`, user_id: `u-${id}`, ...extra };
}

const THIRTEEN = [
  ...Array.from({ length: 12 }, (_, index) => player(`p${index + 1}`, "checked_in", { seed: index + 1 })),
  player("p13", "approved", { seed: 13 }),
];

test("Kopfzeile im Check-in: „12 eingecheckt · 1 fehlt noch“, Balken nach Anteil", () => {
  render(<ParticipantGrid registrations={THIRTEEN} tournament={CHECK_IN} user={null} />);
  const summary = screen.getByTestId("tournament-participants-summary");
  expect(summary).toHaveAttribute("data-phase", "checkin");
  expect(within(summary).getByText("12 eingecheckt, 1 fehlt noch")).toHaveClass("sr-only");
  expect(screen.getByTestId("tournament-participants-count")).toHaveTextContent("12");
  expect(screen.getByTestId("tournament-participants-rest")).toHaveTextContent("1 fehlt noch");
  expect(screen.getByTestId("tournament-participants-rest")).toHaveClass("text-warn");
  // Ohne Beobachter (jsdom) steht der Balken sofort auf seinem Stand.
  expect(screen.getByTestId("tournament-participants-bar").style.transform).toBe(`scaleX(${12 / 13})`);
});

test("Eingecheckt: Häkchen am Bild statt Schild - nur wer fehlt, trägt „Fehlt noch“", () => {
  render(<ParticipantGrid registrations={THIRTEEN} tournament={CHECK_IN} user={null} />);
  const first = screen.getByTestId("tournament-participant-p1");
  expect(within(first).getByTestId("participant-check-p1")).toHaveTextContent("eingecheckt");
  expect(first.querySelector(".tls-status-chip")).toBeNull();
  expect(document.querySelectorAll(".tls-status-chip")).toHaveLength(1);
  const missing = screen.getByTestId("participant-missing-p13");
  expect(missing).toHaveTextContent("Fehlt noch");
  expect(missing).toHaveAttribute("data-kind", "problem");
  expect(screen.queryByTestId("participant-check-p13")).toBeNull();
  // Setzplatz klein in der Ecke.
  expect(screen.getByTestId("participant-seed-p13")).toHaveTextContent("#13");
});

test("Abweichungen tragen ihr Schild aus der Tabelle: Warteliste, Ausstehend, Nicht erschienen", () => {
  const rows = [player("a", "checked_in"), player("w", "waitlist"), player("q", "pending"), player("n", "no_show")];
  render(<ParticipantGrid registrations={rows} tournament={CHECK_IN} user={null} />);
  expect(within(screen.getByTestId("tournament-participant-w")).getByTestId("status-waitlist")).toHaveTextContent("Warteliste");
  expect(within(screen.getByTestId("tournament-participant-q")).getByTestId("status-pending")).toHaveTextContent("Ausstehend");
  expect(within(screen.getByTestId("tournament-participant-n")).getByTestId("status-no_show")).toHaveTextContent("Nicht erschienen");
  // Warteliste und Ausstehend zählen weder als eingecheckt noch als fehlend.
  expect(screen.getByTestId("tournament-participants-rest")).toHaveTextContent("alle da");
});

test("vor dem Check-in: „13 angemeldet · 3 Plätze frei“, Bestätigte ohne Schild und ohne Häkchen", () => {
  const rows = THIRTEEN.map((row) => ({ ...row, status: "approved" }));
  render(<ParticipantGrid registrations={rows} tournament={BEFORE} user={null} />);
  expect(screen.getByTestId("tournament-participants-summary")).toHaveAttribute("data-phase", "before");
  expect(screen.getByTestId("tournament-participants-count")).toHaveTextContent("13");
  expect(screen.getByTestId("tournament-participants-rest")).toHaveTextContent("3 Plätze frei");
  expect(document.querySelectorAll(".tls-status-chip")).toHaveLength(0);
  expect(document.querySelectorAll(".tls-participant__check")).toHaveLength(0);
});

test("nach dem Start: keine Kopfzeile, kein Häkchen - Abweichungen bleiben", () => {
  render(<ParticipantGrid registrations={[player("a", "checked_in"), player("d", "disqualified")]} tournament={LIVE} user={null} />);
  expect(screen.queryByTestId("tournament-participants-summary")).toBeNull();
  expect(screen.queryByTestId("participant-check-a")).toBeNull();
  expect(screen.getByTestId("status-disqualified")).toHaveTextContent("Disqualifiziert");
});

test("du: Ecken-Klammern und „Du“ statt Schild, die eigene Abweichung in der Du-Form", () => {
  const rows = [player("me", "pending", { user_id: "u-self" }), player("b", "approved")];
  render(<ParticipantGrid registrations={rows} tournament={BEFORE} user={{ id: "u-self" }} />);
  const mine = screen.getByTestId("tournament-participant-me");
  expect(mine).toHaveClass("tls-you");
  expect(screen.getByTestId("tournament-participant-me-me")).toHaveTextContent(/^Du$/);
  expect(within(mine).getByTestId("status-pending")).toHaveTextContent("Wartet auf Freigabe");
  expect(screen.getByTestId("tournament-participant-b")).not.toHaveClass("tls-you");
});

test("Team-Turnier: Teams mit Logo oder Platzhalter, Kürzel und Spielerzahl", () => {
  const team = { ...CHECK_IN, team_mode: "team" };
  const rows = [
    { id: "t-a", status: "checked_in", display_name: "Probe Team A", team_id: "ta", team: { id: "ta", name: "Probe Team A", tag: "PTA", member_count: 4, logo_url: "/uploads/probe-logo.png" } },
    { id: "t-b", status: "approved", display_name: "Probe Team B", team_id: "tb", team: { id: "tb", name: "Probe Team B", tag: "PTB", member_count: 3 }, is_mine: true },
  ];
  render(<ParticipantGrid registrations={rows} tournament={team} user={{ id: "u-x" }} />);
  const a = screen.getByTestId("tournament-participant-t-a");
  expect(a).toHaveTextContent("[PTA] · 4 Spieler");
  expect(a.querySelector(".tls-participant__face--team img")).not.toBeNull();
  const b = screen.getByTestId("tournament-participant-t-b");
  expect(b.querySelector(".tls-participant__face--team")).toHaveTextContent("PT");
  expect(screen.getByTestId("tournament-participant-me-t-b")).toHaveTextContent("Dein Team");
  expect(screen.getByTestId("tournament-participants-rest")).toHaveTextContent("1 fehlt noch");
});

test("ohne Bild steht der Platzhalter mit Initialen wie beim Podest", () => {
  render(<ParticipantGrid registrations={[player("x", "approved", { display_name: "Neon Probe" })]} tournament={BEFORE} user={null} />);
  expect(screen.getByTestId("tournament-participant-x").querySelector(".tls-participant__face")).toHaveTextContent("NP");
});

test("nach dem Ende: Endplatz in der Ecke statt Setzplatz", () => {
  const done = { ...LIVE, status: "completed" };
  render(<ParticipantGrid registrations={[player("a", "checked_in", { seed: 4 })]} tournament={done} user={null} finalRank={new Map([["a", 1]])} />);
  expect(screen.getByTestId("tournament-participant-rank-a")).toHaveTextContent("1.");
  expect(screen.queryByTestId("participant-seed-a")).toBeNull();
});

test("frisch eingecheckt (Live-Nachladen): das Häkchen setzt sich und leuchtet einmal - beim ersten Laden nicht", () => {
  const original = window.matchMedia;
  window.matchMedia = (query) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
  try {
    const rows = [player("a", "checked_in"), player("b", "approved")];
    const { rerender } = render(<ParticipantGrid registrations={rows} tournament={CHECK_IN} user={null} />);
    expect(screen.getByTestId("participant-check-a")).not.toHaveClass("tls-participant__check--fresh");
    act(() => {
      rerender(<ParticipantGrid registrations={[rows[0], { ...rows[1], status: "checked_in" }]} tournament={CHECK_IN} user={null} />);
    });
    const fresh = screen.getByTestId("participant-check-b");
    expect(fresh).toHaveClass("tls-participant__check--fresh");
    expect(fresh).toHaveAttribute("data-glow", "on");
    expect(screen.getByTestId("participant-check-a")).not.toHaveClass("tls-participant__check--fresh");
  } finally {
    window.matchMedia = original;
  }
});

test("Zählung und Wörter: Einzahl, Mehrzahl, voll, ohne Platzgrenze", () => {
  expect(participantPhase({ status: "check_in" })).toBe("checkin");
  expect(participantPhase({ status: "registration_closed" })).toBe("before");
  expect(participantPhase({ status: "check_in", started: true })).toBe("after");
  const two = participantSummary([player("a", "approved"), player("b", "registered"), player("c", "checked_in")], CHECK_IN);
  expect(participantSummaryText(two)).toBe("1 eingecheckt, 2 fehlen noch");
  const full = participantSummary([player("a", "approved"), player("b", "checked_in")], { status: "registration_closed", max_participants: 2 });
  expect(participantSummaryText(full)).toBe("2 angemeldet, voll");
  expect(full.share).toBe(1);
  const one = participantSummary([player("a", "approved")], { status: "registration_open", max_participants: 2 });
  expect(participantSummaryText(one)).toBe("1 angemeldet, 1 Platz frei");
  const open = participantSummary([player("a", "approved")], { status: "registration_open" });
  expect(participantSummaryText(open)).toBe("1 angemeldet");
  expect(open.share).toBeNull();
  expect(participantSummary([], CHECK_IN)).toBeNull();
  expect(participantDeviation(player("a", "approved"), "before")).toBeNull();
  expect(participantDeviation(player("a", "approved"), "checkin")).toEqual({ kind: "problem", label: "Fehlt noch" });
});
