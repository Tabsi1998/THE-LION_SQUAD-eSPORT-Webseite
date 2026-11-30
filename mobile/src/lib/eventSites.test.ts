import { activeSites, attendingText, offersSiteChoice, showsSchedule, siteCancelText, siteChip, siteLabel, sitePollHint, siteStateText, siteTimeLine, siteWhere, skippedChanged, skippedPayload, toggleSite } from "./eventSites";
import type { EventLocation } from "../types";

// Pläne A/B/C je Standort (#2636): dieselben Sätze wie im Web (frontend/src/lib/eventSites.js). Zeiten in Wiener Zeit.

const NOW = new Date("2099-12-01T10:00:00Z");
const plans = [{ key: "a", label: "Plan A" }, { key: "b", label: "Plan B" }];
const site = (extra: Partial<EventLocation> = {}): EventLocation => ({ key: "rodeln", name: "Rodeln", has_plans: true, plans, current_plan: "a", decided: false, ...extra });

test("Name: Bezeichnung, sonst Name, sonst „Standort n“", () => {
  expect(siteLabel({ label: "Rodeln", name: "x" })).toBe("Rodeln");
  expect(siteLabel({ name: " Party " })).toBe("Party");
  expect(siteLabel({}, 1)).toBe("Standort 2");
  expect(siteLabel(null)).toBe("Standort 1");
});

test("Zeit: am selben Tag nur die Uhrzeit des Endes, über Mitternacht mit Tag", () => {
  expect(siteTimeLine({ start_date: "2099-12-31T13:00:00Z", end_date: "2099-12-31T16:00:00Z" }, { now: NOW })).toBe("Do 31. Dezember · 14:00 – 17:00");
  expect(siteTimeLine({ start_date: "2099-12-31T18:00:00Z", end_date: "2100-01-01T01:00:00Z" }, { now: NOW })).toBe("Do 31. Dezember · 19:00 – Fr 1. Jänner 2100 · 02:00");
  expect(siteTimeLine({ start_date: "2099-12-31T13:00:00Z" }, { now: NOW })).toBe("Do 31. Dezember · 14:00");
  expect(siteTimeLine({}, { now: NOW })).toBe("");
});

test("Zustand: offen, festgelegt, abgestimmt, fällt aus - ohne Pläne nichts", () => {
  expect(siteStateText(site())).toBe("Plan A · noch offen");
  expect(siteStateText(site({ decided: true, current_plan: "b" }))).toBe("Plan B gilt");
  expect(siteStateText(site({ decided: true, chosen_by: "poll" }))).toBe("Plan A gilt (abgestimmt)");
  expect(siteStateText(site({ cancelled: true }))).toBe("fällt aus");
  expect(siteStateText(site({ has_plans: false }))).toBe("");
  expect(siteStateText(site({ current_plan: "x" }))).toBe("");
  expect(siteChip(site({ cancelled: true }))).toEqual({ kind: "cancelled", label: "Fällt aus" });
  expect(siteChip(site({ decided: true }))).toEqual({ kind: "decided", label: "Plan A gilt" });
  expect(siteChip(site())).toEqual({ kind: "open", label: "Plan A · noch offen" });
  expect(siteChip(site({ has_plans: false }))).toBeNull();
});

test("Absagegrund ohne die Vorsilbe für „alle Pläne“", () => {
  expect(siteCancelText({ cancel_reason: "Alle Pläne abgesagt: kein Schnee" })).toBe("Fällt aus: kein Schnee");
  expect(siteCancelText({ cancel_reason: "Lift zu" })).toBe("Fällt aus: Lift zu");
  expect(siteCancelText({ cancel_reason: "" })).toBe("Fällt aus.");
});

test("Ort: der Ort des Plans, wenn er anders heißt, und die Adresse", () => {
  expect(siteWhere({ name: "Rodeln", place_name: "Hang 1", address_line: "Bergweg 1" })).toBe("Hang 1 · Bergweg 1");
  expect(siteWhere({ name: "Party", place_name: "Party", address_line: "Teststraße 1" })).toBe("Teststraße 1");
  expect(siteWhere({ name: "Party" })).toBe("");
});

