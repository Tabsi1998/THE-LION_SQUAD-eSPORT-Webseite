import { formatClock, formatWhen } from "@/lib/datetime";
import { gameLabel } from "@/lib/gameLabels";
import { minimumFact } from "@/lib/eventMinimum";
import { offerSummary } from "@/lib/pricing";
import { formatTournamentDisplay } from "@/lib/tournamentLabels";
import { viennaDay } from "@/lib/vienna";

// Die Event-Seite als Startpunkt (#1183), Kopf mit Bild (#1273) und Fakten-Kasten (#1346) - die Rechnung ohne React.
// Dieselbe Reihenfolge und dieselben Wörter stehen für die App in mobile/src/lib/eventPage.ts.

/** Die Abschnitte in fester Reihenfolge - in Website und App gleich. */
export const EVENT_SECTIONS = ["yours", "whatson", "live", "photos", "news", "infos", "sponsors"];

/** Die feste Liste der Highlight-Symbole (Server: services/event_facts.HIGHLIGHT_ICONS) mit ihrem Wort. */
export const HIGHLIGHT_ICONS = {
  gamepad: "Zocken",
  trophy: "Turnier",
  flag: "Rennen",
  monitor: "Stationen",
  vr: "Virtual Reality",
  retro: "Retro",
  music: "Musik",
  food: "Essen",
  drink: "Getränke",
  wifi: "WLAN",
  gift: "Preise",
  users: "Treffen",
  camera: "Fotos",
  star: "Besonderes",
};

const VISIBILITY_CHIPS = {
  public: "Öffentlich",
  community: "Nur Community",
  members: "Nur Mitglieder",
  internal: "Intern",
};

/** Das Schild zur Sichtbarkeit - auf Deutsch (#1273). */
export function visibilityChip(visibility) {
  return VISIBILITY_CHIPS[visibility || "public"] || "";
}

/** Route planen: am Handy öffnet das die Karten-App, am PC Google Maps (#1346, die Anfahrt baut #1262). */
export function routeUrl(query) {
  const clean = String(query || "").trim();
  return clean ? `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(clean)}` : "";
}

/** Eintritt beim fremden Veranstalter (#1689): ohne Angabe „noch nicht bekannt“ - nie „frei“ aus Altdaten. */
export function externalEntry(event) {
  if (event?.owned_by_club !== false) return null;
  const entry = event.external_entry;
  return entry && ["free", "paid", "unknown"].includes(entry.mode) ? entry : { mode: "unknown" };
}

/**
 * Die Zeile „Eintritt“ (#1346, #1689): eigene Events aus der Abrechnung (sonst „frei“), fremde Events mit der Angabe des
 * Veranstalters und dem Zusatz „Tickets beim Veranstalter“; ``ticket`` ist der Link für den Knopf „Tickets kaufen“.
 */
export function entryFact(event) {
  const external = externalEntry(event);
  if (!external) {
    const paid = Boolean(event?.offer?.enabled);
    return { key: "entry", label: "Eintritt", title: paid ? offerSummary(event.offer, 1) : "frei", free: !paid, lines: [] };
  }
  if (external.mode === "unknown") return { key: "entry", label: "Eintritt", title: "noch nicht bekannt", free: false, lines: [] };
  const free = external.mode === "free";
  const lines = [external.note, external.ticket_url || !free ? "Tickets beim Veranstalter" : ""].filter(Boolean);
  return {
    key: "entry", label: "Eintritt", title: free ? "frei" : external.price || "kostenpflichtig", free, lines,
    ticket: external.ticket_url || "", ticketLabel: free ? "Ticket holen" : "Tickets kaufen",
  };
}

/** Schild an der Event-Karte (#1689): „ab 12 €“ bzw. „frei“ beim fremden Veranstalter; leer, solange unbekannt. */
export function entryChip(event) {
  const external = externalEntry(event);
  if (!external || external.mode === "unknown") return "";
  return external.mode === "free" ? "frei" : external.price || "kostenpflichtig";
}

function addressLine(event) {
  const cityLine = [event?.postal_code, event?.city].filter(Boolean).join(" ");
  return [event?.address, cityLine].filter(Boolean).join(", ");
}

