// Löwen-Rang (#1452, #1454): 12 Ränge zu je fünf Level, Rang 12 = Level 55–60. Dieselben Namen wie im Backend
// (services/levels.py) - Abzeichen, XP-Balken, Profil und App zeigen überall denselben Namen.
// Die Rahmen sind gezeichnete Grafiken (frontend/public/assets/loewen-rang, erzeugt von
// scripts/loewen_rang_assets.py). Sie sind nicht genau mittig gezeichnet: loewenRangRing.json sagt je Rahmen, wo
// das Loch sitzt (cx, cy) und wie groß es ist (r), alles als Anteil der Kantenlänge.
import RING from "./loewenRangRing.json";

import { ROLE_COLORS } from "@/lib/categoryColors";
export const MAX_LEVEL = 60;
export const RANK_SIZE = 5;
export const RANK_NAMES = [
  "Jungtier", "Fährte", "Rudel", "Jäger", "Silbermähne", "Goldmähne",
  "Löwenhaupt", "Brüller", "Schwingen", "Obsidian", "Sonnenlöwe", "Löwenkönig",
];
export const FRAME_WIDTHS = [160, 320, 640];
// Feste Fläche für Rahmen und Foto zusammen (Kantenlänge in px), gleich für alle Ränge: Profil (am Handy 220), Karte,
// Listen (Chat, Teilnehmer, Rangliste) und klein fürs Podest. Das Foto wird je Rang so groß, dass der Rahmen seitlich und
// unten genau hineinpasst; oben dürfen Krone und Schwingen bis TOP_OVERHANG über die Fläche ragen. Der Kopf ist bei
// jedem Rang gleich hoch.
export const FRAME_SIZES = { profile: 285, card: 150, list: 92, mini: 64 };
export const PROFILE_SMALL = 220;
export const TOP_OVERHANG = 0.15;
// Rangfarbe (#2755): Kante beim Schmieden, Lichtring, Puls beim Level und der Ring unter 40 px. Aus den Materialfarben
// der Signatur abgeleitet; mit dunkler Ziffer #0A0A0A überall mindestens 4,5 : 1 (Test). Dieselbe Tabelle in der App.
export const RANK_COLORS = [
  "#B9C3CF", "#8CC8E6", "#E58A4C", "#D08A4E", "#CFE8FF", ROLE_COLORS.honor,
  "#FF9F43", "#FFB347", "#FFE9A8", "#FF6A2A", "#FFC83D", "#23AAE1",
];
// Unter dieser Kantenlänge (px) zeigt der Rahmen keine Grafik mehr, sondern einen Ring in Rangfarbe mit Level-Zahl.
export const RING_LIMIT = 40;
const CYAN = "#23AAE1";
const GOLD = ROLE_COLORS.honor;

function clampLevel(level) {
  const value = Math.floor(Number(level) || 1);
  return Math.max(1, Math.min(MAX_LEVEL, value));
}

/** Rang 1–12: Level 1–4 sind Rang 1, danach je fünf Level ein Rang, 55–60 Rang 12. */
export function rankForLevel(level) {
  return Math.min(RANK_NAMES.length, Math.floor(clampLevel(level) / RANK_SIZE) + 1);
}

/**
 * Alles, was Rahmen und Schild über ein Level wissen: Rang, Name, Spanne, `step` (Level im Rang), wie viele Rauten
 * das Schild hat und wie viele gefüllt sind (Level 5 leer … 9 = vier gefüllt), MAX bei Level 60.
 */
export function rankInfo(level) {
  const lvl = clampLevel(level);
  const rank = rankForLevel(lvl);
  const from = Math.max(1, (rank - 1) * RANK_SIZE);
  const to = rank === RANK_NAMES.length ? MAX_LEVEL : rank * RANK_SIZE - 1;
  const key = String(rank).padStart(2, "0");
  return {
    level: lvl, rank, key, name: RANK_NAMES[rank - 1], from, to,
    step: lvl - from, pips: to - from, filled: lvl - from,
    // Wie weit im Rang (0 … 1) - der Glanz wird damit stärker.
    progress: (lvl - from) / (to - from),
    max: lvl >= MAX_LEVEL,
    color: rank >= 6 ? GOLD : CYAN,
    tone: RANK_COLORS[rank - 1],
  };
}

/** Die gemessene Ring-Geometrie eines Rahmens. */
export function ringOf(key) {
  return RING[key] || RING["01"];
}

/**
 * Den Rahmen so skalieren und verschieben, dass sein Ring genau auf dem runden Foto mit Radius `P` liegt:
 * Kantenlänge `F` und Versatz der Rahmenmitte (`ox`, `oy`) gegenüber der Fotomitte, in derselben Einheit wie `P`.
 */
export function frameLayout(P, ring) {
  const F = P / ring.r;
  return { F, ox: (0.5 - ring.cx) * F, oy: (0.5 - ring.cy) * F };
}

/**
 * Platz, den die Grafik rund um ein Foto mit Durchmesser 1 braucht - [oben, rechts, unten, links], aus der gemessenen
 * Ausdehnung (`box`) und dem Ring.
 */
export function framePadding(ring) {
  const scale = 1 / (2 * ring.r);
  const [left, top, right, bottom] = ring.box;
  return [(ring.cy - top) * scale - 0.5, (right - ring.cx) * scale - 0.5, (bottom - ring.cy) * scale - 0.5, (ring.cx - left) * scale - 0.5].map((value) => Math.max(0, value));
}

/**
 * Wie das Foto in der festen Fläche (Kantenlänge 1) sitzt: `photo` ist sein Durchmesser, `left`/`top` seine linke obere
 * Ecke. Seitlich und unten passt die ganze Grafik in die Fläche, oben darf sie bis `overhang` hinausragen. Passt sie
 * auch ohne Überstand, steht sie mittig; sonst sitzt sie unten auf und ragt oben hinaus. Auf drei Stellen abgerundet,
 * damit nichts über den Rand ragt.
 */
export function frameFit(ring, overhang = TOP_OVERHANG) {
  const [pt, pr, pb, pl] = framePadding(ring);
  const width = 1 + pl + pr;
  const height = 1 + pt + pb;
  const photo = Math.floor(1000 * Math.min(1 / width, (1 + overhang) / height)) / 1000;
  const artTop = height * photo <= 1 ? (1 - height * photo) / 2 : 1 - height * photo;
  return { photo, left: (1 - width * photo) / 2 + pl * photo, top: artTop + pt * photo };
}

/** Die Bilder eines Rahmens: srcset über 160/320/640 und die Fassung für die Glanz-Maske. */
export function frameSources(key, displayPx = 320) {
  const v = ringOf(key).v;
  const url = (width) => `/assets/loewen-rang/rang-${key}-${width}.webp${v ? `?v=${v}` : ""}`;
  const maskWidth = FRAME_WIDTHS.find((width) => width >= displayPx * 2) || FRAME_WIDTHS[FRAME_WIDTHS.length - 1];
  return {
    src: url(320),
    srcSet: FRAME_WIDTHS.map((width) => `${url(width)} ${width}w`).join(", "),
    mask: url(maskWidth),
  };
}
