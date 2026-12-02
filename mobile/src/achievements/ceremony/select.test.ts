import { IMPACTS, PHONE_PARTICLE_CAP, SEQUENCE_KEYS, counterText, describePackage, entranceOf, impactAt, isLevelGain, itemEyebrow, levelTexts, materialLabel, particleBudget, particleKind, planCeremony, sortByRank, stackTexts } from "./select";

// Auswahl-Logik der App (E13, #623; neu seit Stufe 4, #2742): dieselben Fälle wie im Web (select.test.js) - welcher Ablauf
// für welches Paket, der Auftritt je Material, ab zwei Erfolgen die Sammel-Verleihung. Nur das Partikelbudget ist am Handy kleiner.

const tier = (code: string, material: string, rank: number, category: string, extra: Record<string, unknown> = {}) => ({ code, name: code, material, rank, category, points: rank * 10, ...extra });

describe("levelTexts", () => {
  it("ein Aufstieg nennt das Level und darunter den Titel, ein Prestige den Stern statt „Level 1 erreicht“", () => {
    expect(levelTexts({ level: 12, previous: 11, title: "Rudel" })).toEqual({ heading: "Level 12 erreicht", sub: "Level-Aufstieg", phaseSub: "Level 12 erreicht", phaseHeading: "Rudel" });
    expect(levelTexts({ level: 1, previous: 60, title: "Jungtier", prestige: 2, prestigeGained: true })).toEqual({ heading: "Prestige", sub: "2. Stern · Neustart bei Level 1", phaseSub: "2. Stern · Neustart bei Level 1", phaseHeading: "Prestige" });
    expect(levelTexts({ level: 14, prestige: 2, prestigeGained: false }).heading).toBe("Level 14 erreicht");
  });
});

describe("isLevelGain", () => {
  it("feiert ein höheres Level und einen neuen Stern, nicht die Rücknahme", () => {
    expect(isLevelGain({ level: 11, prestige: 0 }, { level: 12, prestige: 0 })).toBe(true);
    expect(isLevelGain({ level: 12, prestige: 0 }, { level: 12, prestige: 0 })).toBe(false);
    expect(isLevelGain({ level: 60, prestige: 0 }, { level: 1, prestige: 1 })).toBe(true);
    expect(isLevelGain({ level: 1, prestige: 1 }, { level: 60, prestige: 0 })).toBe(false);
    expect(isLevelGain({ level: 3, prestige: 2 }, { level: 40, prestige: 1 })).toBe(false);
    expect(isLevelGain({ level: 5 }, { level: 6 })).toBe(true);
  });
});

