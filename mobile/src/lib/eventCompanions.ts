import type { EventCompanion, EventRegistration } from "../types";

// Begleitpersonen mit Namen (#2615) in der App - dieselben Wörter und Regeln wie im Web (frontend/src/lib/eventCompanions.js).
// Der Server prüft alles noch einmal (Name Pflicht, Höchstzahl, Plätze) und hält `companion_count` gleich der Länge der Liste.

export const COMPANION_NAME_MAX = 80;
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Rechtstext (#2615), freigegeben von Fabian am 29.11.2026 - wörtlich aus dem Web (lib/eventCompanions.js), im Wortlaut
// nur mit seiner Freigabe ändern. Er steht als Hinweis unter den Feldern für Begleitpersonen (kein Pflicht-Haken). Ein
// Test hält ihn gleich mit dem Web.
export const COMPANION_PRIVACY_NOTICE =
  "Du gibst hier Daten anderer Personen an uns weiter. Trag Namen und E-Mail-Adresse nur ein, wenn deine Begleitung " +
  "davon weiß und einverstanden ist. Wir nutzen die Angaben nur für dieses Event – für Einlass, Platzzahl, ihren " +
  "persönlichen Link und Abstimmungen. Sehen kann sie nur die Turnierleitung, öffentlich stehen sie nirgends. Nach dem " +
  "Event löschen wir sie nach unserer Aufbewahrungsfrist.";

export type CompanionRow = { key: string; id: string; name: string; email: string };

let nextKey = 0;
const newKey = () => `neu-${(nextKey += 1)}`;

/** Eine leere Zeile für eine neue Begleitperson. */
export function emptyCompanion(): CompanionRow {
  return { key: newKey(), id: "", name: "", email: "" };
}

/**
 * Die Zeilen des Formulars aus der eigenen Anmeldung: mit Namen die Liste; eine ältere Anmeldung (nur eine Zahl) bekommt
 * so viele leere Zeilen, wie Begleitpersonen gezählt sind - erst mit Namen wird daraus eine Liste.
 */
export function companionRows(own?: EventRegistration | null): CompanionRow[] {
  if (Array.isArray(own?.companions)) {
    return own.companions.map((item) => ({ key: item.id || newKey(), id: item.id || "", name: item.name || "", email: item.email || "" }));
  }
  const count = Math.max(0, Number(own?.companion_count) || 0);
  return Array.from({ length: count }, emptyCompanion);
}

/** Was am Formular fehlt - leer, wenn alles passt. */
export function companionRowsError(rows: CompanionRow[], max = 0): string {
  const list = Array.isArray(rows) ? rows : [];
  if (list.length > max) return `Maximal ${max} Begleitperson${max === 1 ? "" : "en"} pro Anmeldung.`;
  const empty = list.findIndex((row) => !String(row.name || "").trim());
  if (empty >= 0) return `Begleitperson ${empty + 1}: Bitte einen Namen eingeben.`;
  const long = list.findIndex((row) => String(row.name || "").trim().length > COMPANION_NAME_MAX);
  if (long >= 0) return `Begleitperson ${long + 1}: höchstens ${COMPANION_NAME_MAX} Zeichen beim Namen.`;
  const mail = list.findIndex((row) => String(row.email || "").trim() && !EMAIL.test(String(row.email).trim()));
  if (mail >= 0) return `Begleitperson ${mail + 1}: Diese E-Mail-Adresse stimmt nicht.`;
  return "";
}

export type CompanionPayload = { id?: string; name: string; email?: string };

/** Die Liste, wie der Server sie nimmt: bekannte mit Kennung, neue ohne; leere Mail fällt weg. */
export function companionsPayload(rows: CompanionRow[]): CompanionPayload[] {
  return (Array.isArray(rows) ? rows : []).map((row) => {
    const email = String(row.email || "").trim();
    return { ...(row.id ? { id: row.id } : {}), name: String(row.name || "").trim(), ...(email ? { email } : {}) };
  });
}

/** Hat sich an der Liste etwas geändert? (Eine ältere Anmeldung ohne Namen gilt als geändert, sobald Namen dastehen.) */
export function companionsChanged(rows: CompanionRow[], own?: EventRegistration | null): boolean {
  const before = companionsPayload(companionRows(own));
  const after = companionsPayload(rows);
  if (!Array.isArray(own?.companions)) return after.some((row) => row.name) || after.length !== before.length;
  return JSON.stringify(before) !== JSON.stringify(after);
}

/** „Gast Anna, Gast Ben“ - für die Teilnehmerliste der Verwaltung. */
export function companionNamesText(list?: Array<{ name?: string | null }> | null): string {
  return (Array.isArray(list) ? list : []).map((item) => item?.name).filter(Boolean).join(", ");
}

/** Der Stand einer Begleitung in einem kurzen Satz für die anmeldende Person. */
export function companionStateText(companion?: EventCompanion | null): string {
  if (companion?.account_linked) return "Konto verknüpft";
  if (companion?.has_link) return companion.invited_at ? "Link per Mail geschickt" : "Link erstellt";
  return "Noch kein Link";
}

/** Was die Begleitung über sich liest (EventCompanionAccess im Web). */
export const COMPANION_STATUS_TEXT: Record<string, string> = {
  registered: "Du bist als Begleitung dabei",
  checked_in: "Du bist als Begleitung dabei",
  waitlist: "Die Anmeldung steht auf der Warteliste",
};
