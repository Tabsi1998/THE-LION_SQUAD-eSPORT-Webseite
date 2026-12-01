import type { EventRegistration } from "../types";
import {
  admissionDesk, companionsLine, eventParticipantDeviation, eventParticipantPhase, eventParticipantSummary, initials, participantLists,
  showsCheckMark, summaryLine, summarySpeech,
} from "./eventParticipants";

// Teilnehmerliste der Event-Seite (#2676): dieselben Regeln und Wörter wie im Web (frontend/src/lib/participantGrid.js,
// Fälle aus ParticipantGrid.test.jsx „Event-Seite“). Die Kopfzeile zählt Plätze samt Begleitung und nimmt die Zahlen des Servers.

const guest = (id: string, status: string, seats = 1, extra: Partial<EventRegistration> = {}): EventRegistration => (
  { id, status, display_name: `Probe ${id}`, user_id: `u-${id}`, seat_count: seats, companion_count: seats - 1, ...extra }
);

test("Phase: Einlass nur, wenn der Server es sagt (`admission_active`); nach dem Ende und abgesagt keine", () => {
  expect(eventParticipantPhase({ public_phase: { state: "registration_open" } })).toBe("before");
  // Läuft, aber niemand eingelassen (online, Vereinsabend): kein „0 da · 5 fehlen noch“.
  for (const state of ["check_in", "live", "day_break", "paused"]) {
    expect(eventParticipantPhase({ public_phase: { state }, registration_summary: { admission_active: false } })).toBe("before");
  }
  expect(eventParticipantPhase({ public_phase: { state: "live" }, registration_summary: { admission_active: true } })).toBe("checkin");
  expect(eventParticipantPhase({ public_phase: { state: "completed" }, registration_summary: { admission_active: true } })).toBe("after");
  expect(eventParticipantPhase({ status: "cancelled", public_phase: { state: "registration_open" } })).toBe("after");
  expect(eventParticipantPhase(null)).toBe("before");
});

test("Kopfzeile: „6 Anmeldungen · 8 Plätze belegt · 22 frei · 1 auf der Warteliste“ - Wörter wie im Web", () => {
  const event = {
    public_phase: { state: "registration_open" }, max_participants: 30,
    registration_summary: { registered_count: 6, reserved_seats: 8, spots_left: 22, waitlist_count: 1 },
  };
  const summary = eventParticipantSummary(event, []);
  expect(summaryLine(summary)).toBe("6 Anmeldungen · 8 Plätze belegt · 22 frei · 1 auf der Warteliste");
  expect(summarySpeech(summary)).toBe("6 Anmeldungen, 8 Plätze belegt, 22 frei, 1 auf der Warteliste");
  expect(summary?.share).toBeCloseTo(8 / 30);
});

test("Kopfzeile: Zahlen vom Server, sonst zählt die Liste; Einzahl, Mehrzahl, voll, ohne Grenze, noch niemand", () => {
  const rows = [guest("a", "registered", 3), guest("b", "registered")];
  const open = { public_phase: { state: "registration_open" }, max_participants: 10 };
  // Ohne Zahlen vom Server zählt die Liste: zwei Anmeldungen, 3 + 1 Plätze.
  expect(summarySpeech(eventParticipantSummary(open, rows))).toBe("2 Anmeldungen, 4 Plätze belegt, 6 frei");
  const served = eventParticipantSummary({ ...open, registration_summary: { registered_count: 7, reserved_seats: 9, spots_left: 1 } }, rows);
  expect(summarySpeech(served)).toBe("7 Anmeldungen, 9 Plätze belegt, 1 frei");
  expect(served?.share).toBe(0.9);
  expect(summarySpeech(eventParticipantSummary({ ...open, registration_summary: { registered_count: 8, reserved_seats: 10, spots_left: 0 } }, rows))).toBe("8 Anmeldungen, 10 Plätze belegt, voll");
  expect(summarySpeech(eventParticipantSummary({ ...open, registration_summary: { registered_count: 1, reserved_seats: 1, spots_left: 9 } }, rows))).toBe("1 Anmeldung, 1 Platz belegt, 9 frei");
  const unlimited = eventParticipantSummary({ public_phase: { state: "registration_open" }, registration_summary: { registered_count: 2, reserved_seats: 4, spots_left: null } }, rows);
  expect(summarySpeech(unlimited)).toBe("2 Anmeldungen, 4 Plätze belegt");
  expect(unlimited?.share).toBeNull();
  expect(summarySpeech(eventParticipantSummary({ ...open, registration_summary: { registered_count: 8, reserved_seats: 10, spots_left: 0, waitlist_count: 2 } }, rows)))
    .toBe("8 Anmeldungen, 10 Plätze belegt, voll, 2 auf der Warteliste");
  const empty = eventParticipantSummary(open, []);
  expect(summaryLine(empty)).toBe("Noch keine Anmeldung · 10 Plätze frei");
  expect(empty?.share).toBe(0);
  expect(summaryLine(eventParticipantSummary({ ...open, max_participants: 30 }, []))).toBe("Noch keine Anmeldung · 30 Plätze frei");
  expect(summaryLine(eventParticipantSummary({ public_phase: { state: "registration_open" } }, []))).toBe("Noch keine Anmeldung");
  expect(eventParticipantSummary({ public_phase: { state: "completed" } }, rows)).toBeNull();
});

