import { readFileSync } from "node:fs";
import path from "node:path";
import {
  formatAgo,
  formatClock,
  formatDate,
  formatDateTime,
  formatDuration,
  formatMonth,
  formatOfficialDate,
  formatRange,
  formatWhen,
  fromDateTimeLocal,
  getRegistrationState,
  hasOnlineRegistration,
  normalizeDateTimeFields,
  toDateTimeLocalInput,
} from "./datetime";

// getRegistrationState entscheidet, ob sich jemand anmelden darf.
// normalizeDateTimeFields wandelt Formulareingaben vor dem Speichern um.

describe("Formatierung", () => {
  test("leere Werte bekommen den Platzhalter", () => {
    expect(formatDateTime(null)).toBe("TBD");
    expect(formatDate(undefined)).toBe("TBD");
    expect(formatDateTime("", { fallback: "offen" })).toBe("offen");
  });

  test("unlesbare Werte werden unveraendert durchgereicht statt zu crashen", () => {
    expect(formatDateTime("kein datum")).toBe("kein datum");
    expect(formatDate("kein datum")).toBe("kein datum");
  });
});

describe("Formularfelder", () => {
  test("Eingabe und Rueckwandlung ergeben denselben Zeitpunkt", () => {
    const input = toDateTimeLocalInput("2026-09-08T20:30:00Z");
    expect(input).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/);
    expect(new Date(fromDateTimeLocal(input)).getTime()).toBe(new Date("2026-09-08T20:30:00Z").getTime());
  });

  test("ungueltige Eingaben ergeben null statt eines kaputten Datums", () => {
    expect(fromDateTimeLocal("")).toBeNull();
    expect(fromDateTimeLocal("morgen")).toBeNull();
    expect(toDateTimeLocalInput("morgen")).toBe("");
    expect(toDateTimeLocalInput(null)).toBe("");
  });

  test("gesetzte Felder werden nach ISO umgewandelt", () => {
    const payload = normalizeDateTimeFields(
      { start_date: "2026-09-08T20:30", name: "Cup" },
      ["start_date"]
    );

    expect(payload.start_date).toBe(new Date("2026-09-08T20:30").toISOString());
    expect(payload.name).toBe("Cup");
  });

  test("geleerte Felder werden zu null, fehlende bleiben abwesend", () => {
    const payload = normalizeDateTimeFields(
      { start_date: "", other: "x" },
      ["start_date", "end_date"]
    );

    expect(payload.start_date).toBeNull();
    expect("end_date" in payload).toBe(false);
  });
});

describe("Anmeldestatus", () => {
  const future = new Date(Date.now() + 86400000).toISOString();
  const past = new Date(Date.now() - 86400000).toISOString();

  test("ohne Turnier ist keine Anmeldung moeglich", () => {
    expect(getRegistrationState(null).canRegister).toBe(false);
  });

  test("Entwuerfe sind nicht anmeldbar", () => {
    const state = getRegistrationState({ status: "draft" });
    expect(state.canRegister).toBe(false);
    expect(state.state).toBe("draft");
  });

  test("deaktivierte und Nur-Einladung-Turniere sind gesperrt", () => {
    expect(getRegistrationState({ status: "registration_open", registration_enabled: false }).canRegister).toBe(false);
    expect(getRegistrationState({ status: "registration_open", is_invite_only: true }).canRegister).toBe(false);
  });

  test("offen im Zeitfenster", () => {
    const state = getRegistrationState({
      status: "registration_open",
      registration_open_from: past,
      registration_open_until: future,
    });

    expect(state.canRegister).toBe(true);
    expect(state.state).toBe("open");
  });

  test("vor dem Start noch nicht offen", () => {
    const state = getRegistrationState({ status: "registration_open", registration_open_from: future });

    expect(state.canRegister).toBe(false);
    expect(state.state).toBe("scheduled");
  });

  test("nach dem Ende geschlossen", () => {
    const state = getRegistrationState({ status: "registration_open", registration_open_until: past });

    expect(state.canRegister).toBe(false);
    expect(state.state).toBe("closed");
  });

  test("ein anderer Status als registration_open bleibt geschlossen", () => {
    expect(getRegistrationState({ status: "live" }).canRegister).toBe(false);
    expect(getRegistrationState({ status: "completed" }).canRegister).toBe(false);
  });

  test("im Check-in nur mit Vor-Ort-Zugang offen, auch nach der Frist (#2871)", () => {
    const checkIn = { status: "check_in", registration_open_from: past, registration_open_until: past };
    expect(getRegistrationState(checkIn).canRegister).toBe(false);
    const onsite = getRegistrationState({ ...checkIn, onsite_registration: true });
    expect(onsite.canRegister).toBe(true);
    expect(onsite.state).toBe("open");
    expect(onsite.label).toBe("Anmeldung vor Ort offen");
    // Das Feld öffnet nur den Check-in - nicht ein deaktiviertes Turnier und nicht nach dem Start.
    expect(getRegistrationState({ ...checkIn, onsite_registration: true, registration_enabled: false }).canRegister).toBe(false);
    expect(getRegistrationState({ status: "live", onsite_registration: true }).canRegister).toBe(false);
  });

  test("das Substantiv der Beschriftung ist anpassbar", () => {
    expect(getRegistrationState({ status: "live" }, "Einreichung").label).toContain("Einreichung");
  });
});

