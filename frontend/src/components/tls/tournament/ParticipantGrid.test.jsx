import { act, render, screen, within } from "@testing-library/react";
import { ParticipantGrid } from "@/components/tls/tournament/ParticipantGrid";
import {
  eventParticipantDeviation, eventParticipantPhase, eventParticipantSummary, participantDeviation, participantPhase, participantSummary,
  participantSummaryText, sortParticipants,
} from "@/lib/participantGrid";
import { avatarTone } from "@/lib/avatarPlaceholder";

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
  // Ohne Logo derselbe Platzhalter wie im Baum (#1319): Farbe aus dem Teamnamen, nie aus dem Konto, das angemeldet hat.
  const bFace = screen.getByTestId("participant-avatar-t-b-initials");
  expect(bFace).toHaveTextContent("PT");
  expect(bFace).toHaveAttribute("data-tone", avatarTone({ name: "Probe Team B" }).key);
  expect(screen.getByTestId("tournament-participant-me-t-b")).toHaveTextContent("Dein Team");
  expect(screen.getByTestId("tournament-participants-rest")).toHaveTextContent("1 fehlt noch");
});

test("gelöschtes Konto: ein neutrales Symbol statt der Anfangsbuchstaben „GU“ - Name bleibt, Bild nie", () => {
  render(<ParticipantGrid registrations={[player("x", "approved", { display_name: "Gelöschter User", deleted: true, user: { avatar_url: "/uploads/alt.webp" } })]} tournament={BEFORE} user={null} />);
  const face = screen.getByTestId("tournament-participant-x").querySelector(".tls-participant__face");
  expect(face).not.toHaveTextContent("GU");
  expect(face.querySelector("img")).toBeNull();
  expect(face.querySelector("[data-testid='participant-deleted-x']")).not.toBeNull();
  expect(screen.getByTestId("tournament-participant-x")).toHaveTextContent("Gelöschter User");
});

test("ohne Bild steht der Platzhalter mit Initialen wie beim Podest", () => {
  render(<ParticipantGrid registrations={[player("x", "approved", { display_name: "Neon Probe" })]} tournament={BEFORE} user={null} />);
  expect(screen.getByTestId("tournament-participant-x")).toContainElement(screen.getByTestId("participant-avatar-x-initials"));
  expect(screen.getByTestId("participant-avatar-x-initials")).toHaveTextContent("NP");
});

test("Platzhalter (#1319): Farbe aus dem Konto, bleibt beim Umbenennen; ein Gast ohne Konto aus dem Namen; keine Krone", () => {
  const { rerender } = render(<ParticipantGrid registrations={[player("x", "approved", { display_name: "Neon Probe", user_id: "u-np" })]} tournament={BEFORE} user={null} />);
  const tone = avatarTone({ id: "u-np" }).key;
  expect(screen.getByTestId("participant-avatar-x-initials")).toHaveAttribute("data-tone", tone);
  rerender(<ParticipantGrid registrations={[player("x", "approved", { display_name: "Kiwi Blitz", user_id: "u-np" })]} tournament={BEFORE} user={null} />);
  expect(screen.getByTestId("participant-avatar-x-initials")).toHaveTextContent("KB");
  expect(screen.getByTestId("participant-avatar-x-initials")).toHaveAttribute("data-tone", tone);
  rerender(<ParticipantGrid registrations={[player("g", "approved", { display_name: "Gast Probe", user_id: null })]} tournament={BEFORE} user={null} />);
  expect(screen.getByTestId("participant-avatar-g-initials")).toHaveAttribute("data-tone", avatarTone({ name: "Gast Probe" }).key);
  expect(screen.queryByTestId("participant-avatar-g-crown")).toBeNull();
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
  // Überbucht (#2904): öffentlich nie mehr als die Höchstzahl - auch nicht im Check-in.
  const over = [player("a", "approved"), player("b", "approved"), player("c", "checked_in")];
  expect(participantSummaryText(participantSummary(over, { status: "registration_closed", max_participants: 2 }))).toBe("2 angemeldet, voll");
  const overCheckin = participantSummary([player("a", "checked_in"), player("b", "checked_in"), player("c", "checked_in")], { ...CHECK_IN, max_participants: 2 });
  expect(participantSummaryText(overCheckin)).toBe("2 eingecheckt, alle da");
  const overMissing = participantSummary([player("a", "checked_in"), player("b", "approved"), player("c", "approved")], { ...CHECK_IN, max_participants: 2 });
  expect(participantSummaryText(overMissing)).toBe("1 eingecheckt, 1 fehlt noch");
  expect(open.share).toBeNull();
  expect(participantSummary([], CHECK_IN)).toBeNull();
  expect(participantDeviation(player("a", "approved"), "before")).toBeNull();
  expect(participantDeviation(player("a", "approved"), "checkin")).toEqual({ kind: "problem", label: "Fehlt noch" });
});

