import { formatClock, formatWhen, normalizeDateTimeFields, toDateTimeLocalInput } from "@/lib/datetime";
import { viennaDay } from "@/lib/vienna";

// Standorte mit Plänen A/B/C (#2636): die Bausteine für Maske, Verwaltung und Event-Seite. Der Server rechnet, was gilt
// (services/event_sites.py) - hier steht nur, wie es aussieht und was die Maske schickt.

export const MAX_SITE_PLANS = 5;
const PLAN_TEXT = ["key", "name", "address", "postal_code", "city", "country", "note"];
const PLAN_TIMES = ["start_date", "end_date", "door_time"];

export function planLetter(index) {
  return String.fromCharCode(65 + index);
}

export function emptySitePlan() {
  return { key: "", name: "", address: "", postal_code: "", city: "", country: "Österreich", note: "", start_date: "", end_date: "", door_time: "" };
}

/** Die Pläne eines gespeicherten Standorts für die Maske - ohne Zustand, den setzt nur die Leitung per Knopf. */
export function sitePlansToForm(plans) {
  return (Array.isArray(plans) ? plans : []).filter((plan) => plan && plan.key).map((plan) => ({
    ...Object.fromEntries(PLAN_TEXT.map((field) => [field, plan[field] || ""])),
    ...Object.fromEntries(PLAN_TIMES.map((field) => [field, toDateTimeLocalInput(plan[field])])),
  }));
}

export function formToSitePlans(form) {
  return (form || []).map((plan) => {
    const payload = Object.fromEntries(PLAN_TEXT.map((field) => [field, String(plan[field] || "").trim()]));
    for (const field of PLAN_TIMES) payload[field] = plan[field] || null;
    return normalizeDateTimeFields(payload, PLAN_TIMES);
  });
}

export function sitePlansError(plans, label) {
  const list = plans || [];
  if (!list.length) return "";
  if (list.length < 2) return `${label}: Pläne brauchen mindestens zwei (Plan A und B) – oder „Fix“ wählen.`;
  if (list.length > MAX_SITE_PLANS) return `${label}: höchstens ${MAX_SITE_PLANS} Pläne.`;
  for (const [index, plan] of list.entries()) {
    if (!plan.name?.trim() && !plan.address?.trim() && !plan.city?.trim()) return `${label}, Plan ${planLetter(index)}: Name oder Adresse fehlt.`;
    if (plan.start_date && plan.end_date && plan.end_date <= plan.start_date) return `${label}, Plan ${planLetter(index)}: Das Ende liegt vor dem Beginn.`;
  }
  return "";
}

export function siteLabel(site, index = 0) {
  return (site?.label || site?.name || "").trim() || `Standort ${index + 1}`;
}

/** „14:00 – 17:00“ bzw. mit Tag, wenn der Standort an einem anderen Tag endet. */
export function siteTimeLine(site, { now = new Date() } = {}) {
  if (!site?.start_date) return "";
  const start = formatWhen(site.start_date, { now });
  if (!site.end_date) return start;
  const end = viennaDay(site.start_date) === viennaDay(site.end_date) ? formatClock(site.end_date) : formatWhen(site.end_date, { now });
  return `${start} – ${end}`;
}

export function clockRange(item) {
  if (!item?.start_date) return "";
  return item.end_date ? `${formatClock(item.start_date)} – ${formatClock(item.end_date)}` : `ab ${formatClock(item.start_date)}`;
}

/** Die Standorte, die stattfinden. */
export function activeSites(sites) {
  return (sites || []).filter((site) => site && !site.cancelled);
}

/** Zeigt die Seite den Ablauf? Sobald ein Standort Pläne hat oder abgesagt ist - sonst bleibt alles wie bisher (#203). */
export function showsSchedule(sites) {
  return (sites || []).some((site) => site?.has_plans || site?.cancelled);
}

