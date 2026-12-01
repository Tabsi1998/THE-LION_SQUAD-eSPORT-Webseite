import { IMPACTS, SEQUENCES, SEQUENCE_KEYS, STACK_MIN, counterText, describePackage, entranceOf, groupTier, impactAt, itemEyebrow, levelTexts, materialLabel, particleBudget, particleKind, planCeremony, planItem, recountTexts, sortByRank, stackTexts } from "./select";

// Auswahl-Logik (E8): welcher Ablauf für welches Paket, welche Bewegung für welche Kategorie.

const tier = (code, material, rank, category, extra = {}) => ({ code, name: code, material, rank, category, points: rank * 10, ...extra });

describe("levelTexts", () => {
  it("ein Aufstieg nennt das Level und darunter den Titel, ein Prestige den Stern statt „Level 1 erreicht“", () => {
    expect(levelTexts({ level: 12, previous: 11, title: "Rudel" })).toEqual({ heading: "Level 12 erreicht", sub: "Level-Aufstieg", phaseSub: "Level 12 erreicht", phaseHeading: "Rudel" });
    expect(levelTexts({ level: 1, previous: 60, title: "Jungtier", prestige: 2, prestigeGained: true })).toEqual({ heading: "Prestige", sub: "2. Stern · Neustart bei Level 1", phaseSub: "2. Stern · Neustart bei Level 1", phaseHeading: "Prestige" });
    expect(levelTexts({ level: 14, prestige: 2, prestigeGained: false }).heading).toBe("Level 14 erreicht");
  });
});

