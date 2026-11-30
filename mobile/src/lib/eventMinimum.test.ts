import { minimumFact, minimumUnit, type EventMinimum } from "./eventMinimum";
import { cancelledNotice, eventFacts } from "./eventPage";

// Mindestanzahl (#2614) und der Grund einer Absage - dieselben Sätze wie im Web
// (frontend/src/lib/eventMinimum.js, lib/eventPage.js).

const NOW = new Date("2026-12-01T10:00:00Z");
const minimum = (patch: Partial<EventMinimum> = {}): EventMinimum => ({
  count: 8, deadline: "2026-12-18T17:00:00Z", count_companions: false, public: true, have: 5, missing: 3, state: "open", ...patch,
});

test("Einheit: Personen, wenn Begleitpersonen mitzählen, sonst Anmeldungen", () => {
  expect(minimumUnit(true, 1)).toBe("Person");
  expect(minimumUnit(true, 8)).toBe("Personen");
  expect(minimumUnit(false, 1)).toBe("Anmeldung");
  expect(minimumUnit(false, 8)).toBe("Anmeldungen");
});

test("Fakten-Zeile: noch X bis zur Frist, erreicht, zu wenige", () => {
  expect(minimumFact({ minimum: minimum() }, { now: NOW })).toEqual({
    key: "minimum", label: "Mindestzahl", title: "Findet ab 8 Anmeldungen statt", lines: ["Noch 3 bis Fr 18. Dezember · 18:00"],
  });
  expect(minimumFact({ minimum: minimum({ count_companions: true, state: "reached" }) }, { now: NOW })?.lines).toEqual(["Mindestzahl erreicht."]);
  expect(minimumFact({ minimum: minimum({ count_companions: true }) }, { now: NOW })?.title).toBe("Findet ab 8 Personen statt");
  expect(minimumFact({ minimum: minimum({ state: "short", deadline_passed: true }) }, { now: NOW })?.lines)
    .toEqual(["Bis zur Frist nicht erreicht – der Verein entscheidet, ob das Event stattfindet."]);
});

test("keine Zeile: ohne Mindestzahl, ausgeschaltet, vorbei oder abgesagt", () => {
  expect(minimumFact({}, { now: NOW })).toBeNull();
  expect(minimumFact({ minimum: minimum({ public: false }) }, { now: NOW })).toBeNull();
  expect(minimumFact({ minimum: minimum() }, { now: NOW, over: true })).toBeNull();
  expect(minimumFact({ minimum: minimum(), status: "cancelled" }, { now: NOW })).toBeNull();
});

test("im Fakten-Kasten: die Mindestzahl nach dem Eintritt; nach dem Ende keine", () => {
  const event = { id: "e1", title: "Silvester", start_date: "2026-12-31T19:00:00Z", location: "Clubheim West", address: "Teststraße 1", city: "Wien", minimum: minimum() };
  expect(eventFacts(event, { now: NOW }).map((row) => row.key)).toEqual(["when", "where", "entry", "minimum"]);
  expect(eventFacts(event, { now: NOW, over: true }).map((row) => row.key)).toEqual(["when", "where", "entry"]);
});

test("Absage: der Grund steht vorne; die eigene Anmeldung storniert, mit und ohne Kosten", () => {
  expect(cancelledNotice({ status: "registration_open" })).toBeNull();
  expect(cancelledNotice({ status: "cancelled" })).toBe("Dieses Event findet nicht statt.");
  expect(cancelledNotice({ status: "cancelled", cancel_reason: " Zu wenige Anmeldungen. " })).toBe("Grund: Zu wenige Anmeldungen. Dieses Event findet nicht statt.");
  expect(cancelledNotice({ status: "cancelled", cancel_reason: "Halle gesperrt.", own_registration: { cancelled_with_event: true } }))
    .toBe("Grund: Halle gesperrt. Deine Anmeldung wurde mit der Absage storniert.");
  expect(cancelledNotice({ status: "cancelled", own_registration: { cancelled_with_event: true, price: { total_cents: 2000 } } }))
    .toContain("Ein offener Kostenbeitrag wird nicht verrechnet");
});
