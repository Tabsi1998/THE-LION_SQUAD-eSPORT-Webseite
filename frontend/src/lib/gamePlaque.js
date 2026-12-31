// Spiel-Plakette (#1317): ein Kürzel (MK8, RL, FC26) auf der Farbe des Spiels - überall gleich. Der Server liefert die
// Farbe schon aufgelöst (`plaque_color`); fehlt sie (ältere Antwort), rechnet die Website dieselbe Ersatzfarbe wie
// backend/services/game_plaque.py: FNV-1a über die UTF-8-Bytes der Spiel-ID, dann ein Platz in FALLBACK_PALETTE.
// gamePlaque.test.js hält Liste und Rechnung gleich mit dem Server.
import { contrastRatio } from "@/lib/categoryColors";

export const PLAQUE_SIZES = [20, 24, 34, 44];

// Ruhige Ersatzfarben - keine der Farb-Rollen (#1305), weiße Schrift mit mindestens 4,5 : 1.
export const FALLBACK_PALETTE = ["#2E5E8C", "#8C3B5E", "#4A5A7A", "#7A5A2E", "#5C4B8A", "#9C4A26", "#35666E", "#6E4B3A"];

export const INK_LIGHT = "#FFFFFF";
export const INK_DARK = "#0A0A0A";
const HEX = /^#[0-9A-Fa-f]{6}$/;
// Schriftgröße je Plakettengröße (Outfit 800); längere Kürzel (5+ Zeichen) etwas kleiner.
export const PLAQUE_FONT = { 20: 9, 24: 10, 34: 13, 44: 16 };

export function isPlaqueColor(value) {
  return typeof value === "string" && HEX.test(value.trim());
}

function fnv1a(text) {
  let value = 0x811c9dc5;
  for (const byte of new TextEncoder().encode(text)) {
    value ^= byte;
    value = Math.imul(value, 0x01000193) >>> 0;
  }
  return value >>> 0;
}

export function fallbackColor(gameId) {
  return FALLBACK_PALETTE[fnv1a(String(gameId ?? "")) % FALLBACK_PALETTE.length];
}

export function plaqueColor(game) {
  if (isPlaqueColor(game?.plaque_color)) return game.plaque_color.trim().toUpperCase();
  return fallbackColor(game?.id || game?.slug || game?.name || "");
}

/** Das Kürzel: `short_name`, sonst die Anfangsbuchstaben des Namens („Rocket League“ → „RL“, „Valorant“ → „VAL“). */
export function plaqueLabel(game) {
  const short = String(game?.short_name || "").trim();
  if (short) return short;
  const name = String(game?.display_name || game?.name || "").trim();
  const words = name.split(/[\s:._/-]+/).map((word) => word.replace(/[^\p{L}\p{N}]/gu, "")).filter(Boolean);
  if (!words.length) return "?";
  const label = words.length === 1 ? words[0].slice(0, 3) : words.slice(0, 3).map((word) => word[0]).join("");
  return label.toUpperCase();
}

/** Der volle Name für Vorleseprogramme und den Tooltip. */
export function plaqueName(game) {
  return String(game?.display_name || game?.name || game?.short_name || "Spiel").trim();
}

/** Hell oder dunkel schreiben: Weiß, solange es auf der Farbe 4,5 : 1 erreicht - sonst dunkel. */
export function plaqueInk(color) {
  return contrastRatio(INK_LIGHT, color) >= 4.5 ? "light" : "dark";
}

function darken(hex, share) {
  const channels = [1, 3, 5].map((index) => Math.round(parseInt(hex.slice(index, index + 2), 16) * (1 - share)));
  return `#${channels.map((value) => value.toString(16).padStart(2, "0")).join("").toUpperCase()}`;
}

/** Alles, was die Plakette zum Zeichnen braucht - Web und App lesen dieselben Werte. */
export function plaqueLook(game, size = 24) {
  const px = PLAQUE_SIZES.includes(size) ? size : 24;
  const color = plaqueColor(game);
  const ink = plaqueInk(color);
  const label = plaqueLabel(game);
  const font = PLAQUE_FONT[px] * (label.length > 4 ? 0.82 : 1);
  return {
    size: px,
    color,
    // Verlauf zu einem dunkleren Ton (135°); bei dunkler Schrift nur wenig, damit sie überall lesbar bleibt.
    end: darken(color, ink === "light" ? 0.28 : 0.12),
    ink,
    inkColor: ink === "light" ? INK_LIGHT : INK_DARK,
    label,
    name: plaqueName(game),
    fontSize: Math.round(font * 10) / 10,
    radius: 6,
  };
}
