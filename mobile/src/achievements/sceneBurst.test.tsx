import fs from "fs";
import path from "path";
import React from "react";
import { act, render, screen } from "@testing-library/react-native";
import { tapSceneOf } from "./MedalTap";
import { MedalBurstLayer, burstStore } from "./MedalBurstLayer";
import { crestIds, plaqueIds, secretSceneIds } from "./SceneArt";
import { FX_MOTIONS, FX_SVGS, SCENE_BURSTS } from "./sceneArt.generated";
import { SCENE_PARTICLE_CAP, particleKindOf, sceneBurstOf, scenePlan } from "./sceneBurst";

// Erfolge neu, Stufe 4 Teil B3b (#2742): was beim Antippen einer Szene, eines Wappens oder einer Plakette herausfliegt -
// aus sceneBurst.js und den Bausteinen des Webs (scripts/scene-art.js).
// eslint-disable-next-line @typescript-eslint/no-require-imports
const sceneArt = require("../../scripts/scene-art");

const SCENES = path.resolve(__dirname, "../../../frontend/src/components/achievements/scenes");
const codes = JSON.parse(fs.readFileSync(path.join(SCENES, "sceneCodes.json"), "utf8")) as Record<string, Record<string, string>>;

beforeEach(() => {
  jest.useFakeTimers();
  burstStore.reset();
});
afterEach(() => jest.useRealTimers());

test("jede Szene, jedes Wappen und jede Plakette hat ihre Bilder und Teilchen wie im Web", () => {
  const all = [...secretSceneIds(), ...crestIds(), ...plaqueIds()].sort();
  expect(Object.keys(SCENE_BURSTS).sort()).toEqual(all);
  for (const [kind, group] of Object.entries(codes)) {
    for (const id of new Set(Object.values(group))) {
      const web = sceneArt.webSet(id).burst || {};
      const app = SCENE_BURSTS[id];
      expect(app.kind).toBe(kind);
      expect(app.parts).toEqual(web.parts || []);
      expect(app.fx.map((item) => FX_SVGS[item.svg])).toEqual((web.fx || []).map((item: { svg?: string }) => item.svg || ""));
      for (const item of app.fx) expect(FX_MOTIONS[item.motion]).toBeTruthy();
    }
  }
});

test("Bewegungen der Bilder wie scenes.css: Dauer, Verlauf, Drehpunkt", () => {
  // pop: 3 × 420 ms, steigt aus dem Nichts.
  expect(FX_MOTIONS.pop.ms).toBe(1260);
  expect(FX_MOTIONS.pop.tracks.o?.[0]).toEqual([0, 0]);
  // sweep dreht um seinen Fuß.
  expect(FX_MOTIONS.sweep.at).toEqual([0.5, 1]);
});

test("Plan beim Antippen: Legendär doppelt so groß und weit, mehr Teilchen, Grenze am Handy", () => {
  const legendary = scenePlan(SCENE_BURSTS[crestIds()[0]]);
  expect(legendary.scale).toBe(2);
  expect(legendary.reach).toBe(1.8);
  const secret = scenePlan(SCENE_BURSTS[secretSceneIds()[0]]);
  expect(secret.scale).toBe(1);
  expect(secret.reach).toBe(0.9);
  for (const id of Object.keys(SCENE_BURSTS)) {
    const plan = scenePlan(SCENE_BURSTS[id], 2000);
    expect(plan.parts.reduce((sum, part) => sum + part.count, 0)).toBeLessThanOrEqual(SCENE_PARTICLE_CAP);
    // Die Ebene lebt mindestens bis zum Ende des Moments einer Plakette.
    expect(plan.lifetime).toBeGreaterThanOrEqual(2000);
  }
  expect(particleKindOf("ember")).toBe("flame");
  expect(particleKindOf("bubble")).toBe("wisp");
  expect(particleKindOf("confetti")).toBe("confetti");
  expect(particleKindOf("star")).toBe("glint");
});

test("welche Szene beim Antippen übernimmt: Geheim und Legendär nur auf ihrem Material, Plaketten immer", () => {
  const secret = secretSceneIds()[0];
  const crest = crestIds()[0];
  const plaque = plaqueIds()[0];
  expect(tapSceneOf({ material: "hidden", scene_id: secret } as never, "hidden")).toBe(secret);
  expect(tapSceneOf({ material: "gold", scene_id: secret } as never, "gold")).toBeNull();
  expect(tapSceneOf({ material: "legendary", scene_id: crest } as never, "legendary")).toBe(crest);
  expect(tapSceneOf({ material: "gold", scene_id: crest } as never, "gold")).toBeNull();
  expect(tapSceneOf({ material: "bronze", negative: true, scene_id: plaque } as never, "bronze")).toBe(plaque);
  expect(tapSceneOf({ material: "bronze", scene_id: "s000000" } as never, "bronze")).toBeNull();
  expect(sceneBurstOf(null)).toBeNull();
});

test("die Ebene zeigt Bilder und Teilchen der Szene und räumt sich selbst ab", async () => {
  const id = crestIds().find((key) => SCENE_BURSTS[key].fx.length) as string;
  const plan = scenePlan(SCENE_BURSTS[id]);
  await render(<MedalBurstLayer />);
  await act(async () => {
    burstStore.start({ x: 120, y: 300, kind: "glint", count: plan.parts.reduce((sum, part) => sum + part.count, 0), reach: plan.reach, lifetime: plan.lifetime, parts: plan.parts, fx: plan.fx, scale: plan.scale });
  });
  expect(screen.getByTestId("medal-burst-layer")).toBeTruthy();
  expect(screen.getAllByTestId(`scene-fx-${plan.fx[0].motion}`).length).toBeGreaterThan(0);
  await act(async () => { jest.advanceTimersByTime(plan.lifetime + 10); });
  expect(screen.queryByTestId("medal-burst-layer")).toBeNull();
});
