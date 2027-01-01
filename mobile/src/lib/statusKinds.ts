// Zustands-Schilder (#1306, Fabians Variante C - gefüllt fürs Wichtige): dieselben zehn Arten wie das Schild der Website
// (StatusChip). Jede Art hat ein Symbol und ein Wort, die Farbe ist nie die einzige Information. Nur „Anmeldung offen“ und
// „Check-in offen“ sind gefüllt, „Läuft“ ist das einzige rote Schild. Die Werte sind eine Kopie von docs/status-kinds.json
// (die gemeinsame Quelle von Website und App) - statusKinds.test.ts hält beide gleich. Die App rät die Farbe damit nicht
// mehr aus dem Text.

import { roles } from "../theme";

export type StatusKindName = "soon" | "registration" | "checkin" | "free" | "live" | "joined" | "waiting" | "problem" | "done" | "cancelled";
export type StatusVariant = "quiet";
/** Das Aussehen einer Art wie in docs/status-kinds.json: Farbe als Rolle („live“) oder „rolle/0.xx“ mit Deckkraft. */
export type StatusKindLook = {
  label: string;
  icon: string;
  text: string;
  fill: string | null;
  border: string | null;
  borderStyle: "solid" | "dashed";
  filled?: boolean;
  pulse?: boolean;
  strike?: boolean;
};
type StateRow = [StatusKindName, string] | [StatusKindName, string, StatusVariant];

/** Die zehn Arten in fester Reihenfolge wie im Web (lib/statusKinds.js). */
export const STATUS_KIND_ORDER: StatusKindName[] = ["soon", "registration", "checkin", "free", "live", "joined", "waiting", "problem", "done", "cancelled"];

/** Farben außerhalb der Rollen (docs/category-colors.json): Weiß und die dunkle Schrift auf Grün. */
export const STATUS_COLORS = { white: "#FFFFFF", onOk: "#04140D", surface0: "#0A0A0A" } as const;

export const STATUS_KINDS: Record<StatusKindName, StatusKindLook> = {
  soon: { label: "Bald", icon: "clock", text: "white/0.88", fill: null, border: "white/0.24", borderStyle: "solid" },
  registration: { label: "Anmeldung offen", icon: "user-plus", text: "onOk", fill: "ok", border: "ok", borderStyle: "solid", filled: true },
  checkin: { label: "Check-in offen", icon: "circle-check", text: "onOk", fill: "ok", border: "ok", borderStyle: "solid", filled: true },
  free: { label: "Frei", icon: "plug", text: "ok", fill: null, border: "ok/0.6", borderStyle: "solid" },
  live: { label: "Läuft", icon: "live-dot", text: "white", fill: "live/0.16", border: "live/0.6", borderStyle: "solid", pulse: true },
  joined: { label: "Du bist dabei", icon: "check", text: "brand", fill: "brand/0.1", border: "brand/0.55", borderStyle: "solid" },
  waiting: { label: "Wartet", icon: "hourglass", text: "muted", fill: null, border: "white/0.3", borderStyle: "dashed" },
  problem: { label: "Problem", icon: "triangle-alert", text: "warn", fill: "warn/0.1", border: "warn/0.55", borderStyle: "solid" },
  done: { label: "Beendet", icon: "flag", text: "muted", fill: "white/0.06", border: null, borderStyle: "solid" },
  cancelled: { label: "Abgesagt", icon: "ban", text: "quiet", fill: "white/0.04", border: null, borderStyle: "solid", strike: true },
};

/** Ruhige Spielart (Fabian Nr. 303): eine fremde bestätigte Anmeldung - derselbe Haken, aber grau statt Cyan; Cyan heißt „du“. */
export const STATUS_VARIANTS: Record<StatusVariant, Partial<Record<StatusKindName, Pick<StatusKindLook, "text" | "fill" | "border" | "borderStyle">>>> = {
  quiet: {
    joined: { text: "muted", fill: "white/0.04", border: "white/0.24", borderStyle: "solid" },
  },
};