test("Einlass: „6 von 8 Personen da · 2 fehlen noch“ samt Begleitung, „alle da“, Balken nach Anteil", () => {
  const live = { public_phase: { state: "live" }, registration_summary: { admission_active: true, reserved_seats: 8, checked_in_seats: 6 } };
  const summary = eventParticipantSummary(live, [guest("a", "checked_in", 6), guest("b", "registered", 2)]);
  expect(summary?.phase).toBe("checkin");
  expect(summaryLine(summary)).toBe("6 von 8 Personen da · 2 fehlen noch");
  expect(summary?.parts.find((part) => part.key === "missing")?.tone).toBe("warn");
  expect(summary?.share).toBe(6 / 8);
  expect(summaryLine(eventParticipantSummary({ ...live, registration_summary: { admission_active: true, reserved_seats: 12, checked_in_seats: 11 } }, []))).toBe("11 von 12 Personen da · 1 fehlt noch");
  const all = eventParticipantSummary({ ...live, registration_summary: { admission_active: true, reserved_seats: 12, checked_in_seats: 12 } }, []);
  expect(summaryLine(all)).toBe("12 Personen da · alle da");
  expect(all?.parts.find((part) => part.key === "all")?.tone).toBe("ok");
  expect(summaryLine(eventParticipantSummary({ ...live, registration_summary: { admission_active: true, reserved_seats: 1, checked_in_seats: 1 } }, []))).toBe("1 Person da · alle da");
  // Ältere Antwort ohne Plätze am Einlass: die Liste zählt (Begleitung kommt mit der Anmeldung).
  expect(summaryLine(eventParticipantSummary({ public_phase: { state: "live" }, registration_summary: { admission_active: true, reserved_seats: 4 } }, [guest("a", "checked_in", 3), guest("b", "registered")])))
    .toBe("3 von 4 Personen da · 1 fehlt noch");
  // Die Warteliste zählt auch beim Einlass mit.
  expect(summaryLine(eventParticipantSummary({ ...live, registration_summary: { ...live.registration_summary, waitlist_count: 1 } }, []))).toBe("6 von 8 Personen da · 2 fehlen noch · 1 auf der Warteliste");
});

test("Einlass-Tisch: Check-in, läuft, Tagespause, Pause - und nur mit dem Recht zum Einchecken; nicht an `admission_active`", () => {
  for (const state of ["check_in", "live", "day_break", "paused"]) {
    expect([state, admissionDesk({ public_phase: { state }, can_check_in: true })]).toEqual([state, true]);
    // Noch niemand eingelassen: der Tisch steht trotzdem (sonst spränge die Liste beim ersten Check-in).
    expect(admissionDesk({ public_phase: { state }, can_check_in: true, registration_summary: { admission_active: false } })).toBe(true);
  }
  for (const state of ["registration_open", "announced", "completed", "cancelled"]) {
    expect([state, admissionDesk({ public_phase: { state }, can_check_in: true })]).toEqual([state, false]);
  }
  expect(admissionDesk({ public_phase: { state: "live" }, can_check_in: false })).toBe(false);
  expect(admissionDesk({ status: "live", can_check_in: true })).toBe(true);
  expect(admissionDesk(null)).toBe(false);
});

test("Häkchen und „Fehlt noch“: nur beim Einlass, nur unter den Angemeldeten", () => {
  expect(eventParticipantDeviation(guest("b", "registered"), "checkin")).toBe("Fehlt noch");
  expect(eventParticipantDeviation(guest("b", "registered"), "before")).toBe("");
  expect(eventParticipantDeviation(guest("w", "waitlist"), "checkin")).toBe("");
  expect(eventParticipantDeviation(guest("c", "checked_in"), "checkin")).toBe("");
  expect(showsCheckMark(guest("c", "checked_in"), "checkin")).toBe(true);
  expect(showsCheckMark(guest("c", "checked_in"), "after")).toBe(false);
  expect(showsCheckMark(guest("b", "registered"), "checkin")).toBe(false);
});

test("„+N Begleitung“ aus der Zahl der Begleitung, bei älteren Antworten aus den Plätzen", () => {
  expect(companionsLine(guest("a", "registered", 3))).toBe("+2 Begleitung");
  expect(companionsLine(guest("a", "registered", 2))).toBe("+1 Begleitung");
  expect(companionsLine(guest("a", "registered"))).toBe("");
  expect(companionsLine({ id: "x", status: "registered", seat_count: 3 })).toBe("+2 Begleitung");
  expect(companionsLine({ id: "x", status: "registered", companion_count: 1 })).toBe("+1 Begleitung");
});

test("Listen: Angemeldete und Eingecheckte; Warteliste für sich - bei der Verwaltung aus derselben Liste", () => {
  const event = {
    registrations: [guest("a", "registered"), guest("b", "checked_in"), guest("c", "cancelled"), guest("d", "no_show"), guest("e", "waitlist")],
    waitlist_registrations: [guest("f", "waitlist")],
  };
  const { active, waitlist } = participantLists(event);
  expect(active.map((row) => row.id)).toEqual(["a", "b"]);
  expect(waitlist.map((row) => row.id)).toEqual(["e", "f"]);
  expect(participantLists(null)).toEqual({ active: [], waitlist: [] });
});

test("Anfangsbuchstaben wie im Web: zwei Wörter, zusammengeschrieben, Klammern und Emoji zählen nicht", () => {
  expect(initials("Paula Berger")).toBe("PB");
  expect(initials("NeonFalke")).toBe("NF");
  expect(initials("Max")).toBe("M");
  expect(initials("[LSQ] Tabsi")).toBe("LT");
  expect(initials("🦁 Löwenherz")).toBe("L");
  expect(initials("")).toBe("");
});