test("Ablauf erst mit Plänen oder einer Absage; abgesagte zählen nicht als stattfindend", () => {
  expect(showsSchedule([{ key: "a" }, { key: "b" }])).toBe(false);
  expect(showsSchedule([{ key: "a", has_plans: true }])).toBe(true);
  expect(showsSchedule([{ key: "a", cancelled: true }, { key: "b" }])).toBe(true);
  expect(showsSchedule(null)).toBe(false);
  expect(activeSites([{ key: "a", cancelled: true }, { key: "b" }]).map((item) => item.key)).toEqual(["b"]);
});

test("Auswahl nur bei mindestens zwei Standorten, die stattfinden", () => {
  expect(offersSiteChoice([{ key: "a" }, { key: "b" }])).toBe(true);
  expect(offersSiteChoice([{ key: "a" }])).toBe(false);
  expect(offersSiteChoice([{ key: "a" }, { key: "b", cancelled: true }])).toBe(false);
  expect(offersSiteChoice([])).toBe(false);
});

test("Abwählen: der letzte Standort bleibt immer; abgesagte fallen aus der Liste", () => {
  const sites = [{ key: "a" }, { key: "b" }, { key: "c", cancelled: true }];
  expect(toggleSite(sites, [], "a", false)).toEqual(["a"]);
  expect(toggleSite(sites, ["a"], "b", false)).toBeNull();
  expect(toggleSite(sites, ["a"], "a", true)).toEqual([]);
  expect(toggleSite(sites, ["c"], "a", false)).toEqual(["a"]);
});

test("„Nur zu: …“ und Vergleich der Auswahl", () => {
  const sites = [{ key: "rodeln", name: "Rodeln" }, { key: "party", name: "Party" }, { key: "kino", name: "Kino", cancelled: true }];
  expect(attendingText(sites, ["rodeln"])).toBe("Nur zu: Party");
  expect(attendingText(sites, [])).toBe("");
  expect(attendingText([{ key: "party", name: "Party" }], ["rodeln"])).toBe("");
  expect(skippedChanged(["a", "b"], ["b", "a"])).toBe(false);
  expect(skippedChanged(["a"], undefined)).toBe(true);
  expect(skippedChanged([], null)).toBe(false);
});

test("Satz über der Abstimmung nur bei „nur Angemeldete“ - sonst keiner", () => {
  expect(sitePollHint({ name: "Rodeln" }, 0, { voters: "registered" })).toBe("Abstimmen können alle, die bei Rodeln dabei sind.");
  expect(sitePollHint({ name: "Rodeln" }, 0, { voters: "with_companions" })).toBe("");
  expect(sitePollHint({ name: "Rodeln" }, 0, {})).toBe("");
  expect(sitePollHint({ name: "Rodeln" })).toBe("");
});

test("Was die Anmeldung schickt: nur stattfindende Standorte, nur solange es etwas zu wählen gibt", () => {
  const three = [{ key: "a" }, { key: "b" }, { key: "c" }];
  expect(skippedPayload(three, ["a"])).toEqual(["a"]);
  expect(skippedPayload([{ key: "a" }, { key: "b" }, { key: "c", cancelled: true }], ["a", "c"])).toEqual(["a"]);
  // Nur noch ein Standort findet statt: keine Auswahl.
  expect(skippedPayload([{ key: "a" }, { key: "b", cancelled: true }], ["a"])).toEqual([]);
  // Alle übrigen abgewählt (nach einer Absage): die Anmeldung gilt für alle.
  expect(skippedPayload([{ key: "a" }, { key: "b" }, { key: "c", cancelled: true }], ["a", "b"])).toEqual([]);
  expect(skippedPayload(three, undefined)).toEqual([]);
});