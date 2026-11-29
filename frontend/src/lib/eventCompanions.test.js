import { COMPANION_PRIVACY_NOTICE, companionNamesText, companionRows, companionRowsError, companionStateText, companionsChanged, companionsPayload } from "./eventCompanions";

// Begleitpersonen mit Namen (#2615). Erfundene Namen.

test("Zeilen aus der Anmeldung: mit Namen die Liste, Altbestand so viele leere Zeilen wie gezählt", () => {
  const named = companionRows({ companion_count: 1, companions: [{ id: "c1", name: "Gast Anna", email: "anna@gast-test.at" }] });
  expect(named).toEqual([{ key: "c1", id: "c1", name: "Gast Anna", email: "anna@gast-test.at" }]);
  const legacy = companionRows({ companion_count: 2 });
  expect(legacy).toHaveLength(2);
  expect(legacy.every((row) => row.id === "" && row.name === "")).toBe(true);
  expect(new Set(legacy.map((row) => row.key)).size).toBe(2);
  expect(companionRows(null)).toEqual([]);
});

test("Fehler: Höchstzahl, leerer Name, zu lang, falsche Mail - sonst leer", () => {
  expect(companionRowsError([{ name: "A" }, { name: "B" }], 1)).toBe("Maximal 1 Begleitperson pro Anmeldung.");
  expect(companionRowsError([{ name: "A" }, { name: "  " }], 3)).toBe("Begleitperson 2: Bitte einen Namen eingeben.");
  expect(companionRowsError([{ name: "x".repeat(81) }], 3)).toContain("höchstens 80 Zeichen");
  expect(companionRowsError([{ name: "A", email: "keine-mail" }], 3)).toBe("Begleitperson 1: Diese E-Mail-Adresse stimmt nicht.");
  expect(companionRowsError([{ name: "A", email: "a@gast-test.at" }, { name: "B", email: "" }], 2)).toBe("");
});

test("Liste für den Server: bekannte mit Kennung, leere Mail fällt weg, Namen getrimmt", () => {
  expect(companionsPayload([{ id: "c1", name: " Gast Anna ", email: "" }, { id: "", name: "Gast Ben", email: " ben@gast-test.at " }]))
    .toEqual([{ id: "c1", name: "Gast Anna" }, { name: "Gast Ben", email: "ben@gast-test.at" }]);
});

test("geändert: Altbestand erst mit Namen oder anderer Zahl, mit Namen bei jeder Abweichung", () => {
  const legacy = { companion_count: 1 };
  expect(companionsChanged(companionRows(legacy), legacy)).toBe(false);
  expect(companionsChanged([], legacy)).toBe(true);
  expect(companionsChanged([{ id: "", name: "Gast Anna", email: "" }], legacy)).toBe(true);
  const named = { companion_count: 1, companions: [{ id: "c1", name: "Gast Anna", email: null }] };
  expect(companionsChanged(companionRows(named), named)).toBe(false);
  expect(companionsChanged([{ id: "c1", name: "Gast Anna B.", email: "" }], named)).toBe(true);
});

test("Namen und Stand in Worten", () => {
  expect(companionNamesText([{ name: "Gast Anna" }, { name: "Gast Ben" }, null])).toBe("Gast Anna, Gast Ben");
  expect(companionStateText({ account_linked: true })).toBe("Konto verknüpft");
  expect(companionStateText({ has_link: true, invited_at: "2026-12-01T18:00:00+00:00" })).toBe("Link per Mail geschickt");
  expect(companionStateText({ has_link: true })).toBe("Link erstellt");
  expect(companionStateText({})).toBe("Noch kein Link");
});

test("der Hinweis zu Daten Dritter ist da (freigegeben von Fabian am 29.11.2026)", () => {
  expect(COMPANION_PRIVACY_NOTICE).toContain("Daten anderer Personen");
  expect(COMPANION_PRIVACY_NOTICE).toContain("nur die Turnierleitung");
});