/** Was ein Standort mit Plänen gerade sagt: „Plan B gilt“, „Plan A · noch offen“, „abgesagt“. */
export function siteStateText(site) {
  if (!site) return "";
  if (site.cancelled) return "fällt aus";
  if (!site.has_plans) return "";
  const plan = (site.plans || []).find((item) => item.key === site.current_plan);
  if (!plan) return "";
  if (site.decided) return site.chosen_by === "poll" ? `${plan.label} gilt (abgestimmt)` : `${plan.label} gilt`;
  return `${plan.label} · noch offen`;
}

/** Für die Verwaltung: „8 Personen“, mit Warteliste dahinter. */
export function attendanceText(attendance) {
  if (!attendance) return "";
  const people = Number(attendance.people || 0);
  const wait = Number(attendance.waitlist || 0);
  const main = people === 1 ? "1 Person" : `${people} Personen`;
  return wait ? `${main} · ${wait} auf der Warteliste` : main;
}

/** „Kommt nur zu: Silvesterparty“ - die Standorte, zu denen eine Anmeldung kommt. */
export function attendingText(sites, skipped) {
  const out = new Set(skipped || []);
  const list = activeSites(sites);
  if (!out.size || list.length < 2) return "";
  const names = list.filter((site) => !out.has(site.key)).map((site) => siteLabel(site));
  return names.length ? `Nur zu: ${names.join(", ")}` : "";
}

/**
 * Für die Event-Maske (Review #2636): Ist die Zeit gerade aus den Standorten abgeleitet, sagt dieser Satz warum und was
 * geplant war. Leer, wenn die geplante Zeit gilt.
 */
export function derivedTimesNote(event) {
  const planned = event?.planned_times;
  if (!planned || typeof planned !== "object") return "";
  const sites = event.sites || [];
  const dropped = sites.filter((site) => site.cancelled).map((site) => `${siteLabel(site)} abgesagt`);
  const timed = sites.filter((site) => !site.cancelled && site.has_plans && (site.plans || []).some((plan) => plan.current && plan.own_time))
    .map((site) => `${siteLabel(site)} mit eigener Zeit des Plans`);
  const why = [...dropped, ...timed].join(", ");
  const now = event.start_date ? formatWhen(event.start_date, { relative: false }) : "offen";
  const before = planned.start_date ? formatWhen(planned.start_date, { relative: false }) : "keine Zeit";
  return `Die Zeit ergibt sich gerade aus den Standorten${why ? ` (${why})` : ""}: Beginn ${now}. Geplant war ${before} – diese Zeit steht unten und gilt wieder, wenn alle Standorte stattfinden.`;
}

export const SITE_ACTIONS = {
  cancel_plan: { title: "Plan absagen", confirm: "Plan absagen", needsReason: true, tone: "danger" },
  reopen_plan: { title: "Absage zurücknehmen", confirm: "Wieder möglich machen", needsReason: false, tone: "info" },
  choose_plan: { title: "Plan festlegen", confirm: "Festlegen", needsReason: false, tone: "info" },
  cancel_site: { title: "Standort absagen", confirm: "Standort absagen", needsReason: true, tone: "danger" },
  reopen_site: { title: "Findet doch statt", confirm: "Findet statt", needsReason: false, tone: "info" },
};

/** Der Satz über dem Text in der Vorschau: was sich ändert. */
export function changeSummary(preview) {
  if (!preview) return "";
  const parts = [];
  if (preview.dropped) parts.push(`${preview.site} fällt weg.`);
  if (preview.reopened) parts.push(`${preview.site} findet wieder statt.`);
  const changes = preview.changes || {};
  if (changes.time_changed) parts.push(`Neuer Beginn: ${formatWhen(changes.start_after)} (bisher ${formatWhen(changes.start_before)}).`);
  if (changes.place_changed && changes.where_after) parts.push(`Ort in Listen und Kalender: ${changes.where_after}.`);
  if (preview.voters) parts.push(`${preview.voters === 1 ? "1 Person hat" : `${preview.voters} Personen haben`} dafür gestimmt – sie bekommen eine Nachricht und stimmen neu ab.`);
  return parts.join(" ");
}
