import { hashString } from "../seasons/rng";

/*
 * Platzhalter für Personen ohne Foto und Teams ohne Logo (#1319, Fabians Variante A): zwei Buchstaben auf einer ruhigen
 * Farbe. Dieselbe Rechnung steht im Web (frontend/src/lib/avatarPlaceholder.js) - die festen Beispiele in
 * avatarPlaceholder.test.ts und im Web müssen gleich bleiben, dann sieht jemand überall gleich aus.
 */

export type AvatarTone = { key: string; ink: string; from: string; to: string };

// Sechs ruhige Farben, keine gleicht einer Zustandsfarbe (kein reines Rot, kein Gold): Schrift und dunkler Verlauf.
export const AVATAR_TONES: AvatarTone[] = [
  { key: "cyan", ink: "#7DD3E8", from: "#123843", to: "#0C171B" },
  { key: "violett", ink: "#B9A6F2", from: "#2A2145", to: "#121019" },
  { key: "tuerkis", ink: "#6FD9C4", from: "#10352F", to: "#0B1615" },
  { key: "blau", ink: "#8DB4F5", from: "#17284A", to: "#0D121C" },
  { key: "rosa", ink: "#F0A6C8", from: "#3D1C2E", to: "#170E13" },
  { key: "sand", ink: "#DCC8A0", from: "#352D1E", to: "#15120D" },
];

// Wörter trennen Leerzeichen, Unterstrich, Punkt und Bindestrich; Emoji und Klammern am Wortanfang zählen nicht.
const SPLIT = /[\s_.-]+/;
const LEAD = /^[^\p{L}\p{N}]+/u;

function firstUpper(word: string): string {
  const first = [...word][0] || "";
  // „ß“ wird groß zu „SS“ - ein Buchstabe bleibt einer.
  return [...first.toUpperCase()][0] || "";
}

/**
 * Zwei Buchstaben: die Anfänge der ersten zwei Wörter („Neon Falke“ → NF), ein zusammengeschriebener Name zählt an
 * seinen Großbuchstaben als zwei Wörter („NeonFalke“ → NF), sonst die ersten zwei Zeichen („kiwi“ → KI). Ohne
 * Buchstaben oder Ziffern ein „?“.
 */
export function avatarInitials(name?: string | null): string {
  let words = String(name || "").trim().split(SPLIT).map((word) => word.replace(LEAD, "").replace(/[^\p{L}\p{N}]/gu, "")).filter(Boolean);
  if (words.length === 1) {
    const parts = words[0].replace(/(\p{Ll})(\p{Lu})/gu, "$1 $2").split(" ").filter(Boolean);
    if (parts.length > 1) words = parts;
  }
  if (!words.length) return "?";
  if (words.length === 1) return [...words[0]].slice(0, 2).map(firstUpper).join("");
  return firstUpper(words[0]) + firstUpper(words[1]);
}

/**
 * Die Farbe: aus der Konto-ID, damit sie beim Umbenennen bleibt; ohne Konto (Gast, Team ohne Logo) aus dem Namen -
 * klein geschrieben und ohne Ränder, damit „Kiwi “ und „kiwi“ gleich aussehen.
 */
export function avatarTone({ id, name }: { id?: string | null; name?: string | null } = {}): AvatarTone {
  const key = id ? `id:${id}` : `name:${String(name || "").trim().toLowerCase()}`;
  return AVATAR_TONES[hashString(key) % AVATAR_TONES.length];
}
