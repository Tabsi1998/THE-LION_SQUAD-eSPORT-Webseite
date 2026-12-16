import {
  clickSourcesText, durationText, reachSummary,
  amountError, amountProblems, dirtyTabs, draftToForm, euroInput, euroText, filterEventChoices, formToDraft, inPeriod, includesText, parseEuro,
  reportFilename, toggleKey, upgradeTier,
} from "./sponsorReport";

test("Event-Auswahl: Name und Zeitraum filtern, das gewählte Event bleibt", () => {
  const rows = [{ id: "a", name: "Frühjahrs-LAN", day: "2026-03-14" }, { id: "b", name: "Sommerfest", day: "2026-07-01" }, { id: "c", name: "Herbst-LAN", day: "2025-10-01" }];
  const ids = (options) => filterEventChoices(rows, options).map((row) => row.id);
  expect(ids({})).toEqual(["a", "b", "c"]);
  expect(ids({ query: " lan " })).toEqual(["a", "c"]);
  expect(ids({ onlyPeriod: true, start: "2026-01-01", end: "2026-12-31" })).toEqual(["a", "b"]);
  expect(ids({ onlyPeriod: true, start: "2026-01-01", end: "2026-12-31", query: "FRÜH" })).toEqual(["a"]);
  expect(ids({ onlyPeriod: true, start: "2026-01-01", end: "2026-12-31", query: "früh", keepId: "c" })).toEqual(["a", "c"]);
});

// Sponsoring-Bericht (#2723): Beträge wie im PDF, Formular ↔ Entwurf, Auswahl, Upgrade-Stufe wie auf dem Server.

const DRAFT = {
  period_start: "2026-01-01", period_end: "2026-12-31", excluded: ["event:e1"], auto_numbers: ["members"], numbers: [{ value: "2.400", label: "Besuche" }],
  current_amount: null, offer_tier: "gold", offer_amount: 1000.5, offer_start: "2027-01-01", offer_end: "2027-12-31", upgrade: true, upgrade_amount: null,
  personal_text: "Danke!", info_only: false,
};

test("Beträge: deutsche Schreibweisen hinein, wie im PDF heraus", () => {
  expect(["1.000", "1000", "1.000,50", "350,5", "1.500 €", " 99 ", "12.345.678,9"].map(parseEuro)).toEqual([1000, 1000, 1000.5, 350.5, 1500, 99, 12345678.9]);
  expect(["", "0", "-5", "abc", "1,2,3", null].map(parseEuro)).toEqual([null, null, null, null, null, null]);
  // Nie geraten (Review #2723): „1,000“ ist weder 1 noch 1.000, „350.50“ nicht 35.050 - das Feld meldet sich.
  expect(["1,000", "350.50", "1.00", "10.0000"].map(parseEuro)).toEqual([null, null, null, null]);
  expect(amountError("1,000")).toBe("Kein Betrag: bitte so schreiben wie 1.000 oder 1.000,50.");
  expect([amountError(""), amountError("1.000,50"), amountError(1000)]).toEqual(["", "", ""]);
  expect(amountProblems({ current_amount: "abc", offer_amount: "1.100", upgrade_amount: "" })).toEqual(["current_amount"]);
  expect(parseEuro(12.5)).toBe(12.5);
  expect([euroText(1000), euroText(1500.5), euroText(350), euroText(null), euroText(1234567)]).toEqual(["1.000 €", "1.500,50 €", "350 €", "", "1.234.567 €"]);
  expect([euroInput(1000), euroInput(350.5), euroInput(null)]).toEqual(["1000", "350,50", ""]);
});

test("Formular und Entwurf: hin und zurück gleich, leere Tage als null, halbe Zahlen fallen weg", () => {
  const form = draftToForm(DRAFT);
  expect(form.offer_amount).toBe("1000,50");
  expect(formToDraft(form)).toEqual(DRAFT);
  const changed = formToDraft({ ...form, period_start: "", numbers: [...form.numbers, { value: "5", label: "" }], current_amount: "1.200" });
  expect(changed.period_start).toBeNull();
  expect(changed.numbers).toEqual([{ value: "2.400", label: "Besuche" }]);
  expect(changed.current_amount).toBe(1200);
});