describe("Online-Anmeldung", () => {
  test("braucht beide Schalter und mindestens einen Zeitpunkt", () => {
    expect(hasOnlineRegistration({
      online_registration_enabled: true,
      registration_enabled: true,
      registration_open_from: "2026-09-01T10:00:00Z",
    })).toBe(true);

    expect(hasOnlineRegistration({ online_registration_enabled: true, registration_enabled: true })).toBe(false);
    expect(hasOnlineRegistration({ online_registration_enabled: false, registration_enabled: true, registration_open_from: "x" })).toBe(false);
    expect(hasOnlineRegistration(null)).toBe(false);
  });
});

// Wann (#1220, Wahl des Betreibers): „Sa 23. Mai · 18:00“, „heute 18:00“, „morgen 18:00“ - Jahr nur, wenn es nicht das
// laufende ist. Gerechnet in Wiener Zeit; die Uhr steht in diesen Tests fest.
describe("formatWhen", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-05-20T10:00:00Z"));
  });
  afterEach(() => vi.useRealTimers());

  test("Wochentag, Tag, Monat ausgeschrieben und Uhrzeit - ohne Jahr im laufenden Jahr", () => {
    expect(formatWhen("2026-05-23T16:00:00Z")).toBe("Sa 23. Mai · 18:00");
    expect(formatWhen("2026-01-04T18:30:00Z")).toBe("So 4. Jänner · 19:30");
  });

  test("heute und morgen in Wiener Tagen - auch kurz vor und nach Mitternacht", () => {
    expect(formatWhen("2026-05-20T16:00:00Z")).toBe("heute 18:00");
    expect(formatWhen("2026-05-21T16:00:00Z")).toBe("morgen 18:00");
    // 21:59 UTC am 20.5. ist in Wien 23:59 - noch heute; 22:01 UTC ist schon der 21.5. in Wien, also morgen.
    expect(formatWhen("2026-05-20T21:59:00Z")).toBe("heute 23:59");
    expect(formatWhen("2026-05-20T22:01:00Z")).toBe("morgen 00:01");
    expect(formatWhen("2026-05-22T08:00:00Z")).toBe("Fr 22. Mai · 10:00");
    expect(formatWhen("2026-05-19T08:00:00Z")).toBe("Di 19. Mai · 10:00");
  });

  test("ein anderes Jahr steht dabei, ein fester Bezugszeitpunkt geht vor", () => {
    expect(formatWhen("2025-05-23T16:00:00Z")).toBe("Fr 23. Mai 2025 · 18:00");
    expect(formatWhen("2027-01-01T11:00:00Z")).toBe("Fr 1. Jänner 2027 · 12:00");
    expect(formatWhen("2026-12-31T22:30:00Z", { now: new Date("2026-12-31T12:00:00Z") })).toBe("heute 23:30");
    expect(formatWhen("2026-12-31T23:30:00Z", { now: new Date("2026-12-31T12:00:00Z") })).toBe("morgen 00:30");
    expect(formatWhen("2027-01-02T12:00:00Z", { now: new Date("2026-12-31T12:00:00Z") })).toBe("Sa 2. Jänner 2027 · 13:00");
  });

  test("ohne gültigen Wert kommt der Platzhalter", () => {
    expect(formatWhen(null)).toBe("");
    expect(formatWhen("", { fallback: "Termin offen" })).toBe("Termin offen");
    expect(formatWhen("kein datum", { fallback: "Termin offen" })).toBe("Termin offen");
  });
});

// Ein Datumsformat (#1307): dieselben Fälle wie die App (docs/date-cases.json) - Wiener Zeit, Sommerzeit, Mitternacht,
// Jahreswechsel und Zeiträume über Monatsgrenzen. Wer eine Regel ändert, ändert sie dort für Website und App zugleich.
const CASES = JSON.parse(readFileSync(path.join(process.cwd(), "../docs/date-cases.json"), "utf8"));
const caseNow = (row) => new Date(row.now || CASES.now);

