import fs from "fs";
import path from "path";
import React from "react";
import { render, screen } from "@testing-library/react-native";
import { Badge } from "./Badge";
import { LegendBanners } from "./ceremony/stages";
import { CrestEmblem, LegendCrest, crestIds, hasCrest } from "./SceneArt";
import { CRESTS, SCENE_MOTIONS, SCENE_PARTS, type SceneNode } from "./sceneArt.generated";
import { bezier, matrixOf, restState, sceneState } from "./sceneMotion";

// Erfolge neu, Stufe 4 Teil B1 (#2742): die Wappen der legendären Erfolge kommen aus dem Web (scripts/scene-art.js) und
// bewegen sich wie scenes.css. Der Test baut die Daten frisch aus dem Web und vergleicht (Abhilfe: `npm run sync:badge-art`).
// eslint-disable-next-line @typescript-eslint/no-require-imports
const sceneArt = require("../../scripts/scene-art");

const SCENES = path.resolve(__dirname, "../../../frontend/src/components/achievements/scenes");
const codes = JSON.parse(fs.readFileSync(path.join(SCENES, "sceneCodes.json"), "utf8")) as Record<string, Record<string, string>>;

/** Alle Knoten eines Baums, gemeinsame Teile aufgelöst. */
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

test("die erzeugte Datei passt zu den Wappen und Bewegungen des Webs", () => {
  const current = fs.readFileSync(sceneArt.OUT, "utf8").replace(/\r\n/g, "\n");
  expect(current).toBe(sceneArt.build());
});

test("jedes Wappen des Webs ist in der App, ohne Code oder Namen eines Erfolgs", () => {
  expect(crestIds().sort()).toEqual(Object.values(codes.legendary).sort());
  expect(crestIds().length).toBeGreaterThanOrEqual(18);
  // Wie check-secret-bundle.mjs im Web: kein Code eines Erfolgs steht in den Daten - nur die neutrale Kennung.
  const text = fs.readFileSync(sceneArt.OUT, "utf8");
  for (const group of Object.values(codes)) {
    for (const code of Object.keys(group)) expect(text).not.toContain(`"${code}"`);
  }
});

test("die Wappen bestehen nur aus Teilen, die react-native-svg zeichnen kann - ohne Filter und pathLength", () => {
  const tags = new Set<string>();
  for (const id of crestIds()) {
    const crest = CRESTS[id];
    for (const [tag, attrs] of walk([...crest.medal, ...crest.emblem.nodes, ...Object.values(crest.mark).flat()])) {
      tags.add(tag);
      expect(attrs.filter).toBeUndefined();
      expect(attrs.pathLength).toBeUndefined();
      if (tag === "move") expect(SCENE_MOTIONS[attrs.kind]).toBeTruthy();
    }
  }
  for (const tag of tags) {
    expect(["g", "path", "circle", "rect", "ellipse", "polygon", "polyline", "line", "text", "tspan", "defs", "linearGradient", "radialGradient", "stop", "clipPath", "move", "mark-slot"]).toContain(tag);
  }
});

test("der Lichtring zeigt so viele Lichtpunkte wie im Web (pathLength auf den Umfang umgerechnet)", () => {
  // Im Web: pathLength 100, Muster „rayW (100 / rayN · 3 − rayW)“ auf r = 55. In der App dasselbe Muster auf dem Umfang.
  for (const id of crestIds()) {
    const [rayN, rayW] = sceneArt.webSet(id).rays || [18, 3.5];
    const webPeriod = rayW + Math.round(((100 / rayN) * 3 - rayW) * 100) / 100;
    const ring = walk(CRESTS[id].medal).find(([tag, attrs]) => tag === "circle" && attrs.r === "55");
    expect(ring).toBeTruthy();
    const [on, off] = String(ring![1].strokeDasharray).split(" ").map(Number);
    const k = (2 * Math.PI * 55) / 100;
    expect(on).toBeCloseTo(rayW * k, 1);
    expect((2 * Math.PI * 55) / (on + off)).toBeCloseTo(100 / webPeriod, 1);
  }
});