/** Jeder bekannte Zustand: [Art, Wort] oder [Art, Wort, Spielart] - ein Schlüssel heißt überall dasselbe. */
export const STATUS_STATES: Record<string, StateRow> = {
  draft: ["waiting", "Entwurf"],
  scheduled: ["soon", "Angekündigt"],
  announced: ["soon", "Angekündigt"],
  upcoming: ["soon", "Bald"],
  registration_pending: ["soon", "Anmeldung öffnet"],
  registration_open: ["registration", "Anmeldung offen"],
  registration_closed: ["soon", "Anmeldung geschlossen"],
  check_in: ["checkin", "Check-in offen"],
  checkin_open: ["checkin", "Check-in offen"],
  live: ["live", "Läuft"],
  in_progress: ["live", "Läuft"],
  running: ["live", "Läuft"],
  active: ["live", "Läuft"],
  day_break: ["waiting", "Pause"],
  paused: ["waiting", "Pausiert"],
  completed: ["done", "Beendet"],
  results_published: ["done", "Ergebnisse da"],
  archived: ["done", "Archiviert"],
  cancelled: ["cancelled", "Abgesagt"],
  preview: ["waiting", "Vorschau"],
  pending: ["waiting", "Ausstehend"],
  ready: ["soon", "Bereit"],
  waiting_result: ["waiting", "Wartet auf Ergebnis"],
  disputed: ["problem", "Klärung"],
  forfeit: ["done", "Wertung"],
  bye: ["done", "Freilos"],
  approved: ["joined", "Bestätigt", "quiet"],
  registered: ["joined", "Angemeldet", "quiet"],
  checked_in: ["joined", "Eingecheckt", "quiet"],
  waitlist: ["waiting", "Warteliste"],
  waitlisted: ["waiting", "Warteliste"],
  rejected: ["cancelled", "Abgelehnt"],
  declined: ["cancelled", "Abgelehnt"],
  no_show: ["cancelled", "Nicht erschienen"],
  withdrawn: ["cancelled", "Ausgetreten"],
  disqualified: ["cancelled", "Disqualifiziert"],
  free: ["free", "Frei"],
  busy: ["live", "Belegt"],
  in_use: ["live", "Belegt"],
  broken: ["problem", "Defekt"],
  reserved: ["waiting", "Reserviert"],
  crossplay: ["joined", "Crossplay", "quiet"],
  start_right_forecast: ["soon", "Prognose"],
  start_right_confirmed: ["joined", "Automatisch dabei", "quiet"],
  start_right_offered: ["waiting", "Zusage offen"],
  start_right_accepted: ["joined", "Zugesagt", "quiet"],
  start_right_participating: ["joined", "Spielt mit", "quiet"],
  start_right_declined: ["cancelled", "Abgemeldet"],
  start_right_expired: ["cancelled", "Verfallen"],
  start_right_revoked: ["cancelled", "Zurückgenommen"],
  start_right_rejected: ["cancelled", "Abgelehnt"],
  start_right_waitlist: ["waiting", "Warteliste"],
  id_locked: ["joined", "Festgehalten", "quiet"],
  id_pending: ["waiting", "Im Profil"],
  id_missing: ["problem", "Fehlt"],
  id_late: ["problem", "Wartet auf Freigabe"],
  id_format: ["problem", "Format passt nicht"],
  id_taken: ["problem", "ID schon vergeben"],
  id_banned: ["problem", "Gesperrt"],
  id_sanctioned: ["problem", "Spielsperre"],
  id_free: ["joined", "Keine Pflicht-ID", "quiet"],
  zone_up: ["done", "Steigt auf"],
  zone_down: ["done", "Steigt ab"],
  zone_tie: ["problem", "Gleichstand"],
  zone_stays: ["done", "Bleibt"],
  incident_proposed: ["waiting", "Wartet auf Antwort"],
  incident_agreed: ["joined", "Einig", "quiet"],
  incident_in_review: ["problem", "In Klärung"],
  incident_decided: ["done", "Entschieden"],
  incident_withdrawn: ["cancelled", "Zurückgezogen"],
  incident_closed: ["done", "Geschlossen"],
  map_clarification: ["problem", "In Klärung"],
  map_surplus: ["done", "Zählt nicht"],
  version_active: ["joined", "Gilt", "quiet"],
  version_replaced: ["done", "Ersetzt"],
  decision_void: ["done", "Gilt nicht mehr"],
  close_closed: ["done", "Abgeschlossen"],
  close_ready: ["soon", "Bereit zum Abschluss"],
  close_blocked: ["problem", "Offen"],
  postseason_waiting: ["waiting", "Wartet"],
  postseason_ready: ["soon", "Bereit zum Anlegen"],
  postseason_created: ["soon", "Angelegt"],
  postseason_closed: ["done", "Abgeschlossen"],
  postseason_none: ["done", "Keine Playoffs"],
  sanction_provisional: ["waiting", "Vorläufig"],
  sanction_active: ["problem", "Gilt"],
  sanction_served: ["done", "Abgelaufen"],
  sanction_revoked: ["cancelled", "Widerrufen"],
  procedure_open: ["problem", "Offen"],
  procedure_withdrawn: ["cancelled", "Zurückgezogen"],
  procedure_decided: ["done", "Entschieden"],
  report_open: ["problem", "Offen"],
  report_reviewing: ["waiting", "In Prüfung"],
  report_justified: ["done", "Berechtigt"],
  report_resolved: ["done", "Erledigt"],
  report_dismissed: ["cancelled", "Verworfen"],
  billing_pending: ["waiting", "Neu"],
  billing_waiting_write_access: ["waiting", "Schreibzugriff fehlt"],
  billing_waiting_link: ["waiting", "Geschäftspartner fehlt"],
  billing_waiting_review: ["problem", "Zuordnung prüfen"],
  billing_ready: ["soon", "Bereit"],
  billing_held: ["waiting", "Wartet auf Freigabe"],
  billing_invoiced: ["done", "Rechnung angelegt"],
  billing_cancelled: ["cancelled", "Storniert"],
  billing_failed: ["problem", "Gescheitert"],
  payment_draft: ["waiting", "Entwurf"],
  payment_validated: ["waiting", "Freigegeben"],
  payment_open: ["waiting", "Offen"],
  payment_partial: ["waiting", "Teilweise bezahlt"],
  payment_paid: ["done", "Bezahlt"],
  payment_paid_reduced: ["done", "Bezahlt mit Abzug"],
  payment_overdue: ["problem", "Überfällig"],
  payment_overpaid: ["problem", "Überzahlung"],
  payment_credited: ["done", "Gutgeschrieben"],
  payment_abandoned: ["cancelled", "Aufgegeben"],
  access_active: ["joined", "Aktiv", "quiet"],
  access_revoked: ["cancelled", "Deaktiviert"],
  access_expired: ["done", "Abgelaufen"],
  access_exhausted: ["done", "Limit erreicht"],};