// Events (#2676): dasselbe Raster, die Kopfzeile zählt Plätze samt Begleitung und nimmt die Zahlen des Servers.
describe("Event-Seite", () => {
  const guest = (id, status, seats = 1, extra = {}) => ({ id, status, display_name: `Probe ${id}`, user_id: `u-${id}`, seat_count: seats, companion_count: seats - 1, ...extra });

  test("Phase: Einlass nur, wenn der Server es sagt (`admission_active`); nach dem Ende und abgesagt keine", () => {
    expect(eventParticipantPhase({ public_phase: { state: "registration_open" } })).toBe("before");
    // Läuft, aber niemand eingelassen (online, Vereinsabend): kein „0 da · 5 fehlen noch“.
    for (const state of ["check_in", "live", "day_break", "paused"]) {
      expect(eventParticipantPhase({ public_phase: { state }, registration_summary: { admission_active: false, checked_in_count: 0 } })).toBe("before");
    }
    // Die Tür vor dem Beginn: Der Server sagt nein - die Liste kippt nicht.
    expect(eventParticipantPhase({ public_phase: { state: "registration_open" }, registration_summary: { admission_active: false, checked_in_count: 1 } })).toBe("before");
    expect(eventParticipantPhase({ public_phase: { state: "live" }, registration_summary: { admission_active: true } })).toBe("checkin");
    expect(eventParticipantPhase({ public_phase: { state: "completed" }, registration_summary: { admission_active: true } })).toBe("after");
    expect(eventParticipantPhase({ status: "cancelled", public_phase: { state: "registration_open" } })).toBe("after");
  });

  test("Kopfzeile: Anmeldungen, belegte und freie Plätze - eindeutig getrennt, Zahlen vom Server, Einzahl und Mehrzahl", () => {
    const rows = [guest("a", "registered", 3), guest("b", "registered")];
    const open = { public_phase: { state: "registration_open" }, max_participants: 10 };
    // Ohne Zahlen vom Server zählt die Liste: zwei Anmeldungen, 3 + 1 Plätze.
    expect(participantSummaryText(eventParticipantSummary(open, rows))).toBe("2 Anmeldungen, 4 Plätze belegt, 6 frei");
    // Mit Zahlen vom Server (die Tür zählt dort mit) - die eine Stelle für diese Zahlen auf der Seite.
    const served = { ...open, registration_summary: { registered_count: 7, reserved_seats: 9, spots_left: 1 } };
    const one = eventParticipantSummary(served, rows);
    expect(participantSummaryText(one)).toBe("7 Anmeldungen, 9 Plätze belegt, 1 frei");
    expect(one.share).toBe(0.9);
    expect(participantSummaryText(eventParticipantSummary({ ...open, registration_summary: { registered_count: 8, reserved_seats: 10, spots_left: 0 } }, rows))).toBe("8 Anmeldungen, 10 Plätze belegt, voll");
    expect(participantSummaryText(eventParticipantSummary({ ...open, registration_summary: { registered_count: 1, reserved_seats: 1, spots_left: 9 } }, rows))).toBe("1 Anmeldung, 1 Platz belegt, 9 frei");
    const unlimited = eventParticipantSummary({ public_phase: { state: "registration_open" }, registration_summary: { registered_count: 2, reserved_seats: 4, spots_left: null } }, rows);
    expect(participantSummaryText(unlimited)).toBe("2 Anmeldungen, 4 Plätze belegt");
    expect(unlimited.share).toBeNull();
    // Die Warteliste gehört dazu - an derselben Stelle.
    expect(participantSummaryText(eventParticipantSummary({ ...open, registration_summary: { registered_count: 8, reserved_seats: 10, spots_left: 0, waitlist_count: 2 } }, rows)))
      .toBe("8 Anmeldungen, 10 Plätze belegt, voll, 2 auf der Warteliste");
    // Noch niemand: die freien Plätze stehen trotzdem da.
    const empty = eventParticipantSummary(open, []);
    expect(participantSummaryText(empty)).toBe("Noch keine Anmeldung, 10 Plätze frei");
    expect(empty.share).toBe(0);
    expect(participantSummaryText(eventParticipantSummary({ public_phase: { state: "registration_open" } }, []))).toBe("Noch keine Anmeldung");
    expect(eventParticipantSummary({ public_phase: { state: "completed" } }, rows)).toBeNull();
  });

  test("Einlass: „11 von 12 Personen da · 1 fehlt noch“ samt Begleitung, „alle da“, Balken nach Anteil", () => {
    const live = { public_phase: { state: "live" }, registration_summary: { admission_active: true, reserved_seats: 12, checked_in_seats: 11 } };
    const summary = eventParticipantSummary(live, [guest("a", "checked_in", 11), guest("b", "registered")]);
    expect(participantSummaryText(summary)).toBe("11 von 12 Personen da, 1 fehlt noch");
    expect(summary.parts.find((part) => part.key === "missing").tone).toBe("warn");
    expect(summary.share).toBe(11 / 12);
    expect(participantSummaryText(eventParticipantSummary({ ...live, registration_summary: { admission_active: true, reserved_seats: 12, checked_in_seats: 10 } }, []))).toBe("10 von 12 Personen da, 2 fehlen noch");
    const all = eventParticipantSummary({ ...live, registration_summary: { admission_active: true, reserved_seats: 12, checked_in_seats: 12 } }, []);
    expect(participantSummaryText(all)).toBe("12 Personen da, alle da");
    expect(all.parts.find((part) => part.key === "all").tone).toBe("ok");
    expect(participantSummaryText(eventParticipantSummary({ ...live, registration_summary: { admission_active: true, reserved_seats: 1, checked_in_seats: 1 } }, []))).toBe("1 Person da, alle da");
    // Ältere Antwort ohne Plätze am Einlass: die Liste zählt (Begleitung kommt mit der Anmeldung).
    expect(participantSummaryText(eventParticipantSummary({ public_phase: { state: "live" }, registration_summary: { admission_active: true, reserved_seats: 4 } }, [guest("a", "checked_in", 3), guest("b", "registered")]))).toBe("3 von 4 Personen da, 1 fehlt noch");
    expect(eventParticipantDeviation(guest("b", "registered"), "checkin")).toEqual({ kind: "problem", label: "Fehlt noch" });
    expect(eventParticipantDeviation(guest("b", "registered"), "before")).toBeNull();
    expect(eventParticipantDeviation(guest("w", "waitlist"), "checkin")).toBeNull();
  });

  test("Aufdecken nach Kennung: Live-Nachladen schiebt keine andere Kachel in die Bewegung", () => {
    const rows = [guest("a", "registered"), guest("b", "registered")];
    const { rerender } = render(<ParticipantGrid scope="event" registrations={rows} user={null} phase="before" summary={null} revealIds={["b"]} />);
    expect(screen.getByTestId("event-participant-b")).toHaveClass("tls-participant--revealed");
    expect(screen.getByTestId("event-participant-b").style.getPropertyValue("--tls-reveal-step")).toBe("0");
    expect(screen.getByTestId("event-participant-a")).not.toHaveClass("tls-participant--revealed");
    // Eine neue Anmeldung vorne und hinten: nur „b“ bleibt die aufgedeckte Kachel - nichts wird neu bewegt.
    rerender(<ParticipantGrid scope="event" registrations={[guest("x", "registered"), ...rows, guest("y", "registered")]} user={null} phase="before" summary={null} revealIds={["b"]} />);
    expect([...document.querySelectorAll(".tls-participant--revealed")].map((card) => card.dataset.testid)).toEqual(["event-participant-b"]);
  });

  test("Raster mit scope „event“: Bild an der Zeile, Zusatzzeile, Häkchen, Kennungen mit Vorsilbe", () => {
    const rows = [
      guest("a", "checked_in", 3, { avatar_url: "/uploads/probe-a.webp" }),
      guest("b", "registered", 1, { avatar_url: null, display_name: "" }),
    ];
    const meta = (row) => [{ text: row.companion_count ? `+${row.companion_count} Begleitung` : "", testId: `plus-${row.id}` }];
    render(<ParticipantGrid scope="event" registrations={rows} user={{ id: "u-b" }} phase="checkin" summary={null} deviationOf={eventParticipantDeviation} metaOf={meta} fallbackName="Teilnehmer" />);
    expect(screen.getByTestId("event-participants-list").children).toHaveLength(2);
    expect(screen.queryByTestId("event-participants-summary")).toBeNull();
    expect(screen.getByTestId("event-participant-a").querySelector(".tls-participant__face img")).not.toBeNull();
    expect(screen.getByTestId("plus-a")).toHaveTextContent("+2 Begleitung");
    expect(screen.queryByTestId("plus-b")).toBeNull();
    expect(screen.getByTestId("participant-check-a")).toBeInTheDocument();
    const mine = screen.getByTestId("event-participant-b");
    expect(mine).toHaveTextContent("Teilnehmer");
    expect(mine).toHaveClass("tls-you");
    expect(within(mine).getByTestId("participant-missing-b")).toHaveTextContent("Fehlt noch");
  });
});