test("Bewegung wie scenes.css: Funkeln, Pulsieren, Verzögerung, hin und her, Drehpunkt", () => {
  // cubic-bezier wie im Browser (--tls-ease-move): Ränder fest, in der Mitte nachgerechnet (Halbieren, 60 Schritte).
  expect(bezier(0, 0.77, 0, 0.175, 1)).toBe(0);
  expect(bezier(1, 0.77, 0, 0.175, 1)).toBe(1);
  expect(bezier(0.5, 0.77, 0, 0.175, 1)).toBeCloseTo(0.596, 3);
  expect(bezier(0.5, 0.2, 0.7, 0.2, 1)).toBeGreaterThan(0.8);

  const twinkle = SCENE_MOTIONS.twinkle;
  const star = { kind: "twinkle", d: 10, box: [20, 30, 8, 8] };
  // Ohne Bewegung halb hell (.tls-sc-twinkle { opacity: 0.6 }).
  expect(restState(twinkle, star).opacity).toBe(0.6);
  // Bei 75 % voll da, um 45° gedreht, in voller Größe - um die eigene Mitte.
  const peak = sceneState(twinkle, star, 0.75 * 10 * 240);
  expect(peak.opacity).toBeCloseTo(1, 5);
  const m = matrixOf(20, 30, 0, 0, 45, 1, 1);
  peak.matrix.forEach((v, i) => expect(v).toBeCloseTo(m[i], 4));
  // Die Mitte bleibt, wo sie ist.
  expect(peak.matrix[0] * 20 + peak.matrix[2] * 30 + peak.matrix[4]).toBeCloseTo(20, 4);
  expect(peak.matrix[1] * 20 + peak.matrix[3] * 30 + peak.matrix[5]).toBeCloseTo(30, 4);
  // Vor einer Verzögerung steht das Ruhebild.
  expect(sceneState(twinkle, { ...star, w: 3 }, 100).opacity).toBe(0.6);

  const pulse = SCENE_MOTIONS.pulse;
  const dot = { kind: "pulse", d: 10 };
  expect(sceneState(pulse, dot, 0).opacity).toBeCloseTo(0.45, 5);
  expect(sceneState(pulse, dot, 5 * 240).opacity).toBeCloseTo(1, 5);

  // Flammenzungen wachsen aus dem Fuß (transform-origin 50 % 100 %) und laufen hin und her (alternate).
  const tongue = SCENE_MOTIONS.tongue;
  expect(tongue.alt).toBe(true);
  expect(tongue.at).toEqual([0.5, 1]);
  const flame = { kind: "tongue", d: 5, box: [50, 2.5, 11, 15] };
  const start = sceneState(tongue, flame, 0);
  const back = sceneState(tongue, flame, 2 * 5 * 240);
  expect(start.opacity).toBeCloseTo(0.75, 5);
  expect(back.opacity).toBeCloseTo(0.75, 5);
  expect(sceneState(tongue, flame, 5 * 240 - 1).opacity).toBeCloseTo(1, 2);
  // Der Fuß (50|10) bleibt beim Skalieren stehen.
  const s = sceneState(tongue, flame, 2000).matrix;
  expect(s[1] * 50 + s[3] * 10 + s[5]).toBeCloseTo(10, 4);
});

test("Badge zeigt bei einer legendären Vergabe das eigene Wappen, offene Stufen und Unbekanntes nicht", async () => {
  const id = crestIds()[0];
  const earned = await render(<Badge material="legendary" scene={id} size={96} />);
  expect(screen.getByTestId(`crest-${id}`)).toBeTruthy();
  expect(screen.queryByTestId("badge-lion-crest")).toBeNull();
  await earned.unmount();

  const locked = await render(<Badge material="legendary" scene={id} earned={false} size={96} />);
  expect(screen.queryByTestId(`crest-${id}`)).toBeNull();
  await locked.unmount();

  // Eine Gold-Stufe einer legendären Gruppe bleibt Gold; eine unbekannte Kennung bleibt das bisherige Emblem.
  const gold = await render(<Badge material="gold" scene={id} size={96} />);
  expect(screen.queryByTestId(`crest-${id}`)).toBeNull();
  await gold.unmount();
  await render(<Badge material="legendary" scene="s000000" size={96} />);
  expect(screen.getByTestId("badge-lion-crest")).toBeTruthy();
  expect(hasCrest("s000000")).toBe(false);
});

test("das Band zeigt das Jahr der Saison - ohne bekanntes Jahr einen Stern statt einer erfundenen Zahl", async () => {
  // Wappen, deren Band die Jahreszahl trägt (BandYear im Web).
  const withYear = crestIds().filter((id) => CRESTS[id].mark.y.length && JSON.stringify(CRESTS[id].mark.y) !== JSON.stringify(CRESTS[id].mark[""]));
  expect(withYear.length).toBeGreaterThan(0);
  const id = withYear[0];
  // SVG-Text steht in react-native-svg als Inhalt eines TSpan, nicht als Text-Knoten.
  const view = await render(<Badge material="legendary" scene={id} year={2025} size={96} />);
  expect(JSON.stringify(view.toJSON())).toContain('"content":"2025"');
  await view.unmount();
  const none = await render(<Badge material="legendary" scene={id} size={96} />);
  const json = JSON.stringify(none.toJSON());
  expect(json).not.toContain("2025");
  expect(json).not.toContain("@Y@");
});

test("Wappen zeichnet still und bewegt; die Kennung der Verläufe ist je Medaille eigen", async () => {
  const id = crestIds()[0];
  const { Svg } = { Svg: require("react-native-svg").default };
  for (const motion of ["none", "sheen", "full"] as const) {
    const view = await render(
      <Svg viewBox="0 0 100 100">
        <LegendCrest uid="u1" sceneId={id} size={96} motion={motion} />
      </Svg>,
    );
    expect(screen.getByTestId(`crest-${id}`)).toBeTruthy();
    expect(JSON.stringify(view.toJSON())).not.toContain("XUIDX");
    await view.unmount();
  }
});

test("Verleihung: die Banner tragen das eigene Wappen, ohne Wappen den Vereinslöwen", async () => {
  const id = crestIds()[0];
  const own = await render(<LegendBanners sceneId={id} />);
  expect(screen.getAllByTestId("crest-emblem")).toHaveLength(2);
  await own.unmount();
  await render(<LegendBanners />);
  expect(screen.queryByTestId("crest-emblem")).toBeNull();
  expect(screen.getAllByTestId("ceremony-crest")).toHaveLength(2);
  const alone = await render(<CrestEmblem sceneId="s000000" />);
  expect(alone.toJSON()).toBeNull();
});