/** Die eigene Anmeldung („Dein Stand“, Startseite): dieselben Arten, Wörter in der Du-Form. */
export const OWN_STATUS_STATES: Record<string, StateRow> = {
  approved: ["joined", "Du bist dabei"],
  registered: ["joined", "Du bist dabei"],
  checked_in: ["joined", "Eingecheckt"],
  pending: ["waiting", "Wartet auf Freigabe"],
  cancelled: ["cancelled", "Abgemeldet"],
};

/** Der eigene Stand als Schild, wenn das Wort vom Server kommt: Warteliste und Anfrage warten, Gefahrenes und Erledigtes
 *  ist vorbei, alles andere heißt „du bist dabei“. */
export const OWN_BADGE_KINDS: Record<string, StatusKindName> = {
  waitlist: "waiting",
  waitlisted: "waiting",
  pending: "waiting",
  requested: "waiting",
  driven: "done",
  done: "done",
};

/** Zustände, die „Läuft“ zeigen, deren Punkt aber still steht: eine Saison läuft Monate, ein Puls hieße „gerade jetzt“. */
export const STILL_STATES = ["active"];

export type ResolvedStatus = { kind: StatusKindName; word: string; known: boolean; pulse: boolean; variant: StatusVariant | null };

/** Ein unbekannter Zustand zeigt nie den Rohwert: ruhig, mit dem Wort der Stelle oder „Unbekannt“. */
export const UNKNOWN_STATUS: ResolvedStatus = { kind: "waiting", word: "Unbekannt", known: false, pulse: false, variant: null };

const normalize = (status?: string | null) => String(status ?? "").trim().toLowerCase();
const has = (table: object, key: string) => Object.prototype.hasOwnProperty.call(table, key);

/** Art und Wort zu einem Zustand wie `statusKind` im Web. `own` nimmt die Du-Form der eigenen Anmeldung. */
export function statusKind(status?: string | null, { own = false }: { own?: boolean } = {}): ResolvedStatus {
  const key = normalize(status);
  const hit = (own && has(OWN_STATUS_STATES, key) && OWN_STATUS_STATES[key]) || (has(STATUS_STATES, key) ? STATUS_STATES[key] : null);
  if (!hit) return { ...UNKNOWN_STATUS };
  return {
    kind: hit[0],
    word: hit[1],
    known: true,
    variant: hit[2] || null,
    pulse: Boolean(STATUS_KINDS[hit[0]].pulse) && !STILL_STATES.includes(key),
  };
}

/** Die Art zum eigenen Stand (siehe OWN_BADGE_KINDS), sonst „joined“. */
export function ownBadgeKind(state?: string | null): StatusKindName {
  const key = normalize(state);
  return has(OWN_BADGE_KINDS, key) ? OWN_BADGE_KINDS[key] : "joined";
}

/** Ist das eine der zehn Arten? */
export function isStatusKind(value?: string | null): value is StatusKindName {
  return has(STATUS_KINDS, String(value || ""));
}

const ROLE_COLORS: Record<string, string> = { ...roles, ...STATUS_COLORS };

/** Eine Farbe aus der Tabelle („live“, „white/0.88“) als Farbwert für React Native; ohne Farbe durchsichtig. */
export function statusColor(value?: string | null): string {
  if (!value) return "transparent";
  const [role, alpha] = value.split("/");
  const hex = ROLE_COLORS[role];
  if (!hex) return "transparent";
  if (alpha === undefined) return hex;
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${Number(alpha)})`;
}

/** Das Aussehen einer Art, mit Spielart: Schrift-, Flächen- und Rahmenfarbe als Farbwerte. */
export function statusLook(kind: StatusKindName, variant?: StatusVariant | null) {
  const base = STATUS_KINDS[kind];
  const look = { ...base, ...((variant && STATUS_VARIANTS[variant]?.[kind]) || {}) };
  return {
    ...look,
    textColor: statusColor(look.text),
    fillColor: statusColor(look.fill),
    borderColor: statusColor(look.border),
  };
}
