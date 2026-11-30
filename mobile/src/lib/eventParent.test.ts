import { parentParams, spokenWhen, subEventLabel, subEventParams, subEventPlace, subEventRows, subEventSpoken } from "./eventParent";

// Unter-Events (#2663): dieselben Wörter und dieselbe Rechnung wie im Web (frontend/src/lib/eventParent.test.js).

const NOW = new Date("2026-11-30T10:00:00Z");

test("Schild je Sichtbarkeit - öffentliche tragen keins", () => {
  expect(subEventLabel("members")).toBe("Nur Vereinsmitglieder");
  expect(subEventLabel("internal")).toBe("Nur intern");
  expect(subEventLabel("community")).toBe("Nur Community");
  expect(subEventLabel("public")).toBe("");
  expect(subEventLabel(null)).toBe("");
});

test("Ort ohne Doppel, online ohne Ort heißt „Online“", () => {
  expect(subEventPlace({ location: "Messehalle", city: "Wels" })).toBe("Messehalle, Wels");
  expect(subEventPlace({ location: "Messe Wels", city: "wels" })).toBe("Messe Wels");
  expect(subEventPlace({ location: " ", city: null, is_online: true })).toBe("Online");
  expect(subEventPlace({ location: "Vereinsheim", is_online: true })).toBe("Vereinsheim");
  expect(subEventPlace(null)).toBe("");
});

test("ältere oder kaputte Antwort: keine Zeilen", () => {
  expect(subEventRows(undefined)).toEqual([]);
  expect(subEventRows({ id: "x" })).toEqual([]);
  expect(subEventRows([null, { name: "ohne Kennung" }, { id: "s1", name: "LAN" }])).toEqual([{ id: "s1", name: "LAN" }]);
});

test("Antippen öffnet das Unter-Event - den Zugang nur mit Speziallink und nur, wenn die Seite ihn kennt", () => {
  expect(subEventParams({ id: "s1", slug: "lan" })).toEqual({ id: "lan" });
  expect(subEventParams({ id: "s1", slug: "lan" }, "tok")).toEqual({ id: "lan" });
  expect(subEventParams({ id: "s1", access_link: { kind: "view" } }, "tok")).toEqual({ id: "s1", access: "tok" });
  expect(subEventParams({ id: "s1", access_link: { kind: "view" } }, "")).toEqual({ id: "s1" });
});

test("Sprung zum Haupt-Event nur mit Name und Kennung", () => {
  expect(parentParams({ id: "p1", slug: "messe", name: "Messe" })).toEqual({ id: "messe" });
  expect(parentParams({ id: "p1", name: "Messe" })).toEqual({ id: "p1" });
  expect(parentParams({ id: "p1", name: "" })).toBeNull();
  expect(parentParams(null)).toBeNull();
});

test("die Zeile als ein Satz zum Vorlesen", () => {
  expect(spokenWhen("Sa 5. Dezember · 18:00")).toBe("Samstag 5. Dezember, 18:00");
  expect(spokenWhen("heute 18:00")).toBe("heute 18:00");
  expect(subEventSpoken({ id: "s1", name: "Private LAN-Party", visibility: "members", start_date: "2026-12-05T17:00:00Z", location: "Messehalle" }, { now: NOW }))
    .toBe("Private LAN-Party, Nur Vereinsmitglieder, Samstag 5. Dezember, 18:00, Messehalle");
  expect(subEventSpoken({ id: "s2", name: "Turnier", visibility: "public" }, { now: NOW })).toBe("Turnier");
});