describe("planCeremony", () => {
  it("nimmt Material und Bewegung von der höchsten Stufe", () => {
    const plan = planCeremony({ tiers: [tier("a", "bronze", 3, "match"), tier("b", "gold", 5, "fastlap"), tier("c", "wood", 1, "team")] });
    expect(plan.material).toBe("gold");
    expect(plan.entrance).toBe("impact");
    expect(plan.sequence).toBe("stack");
    expect(plan.tiers.map((t) => t.code)).toEqual(["b", "a", "c"]);
    expect(plan.items.map((item) => [item.code, item.material, item.sequence])).toEqual([["b", "gold", "single"], ["a", "bronze", "single"], ["c", "wood", "single"]]);
    expect(plan.points).toBe(90);
    expect(plan.duration).toBe(3000 + 2500 * 3);
    expect(plan.sound).toEqual({ material: "gold", special: null });
  });

  it("kennt neun Abläufe (die Sammel-Zeremonie der Neuberechnung kam mit #2340)", () => {
    expect(SEQUENCE_KEYS).toEqual(["single", "stack", "first", "group", "category", "diamond", "legendary", "levelup", "recount"]);
  });

  it("wählt die Sonderabläufe in der richtigen Rangfolge", () => {
    expect(planCeremony({ tiers: [tier("a", "silver", 4, "match")] }).sequence).toBe("single");
    expect(planCeremony({ tiers: [tier("a", "diamond", 7, "match")] }).sequence).toBe("diamond");
    expect(planCeremony({ tiers: [tier("a", "legendary", 8, "special")] }).sequence).toBe("legendary");
    expect(planCeremony({ tiers: [tier("a", "legendary", 8, "special")], context: { groupCompleted: "x" } }).sequence).toBe("group");
    // Gemischtes Paket: abgeschlossen hat die Gruppe „x“, nicht die höchste Stufe - die Gruppe trägt Sockel und Titel.
    const mixed = planCeremony({ tiers: [tier("s", "hidden", 9, "hidden"), tier("g", "gold", 5, "match", { group_code: "x" })], context: { groupCompleted: "x" } });
    expect(mixed.groupCompleted).toBe("x");
    expect(groupTier(mixed).code).toBe("g");
    expect(groupTier(planCeremony({ tiers: [tier("a", "gold", 5, "match")] })).code).toBe("a");
    expect(planCeremony({ tiers: [tier("a", "diamond", 7, "match")], context: { groupCompleted: "x", categoryCompleted: "match" } }).sequence).toBe("category");
    expect(planCeremony({ tiers: [tier("a", "wood", 1, "match")], context: { firstEver: true, categoryCompleted: "match" } }).sequence).toBe("first");
    expect(planCeremony({ tiers: [], levelUp: { level: 10, title: "Rudel" } }).sequence).toBe("levelup");
    const withLevel = planCeremony({ tiers: [tier("a", "gold", 5, "team")], levelUp: { level: 10 } });
    expect(withLevel.sequence).toBe("single");
    expect(withLevel.levelUp).toEqual({ level: 10 });
  });

  it("feiert Negatives nie und leere Pakete auch nicht", () => {
    expect(planCeremony({ tiers: [tier("n", "hidden", 9, "negative", { is_negative: true })] })).toBeNull();
    expect(planCeremony({ tiers: [] })).toBeNull();
    expect(planCeremony(null)).toBeNull();
    const mixed = planCeremony({ tiers: [tier("n", "hidden", 9, "negative", { is_negative: true }), tier("a", "iron", 2, "profile")] });
    expect(mixed.tiers.map((t) => t.code)).toEqual(["a"]);
    expect(mixed.sequence).toBe("single");
    expect(mixed.entrance).toBe("impact");
  });

  it("leitet Material und Rang aus alten Leveln ab und erkennt Geheimes", () => {
    const plan = planCeremony({ tiers: [{ code: "old", name: "Alt", level: 3, category: "content", points: 60 }] });
    expect(plan.material).toBe("gold");
    expect(plan.entrance).toBe("impact");
    expect(plan.hidden).toBe(false);
    const secret = planCeremony({ tiers: [tier("s", "hidden", 9, "hidden", { hidden: true, award_id: "aw-9" })] });
    expect(secret.hidden).toBe(true);
    expect(secret.entrance).toBe("reveal");
    // Geheimes hat keine Teilen-Karte - sie verriete Namen und Hinweis an alle, die es nicht gefunden haben.
    expect(secret.shareId).toBeNull();
    expect(planCeremony({ tiers: [tier("g", "gold", 5, "match", { award_id: "aw-1" })] }).shareId).toBe("aw-1");
    expect(sortByRank([{ code: "x", level: 2 }, { code: "y", level: 4 }]).map((t) => t.code)).toEqual(["y", "x"]);
  });

  it("hält das Partikelbudget und kennt eine Partikelart je Material", () => {
    expect(particleBudget("single", "wood")).toBe(40);
    expect(particleBudget("legendary", "legendary")).toBe(160);
    expect(particleBudget("diamond", "diamond")).toBe(160);
    expect(particleBudget("category", "gold")).toBe(140);
    for (const m of ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond", "legendary", "hidden"]) expect(typeof particleKind(m)).toBe("string");
  });
});

describe("describePackage", () => {
  const groups = [
    { code: "g1", category: "match", tiers: [{ code: "g1_1", earned: true }, { code: "g1_2", earned: true }, { code: "g1_3", earned: true }] },
    { code: "g2", category: "match", tiers: [{ code: "g2_1", earned: true }, { code: "g2_2", earned: false, current: 1, target: 5 }] },
    { code: "neg", category: "negative", is_negative: true, tiers: [{ code: "neg_1", earned: true }] },
  ];
  it("erkennt den ersten Erfolg, eine abgeschlossene Gruppe und eine abgeschlossene Kategorie", () => {
    expect(describePackage(groups, [{ code: "g1_3" }])).toEqual({ firstEver: false, groupCompleted: "g1", categoryCompleted: null });
    const first = [{ code: "only", category: "team", tiers: [{ code: "only_1", earned: true }, { code: "only_2", earned: false }] }];
    expect(describePackage(first, [{ code: "only_1" }]).firstEver).toBe(true);
    const done = [
      { code: "a", category: "season", tiers: [{ code: "a1", earned: true }, { code: "a2", earned: true }, { code: "a3", earned: true }] },
      { code: "b", category: "season", tiers: [{ code: "b1", earned: true }, { code: "b2", earned: true }, { code: "b3", earned: true }] },
      { code: "c", category: "season", tiers: [{ code: "c1", earned: true }, { code: "c2", earned: true }, { code: "c3", earned: true, manual_only: true }] },
    ];
    expect(describePackage(done, [{ code: "b3" }]).categoryCompleted).toBe("season");
    expect(describePackage(done, [{ code: "b3" }]).groupCompleted).toBe("b");
  });
});

describe("planCeremony: Neuberechnung (#2340)", () => {
  it("macht aus den nachgerechneten Stufen eine Sammel-Zeremonie - vor jedem anderen Sonderablauf", () => {
    const tiers = [tier("a", "bronze", 3, "match"), tier("b", "gold", 5, "team"), tier("c", "diamond", 7, "season")];
    const plan = planCeremony({ tiers, context: { recount: true, firstEver: true, groupCompleted: "x" } });
    expect(plan.sequence).toBe("recount");
    expect(plan.tiers.map((t) => t.code)).toEqual(["c", "b", "a"]);
    expect(plan.duration).toBe(6500 + 150 * 3);
    expect(plan.sound).toEqual({ material: "diamond", special: null });
    expect(plan.particles).toBe(particleBudget("recount", "diamond"));
    // Gezeigt werden höchstens zwölf Abzeichen - länger dauert es auch mit vierzig nicht.
    expect(planCeremony({ tiers: Array.from({ length: 40 }, (_, i) => tier(`t${i}`, "wood", 1, "match")), context: { recount: true } }).duration).toBe(6500 + 150 * 12);
  });

  it("spricht im Singular und Plural", () => {
    expect(recountTexts(1)).toEqual({ heading: "Du hast einen Erfolg nachträglich bekommen", sub: "Erfolge neu berechnet" });
    expect(recountTexts(7).heading).toBe("Du hast 7 Erfolge nachträglich bekommen");
  });
});

describe("Verleihung neu (#2740)", () => {
  it("ab zwei Erfolgen immer die Sammel-Verleihung - auch mit Legendär, Diamant, erstem Erfolg, Gruppe oder Kategorie", () => {
    expect(STACK_MIN).toBe(2);
    const two = [tier("l", "legendary", 8, "special"), tier("w", "wood", 1, "match", { group_code: "g" })];
    expect(planCeremony({ tiers: [two[0]] }).sequence).toBe("legendary");
    expect(planCeremony({ tiers: two }).sequence).toBe("stack");
    expect(planCeremony({ tiers: [tier("d", "diamond", 7, "match"), tier("s", "silver", 4, "match")] }).sequence).toBe("stack");
    for (const context of [{ firstEver: true }, { groupCompleted: "g" }, { categoryCompleted: "match" }]) {
      expect(planCeremony({ tiers: two, context }).sequence).toBe("stack");
    }
    // Die Neuberechnung bleibt ihre eigene Sammel-Zeremonie.
    expect(planCeremony({ tiers: two, context: { recount: true } }).sequence).toBe("recount");
    // „Einzeln ansehen“: jeder Erfolg mit seinem eigenen Auftritt.
    const items = planCeremony({ tiers: [...two, tier("h", "hidden", 9, "hidden", { hidden: true, award_id: "aw-h" }), tier("d", "diamond", 7, "match", { award_id: "aw-d" })] }).items;
    expect(items.map((item) => [item.code, item.sequence, item.entrance])).toEqual([
      ["h", "single", "reveal"], ["l", "legendary", "banners"], ["d", "diamond", "impact"], ["w", "single", "impact"],
    ]);
    expect(items[0].shareId).toBeNull();
    expect(items[2].shareId).toBe("aw-d");
    expect(items[1].sound).toEqual({ material: "legendary", special: "legendary" });
    expect(planCeremony({ tiers: [two[0]] }).items).toEqual([]);
  });

  it("jede Stufe schlägt größer ein als die davor", () => {
    const order = ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond"];
    expect(Object.keys(IMPACTS)).toEqual(order);
    for (let i = 1; i < order.length; i += 1) {
      const [lower, upper] = [IMPACTS[order[i - 1]], IMPACTS[order[i]]];
      expect(upper.step).toBe(lower.step + 1);
      expect(upper.fall).toBeGreaterThan(lower.fall);
      expect(upper.squash).toBeGreaterThan(lower.squash);
      expect(upper.calm).toBeGreaterThan(lower.calm);
      // Spürbar mehr je Stufe (Review #2740): jede rüttelt stärker als die davor.
      expect(upper.shake).toBeGreaterThan(lower.shake);
      for (const key of ["rings", "shake", "flash", "drop"]) expect(upper[key]).toBeGreaterThanOrEqual(lower[key]);
    }
    expect(IMPACTS.diamond.rings).toBeGreaterThan(IMPACTS.wood.rings);
    expect(IMPACTS.diamond.shake).toBeGreaterThan(IMPACTS.wood.shake);
    expect(impactAt("wood")).toBe(Math.round(IMPACTS.wood.drop * 0.6));
    expect(impactAt("legendary")).toBeLessThan(impactAt("hidden"));
    expect([entranceOf("gold"), entranceOf("legendary"), entranceOf("hidden")]).toEqual(["impact", "banners", "reveal"]);
  });

  it("Legendär ist kürzer als die 10 s davor", () => {
    expect(SEQUENCES.legendary.duration).toBeLessThan(10000);
    expect(planCeremony({ tiers: [tier("l", "legendary", 8, "special")] }).duration).toBe(SEQUENCES.legendary.duration);
    expect(planItem(tier("l", "legendary", 8, "special")).duration).toBe(SEQUENCES.legendary.duration);
  });

  it("Texte: Zähler, Zeile über dem Namen, Sammel-Überschrift", () => {
    expect(counterText(1, 5)).toBe("2 von 5");
    expect(materialLabel(tier("g", "gold", 5, "match"))).toBe("Gold V");
    expect(materialLabel(tier("l", "legendary", 8, "special"))).toBe("Legendär");
    expect(itemEyebrow(tier("g", "gold", 5, "match"), "single")).toBe("Neue Stufe · Gold V");
    expect(itemEyebrow(tier("l", "legendary", 8, "special"), "legendary")).toBe("Legendär");
    expect(itemEyebrow(tier("h", "hidden", 9, "hidden"), "single")).toBe("Geheimnis gelüftet");
    expect(itemEyebrow(tier("f", "wood", 1, "match"), "first")).toBe("Dein erster Erfolg");
    const tiers = [tier("a", "gold", 5, "match"), tier("b", "wood", 1, "match")];
    expect(stackTexts(planCeremony({ tiers }))).toEqual({ eyebrow: "Neue Erfolge", heading: "2 neue Erfolge" });
    expect(stackTexts(planCeremony({ tiers, context: { firstEver: true } })).eyebrow).toBe("Deine ersten Erfolge");
    expect(stackTexts(planCeremony({ tiers, context: { catchUp: true } })).eyebrow).toBe("Während du weg warst");
    expect(stackTexts(planCeremony({ tiers: [{ ...tiers[0], group_code: "g", group_name: "Spielmacher" }, tiers[1]], context: { groupCompleted: "g" } })).eyebrow).toBe("Spielmacher vollständig");
  });
});

describe("planCeremony: Turnier-Platz (#1180)", () => {
  it("macht aus einem Platz einen eigenen, stillen Ablauf ohne Partikel", () => {
    const placement = { key: "t1:r1", rank: 2, metal: "silver", title: "Zweiter Platz", name: "Jo", tournamentTitle: "Cup" };
    const plan = planCeremony({ id: "p", placement });
    expect(plan).toMatchObject({ id: "p", sequence: "placement", placement, particles: 0 });
    expect(planCeremony({ placement: null, tiers: [] })).toBeNull();
  });
});
