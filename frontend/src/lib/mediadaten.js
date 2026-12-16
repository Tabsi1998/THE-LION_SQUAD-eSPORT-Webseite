// Mediadaten-Blatt (#1956): Zeitraum, Schalter und Social-Zeilen - ohne React, damit es sich testen lässt.
import { viennaDay } from "@/lib/vienna";

export const PERIODS = [
  { key: "jahr", label: "Dieses Jahr" },
  { key: "vorjahr", label: "Letztes Jahr" },
  { key: "12monate", label: "Letzte 12 Monate" },
  { key: "frei", label: "Frei" },
];

export const SOCIAL_MAX = 8;
export const SOCIAL_FRESH_DAYS = 90;

/** Die Abfrage für Blatt, Vorschau und PDF - dieselben Werte, damit Vorschau und PDF gleich sind. */
export function periodParams({ preset, von, bis }) {
  if (preset === "frei") return { zeitraum: "frei", von, bis };
  return { zeitraum: preset || "jahr" };
}

/** Eine neue, leere Social-Zeile mit dem heutigen Wiener Tag. */
export function emptySocial(today = viennaDay(new Date())) {
  return { channel: "", followers: "", day: today };
}

/** Erscheint die Zeile auf dem Blatt? Ohne Kanal, ohne Zahl oder älter als 90 Tage nicht. */
export function socialState(row, today = viennaDay(new Date())) {
  if (!String(row?.channel || "").trim() || !(Number(row?.followers) > 0) || !row?.day) return "leer";
  const age = (Date.parse(`${today}T12:00:00Z`) - Date.parse(`${row.day}T12:00:00Z`)) / 86400000;
  if (age > SOCIAL_FRESH_DAYS) return "alt";
  if (age < 0) return "zukunft";
  return "ok";
}

/** Was gespeichert wird: nur die Auswahl, Follower als Zahl. */
export function settingsBody(settings) {
  return {
    intro: settings.intro || "",
    hidden: [...(settings.hidden || [])],
    contact_role: settings.contact_role || "",
    contact_email: settings.contact_email || "",
    social: (settings.social || []).slice(0, SOCIAL_MAX).map((row) => ({
      channel: String(row.channel || "").trim(), followers: Math.max(0, Math.floor(Number(row.followers) || 0)), day: row.day || "",
    })),
  };
}

export function toggleHidden(hidden, key, visible) {
  const next = new Set(hidden || []);
  if (visible) next.delete(key);
  else next.add(key);
  return [...next];
}
