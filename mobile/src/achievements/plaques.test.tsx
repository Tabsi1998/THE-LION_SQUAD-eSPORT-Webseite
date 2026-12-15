import fs from "fs";
import path from "path";
import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { Badge } from "./Badge";
import { MedalTap, plaqueOf } from "./MedalTap";
import { hasPlaque, plaqueIds, plaqueShake, plaqueTapEnd } from "./SceneArt";
import { PLAQUES, PLAQUE_SHAKES, SCENE_PARTS, TAP_MOTIONS, type SceneNode } from "./sceneArt.generated";
import { shakeAt, tapState } from "./sceneMotion";

// Erfolge neu, Stufe 4 Teil B3 (#2742): Negativ- und Fun-Plaketten kommen aus dem Web (scripts/scene-art.js) - die
// Blechplakette mit eigener Szene, ihr Moment beim Antippen (tls-tp-… in scenes.css) und wie sie wackelt (SHAKE_FRAMES).

const SCENES = path.resolve(__dirname, "../../../frontend/src/components/achievements/scenes");
const codes = JSON.parse(fs.readFileSync(path.join(SCENES, "sceneCodes.json"), "utf8")) as Record<string, Record<string, string>>;
// eslint-disable-next-line @typescript-eslint/no-require-imports
const sceneArt = require("../../scripts/scene-art");

function walk(nodes: SceneNode[], out: Array<[string, Record<string, any>]> = []): Array<[string, Record<string, any>]> {
  for (const node of nodes) {
    if (typeof node === "string") continue;
    if (node[0] === "@") {
      walk([SCENE_PARTS[node[1] as number]], out);
      continue;
    }
    out.push([node[0], node[1] as Record<string, any>]);
    walk((node[2] as SceneNode[]) || [], out);
  }
  return out;
}

test("jede Plakette des Webs ist in der App, mit ihrem Wackeln", () => {
  expect(plaqueIds().sort()).toEqual([...new Set(Object.values(codes.negative))].sort());
  expect(plaqueIds().length).toBeGreaterThanOrEqual(50);
  for (const id of plaqueIds()) {
    const web = sceneArt.webSet(id);
    expect(plaqueShake(id)).toBe(web.burst?.shake && PLAQUE_SHAKES[web.burst.shake] ? web.burst.shake : "wobble");
    for (const [tag, attrs] of walk(PLAQUES[id].medal)) {
      expect(attrs.filter).toBeUndefined();
      if (tag === "tap") expect(TAP_MOTIONS[attrs.kind]).toBeTruthy();
    }
  }
  // Jede Plakette hat mindestens ein Teil, das beim Antippen etwas tut.
  for (const id of plaqueIds()) expect(walk(PLAQUES[id].medal).some(([tag]) => tag === "tap")).toBe(true);
});

test("Momente beim Antippen wie scenes.css: einmal, mit Verzögerung, Anfang und Ende halten", () => {
  const show = TAP_MOTIONS.show;
  // 4 × 420 ms, Teile mit „show“ ruhen unsichtbar.
  expect(show.ms).toBe(1680);
  const part = { kind: "show", box: [50, 50, 10, 10] };
  expect(tapState(show, part, -1).opacity).toBe(0);
  // Angetippt, aber noch in der Verzögerung (2 × 150 ms): der erste Stand.
  expect(tapState(show, { ...part, w: 2 }, 100).opacity).toBe(0);
  // Bei 24 % voll da, am Ende wieder weg (und bleibt so, bis die Plakette nicht mehr angetippt ist).
  expect(tapState(show, part, 0.24 * 1680).opacity).toBeCloseTo(1, 5);
  expect(tapState(show, part, 5000).opacity).toBeCloseTo(0, 5);

  const hop = TAP_MOTIONS.hop;
  const peak = tapState(hop, { kind: "hop", box: [50, 50, 10, 10] }, 0.3 * hop.ms).matrix;
  expect(peak[5]).toBeCloseTo(-8, 4);
  // Ohne Antippen sichtbar und an seinem Platz.
  expect(tapState(hop, { kind: "hop" }, -1)).toEqual({ opacity: 1, matrix: [1, 0, 0, 1, 0, 0] });
});

test("das Wackeln der Plakette folgt SHAKE_FRAMES (Stationen ohne offset gleichmäßig verteilt)", () => {
  const wobble = PLAQUE_SHAKES.wobble;
  // 2 × 420 ms; 20 %: rotate(-9deg) translateY(2px), 40 %: rotate(7deg).
  expect(wobble.ms).toBe(840);
  expect(shakeAt(wobble, 0.2)).toEqual({ x: 0, y: 2, r: -9, s: 1 });
  expect(shakeAt(wobble, 0.4).r).toBeCloseTo(7, 5);
  expect(shakeAt(wobble, 1)).toEqual({ x: 0, y: 0, r: 0, s: 1 });
  expect(shakeAt(PLAQUE_SHAKES.sink, 0.45).s).toBeCloseTo(0.94, 5);
  expect(shakeAt(PLAQUE_SHAKES.tilt, 0.25).x).toBeCloseTo(-10, 5);
});

test("Badge: Negativ mit Szene ist die Plakette - bei jedem Material, nie als offene Stufe", async () => {
  const id = plaqueIds()[0];
  const bronze = await render(<Badge material="bronze" negative scene={id} size={96} />);
  expect(screen.getByTestId(`plaque-${id}`)).toBeTruthy();
  await bronze.unmount();
  const open = await render(<Badge material="bronze" negative scene={id} earned={false} size={96} />);
  expect(screen.queryByTestId(`plaque-${id}`)).toBeNull();
  await open.unmount();
  // Ohne Negativ keine Plakette, auch mit derselben Kennung.
  await render(<Badge material="bronze" scene={id} size={96} />);
  expect(screen.queryByTestId(`plaque-${id}`)).toBeNull();
  expect(hasPlaque("s000000")).toBe(false);
});

test("Antippen einer Plakette: „antippen“, wackelt, und die Teile spielen bis zum letzten Moment", async () => {
  const id = plaqueIds()[0];
  const award = { code: "x", name: "Missgeschick", material: "bronze", negative: true, scene_id: id };
  expect(plaqueOf(award)).toBe(id);
  expect(plaqueOf({ ...award, negative: false })).toBeNull();
  expect(plaqueTapEnd(id)).toBeGreaterThanOrEqual(TAP_MOTIONS.show.ms);
  await render(
    <MedalTap award={award} testID="tap">
      <Badge material="bronze" negative scene={id} size={96} />
    </MedalTap>,
  );
  expect(screen.getByLabelText("Missgeschick antippen")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("tap"));
  expect(screen.getByTestId(`plaque-${id}`)).toBeTruthy();
});