describe("planCeremony", () => {
  it("nimmt das Material von der höchsten Stufe; ab zwei Erfolgen die Sammel-Verleihung mit „Einzeln ansehen“", () => {
    const plan = planCeremony({ tiers: [tier("a", "bronze", 3, "match"), tier("b", "gold", 5, "fastlap"), tier("c", "wood", 1, "team")] })!;
    expect(plan.material).toBe("gold");
    expect(plan.entrance).toBe("impact");
    expect(plan.sequence).toBe("stack");
    expect(plan.tiers.map((t) => t.code)).toEqual(["b", "a", "c"]);
    expect(plan.points).toBe(90);
    expect(plan.items.map((item) => [item.code, item.material, item.sequence])).toEqual([["b", "gold", "single"], ["a", "bronze", "single"], ["c", "wood", "single"]]);
    expect(plan.duration).toBe(3000 + 2500 * 3);
    expect(plan.sound).toEqual({ material: "gold", special: null });
  });

  it("kennt acht Abläufe und den Auftritt je Material: Einschlag, Banner, Rauch", () => {
    expect(["wood", "gold", "diamond", "legendary", "hidden"].map(entranceOf)).toEqual(["impact", "impact", "impact", "banners", "reveal"]);
    // Aufgesetzt wird bei 60 % des Falls; Legendär nach den Bannern, Geheim aus dem Rauch.
    expect(impactAt("wood")).toBe(Math.round(IMPACTS.wood.drop * 0.6));
    expect(impactAt("legendary")).toBe(900);
    expect(impactAt("hidden")).toBe(1150);
    expect(SEQUENCE_KEYS).toEqual(["single", "stack", "first", "group", "category", "diamond", "legendary", "levelup"]);
  });

  it("wählt die Sonderabläufe in der richtigen Rangfolge", () => {
    expect(planCeremony({ tiers: [tier("a", "silver", 4, "match")] })!.sequence).toBe("single");
    expect(planCeremony({ tiers: [tier("a", "diamond", 7, "match")] })!.sequence).toBe("diamond");
    expect(planCeremony({ tiers: [tier("a", "legendary", 8, "special")] })!.sequence).toBe("legendary");
    expect(planCeremony({ tiers: [tier("a", "legendary", 8, "special")], context: { groupCompleted: "x" } })!.sequence).toBe("group");
    expect(planCeremony({ tiers: [tier("a", "diamond", 7, "match")], context: { groupCompleted: "x", categoryCompleted: "match" } })!.sequence).toBe("category");
    expect(planCeremony({ tiers: [tier("a", "wood", 1, "match")], context: { firstEver: true, categoryCompleted: "match" } })!.sequence).toBe("first");
    expect(planCeremony({ tiers: [], levelUp: { level: 10, title: "Rudel" } })!.sequence).toBe("levelup");
    const withLevel = planCeremony({ tiers: [tier("a", "gold", 5, "team")], levelUp: { level: 10 } })!;
    expect(withLevel.sequence).toBe("single");
    expect(withLevel.levelUp).toEqual({ level: 10 });
  });

  it("feiert Negatives nie und leere Pakete auch nicht", () => {
    expect(planCeremony({ tiers: [tier("n", "hidden", 9, "negative", { is_negative: true })] })).toBeNull();
    expect(planCeremony({ tiers: [] })).toBeNull();
    expect(planCeremony(null)).toBeNull();
    const mixed = planCeremony({ tiers: [tier("n", "hidden", 9, "negative", { is_negative: true }), tier("a", "iron", 2, "profile")] })!;
    expect(mixed.tiers.map((t) => t.code)).toEqual(["a"]);
  });

  it("leitet Material und Rang aus alten Leveln ab und erkennt Geheimes", () => {
    const plan = planCeremony({ tiers: [{ code: "old", name: "Alt", level: 3, category: "content", points: 60 }] })!;
    expect(plan.material).toBe("gold");
    expect(plan.hidden).toBe(false);
    const secret = planCeremony({ tiers: [tier("s", "hidden", 9, "hidden", { hidden: true, award_id: "aw-9" })] })!;
    expect(secret.hidden).toBe(true);
    expect(secret.entrance).toBe("reveal");
    // Geheime Erfolge haben keine Teilen-Karte.
    expect(secret.shareId).toBeNull();
    expect(sortByRank([{ code: "x", level: 2 }, { code: "y", level: 4 }]).map((t) => t.code)).toEqual(["y", "x"]);
  });

  it("hält das Partikelbudget und kennt eine Partikelart je Material", () => {
    // Am Handy höchstens 60 Partikel - im selben Verhältnis wie im Web (160 am PC).
    expect(particleBudget("single", "wood")).toBe(15);
    expect(particleBudget("legendary", "legendary")).toBe(PHONE_PARTICLE_CAP);
    expect(particleBudget("diamond", "diamond")).toBe(PHONE_PARTICLE_CAP);
    expect(particleBudget("category", "gold")).toBe(53);
    for (const m of ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond", "legendary", "hidden"]) expect(typeof particleKind(m)).toBe("string");
  });
});

describe("Sammel-Verleihung und Texte (#2742)", () => {
  it("ab zwei Erfolgen immer erst die Sammel-Verleihung - erster Erfolg und Gruppe stehen in der Zeile darüber", () => {
    const first = planCeremony({ tiers: [tier("a", "wood", 1, "match"), tier("b", "iron", 2, "match")], context: { firstEver: true } })!;
    expect(first.sequence).toBe("stack");
    expect(first.firstEver).toBe(true);
    expect(stackTexts(first)).toEqual({ eyebrow: "Deine ersten Erfolge", heading: "2 neue Erfolge" });
    expect(stackTexts(planCeremony({ tiers: [tier("a", "wood", 1, "match"), tier("b", "iron", 2, "match")], context: { catchUp: true } })!).eyebrow).toBe("Während du weg warst");
    // Legendär und Diamant behalten in „Einzeln ansehen“ ihren eigenen Auftritt; Geheimes hat keine Teilen-Karte.
    const mixed = planCeremony({ tiers: [tier("l", "legendary", 8, "special", { award_id: "x1" }), tier("d", "diamond", 7, "match"), tier("h", "hidden", 9, "hidden", { award_id: "x2" })] })!;
    expect(mixed.items.find((item) => item.code === "l")).toMatchObject({ sequence: "legendary", entrance: "banners", shareId: "x1", duration: 7000 });
    expect(mixed.items.find((item) => item.code === "d")).toMatchObject({ sequence: "diamond", entrance: "impact" });
    expect(mixed.items.find((item) => item.code === "h")).toMatchObject({ entrance: "reveal", shareId: null });
  });

  it("die Stufe nur als Material, die Zeile darüber, der Zähler", () => {
    expect(materialLabel({ material: "gold", rank: 5 })).toBe("Gold");
    expect(materialLabel({ level: 4 })).toBe("Platin");
    const plan = planCeremony({ tiers: [tier("a", "gold", 5, "match")] })!;
    expect(itemEyebrow(plan.top, "single", plan)).toBe("Neue Stufe · Gold");
    expect(itemEyebrow({ material: "hidden" }, "single", plan)).toBe("Geheimnis gelüftet");
    expect(itemEyebrow({ material: "legendary" }, "legendary", plan)).toBe("Legendär");
    expect(counterText(1, 5)).toBe("2 von 5");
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
