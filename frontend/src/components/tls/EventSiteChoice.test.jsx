import { skippedPayload } from "./EventSiteChoice";

// Was als `skipped_locations` an den Server geht (#2636): nur Standorte, die stattfinden, und nur, solange es eine Auswahl gibt.
const site = (key, extra = {}) => ({ key, label: key, ...extra });

test("zwei Standorte, einer abgewählt: geht so an den Server", () => {
  expect(skippedPayload({ locations: [site("rodeln"), site("party")] }, ["rodeln"])).toEqual(["rodeln"]);
});

test("Rodeln abgewählt, danach die Party abgesagt: keine Auswahl mehr, die Anmeldung gilt für alle", () => {
  expect(skippedPayload({ locations: [site("rodeln"), site("party", { cancelled: true })] }, ["rodeln"])).toEqual([]);
});

test("drei Standorte, einer der abgewählten inzwischen abgesagt: nur die übrigen abgewählten", () => {
  const event = { locations: [site("a"), site("b", { cancelled: true }), site("c")] };
  expect(skippedPayload(event, ["a", "b"])).toEqual(["a"]);
});

test("alle übrigen abgewählt: kein Standort bliebe - leere Liste statt Fehler vom Server", () => {
  const event = { locations: [site("a"), site("b"), site("c", { cancelled: true })] };
  expect(skippedPayload(event, ["a", "b"])).toEqual([]);
});

test("ohne Auswahl und ohne Standorte: leere Liste", () => {
  expect(skippedPayload({ locations: [site("a"), site("b")] }, undefined)).toEqual([]);
  expect(skippedPayload({}, ["a"])).toEqual([]);
});