function endClock(start, end) {
  if (!start || !end) return "";
  return viennaDay(start) === viennaDay(end) ? formatClock(end) : formatWhen(end);
}

/**
 * Was im Fakten-Kasten steht (#1346): Wann (Zeitraum, je Tag die Uhrzeit), Wo (Ort, Adresse, Route), Eintritt (aus den
 * Preisen, sonst „frei“; beim fremden Veranstalter seine Angabe, #1689) und Mitbringen. Ohne Angabe fällt eine Zeile
 * weg - nie „unbekannt“; nur der Eintritt beim fremden Veranstalter sagt ehrlich „noch nicht bekannt“.
 */
export function eventFacts(event, { now = new Date(), over = false } = {}) {
  if (!event) return [];
  const rows = [];
  const schedule = event.schedule;
  if (schedule?.multi_day && schedule.days?.length) {
    rows.push({
      key: "when", label: "Wann", title: schedule.range_label || schedule.label,
      lines: schedule.days.map((day) => `${day.label} · ${day.time_label}`),
    });
  } else if (event.start_date) {
    const end = endClock(event.start_date, event.end_date);
    rows.push({ key: "when", label: "Wann", title: `${formatWhen(event.start_date, { now })}${end ? ` – ${end}` : ""}`, lines: [] });
  }
  // Abgesagte Standorte (#2636) zählen nicht mit - sie stehen durchgestrichen im Ablauf.
  const places = (event.locations || []).filter((place) => !place?.cancelled);
  if (places.length > 1) {
    rows.push({ key: "where", label: "Wo", title: `${places.length} Standorte`, lines: places.map((place) => {
      const name = place.name || place.address_line;
      // Mit Plänen (#2636): der Ort, der gerade gilt, steht dahinter.
      return place.has_plans && place.place_name && place.place_name !== place.name ? `${name}: ${place.place_name}` : name;
    }).filter(Boolean) });
  } else if (event.is_online && !event.is_hybrid) {
    rows.push({ key: "where", label: "Wo", title: "Online", lines: [] });
  } else {
    const place = places[0];
    // Ein Standort mit Plänen (#2636): sein geltender Plan ist der Ort.
    const name = (place?.has_plans ? place.place_name : place?.name) || event.location || event.city || "";
    const address = place?.address_line || addressLine(event);
    const query = place?.map_query || event.map_query || address || name;
    if (name || address) {
      const lines = name && address && address !== name ? [address] : [];
      // Plan A/B/C (#2613): welcher Plan gerade gilt, mit seinem Hinweis.
      const plan = event.place_plan;
      if (plan?.label && Number(plan.total) > 1) lines.push(`${plan.label} aktiv${plan.note ? ` · ${plan.note}` : ""}`);
      if (place?.has_plans) {
        const current = (place.plans || []).find((item) => item.key === place.current_plan);
        if (current) lines.push(`${current.label} ${place.decided ? "gilt" : "– noch offen"}${current.note ? ` · ${current.note}` : ""}`);
      }
      rows.push({ key: "where", label: "Wo", title: name || address, lines, route: routeUrl(query), hybrid: Boolean(event.is_hybrid) });
    }
  }
  rows.push(entryFact(event));
  // Mindestanzahl bis zu einer Frist (#2614): nur, wenn eingestellt und sichtbar geschaltet.
  const minimum = minimumFact(event, { now, over });
  if (minimum) rows.push(minimum);
  const bring = (event.bring_along || []).filter(Boolean);
  if (bring.length) rows.push({ key: "bring", label: "Mitbringen", title: bring[0], lines: bring.slice(1) });
  return rows;
}

export function clock(value) {
  return value ? formatClock(value) : "";
}

export function weekdayClock(value) {
  if (!value) return "";
  const weekday = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"][new Date(`${viennaDay(value)}T12:00:00Z`).getUTCDay()];
  return `${weekday} ${clock(value)}`;
}

const OPEN_STATES = new Set(["registration_open"]);

