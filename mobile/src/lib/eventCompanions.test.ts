import { readFileSync } from "fs";
import path from "path";
import {
  COMPANION_PRIVACY_NOTICE, companionNamesText, companionRows, companionRowsError, companionsChanged, companionsPayload, companionStateText,
} from "./eventCompanions";

// Begleitpersonen mit Namen (#2615): dieselben Regeln und Wörter wie im Web (frontend/src/lib/eventCompanions.js).

test("der freigegebene Hinweis zu Daten Dritter steht wörtlich wie im Web", () => {
  const web = readFileSync(path.resolve(__dirname, "../../../frontend/src/lib/eventCompanions.js"), "utf8");
  const block = web.slice(web.indexOf("export const COMPANION_PRIVACY_NOTICE"), web.indexOf(";", web.indexOf("export const COMPANION_PRIVACY_NOTICE")));
  const text = [...block.matchAll(/"([^"]*)"/g)].map((match) => match[1]).join("");
  expect(text.length).toBeGreaterThan(100);
  expect(COMPANION_PRIVACY_NOTICE).toBe(text);
});

test("Zeilen aus der eigenen Anmeldung: mit Namen die Liste, ältere Anmeldung leere Zeilen je Begleitperson", () => {
  expect(companionRows({ companions: [{ id: "c1", name: "Gast Anna", email: "anna@lionsquad-test.at" }] })).toEqual([
    { key: "c1", id: "c1", name: "Gast Anna", email: "anna@lionsquad-test.at" },
  ]);
  const legacy = companionRows({ companion_count: 2 });
  expect(legacy).toHaveLength(2);
  expect(legacy.every((row) => row.id === "" && row.name === "")).toBe(true);
  expect(companionRows(null)).toEqual([]);
});

test("Prüfen: Höchstzahl, Name Pflicht, Länge, Mail-Form", () => {
  const row = (name: string, email = "") => ({ key: name || "x", id: "", name, email });
  expect(companionRowsError([row("A"), row("B")], 1)).toBe("Maximal 1 Begleitperson pro Anmeldung.");
  expect(companionRowsError([row("A"), row("B"), row("C")], 2)).toBe("Maximal 2 Begleitpersonen pro Anmeldung.");
  expect(companionRowsError([row("Gast Anna"), row("  ")], 2)).toBe("Begleitperson 2: Bitte einen Namen eingeben.");
  expect(companionRowsError([row("x".repeat(81))], 2)).toBe("Begleitperson 1: höchstens 80 Zeichen beim Namen.");
  expect(companionRowsError([row("Gast Anna", "kein-at")], 2)).toBe("Begleitperson 1: Diese E-Mail-Adresse stimmt nicht.");
  expect(companionRowsError([row("Gast Anna", "anna@lionsquad-test.at")], 2)).toBe("");
});

test("was der Server bekommt: bekannte mit Kennung, leere Mail fällt weg, Namen getrimmt", () => {
  expect(companionsPayload([
    { key: "c1", id: "c1", name: " Gast Anna ", email: "" },
    { key: "n", id: "", name: "Gast Ben", email: " ben@lionsquad-test.at " },
  ])).toEqual([{ id: "c1", name: "Gast Anna" }, { name: "Gast Ben", email: "ben@lionsquad-test.at" }]);
});

test("geändert? Mit Liste der Vergleich; ältere Anmeldung erst mit Namen oder anderer Zahl", () => {
  const own = { companions: [{ id: "c1", name: "Gast Anna" }] };
  expect(companionsChanged(companionRows(own), own)).toBe(false);
  expect(companionsChanged([{ key: "c1", id: "c1", name: "Gast Annika", email: "" }], own)).toBe(true);
  const legacy = { companion_count: 1 };
  expect(companionsChanged(companionRows(legacy), legacy)).toBe(false);
  expect(companionsChanged([{ key: "n", id: "", name: "Gast Ben", email: "" }], legacy)).toBe(true);
  expect(companionsChanged([], legacy)).toBe(true);
});

test("Namen für die Verwaltung und der Stand einer Begleitung", () => {
  expect(companionNamesText([{ name: "Gast Anna" }, { name: "" }, { name: "Gast Ben" }])).toBe("Gast Anna, Gast Ben");
  expect(companionStateText({ id: "c", name: "A", account_linked: true, has_link: true })).toBe("Konto verknüpft");
  expect(companionStateText({ id: "c", name: "A", has_link: true, invited_at: "2026-11-30T10:00:00Z" })).toBe("Link per Mail geschickt");
  expect(companionStateText({ id: "c", name: "A", has_link: true })).toBe("Link erstellt");
  expect(companionStateText({ id: "c", name: "A" })).toBe("Noch kein Link");
});
