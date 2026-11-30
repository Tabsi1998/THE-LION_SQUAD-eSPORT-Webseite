// Unter-Events (#2663): ein Event gehört zu einem anderen - etwa die vereinsinterne LAN nach der öffentlichen Messe.
// Der Server schickt am Haupt-Event nur, was die Person sehen darf (`sub_events`), und am Unter-Event den Rückverweis
// (`parent_event`), wenn das Haupt-Event sichtbar ist. Hier stehen nur Wörter und die Auswahl der Verwaltung.

// Dieselben Wörter wie die Sichtbarkeit in der Verwaltung (`/events/meta`): „Nur Vereinsmitglieder“, „Nur intern“.
const VISIBILITY_LABELS = {
  community: "Nur Community",
  members: "Nur Vereinsmitglieder",
  internal: "Nur intern",
};

/** Das Schild eines Unter-Events - öffentliche tragen keins. */
export function subEventLabel(visibility) {
  return VISIBILITY_LABELS[visibility] || "";
}

/** Der Ort in einer Zeile: Ort und Stadt, ohne Doppel; online ohne Ort heißt „Online“. */
export function subEventPlace(item) {
  const parts = [];
  for (const part of [item?.location, item?.city]) {
    const clean = String(part || "").trim();
    if (clean && !parts.some((seen) => seen.toLowerCase().includes(clean.toLowerCase()))) parts.push(clean);
  }
  if (!parts.length && item?.is_online) return "Online";
  return parts.join(", ");
}

/** Der Weg zum Unter-Event - mit dem Speziallink, wenn die Person nur über ihn hineinkommt. */
export function subEventPath(item, accessToken = "") {
  const path = `/events/${encodeURIComponent(item?.slug || item?.id || "")}`;
  return item?.access_link && accessToken ? `${path}?access=${encodeURIComponent(accessToken)}` : path;
}

/**
 * Welche Events in der Verwaltung als Haupt-Event zur Wahl stehen: nicht das Event selbst, keine Unter-Events (keine Kette)
 * und keine archivierten - dieselben Regeln, die der Server prüft. Das gewählte bleibt immer in der Liste.
 */
export function parentOptions(events, { currentId = "", selected = "" } = {}) {
  return (Array.isArray(events) ? events : []).filter((item) => item?.id && (item.id === selected || (
    item.id !== currentId && !item.parent_event_id && !item.parent_hidden && item.status !== "archived"
  )));
}

/** Suche in der Auswahl: nach Name oder Slug; das gewählte steht oben, auch wenn es nicht passt. */
export function filterParentOptions(options, { query = "", selected = "" } = {}) {
  const needle = String(query || "").trim().toLowerCase();
  const rows = needle
    ? options.filter((item) => item.id === selected || `${item.name || ""} ${item.slug || ""}`.toLowerCase().includes(needle))
    : options;
  return [...rows].sort((a, b) => Number(b.id === selected) - Number(a.id === selected));
}