/**
 * Die Zeilen „Was läuft beim Event“ (#1183): jedes Turnier und jede Fast Lap nach Beginn - mit Tag-Etikett („Tag 2“)
 * und Uhrzeit, Spielart und dem eigenen Stand. Eintägige Events zeigen nur die Uhrzeit. „Anmelden“ steht nur, wenn die
 * Anmeldung offen ist und die Person noch nicht dabei ist.
 */
export function whatsOnRows(event) {
  const multi = Boolean(event?.schedule?.multi_day);
  const rows = [
    ...(event?.tournaments || []).map((item) => ({ kind: "tournament", item })),
    ...(event?.f1_challenges || []).map((item) => ({ kind: "fastlap", item })),
  ].map(({ kind, item }) => {
    const team = kind === "tournament" && (item.team_mode || "solo") !== "solo";
    const state = item.public_phase?.state || item.status;
    const mine = item.my_status || null;
    return {
      kind,
      id: item.id,
      title: item.title || (kind === "fastlap" ? "Fast Lap" : "Turnier"),
      path: `/${kind === "fastlap" ? "fastlap" : "tournaments"}/${item.slug || item.id}`,
      start: item.start_date || null,
      dayLabel: multi && item.event_day ? `Tag ${item.event_day.index}` : "",
      timeLabel: multi ? weekdayClock(item.start_date) : clock(item.start_date),
      mode: kind === "fastlap" ? "Bestzeit fahren" : team ? "Team" : "Einzel",
      detail: kind === "tournament" ? [item.game ? gameLabel(item.game) : item.game_name, item.format ? formatTournamentDisplay(item) : ""].filter(Boolean).join(" · ") : "",
      mine: mine ? { state: mine.state || null, label: mine.label, team: mine.team_name || null } : null,
      action: !mine && kind === "tournament" && OPEN_STATES.has(state) ? "register" : null,
      phase: item.public_phase || null,
      status: item.status,
      accessLink: Boolean(item.access_link),
    };
  });
  return rows.sort((a, b) => String(a.start || "9999").localeCompare(String(b.start || "9999")) || a.title.localeCompare(b.title));
}

/** Reiter der Seite (#1183): „Übersicht“, dazu „Live“, solange etwas läuft oder kommt und es Turniere/Fast Laps gibt. */
export function eventTabs(event, { over = false } = {}) {
  const tabs = [{ key: "overview", label: "Übersicht" }];
  if (!over && ((event?.tournaments || []).length || (event?.f1_challenges || []).length)) tabs.push({ key: "live", label: "Live" });
  return tabs;
}

// Emoji am Anfang eines Zwischentitels (#1346): steht seit #1308 zentral in lib/headingEmoji.js - gilt für jeden Lesetext.
export { stripHeadingEmoji } from "@/lib/headingEmoji";

function plain(text) {
  return String(text || "")
    .replace(/\p{Extended_Pictographic}|\u200d|\ufe0f/gu, "")
    .replace(/[#*_`>[\]()!]/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .toLowerCase();
}

/** Abgesagt (#2118): der Satz unter „Event abgesagt“ - für die Person, deren Anmeldung mit dem Event storniert wurde,
 * mit dem Hinweis zum Kostenbeitrag. ``null``, solange das Event nicht abgesagt ist. */
export function cancelledNotice(event) {
  if (event?.status !== "cancelled") return null;
  // Grund der Absage (#2614): steht vorne, wenn die Verwaltung einen angegeben hat.
  const reason = String(event.cancel_reason || "").trim();
  const why = reason ? `Grund: ${reason} ` : "";
  const own = event.own_registration;
  if (own?.cancelled_with_event) {
    return why + (own.price
      ? "Deine Anmeldung wurde mit der Absage storniert. Ein offener Kostenbeitrag wird nicht verrechnet; wurde schon eine Rechnung gestellt, meldet sich der Verein bei dir."
      : "Deine Anmeldung wurde mit der Absage storniert.");
  }
  return `${why}Dieses Event findet nicht statt.`;
}

/** Warnung in der Verwaltung (#1273): die Beschreibung beginnt mit dem Titel (oft als Überschrift mit Emoji). */
export function descriptionEchoesTitle(name, description) {
  const title = plain(name);
  if (title.length < 3) return false;
  return plain(description).startsWith(title);
}
