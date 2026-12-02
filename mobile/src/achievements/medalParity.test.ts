import fs from "fs";
import path from "path";
import { CHOREOGRAPHY, IMPACTS, LEGENDARY_TAP, MATERIAL_LOOKS, MEDAL_TONES } from "./badgeArt.generated";
import { type StageAward, isMedalMaterial, lookFor, medalTextColor, stageLabel } from "./badgeArt";

// Erfolge neu, Stufe 4 (#2742): Gleichstand Web gegen App. Der Test lädt die echten Web-Funktionen (materials.js,
// stage.js, tap.js - reine Daten und kleine Funktionen ohne DOM) und vergleicht sie mit der App: dieselben Materialien,
// dieselben Farben, dieselben Stufen-Etiketten („Gold“, ohne Zahl). Ändert jemand im Web eine Farbe oder ein Etikett,
// fällt die App hier auf.

const WEB = path.resolve(__dirname, "../../../frontend/src/components/achievements");
const source = (file: string) => fs.readFileSync(path.join(WEB, file), "utf8").replace(/\r\n/g, "\n");

type WebMaterials = {
  MATERIAL_LOOKS: Record<string, Record<string, unknown>>;
  MEDAL_TONES: Record<string, Record<string, unknown>>;
  isMedalMaterial: (material: string) => boolean;
  medalTextColor: (material: string, options?: { earned?: boolean }) => string;
  lookFor: (material: unknown, level: unknown, options?: Record<string, unknown>) => { key: string; name: string };
};

/** materials.js hat keine Importe - ohne `export` als Funktion ausgeführt liefert es seine eigenen Werte und Funktionen. */
function loadWebMaterials(): WebMaterials {
  const text = source("materials.js");
  expect(text).not.toMatch(/^import /m);
  const names = [...text.matchAll(/^export (?:const|function) ([A-Za-z_]+)/gm)].map((m) => m[1]);
  return Function(`"use strict"; ${text.replace(/^export /gm, "")}; return { ${names.join(", ")} };`)() as WebMaterials;
}

/** stageLabel aus stage.js mit tapMaterial aus tap.js - beide aus dem Web, die Importe von außen eingesetzt. */
function loadWebStageLabel(web: WebMaterials): (award: Record<string, unknown>) => string {
  const tap = source("tap.js");
  const tapMaterial = /export function tapMaterial\([\s\S]*?\n}/.exec(tap)?.[0];
  const stage = /export function stageLabel\([\s\S]*?\n}/.exec(source("stage.js"))?.[0];
  expect(tapMaterial).toBeTruthy();
  expect(stage).toBeTruthy();
  const body = `${tapMaterial}\n${stage}`.replace(/^export /gm, "");
  return Function("lookFor", "MATERIAL_LOOKS", `"use strict"; ${body}; return stageLabel;`)(web.lookFor, web.MATERIAL_LOOKS);
}

const web = loadWebMaterials();
const webStageLabel = loadWebStageLabel(web);
const MATERIALS = ["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond", "legendary", "hidden"];

test("dieselben neun Materialien in derselben Reihenfolge, mit denselben Farben und Namen", () => {
  expect(Object.keys(web.MATERIAL_LOOKS)).toEqual(MATERIALS);
  expect(Object.keys(MATERIAL_LOOKS)).toEqual(MATERIALS);
  expect(MATERIAL_LOOKS).toEqual(web.MATERIAL_LOOKS);
});

test("die Medaillen-Töne (hell, Grund, dunkel, Schrift, Flamme, Rahmen) sind die des Webs", () => {
  expect(MEDAL_TONES).toEqual(web.MEDAL_TONES);
  for (const material of [...MATERIALS, "locked", "gibt-es-nicht"]) {
    expect([material, isMedalMaterial(material)]).toEqual([material, web.isMedalMaterial(material)]);
    expect([material, medalTextColor(material)]).toEqual([material, web.medalTextColor(material)]);
    expect([material, medalTextColor(material, { earned: false })]).toEqual([material, web.medalTextColor(material, { earned: false })]);
  }
});

test("Stufen-Etiketten: nur das Material, wie im Web - auch für alte Vergaben ohne Material", () => {
  const awards: Array<Record<string, unknown>> = [
    ...MATERIALS.map((material) => ({ material })),
    { level: 1 }, { level: 3 }, { level: 4 }, { level: 5 }, { level: 5, is_negative: true }, { level: 5, negative: true },
    { material: "gold", material_name: "Gold" }, { material_name: "Sonderstufe" }, { level_name: "Alt" }, {},
  ];
  for (const award of awards) {
    expect([award, stageLabel(award as StageAward)]).toEqual([award, webStageLabel(award)]);
  }
  expect(stageLabel({ material: "gold" })).toBe("Gold");
  for (const material of MATERIALS) expect(lookFor(material).name).toBe(web.lookFor(material, null).name);
});

test("Einschlag, Antippen und Legendär beim Antippen kommen aus dem Web", () => {
  expect(Object.keys(IMPACTS)).toEqual(["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond"]);
  // Jede Stufe schlägt etwas größer ein als die davor.
  const steps = Object.values(IMPACTS);
  for (let i = 1; i < steps.length; i += 1) {
    expect(steps[i].fall).toBeGreaterThanOrEqual(steps[i - 1].fall);
    expect(steps[i].drop).toBeGreaterThan(steps[i - 1].drop);
  }
  expect(Object.keys(CHOREOGRAPHY)).toEqual(MATERIALS);
  expect(LEGENDARY_TAP).toEqual({ reach: 2, more: 1.6 });
});
