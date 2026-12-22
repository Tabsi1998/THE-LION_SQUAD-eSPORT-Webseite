import { formatDuration } from "@/lib/datetime";
// Sponsoring-Bericht je Sponsor (#2723): Entwurf ↔ Formular, Beträge, Auswahl, die nächsthöhere Stufe. Dieselben Regeln wie
// `backend/services/sponsor_report.py` - der Server rechnet das PDF, hier steht nur, was die Verwaltung beim Tippen braucht.

export const TIER_ORDER = ["bronze", "silver", "gold", "platinum", "main"];
export const TIER_LABELS = { main: "Hauptsponsor", platinum: "Platin", gold: "Gold", silver: "Silber", bronze: "Bronze" };
// Farben der Stufen wie in der Paketbeschreibung (Balken von - bis) - dieselben wie im PDF.
export const TIER_BARS = {
  bronze: ["#93603A", "#D08A45"],
  silver: ["#A9A9A9", "#E6E6E6"],
  gold: ["#C39410", "#FFD84A"],
  platinum: ["#BCD4E2", "#EAF2F8"],
  main: ["#125B7B", "#23AAE1"],
};
export const NUMBERS_MAX = 6;
export const TEXT_MAX = 2000;
export const ITEM_TEXT_MAX = 300;

// Beträge nur in deutscher Schreibweise (Review #2723): Punkt trennt Tausender, Komma die Cent - „1.000“, „1000“, „1.000,50“,
// „350,5“. Alles andere ist kein Betrag und wird nie geraten: „1,000“ (Tausender auf Englisch? ein Euro?) und „350.50“ melden
// das Feld, statt still 1 oder 35.050 zu lesen.
const EURO_PATTERN = /^(\d+|\d{1,3}(\.\d{3})+)(,\d{1,2})?$/;
const cleanAmount = (value) => String(value ?? "").replace(/€/g, "").replace(/\s/g, "");

/** Ein Betrag in deutscher Schreibweise → Zahl; leer, keine gültige Schreibweise oder 0 → null. */
export function parseEuro(value) {
  if (typeof value === "number") return Number.isFinite(value) && value > 0 ? Math.round(value * 100) / 100 : null;
  const text = cleanAmount(value);
  if (!EURO_PATTERN.test(text)) return null;
  const number = Number(text.replace(/\./g, "").replace(",", "."));
  return number > 0 ? Math.round(number * 100) / 100 : null;
}

/** Was am Betrag nicht stimmt - leer, wenn er passt oder leer ist (leer heißt: der Preis aus Dolibarr). */
export function amountError(value) {
  if (typeof value === "number" || !cleanAmount(value)) return "";
  return parseEuro(value) === null ? "Kein Betrag: bitte so schreiben wie 1.000 oder 1.000,50." : "";
}

/** Betrag fürs Eingabefeld: „1000“, „350,50“ - leer ohne Betrag. */
export function euroInput(amount) {
  if (amount === null || amount === undefined || amount === "") return "";
  const cents = Math.round(Number(amount) * 100);
  return cents % 100 === 0 ? String(cents / 100) : `${Math.floor(cents / 100)},${String(cents % 100).padStart(2, "0")}`;
}

/** „1.000 €“, „350,50 €“ - wie im PDF. */
export function euroText(amount) {
  if (amount === null || amount === undefined || amount === "") return "";
  const cents = Math.round(Number(amount) * 100);
  const whole = String(Math.floor(cents / 100)).replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return cents % 100 === 0 ? `${whole} €` : `${whole},${String(cents % 100).padStart(2, "0")} €`;
}

const AMOUNTS = ["current_amount", "offer_amount", "upgrade_amount"];

/** Die Betragsfelder, in denen etwas steht, das kein Betrag ist - dann wird weder gespeichert noch ein PDF gemacht. */
export function amountProblems(form) {
  return AMOUNTS.filter((key) => amountError(form?.[key]));
}

export function draftToForm(draft) {
  const form = { ...draft, excluded: [...(draft?.excluded || [])], auto_numbers: [...(draft?.auto_numbers || [])],
    numbers: (draft?.numbers || []).map((row) => ({ value: row.value || "", label: row.label || "" })),
    period_start: draft?.period_start || "", period_end: draft?.period_end || "", offer_start: draft?.offer_start || "", offer_end: draft?.offer_end || "",
    offer_tier: draft?.offer_tier || "bronze", upgrade: draft?.upgrade !== false, personal_text: draft?.personal_text || "",
    info_only: draft?.info_only === true };
  for (const key of AMOUNTS) form[key] = euroInput(draft?.[key]);
  return form;
}

/** Was an den Server geht: Beträge als Zahl, leere Tage als null, unvollständige Zahlen fallen weg. */
export function formToDraft(form) {
  const draft = {
    period_start: form.period_start || null, period_end: form.period_end || null,
    excluded: [...(form.excluded || [])],
    auto_numbers: [...(form.auto_numbers || [])],
    numbers: (form.numbers || []).map((row) => ({ value: String(row.value || "").trim(), label: String(row.label || "").trim() })).filter((row) => row.value && row.label),
    offer_tier: form.offer_tier || null, offer_start: form.offer_start || null, offer_end: form.offer_end || null,
    upgrade: form.upgrade !== false, personal_text: String(form.personal_text || "").trim(),
    // Nur Auskunft (#3122): das PDF ohne Betrag, Paket und Angebot.
    info_only: form.info_only === true,
  };
  for (const key of AMOUNTS) draft[key] = parseEuro(form[key]);
  return draft;
}

