import {
  differsFromDefault, dpiAt, draftToPreset, draftToRules, newPresetDraft, newPresetKey, presetToDraft, rulesToDraft, sampleBox, setsUsing,
} from "./shopPresets";

const CHEST = { key: "chest_right", label: "Brust rechts (vom Träger aus)", hint: "Hier sitzt der Löwe.", kind: "motif", families: ["front"],
  center_x: 0.27, anchor: "top", top_cm: 5, width_cm: 8.9 };
const BELOW = { key: "text_below", label: "Unter dem Motiv", hint: "", kind: "text", families: ["front", "back"], center_x: 0.5, anchor: "top",
  top_cm: 0, follow: "below", gap_cm: 1 };

test("Entwurf und zurück: Mitte in Prozent, Maße mit Komma - unverändert gleich wie vom Server", () => {
  const draft = presetToDraft(CHEST);
  expect([draft.center, draft.top, draft.width]).toEqual(["27", "5", "8,9"]);
  expect(draftToPreset(draft)).toEqual({ ok: true, errors: {}, preset: CHEST });
  expect(draftToPreset(presetToDraft(BELOW)).preset).toEqual(BELOW);
});

test("Grenzen wie der Server - der Fehler steht am Feld", () => {
  const bad = draftToPreset({ ...presetToDraft(CHEST), key: "Brust Links", label: " ", families: [], center: "120", width: "0,2", top: "abc" });
  expect(bad.ok).toBe(false);
  expect(Object.keys(bad.errors).sort()).toEqual(["center", "families", "key", "label", "top", "width"]);
  expect(bad.errors.center).toBe("Waagrechte Mitte (%): eine Zahl von 0 bis 100.");
  // Ein Abstand braucht nur, wer unter einem Motiv bzw. der Ebene davor steht.
  const free = draftToPreset({ ...presetToDraft(BELOW), follow: "", gap: "x" });
  expect(free.ok).toBe(true);
  expect(free.preset).not.toHaveProperty("gap_cm");
  expect(draftToPreset({ ...presetToDraft(BELOW), gap: "60" }).errors.gap).toBe("Abstand (cm): eine Zahl von 0 bis 50.");
});

test("neue Vorgaben bekommen eine freie Kennung", () => {
  const drafts = [presetToDraft(CHEST), { key: "eigene_motiv_1" }];
  expect(newPresetKey(drafts, "motif")).toBe("eigene_motiv_2");
  expect(newPresetKey(drafts, "text")).toBe("eigene_text_1");
  const added = newPresetDraft(drafts, "text");
  expect([added.kind, added.anchor, added.width]).toEqual(["text", "middle", ""]);
});

test("Vorlagen, die eine Vorgabe benutzen, und Abweichung von der Werksvorgabe", () => {
  const sets = [{ key: "jersey_chest", label: "Trikot Brust", layers: [{ preset: "chest_right" }, { preset: "text_opposite" }] }];
  expect(setsUsing(sets, "chest_right").map((set) => set.label)).toEqual(["Trikot Brust"]);
  expect(setsUsing(sets, "back_large")).toEqual([]);
  expect(differsFromDefault(CHEST, [CHEST])).toBe(false);
  expect(differsFromDefault({ ...CHEST, top_cm: 6 }, [CHEST])).toBe(true);
  expect(differsFromDefault({ ...CHEST, key: "eigene_motiv_1" }, [CHEST])).toBeNull();
  // Die Reihenfolge der Felder zählt nicht (Server und Entwurf ordnen anders).
  const reordered = Object.fromEntries(Object.entries(BELOW).reverse());
  expect(differsFromDefault(draftToPreset(presetToDraft(reordered)).preset, [BELOW])).toBe(false);
});

test("Skizze: Lage auf der Beispiel-Fläche wie der Server, in der Fläche gehalten", () => {
  const box = sampleBox(CHEST);
  expect(box.left).toBeCloseTo(0.27 * 30.48 - 4.45, 5);
  expect([box.top, box.width, box.height]).toEqual([5, 8.9, 8.9]);
  expect(sampleBox({ ...CHEST, anchor: "bottom", top_cm: 2 }).top).toBeCloseTo(40.64 - 8.9 - 2, 5);
  expect(sampleBox({ ...CHEST, center_x: 1 }).left).toBeCloseTo(30.48 - 8.9, 5);
  expect(sampleBox(BELOW)).toBeNull();
});

test("Regeln: Sicherheitsrand je Fläche, Auflösung in Prozent der Vorlage", () => {
  const rules = { safe_margin_cm: { front: 0, back: 0, sleeve: 0.5, label: 0, other: 1 }, min_dpi_ratio: 0.66, warn_dpi_ratio: 1, min_width_cm: 1 };
  const draft = rulesToDraft(rules);
  expect([draft.min, draft.warn, draft.margins.sleeve]).toEqual(["66", "100", "0,5"]);
  expect(draftToRules(draft)).toEqual({ ok: true, errors: {}, rules });
  expect(dpiAt("66", 150)).toBe(99);
  const wrong = draftToRules({ ...draft, warn: "50" });
  expect(wrong.errors.warn).toBe("Die Warnschwelle darf nicht unter der Mindest-Auflösung liegen.");
  expect(draftToRules({ ...draft, margins: { ...draft.margins, back: "11" } }, { back: "Rückseite" }).errors.margin_back)
    .toBe("Sicherheitsrand Rückseite (cm): eine Zahl von 0 bis 10.");
});
