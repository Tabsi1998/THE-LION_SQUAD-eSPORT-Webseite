// Spiel-Plakette (#1317): ein Kürzel (MK8, RL, FC26) auf der Farbe des Spiels - in Website und App gleich. Der Server
// liefert die Farbe schon aufgelöst (`plaque_color`); fehlt sie (ältere Antwort), rechnet die App dieselbe Ersatzfarbe wie
// backend/services/game_plaque.py und frontend/src/lib/gamePlaque.js: FNV-1a über die UTF-8-Bytes der Spiel-ID, dann ein
// Platz in FALLBACK_PALETTE. gamePlaque.test.ts (App) und gamePlaque.parity.test.js (Web) halten alle drei gleich.

export type PlaqueGame = {
  id?: string | null;
  slug?: string | null;
  name?: string | null;
  display_name?: string | null;
  short_name?: string | null;
  plaque_color?: string | null;
} | null | undefined;

export type PlaqueSize = 20 | 24 | 34 | 44;

export const PLAQUE_SIZES: PlaqueSize[] = [20, 24, 34, 44];

// Ruhige Ersatzfarben - keine der Farb-Rollen (#1305), weiße Schrift mit mindestens 4,5 : 1.
export const FALLBACK_PALETTE = ["#2E5E8C", "#8C3B5E", "#4A5A7A", "#7A5A2E", "#5C4B8A", "#9C4A26", "#35666E", "#6E4B3A"];

export const INK_LIGHT = "#FFFFFF";
export const INK_DARK = "#0A0A0A";
const HEX = /^#[0-9A-Fa-f]{6}$/;
// Schriftgröße je Plakettengröße (Outfit 800 im Web, fett in der App); längere Kürzel (5+ Zeichen) etwas kleiner.
export const PLAQUE_FONT: Record<PlaqueSize, number> = { 20: 9, 24: 10, 34: 13, 44: 16 };

export function isPlaqueColor(value: unknown): value is string {
  return typeof value === "string" && HEX.test(value.trim());
}

// UTF-8 ohne TextEncoder - den gibt es nicht in jeder Hermes-Fassung.
function utf8(text: string): number[] {
  const bytes: number[] = [];
  for (const char of text) {
    const code = char.codePointAt(0) as number;
    if (code < 0x80) bytes.push(code);
    else if (code < 0x800) bytes.push(0xc0 | (code >> 6), 0x80 | (code & 0x3f));
    else if (code < 0x10000) bytes.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f));
    else bytes.push(0xf0 | (code >> 18), 0x80 | ((code >> 12) & 0x3f), 0x80 | ((code >> 6) & 0x3f), 0x80 | (code & 0x3f));
  }
  return bytes;
}

function fnv1a(text: string): number {
  let value = 0x811c9dc5;
  for (const byte of utf8(text)) {
    value ^= byte;
    value = Math.imul(value, 0x01000193) >>> 0;
  }
  return value >>> 0;
}

export function fallbackColor(gameId: unknown): string {
  return FALLBACK_PALETTE[fnv1a(String(gameId ?? "")) % FALLBACK_PALETTE.length];
}

export function plaqueColor(game: PlaqueGame): string {
  if (isPlaqueColor(game?.plaque_color)) return game!.plaque_color!.trim().toUpperCase();
  return fallbackColor(game?.id || game?.slug || game?.name || "");
}

/** Das Kürzel: `short_name`, sonst die Anfangsbuchstaben des Namens („Rocket League“ → „RL“, „Valorant“ → „VAL“). */
export function plaqueLabel(game: PlaqueGame): string {
  const short = String(game?.short_name || "").trim();
  if (short) return short;
  const name = String(game?.display_name || game?.name || "").trim();
  const words = name.split(/[\s:._/-]+/).map((word) => word.replace(/[^\p{L}\p{N}]/gu, "")).filter(Boolean);
  if (!words.length) return "?";
  const label = words.length === 1 ? words[0].slice(0, 3) : words.slice(0, 3).map((word) => word[0]).join("");
  return label.toUpperCase();
}

/** Der volle Name für Vorleseprogramme. */
type LabelGame = { name?: string | null; display_name?: string | null; kind?: string | null; parent_game_id?: string | null; parent_game?: { name?: string | null; display_name?: string | null } | null };

/**
 * Der Spielname wie `gameLabel` im Web (frontend/src/lib/gameLabels.js): erst `display_name`, bei einer Fassung eines
 * Hauptspiels „Hauptspiel: Fassung“, sonst der Name; `fallback` (etwa `game_name` des Turniers), wenn das Spiel nichts sagt.
 */
export function gameLabel(game: LabelGame | null | undefined, fallback?: string | null): string {
  if (!game) return fallback || "";
  if (game.display_name) return game.display_name;
  const parentName = game.parent_game?.display_name || game.parent_game?.name;
  const name = game.name || "";
  if ((game.kind === "edition" || game.parent_game_id) && parentName && name) {
    const lowerName = name.toLowerCase();
    const lowerParent = parentName.toLowerCase();
    if (lowerName !== lowerParent && !lowerName.startsWith(`${lowerParent}:`)) return `${parentName}: ${name}`;
  }
  return name || fallback || "";
}

export function plaqueName(game: PlaqueGame): string {
  return spokenGame(game) || "Spiel";
}

/** Der Spielname zum Vorlesen neben einer Plakette, die selbst schweigt (#1317) - leer, wenn das Spiel nichts sagt. */
export function spokenGame(game: PlaqueGame): string {
  return String(game?.display_name || game?.name || game?.short_name || "").trim();
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((index) => {
    const channel = parseInt(hex.slice(index, index + 2), 16) / 255;
    return channel <= 0.03928 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** Kontrastverhältnis zweier Farben („#RRGGBB“), 1 bis 21 - wie `contrastRatio` im Web. */
export function contrastRatio(foreground: string, background: string): number {
  const [light, dark] = [luminance(foreground), luminance(background)].sort((a, b) => b - a);
  return (light + 0.05) / (dark + 0.05);
}

/** Hell oder dunkel schreiben: Weiß, solange es auf der Farbe 4,5 : 1 erreicht - sonst dunkel. */
export function plaqueInk(color: string): "light" | "dark" {
  return contrastRatio(INK_LIGHT, color) >= 4.5 ? "light" : "dark";
}

function darken(hex: string, share: number): string {
  const channels = [1, 3, 5].map((index) => Math.round(parseInt(hex.slice(index, index + 2), 16) * (1 - share)));
  return `#${channels.map((value) => value.toString(16).padStart(2, "0")).join("").toUpperCase()}`;
}

export type PlaqueLook = {
  size: PlaqueSize;
  color: string;
  end: string;
  ink: "light" | "dark";
  inkColor: string;
  label: string;
  name: string;
  fontSize: number;
  radius: number;
};

/** Alles, was die Plakette zum Zeichnen braucht - dieselben Werte wie `plaqueLook` im Web. */
export function plaqueLook(game: PlaqueGame, size: number = 24): PlaqueLook {
  const px = (PLAQUE_SIZES as number[]).includes(size) ? (size as PlaqueSize) : 24;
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
