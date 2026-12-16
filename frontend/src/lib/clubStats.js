// Statistik-Übersicht (#3090): Zeiträume, Zahlen und Stand der Quellen - ohne React, damit es sich testen lässt.
import { dayNoon, viennaDay } from "@/lib/vienna";

const DAY_MS = 24 * 60 * 60 * 1000;

export const RANGE_PRESETS = [
  { key: "7", label: "7 Tage", days: 7 },
  { key: "30", label: "30 Tage", days: 30 },
  { key: "90", label: "90 Tage", days: 90 },
  { key: "year", label: "Dieses Jahr" },
];

/** Der Tag `count` Kalendertage vor `day` („JJJJ-MM-TT“) - über den Mittag gerechnet, die Zeitumstellung stört so nicht. */
export function daysBefore(day, count) {
  return new Date(dayNoon(day).getTime() - count * DAY_MS).toISOString().slice(0, 10);
}

/** Von/bis für eine Vorgabe, bis einschließlich heute (Wiener Tag). */
export function presetRange(key, today = viennaDay(new Date())) {
  if (key === "year") return { von: `${today.slice(0, 4)}-01-01`, bis: today };
  const preset = RANGE_PRESETS.find((item) => item.key === key) || RANGE_PRESETS[1];
  return { von: daysBefore(today, preset.days - 1), bis: today };
}

export function formatCount(value) {
  if (value == null) return "–";
  return Number(value).toLocaleString("de-AT");
}

/** Anteil 0…1 als Prozent mit Komma; `digits` Nachkommastellen. */
export function formatPercent(value, digits = 1) {
  if (value == null || Number.isNaN(Number(value))) return "–";
  return `${(Number(value) * 100).toLocaleString("de-AT", { minimumFractionDigits: digits, maximumFractionDigits: digits })} %`;
}

export function formatPosition(value) {
  if (value == null) return "–";
  return Number(value).toLocaleString("de-AT", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

const STATES = {
  ok: { label: "Verbunden", tone: "ok" },
  error: { label: "Fehler", tone: "warn" },
  missing: { label: "Nicht eingerichtet", tone: "quiet" },
};

/** Stand einer externen Quelle für die Kachel; unbekannte Werte gelten als nicht eingerichtet. */
export function sourceState(status) {
  return STATES[status?.state] || STATES.missing;
}

/** Klickrate in Prozent - nur, wenn es Anzeigen gab. */
export function clickRate(clicks, views) {
  if (!views) return null;
  return clicks / views;
}