test("Nur Auskunft (#3122): nur ein echtes true schaltet um, hin und zurück gleich", () => {
  expect(draftToForm({ ...DRAFT, info_only: true }).info_only).toBe(true);
  expect(formToDraft(draftToForm({ ...DRAFT, info_only: true })).info_only).toBe(true);
  expect(draftToForm({ ...DRAFT, info_only: undefined }).info_only).toBe(false);
  expect(formToDraft({ ...draftToForm(DRAFT), info_only: "ja" }).info_only).toBe(false);
});

test("Punkt am Reiter: nur dort, wo sich etwas geändert hat", () => {
  const form = draftToForm(DRAFT);
  expect(dirtyTabs(form, DRAFT)).toEqual({ eckdaten: false, leistungen: false, zahlen: false, angebot: false });
  expect(dirtyTabs({ ...form, excluded: [], personal_text: "Hallo" }, DRAFT)).toEqual({ eckdaten: false, leistungen: true, zahlen: false, angebot: true });
  // Nur Auskunft (#3122) gehört zu den Eckdaten, die Haken der Vereins-Reichweite zu den Zahlen.
  expect(dirtyTabs({ ...form, info_only: true }, DRAFT)).toEqual({ eckdaten: true, leistungen: false, zahlen: false, angebot: false });
  expect(dirtyTabs({ ...form, excluded: ["event:e1", "club:search"] }, DRAFT)).toEqual({ eckdaten: false, leistungen: false, zahlen: true, angebot: false });
  // „1.000,50“ ist derselbe Betrag wie 1000.5 - kein Punkt.
  expect(dirtyTabs({ ...form, offer_amount: "1.000,50" }, DRAFT).angebot).toBe(false);
});

test("Auswahl, Zeitraum, nächsthöhere Stufe, „beinhaltet“, Dateiname", () => {
  expect(toggleKey(["a"], "a", true)).toEqual([]);
  expect(toggleKey([], "a", false)).toEqual(["a"]);
  expect(toggleKey(["a"], "a", false)).toEqual(["a"]);
  expect([inPeriod("2026-05-12", "2026-01-01", "2026-12-31"), inPeriod("2025-12-31", "2026-01-01", "2026-12-31"), inPeriod("2026-05-12", "", "2026-12-31")]).toEqual([true, false, false]);
  const tiers = [{ key: "silver", benefits: { count: 2 } }, { key: "gold", benefits: { count: 0 }, amount: null }, { key: "platinum", benefits: { count: 0 }, amount: 1500 }];
  expect(upgradeTier("bronze", tiers)).toBe("silver");
  expect(upgradeTier("silver", tiers)).toBe("platinum");
  expect(upgradeTier("platinum", tiers)).toBeNull();
  expect(upgradeTier("unbekannt", tiers)).toBeNull();
  expect([includesText(["Bronze"]), includesText(["Bronze", "Silber", "Gold"]), includesText([])]).toEqual([
    "beinhaltet alle Leistungen aus Bronze", "beinhaltet alle Leistungen aus Bronze, Silber & Gold", "",
  ]);
  expect(reportFilename({ "x-report-filename": "Sponsoring-A-2027.pdf" })).toBe("Sponsoring-A-2027.pdf");
  expect(reportFilename({ "content-disposition": 'attachment; filename="Sponsoring-B-2027.pdf"' })).toBe("Sponsoring-B-2027.pdf");
  expect(reportFilename({}, "x.pdf")).toBe("x.pdf");
});

test("Reichweite (#1955): Bildzeit wie im PDF, Klicks nach Stelle mit den meisten zuerst", () => {
  expect([0, 20, 60, 779, 3600, 8100].map(durationText)).toEqual(["0 Min.", "unter 1 Min.", "1 Min.", "12 Min.", "1 Std.", "2 Std. 15 Min."]);
  expect(clickSourcesText({ footer: 12, home: 30, irgendwo: 2, event: 0 })).toBe("Startseite 30 · Fußzeile 12 · Sonstige 2");
  expect(clickSourcesText({})).toBe("");
});

test("Sponsor-Karte (#1955): Klicks und Bildzeit der letzten 30 Tage, ohne Nullen", () => {
  expect(reachSummary({ clicks: 12, views: 80, seconds: 5400 })).toBe("12 Klicks · 80-mal im Bild · 1 Std. 30 Min. Bildzeit am TV");
  expect(reachSummary({ clicks: 1, seconds: 30 })).toBe("1 Klick");
  expect(reachSummary({ clicks: 0, views: 0, seconds: 0 })).toBe("noch keine Klicks, keine Sichtbarkeit und keine Bildzeit");
});