/** Welche Reiter ungespeicherte Änderungen haben - der Punkt am Reiter. */
export function dirtyTabs(form, saved) {
  if (!form || !saved) return {};
  const now = formToDraft(form);
  const before = formToDraft(draftToForm(saved));
  const differs = (keys) => keys.some((key) => JSON.stringify(now[key] ?? null) !== JSON.stringify(before[key] ?? null));
  // Die Haken der Vereins-Reichweite (`club:…`, #3122) stehen unter „Zahlen“, alle anderen unter „Leistungen“.
  const picked = (draft, club) => (draft.excluded || []).filter((key) => key.startsWith("club:") === club).sort();
  const excludedDiffers = (club) => JSON.stringify(picked(now, club)) !== JSON.stringify(picked(before, club));
  return {
    eckdaten: differs(["period_start", "period_end", "current_amount", "info_only"]),
    leistungen: excludedDiffers(false),
    zahlen: differs(["auto_numbers", "numbers"]) || excludedDiffers(true),
    angebot: differs(["offer_tier", "offer_amount", "offer_start", "offer_end", "upgrade", "upgrade_amount", "personal_text"]),
  };
}

export function toggleKey(list, key, on) {
  const rest = (list || []).filter((entry) => entry !== key);
  return on ? rest : [...rest, key];
}

/** Liegt eine Ergänzung im Zeitraum? Tage als „JJJJ-MM-TT“ vergleichen sich als Text. */
export function inPeriod(day, start, end) {
  return Boolean(day && start && end && start <= day && day <= end);
}

/** Die nächsthöhere Stufe, die etwas zu bieten hat (Leistungen unter „Sponsor werden“ oder ein Preis) - wie der Server. */
export function upgradeTier(tier, tiers) {
  const index = TIER_ORDER.indexOf(tier);
  if (index < 0) return null;
  const byKey = Object.fromEntries((tiers || []).map((row) => [row.key, row]));
  return TIER_ORDER.slice(index + 1).find((key) => (byKey[key]?.benefits?.count || 0) > 0 || byKey[key]?.amount) || null;
}

/**
 * Events für den Bezug einer Ergänzung (Review #2723): nach Name (Teil, Groß-/Kleinschreibung egal) und auf Wunsch nur im
 * Zeitraum des Berichts. Das gerade gewählte Event bleibt immer in der Liste, sonst verschwände es beim Bearbeiten.
 */
export function filterEventChoices(choices, { query = "", start = "", end = "", onlyPeriod = false, keepId = "" } = {}) {
  const needle = String(query || "").trim().toLocaleLowerCase("de");
  return (choices || []).filter((row) => row.id === keepId || (
    (!needle || String(row.name || "").toLocaleLowerCase("de").includes(needle))
    && (!onlyPeriod || inPeriod(row.day, start, end))
  ));
}

/** „beinhaltet alle Leistungen aus Bronze & Silber“ */
export function includesText(labels) {
  if (!labels?.length) return "";
  const joined = labels.length === 1 ? labels[0] : `${labels.slice(0, -1).join(", ")} & ${labels.at(-1)}`;
  return `beinhaltet alle Leistungen aus ${joined}`;
}

/** Dateiname aus der Antwort des Servers - sonst ein schlichter Rückfall. */
export function reportFilename(headers, fallback = "Sponsoring.pdf") {
  const direct = headers?.["x-report-filename"];
  if (direct) return direct;
  const match = /filename="([^"]+)"/.exec(headers?.["content-disposition"] || "");
  return match ? match[1] : fallback;
}

// Reichweite (#1955): Bildzeit in der Dauer-Form der Website (`formatDuration`, #1304) - „1 Std. 30 Min.“, wie im PDF.
// Unter einer Minute steht im Bericht nichts; hier heißt es dann „unter 1 Min.“.
export function durationText(seconds) {
  const total = Math.max(0, Number(seconds) || 0);
  if (total < 60) return total > 0 ? "unter 1 Min." : "0 Min.";
  return formatDuration(Math.floor(total / 60) * 60000);
}

const SOURCE_LABELS = {
  home: "Startseite", footer: "Fußzeile", "sponsors-page": "Sponsorenseite", former: "Sponsorenseite (ehemalig)", event: "Event-Seiten",
  banner: "Hauptsponsor-Banner", tv: "TV-Ansicht", app: "LionsAPP", qr: "QR-Code", other: "Sonstige",
};

/** Klicks nach Stelle für die Verwaltung: „Startseite 30 · Fußzeile 12“, die meisten zuerst. */
export function clickSourcesText(bySource = {}) {
  return Object.entries(bySource || {})
    .filter(([, count]) => Number(count) > 0)
    .sort((a, b) => Number(b[1]) - Number(a[1]))
    .map(([key, count]) => `${SOURCE_LABELS[key] || SOURCE_LABELS.other} ${count}`)
    .join(" · ");
}

/** Die Zeile auf der Sponsor-Karte (#1955): „12 Klicks · 80-mal im Bild · 1 Std. 30 Min. Bildzeit am TV“ - Nullen bleiben weg. */
export function reachSummary(reach = {}) {
  const clicks = Number(reach?.clicks) || 0;
  const views = Number(reach?.views) || 0;
  const seconds = Number(reach?.seconds) || 0;
  const parts = [
    clicks ? `${clicks} ${clicks === 1 ? "Klick" : "Klicks"}` : "",
    views ? `${views}-mal im Bild` : "",
    seconds >= 60 ? `${durationText(seconds)} Bildzeit am TV` : "",
  ].filter(Boolean);
  return parts.length ? parts.join(" · ") : "noch keine Klicks, keine Sichtbarkeit und keine Bildzeit";
}
