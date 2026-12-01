import { MATERIAL_ORDER, MEDAL_TONES, isMedalMaterial, medalTextColor } from "./materials";

// Schrift der Materialien (#2740): jeder Materialname und jede Zeile über dem Namen in der Verleihung liegt über WCAG AA
// (4,5 : 1) auf dem dunklen Grund - auch Legendär und Geheim, deren Randfarbe als Text zu dunkel wäre.

function luminance(hex) {
  const value = hex.replace("#", "");
  const channel = (i) => {
    const c = parseInt(value.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4);
}

function contrast(a, b) {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// Der dunkelste und der hellste Grund der Seite (Karten bis #1F1F24).
const GROUNDS = ["#0A0A0A", "#1F1F24"];

test.each(MATERIAL_ORDER)("%s: Schrift über 4,5 : 1 auf jedem dunklen Grund", (material) => {
  const color = medalTextColor(material);
  for (const ground of GROUNDS) expect(contrast(color, ground)).toBeGreaterThanOrEqual(4.5);
});

test("der Flammen-Verlauf des legendären Namens (#2763) liegt überall über 4,5 : 1 - auch auf dem rötlichsten Grund der Karte", () => {
  const mix = (a, b, share) => {
    const ch = (hex, i) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16);
    return `#${[0, 1, 2].map((i) => Math.round(ch(a, i) * share + ch(b, i) * (1 - share)).toString(16).padStart(2, "0")).join("")}`;
  };
  // pinned-medal.css: Grund = dunkles Rot 55 % über #0A0A0A, darauf höchstens 28 % Randrot (der Schein links).
  const base = mix("#3E0905", "#0A0A0A", 0.55);
  const reddest = mix("#FF3B30", base, 0.28);
  const flame = MEDAL_TONES.legendary.flame;
  expect(flame).toHaveLength(3);
  for (const color of flame) {
    for (const ground of [...GROUNDS, base, reddest]) expect(contrast(color, ground)).toBeGreaterThanOrEqual(4.5);
  }
});

test("Legendär und Geheim schreiben im eigenen, helleren Ton - und bekommen dadurch keine Medaille", () => {
  expect(medalTextColor("legendary")).toBe("#FF7A6E");
  expect(medalTextColor("hidden")).toBe("#C79BFF");
  // Heller als die Randfarbe - mit Luft über 4,5 : 1 auch auf rötlichem bzw. violettem Schein.
  for (const ground of GROUNDS) {
    expect(contrast("#FF7A6E", ground)).toBeGreaterThan(contrast("#FF3B30", ground) + 1);
    expect(contrast("#C79BFF", ground)).toBeGreaterThan(contrast("#A855F7", ground) + 1);
  }
  expect(isMedalMaterial("legendary")).toBe(false);
  expect(isMedalMaterial("hidden")).toBe(false);
  expect(isMedalMaterial("gold")).toBe(true);
  expect(MEDAL_TONES.legendary.base).toBeUndefined();
});
