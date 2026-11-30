import type { EventLocation } from "../types";
import { formatWhen } from "./format";
import { viennaDay, viennaTime } from "./vienna";

// Standorte mit Plänen A/B/C (#2636) in der App - dieselben Wörter und Regeln wie im Web (frontend/src/lib/eventSites.js,
// components/tls/EventSites.jsx und EventSiteChoice.jsx). Was gilt, rechnet der Server (services/event_sites.py): welcher
// Plan gerade gilt, ob er festgelegt ist, welcher Standort ausfällt und die Zeit des Events. Die App zeigt es nur.

type TimedItem = { start_date?: string | null; end_date?: string | null };

/** „Rodeln“ - ohne Namen „Standort 2“. */
export function siteLabel(site: Pick<EventLocation, "label" | "name"> | null | undefined, index = 0): string {
  return String(site?.label || site?.name || "").trim() || `Standort ${index + 1}`;
}

function clockOf(value: string): string {
  return viennaTime(value, { hour: "2-digit", minute: "2-digit" });
}

/** „heute 14:00 – 17:00“ bzw. mit Tag, wenn der Standort an einem anderen Tag endet. */
export function siteTimeLine(item: TimedItem | null | undefined, { now = new Date() }: { now?: Date } = {}): string {
  if (!item?.start_date) return "";
  const start = formatWhen(item.start_date, { now });
  if (!item.end_date) return start;
  const end = viennaDay(item.start_date) === viennaDay(item.end_date) ? clockOf(item.end_date) : formatWhen(item.end_date, { now });
  return `${start} – ${end}`;
}

/** Die Standorte, die stattfinden. */
export function activeSites(sites: EventLocation[] | null | undefined): EventLocation[] {
  return (sites || []).filter((site) => site && !site.cancelled);
}

/** Zeigt die Seite den Ablauf? Sobald ein Standort Pläne hat oder abgesagt ist - sonst bleibt alles wie bisher (#203). */
export function showsSchedule(sites: EventLocation[] | null | undefined): boolean {
  return (sites || []).some((site) => Boolean(site?.has_plans || site?.cancelled));
}

/** Was ein Standort mit Plänen gerade sagt: „Plan B gilt“, „Plan A · noch offen“, „fällt aus“. */
export function siteStateText(site: EventLocation | null | undefined): string {
  if (!site) return "";
  if (site.cancelled) return "fällt aus";
  if (!site.has_plans) return "";
  const plan = (site.plans || []).find((item) => item.key === site.current_plan);
  if (!plan) return "";
  if (site.decided) return site.chosen_by === "poll" ? `${plan.label} gilt (abgestimmt)` : `${plan.label} gilt`;
  return `${plan.label} · noch offen`;
}

export type SiteChip = { kind: "cancelled" | "decided" | "open"; label: string };

/** Das Schild beim Standort - wie `stateChip` im Web. */
export function siteChip(site: EventLocation | null | undefined): SiteChip | null {
  if (!site) return null;
  if (site.cancelled) return { kind: "cancelled", label: "Fällt aus" };
  if (!site.has_plans) return null;
  const label = siteStateText(site);
  if (!label) return null;
  return site.decided ? { kind: "decided", label } : { kind: "open", label };
}

/** Der Satz bei einem abgesagten Standort: „Fällt aus: Lift zu“ - ohne die Vorsilbe, die der Server bei „alle Pläne“ setzt. */
export function siteCancelText(site: EventLocation | null | undefined): string {
  const reason = String(site?.cancel_reason || "").replace(/^Alle Pläne abgesagt: /, "").trim();
  return reason ? `Fällt aus: ${reason}` : "Fällt aus.";
}

/** Ort unter dem Namen: der Ort, der gerade gilt (mit Plänen der Name des Plans), und die Adresse. */
export function siteWhere(site: EventLocation | null | undefined): string {
  if (!site) return "";
  const place = site.place_name && site.place_name !== site.name ? site.place_name : "";
  return [place, site.address_line].filter(Boolean).join(" · ");
}

/**
 * Über der Abstimmung eines Standorts: wer abstimmen kann. Nur, wenn die Abstimmung nichts weiter verlangt - bei „nur die
 * Angemeldeten“ (`voters: "registered"`, Vorgabe des Servers) heißt das genau: angemeldet und bei diesem Standort dabei.
 * Stimmen auch Begleitpersonen ab (nur mit eigenem Konto) oder fehlt die Angabe, steht kein Satz da - dann sagt der Grund
 * des Servers (`reason_text`), warum jemand nicht abstimmen kann.
 */
export function sitePollHint(site: EventLocation | null | undefined, index = 0, poll?: { voters?: string | null } | null): string {
  if (poll?.voters !== "registered") return "";
  return `Abstimmen können alle, die bei ${siteLabel(site, index)} dabei sind.`;
}

/** „Nur zu: Silvesterparty“ - die Standorte, zu denen eine Anmeldung kommt. Leer, wenn sie überall dabei ist. */
export function attendingText(sites: EventLocation[] | null | undefined, skipped: string[] | null | undefined): string {
  const out = new Set(skipped || []);
  const list = activeSites(sites);
  if (!out.size || list.length < 2) return "";
  const names = list.filter((site) => !out.has(String(site.key || ""))).map((site) => siteLabel(site));
  return names.length ? `Nur zu: ${names.join(", ")}` : "";
}

/** Fragt die Anmeldung „Wo bist du dabei?“ Nur bei mindestens zwei Standorten, die stattfinden. */
export function offersSiteChoice(sites: EventLocation[] | null | undefined): boolean {
  return activeSites(sites).filter((site) => site.key).length >= 2;
}

/**
 * Einen Standort an- oder abwählen - die neue Liste der abgewählten Standorte. Mindestens einer bleibt: Den letzten
 * gewählten abzuwählen geht nicht (dann `null`, nichts ändert sich).
 */
export function toggleSite(sites: EventLocation[] | null | undefined, skipped: string[] | null | undefined, key: string, on: boolean): string[] | null {
  const list = activeSites(sites).filter((site) => site.key);
  const next = new Set(skipped || []);
  if (on) next.delete(key);
  else next.add(key);
  if (list.every((site) => next.has(String(site.key)))) return null;
  return list.filter((site) => next.has(String(site.key))).map((site) => String(site.key));
}

/**
 * Was die Anmeldung als `skipped_locations` schickt: nur Standorte, die gerade stattfinden, und nur, solange es etwas zu
 * wählen gibt. Wurde nach dem Abwählen ein Standort abgesagt (die Seite lädt neu, die Auswahl bleibt), fiele sonst eine
 * Liste an, die der Server ablehnt („nur ein Standort“) - und im Formular wäre nichts mehr zu ändern. Bliebe kein
 * Standort übrig, gilt die Anmeldung für alle.
 */
export function skippedPayload(sites: EventLocation[] | null | undefined, skipped: string[] | null | undefined): string[] {
  if (!offersSiteChoice(sites)) return [];
  const active = activeSites(sites).filter((site) => site.key).map((site) => String(site.key));
  const kept = (skipped || []).filter((key) => active.includes(key));
  return kept.length >= active.length ? [] : kept;
}

/** Haben sich die abgewählten Standorte geändert? Reihenfolge zählt nicht. */
export function skippedChanged(a: string[] | null | undefined, b: string[] | null | undefined): boolean {
  return [...(a || [])].sort().join("|") !== [...(b || [])].sort().join("|");
}
