import { RANK_COLORS, rankInfo } from "./loewenRang";
import { CALM_DURATION, FORGE_FROM, SPARK_COUNT, contrast, forgeDuration, forgeFrame, forgeRenderer, hexToRgb, holdTime, spring } from "./loewenSchmiede";

// Löwen-Rang neu (#2755): Drehbuch des Rang-Aufstiegs aus docs/entwicklung/loewen-rang-2755.md.

test("Dauer 1500 ms + Rang × 182 ms - wie in der Tabelle des Entwurfs", () => {
  expect(Array.from({ length: 11 }, (_, i) => forgeDuration(i + 2))).toEqual([1864, 2046, 2228, 2410, 2592, 2774, 2956, 3138, 3320, 3502, 3684]);
  expect(forgeDuration(99)).toBe(3684);
  expect(CALM_DURATION).toBe(400);
});

test("Rangfarben: 12 Stück, mit dunkler Ziffer mindestens 4,5 : 1, Löwenkönig in Markenblau", () => {
  expect(RANK_COLORS).toHaveLength(12);
  for (const color of RANK_COLORS) expect(contrast(color, "#0A0A0A")).toBeGreaterThanOrEqual(4.5);
  expect(rankInfo(60).tone).toBe("#23AAE1");
  expect(rankInfo(25).tone).toBe("#FFD700");
  expect(hexToRgb("#FF0000")).toEqual([1, 0, 0]);
});

test("Weg: reduziert → Überblendung, sonst WebGL oder CSS", () => {
  expect(forgeRenderer({ reduced: true, webgl: true })).toBe("calm");
  expect(forgeRenderer({ webgl: true })).toBe("webgl");
  expect(forgeRenderer({ webgl: false })).toBe("css");
});

test("Anhalten erst ab Rang 9: die Zeit steht zwischen 0,36 und 0,42 und holt danach auf", () => {
  expect(holdTime(0.4, 8)).toBe(0.4);
  expect(holdTime(0.4, 9)).toBe(0.36);
  expect(holdTime(1, 9)).toBeCloseTo(1, 10);
  expect(forgeFrame(0.4, 9).holding).toBe(true);
  expect(forgeFrame(0.4, 8).holding).toBe(false);
});

test("Ablauf: Start ruhig, Höhepunkt schmiedet, am Ende steht der neue Rahmen und der Text", () => {
  const start = forgeFrame(0, 6);
  expect(start.old).toBe(1);
  expect(start.fresh).toBe(0);
  expect(start.cam.scale).toBe(1);
  expect(start.kicker).toBe(0);
  const peak = forgeFrame(0.5, 6);
  expect(peak.gl).toBe(1);
  expect(peak.old).toBe(0);
  expect(peak.progress).toBeGreaterThan(0);
  expect(peak.progress).toBeLessThan(1);
  const end = forgeFrame(1, 6, { letters: 1 });
  expect(end.fresh).toBe(1);
  expect(end.gl).toBe(0);
  expect(end.kicker).toBeCloseTo(1);
  expect(end.letters[0].opacity).toBeCloseTo(1);
  expect(end.button).toBeCloseTo(1);
  expect(spring(1)).toBeGreaterThan(0.99);
});

test("ohne WebGL: alt blitzt weg (bis 1,08), neu rastet ein (1,12 → 1)", () => {
  const mid = forgeFrame(0.45, 5, { renderer: "css" });
  expect(mid.gl).toBe(0);
  expect(mid.oldScale).toBeGreaterThan(1);
  const end = forgeFrame(1, 5, { renderer: "css" });
  expect(end.old).toBe(0);
  expect(end.oldScale).toBeCloseTo(1.08);
  expect(end.fresh).toBe(1);
  expect(end.freshScale).toBeCloseTo(1);
});

test("Funken ab Rang 4, Stoß ab Rang 7, Strahlen ab Rang 9", () => {
  const glowing = (rank) => forgeFrame(0.25, rank, { box: 200 }).sparks.some((s) => s.opacity > 0);
  expect(forgeFrame(0.25, 3).sparks).toHaveLength(SPARK_COUNT);
  expect(glowing(3)).toBe(false);
  expect(glowing(FORGE_FROM.sparks)).toBe(true);
  const at = 0.62;
  expect(forgeFrame(at, 6).shock).toBe(0);
  expect(forgeFrame(at, 7).shock).toBeGreaterThan(0);
  expect(forgeFrame(0.8, 8).rays).toBe(0);
  expect(forgeFrame(0.8, 9).rays).toBeGreaterThan(0);
});

test("Löwenkönig: Name Buchstabe für Buchstabe, sonst als Ganzes", () => {
  const king = forgeFrame(0.7, 12, { letters: 10 }).letters.map((l) => l.opacity);
  expect(king[0]).toBeGreaterThan(king[9]);
  const other = forgeFrame(0.7, 11, { letters: 3 }).letters.map((l) => l.opacity);
  expect(new Set(other).size).toBe(1);
});

test("Bewegung reduzieren: nur Überblendung, keine Kamera", () => {
  const half = forgeFrame(0.5, 12, { renderer: "calm", letters: 2 });
  expect(half.calm).toBe(true);
  expect(half.old).toBe(0.5);
  expect(half.fresh).toBe(0.5);
  expect(half.cam).toBeUndefined();
});