describe("gemeinsame Datumsfälle (docs/date-cases.json)", () => {
  test.each(CASES.when)("formatWhen: $note", (row) => {
    expect(formatWhen(row.value, { now: caseNow(row), time: row.time !== false })).toBe(row.expected);
  });

  test.each(CASES.range)("formatRange: $note", (row) => {
    expect(formatRange(row.start, row.end, { now: caseNow(row) })).toBe(row.expected);
  });

  test.each(CASES.ago)("formatAgo: $note", (row) => {
    expect(formatAgo(row.value, { now: caseNow(row) })).toBe(row.expected);
  });

  test("ohne gültigen Wert kommt der Platzhalter", () => {
    expect(formatRange(null, null, { fallback: "Termin folgt" })).toBe("Termin folgt");
    expect(formatAgo(undefined)).toBe("");
    expect(formatAgo("kein datum", { fallback: "—" })).toBe("—");
  });

  test("weit in der Zukunft sagt formatAgo das Datum statt „gerade eben“", () => {
    expect(formatAgo("2026-05-23T16:00:00Z", { now: new Date(CASES.now) })).toBe("Sa 23. Mai · 18:00");
  });

  test.each(CASES.when_fixed)("formatWhen ohne heute/morgen: $note", (row) => {
    expect(formatWhen(row.value, { now: caseNow(row), time: row.time !== false, relative: false })).toBe(row.expected);
  });

  test.each(CASES.day)("reiner Kalendertag: $note", (row) => {
    expect(formatWhen(row.value, { now: caseNow(row) })).toBe(row.expected);
  });

  test.each(CASES.official)("amtliches Datum: $note", (row) => {
    expect(formatOfficialDate(row.value)).toBe(row.expected);
  });

  // Randfälle (#1307, Review): Web und Server schreiben auch hier gleich.
  test.each(CASES.edges)("Randfall ($fn): $note", (row) => {
    const now = caseNow(row);
    if (row.fn === "ago") expect(formatAgo(row.value, { now })).toBe(row.expected);
    else if (row.fn === "when_bad_now") expect(formatWhen(row.value, { now: "kein Datum" })).toBe(row.expected);
    else expect(formatWhen(row.value, { now })).toBe(row.expected);
  });
});

// Die alten Namen schreiben dieselbe Form (#1307) - Seiten, die sie noch rufen, ändern sich ohne eigenes Zutun mit.
describe("formatDateTime, formatDate, formatClock und formatMonth", () => {
  const now = new Date(CASES.now);

  test("formatDateTime ist formatWhen, formatDate der Tag", () => {
    expect(formatDateTime("2026-05-23T16:00:00Z", { now })).toBe("Sa 23. Mai · 18:00");
    expect(formatDateTime("2026-05-20T16:00:00Z", { now })).toBe("heute 18:00");
    expect(formatDateTime("2026-05-20T16:00:00Z", { now, relative: false })).toBe("Mi 20. Mai · 18:00");
    expect(formatDate("2026-05-23T16:00:00Z", { now })).toBe("Sa 23. Mai");
    expect(formatDate("2026-12-31", { now })).toBe("Do 31. Dezember");
    expect(formatDate("2025-03-01", { now })).toBe("Sa 1. März 2025");
  });

  test("die Uhrzeit allein - auch um Mitternacht zweistellig", () => {
    expect(formatClock("2026-05-20T22:00:00Z")).toBe("00:00");
    expect(formatClock("2026-01-15T18:05:00Z")).toBe("19:05");
    expect(formatClock(null)).toBe("");
    expect(formatClock("kaputt")).toBe("");
  });

  test("der Monat als Überschrift", () => {
    expect(formatMonth("2026-02-10T10:00:00Z")).toBe("Februar 2026");
    expect(formatMonth("2026-01-01")).toBe("Jänner 2026");
    expect(formatMonth("2026-12-31T23:30:00Z", { year: false })).toBe("Jänner");
    expect(formatMonth(undefined)).toBe("");
  });

  test("kein Wochentag mit Punkt, kein „Mi.,“ und keine Zahlen-Monate", () => {
    for (const value of ["2026-05-23T16:00:00Z", "2026-11-30T09:00:00Z", "2027-01-02T12:00:00Z"]) {
      expect(formatDateTime(value, { now })).not.toMatch(/\.,|\d{2}\.\d{2}\./);
    }
  });
});

// Dauern (#1304): „154 Tage 16 Std.“ statt „154T 16H“ - dieselben Fälle für Website und App (docs/duration-cases.json).
const DURATIONS = JSON.parse(readFileSync(path.join(process.cwd(), "../docs/duration-cases.json"), "utf8"));

describe("formatDuration", () => {
  test.each(DURATIONS.cases)("$note", (row) => {
    expect(formatDuration(row.ms, row.round ? { round: row.round } : undefined)).toBe(row.expected);
  });

  test("ohne gültigen Wert: leer", () => {
    expect(formatDuration(null)).toBe("");
    expect(formatDuration(undefined)).toBe("");
    expect(formatDuration("")).toBe("");
    expect(formatDuration("bald")).toBe("");
    expect(formatDuration(Number.NaN)).toBe("");
  });

  test("keine Abkürzungen wie „154T“ oder „16h“", () => {
    for (const row of DURATIONS.cases) expect(formatDuration(row.ms)).not.toMatch(/\d\s?(?:T|h|H|d|m|s)\b/);
  });
});
