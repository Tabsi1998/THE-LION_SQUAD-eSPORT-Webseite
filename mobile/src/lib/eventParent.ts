import { formatWhen } from "./format";

// Unter-Events (#2663) in der App - dieselben Wörter und dieselbe Rechnung wie im Web (frontend/src/lib/eventParent.js): ein
// Event gehört zu einem anderen, etwa die vereinsinterne LAN nach der öffentlichen Messe. Der Server schickt am Haupt-Event
// nur, was die Person sehen darf (`sub_events`), und am Unter-Event den Rückverweis (`parent_event`), wenn das Haupt-Event
// sichtbar ist (backend/services/event_parent.py). Fehlen die Felder (älterer Server), bleibt die Seite wie bisher.

/** Ein Unter-Event, wie es am Haupt-Event mitkommt. `access_link` nur, wenn die Person über den Speziallink hineinkommt. */
export type SubEvent = {
  id: string;
  slug?: string | null;
  name?: string | null;
  visibility?: string | null;
  status?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  location?: string | null;
  city?: string | null;
  is_online?: boolean | null;
  access_link?: unknown;
};

/** Der Rückverweis am Unter-Event. */
export type ParentEvent = { id: string; slug?: string | null; name?: string | null };

// Dieselben Wörter wie die Sichtbarkeit in der Verwaltung (`/events/meta`) und im Web: öffentliche tragen kein Schild.
const VISIBILITY_LABELS: Record<string, string> = {
  community: "Nur Community",
  members: "Nur Vereinsmitglieder",
  internal: "Nur intern",
};

/** Das Schild eines Unter-Events - öffentliche tragen keins. */
export function subEventLabel(visibility?: string | null): string {
  return VISIBILITY_LABELS[String(visibility || "")] || "";
}

/** Nur die Einträge, die sich öffnen lassen - eine kaputte Antwort (kein Array, Zeile ohne Kennung) zeigt nichts. */
export function subEventRows(items: unknown): SubEvent[] {
  return Array.isArray(items) ? items.filter((item): item is SubEvent => Boolean(item && typeof item === "object" && (item as SubEvent).id)) : [];
}

/** Der Ort in einer Zeile: Ort und Stadt, ohne Doppel; online ohne Ort heißt „Online“. */
export function subEventPlace(item?: Pick<SubEvent, "location" | "city" | "is_online"> | null): string {
  const parts: string[] = [];
  for (const part of [item?.location, item?.city]) {
    const clean = String(part || "").trim();
    if (clean && !parts.some((seen) => seen.toLowerCase().includes(clean.toLowerCase()))) parts.push(clean);
  }
  if (!parts.length && item?.is_online) return "Online";
  return parts.join(", ");
}

/**
 * Wohin das Antippen führt: das Unter-Event in der App - mit dem Zugang aus dem Speziallink, wenn die Person nur über ihn
 * hineinkommt (wie `subEventPath` im Web). Der Zugang bleibt Parameter des Screens, nie abgelegt.
 */
export function subEventParams(item: Pick<SubEvent, "id" | "slug" | "access_link">, access = ""): { id: string; access?: string } {
  const id = String(item.slug || item.id);
  return item.access_link && access ? { id, access } : { id };
}

/** Der Sprung zum Haupt-Event - ohne Kennung keiner. */
export function parentParams(parent?: ParentEvent | null): { id: string } | null {
  const id = String(parent?.slug || parent?.id || "");
  return parent?.name && id ? { id } : null;
}

const SPOKEN_DAYS: Record<string, string> = { Mo: "Montag", Di: "Dienstag", Mi: "Mittwoch", Do: "Donnerstag", Fr: "Freitag", Sa: "Samstag", So: "Sonntag" };

/** „Sa 5. Dezember · 18:00“ zum Vorlesen: „Samstag 5. Dezember, 18:00“ - heute und morgen bleiben, wie sie sind. */
export function spokenWhen(text: string): string {
  return text.replace(/^(Mo|Di|Mi|Do|Fr|Sa|So) /, (_, day: string) => `${SPOKEN_DAYS[day]} `).replace(" · ", ", ");
}

/** Die Zeile als ein Satz für den Bildschirmleser: „Private LAN-Party, Nur Vereinsmitglieder, Samstag 5. Dezember, 18:00, Messehalle“. */
export function subEventSpoken(item: SubEvent, { now = new Date() }: { now?: Date } = {}): string {
  const when = formatWhen(item.start_date, { now });
  return [item.name || "Event", subEventLabel(item.visibility), when ? spokenWhen(when) : "", subEventPlace(item)].filter(Boolean).join(", ");
}
