// Turnier aus Vorlage (#1658): Auswahl, Antworten und Vorschau. Was eine Vorlage ist und was sie übernimmt, entscheidet
// der Server (`services/tournament_templates.py`) - hier nur, was die Seite daraus zeigt und was sie zurückschickt.
import { formatWhen } from "@/lib/datetime";
import { fromViennaInput, viennaInputValue } from "@/lib/vienna";
import { STAGE_TYPE_LABELS, formatTournamentFormat } from "@/lib/tournamentLabels";

export const EVENT_MODE_WORDS = { local: "Vor Ort", online: "Online", hybrid: "Hybrid" };
const RESULT_WORDS = { staff_only: "Turnierleitung trägt ein", player_confirmed: "Beide Parteien melden", hybrid: "Hybrid" };
const SCHEDULE_WORDS = { fixed_by_staff: "Fix durch Turnierleitung", player_proposal: "Teilnehmer schlagen vor", hybrid: "Hybrid" };
const WEEKDAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"];

/** Die Quelle für den Server: fertige Vorlage, gespeicherte Vorlage oder ein Turnier („Als Vorlage kopieren“). */
export function templateSource(template) {
  if (!template) return null;
  if (template.kind === "builtin") return { kind: "builtin", key: template.key };
  if (template.kind === "saved") return { kind: "saved", key: template.id };
  return { kind: "tournament", key: template.id };
}

/** Eindeutiger Schlüssel einer Vorlage in der Auswahl. */
export function templateId(template) {
  const source = templateSource(template);
  return source ? `${source.kind}:${source.key}` : "";
}

/** Ein passendes Spiel für eine fertige Vorlage (Mario-Kart-Serie → ein Spiel mit „Mario Kart“ im Namen). */
export function suggestedGameId(template, games = []) {
  const hint = String(template?.game_hint || "").trim().toLowerCase();
  if (!hint) return "";
  const match = games.find((game) => String(game?.name || "").toLowerCase().includes(hint));
  return match?.id || "";
}

function minutesText(minutes) {
  const value = Number(minutes);
  if (!Number.isFinite(value) || value <= 0) return "";
  if (value % (24 * 60) === 0) {
    const days = value / (24 * 60);
    if (days % 7 === 0 && days >= 14) return `${days / 7} Wochen`;
    return days === 1 ? "1 Tag" : `${days} Tage`;
  }
  if (value % 60 === 0) return value === 60 ? "1 Stunde" : `${value / 60} Stunden`;
  return `${value} Minuten`;
}

/** Kurz auf der Karte: Format, Teilnahme, Austragung, Phasen. */
export function templateFacts(template) {
  const settings = template?.settings || {};
  const facts = [formatTournamentFormat(settings.format || "single_elim")];
  facts.push(settings.team_mode === "team" ? `Teams zu ${settings.team_size || 2}` : "Solo");
  if (settings.event_mode) facts.push(EVENT_MODE_WORDS[settings.event_mode] || settings.event_mode);
  if (settings.max_participants) facts.push(`bis ${settings.max_participants}`);
  const stages = template?.stages || [];
  if (stages.length > 1) facts.push(`${stages.length} Phasen`);
  return facts;
}

/** Der Anmeldeschluss, den die Vorlage ohne eigene Angabe setzt - als Feldwert (Wiener Uhr), leer ohne Beginn. */
export function suggestedDeadline(startInput, timing) {
  const start = fromViennaInput(startInput);
  const minutes = Number(timing?.registration_closes_minutes);
  if (!start || !Number.isFinite(minutes) || minutes <= 0) return "";
  return viennaInputValue(new Date(new Date(start).getTime() - minutes * 60000).toISOString());
}

/** Die Antworten fürs Anlegen. Leere Felder fallen weg - dann gilt die Vorlage oder das Event. */
export function answersPayload(form, { needsGame = false } = {}) {
  const payload = { title: String(form?.title || "").trim() };
  const start = fromViennaInput(form?.start_date || "");
  if (start) payload.start_date = start;
  const deadline = fromViennaInput(form?.registration_open_until || "");
  if (deadline) payload.registration_open_until = deadline;
  const location = String(form?.location || "").trim();
  if (location) payload.location = location;
  if (form?.event_id) payload.event_id = form.event_id;
  if (needsGame && form?.game_id) payload.game_id = form.game_id;
  return payload;
}

/** Was im Formular noch fehlt - leer, wenn angelegt werden kann. */
export function answersProblem(form, { needsGame = false } = {}) {
  if (!String(form?.title || "").trim()) return "Bitte einen Titel angeben.";
  if (needsGame && !form?.game_id) return "Bitte ein Spiel wählen.";
  const start = fromViennaInput(form?.start_date || "");
  const deadline = fromViennaInput(form?.registration_open_until || "");
  if (start && deadline && deadline > start) return "Der Anmeldeschluss liegt nach dem Beginn.";
  return "";
}

// Die eine Schreibweise der Seite - ein anderes Jahr steht mit Jahr da (die Kopie fürs nächste Jahr).
const when = (value) => formatWhen(value, { relative: false });

/** Die Vorschau vor dem Anlegen: Zeilen [Beschriftung, Wert] aus der Antwort von `/preview`. */
export function previewRows(preview) {
  const t = preview?.tournament || {};
  const rows = [
    ["Titel", t.title],
    ["Spiel", preview?.game_name],
    ["Format", formatTournamentFormat(t.format)],
    ["Teilnahme", t.team_mode === "team" ? `Teams zu ${t.team_size}, ${t.min_participants}–${t.max_participants} Teams` : `Solo, ${t.min_participants}–${t.max_participants} Spieler`],
    ["Best of", t.best_of > 1 ? String(t.best_of) : ""],
    ["Austragung", EVENT_MODE_WORDS[t.event_mode] || ""],
    ["Ergebnisse", RESULT_WORDS[t.result_entry_mode] || ""],
    ["Termine", SCHEDULE_WORDS[t.schedule_mode] || ""],
    ["Spielwochen", t.format === "league" ? `${t.matchday_days} Tage, sonst ${WEEKDAYS[t.default_match_weekday] || ""} ${t.default_match_time || ""}`.trim() : ""],
    ["Event", preview?.event_title],
    ["Ort", t.location],
    ["Beginn", when(t.start_date)],
    ["Check-in", t.check_in_from ? `${when(t.check_in_from)} bis ${when(t.check_in_until) || "Beginn"}` : ""],
    ["Ende", when(t.end_date)],
    ["Anmeldeschluss", when(t.registration_open_until)],
    ["Regeln", t.rules ? "übernommen" : ""],
    ["Preise", t.prize_pool || ((t.prize_places || []).length ? `${t.prize_places.length} Plätze` : "")],
    ["Sichtbarkeit", { public: "Öffentlich", community: "Community", members: "Mitglieder", internal: "Intern" }[t.visibility] || ""],
    ["Discord", t.discord_skip ? "ohne Discord" : t.discord_registration ? "Anmeldung auch über Discord" : ""],
    ["Status", "Entwurf"],
  ];
  return rows.filter(([, value]) => value != null && String(value).trim() !== "");
}

/** Die Phasen der Vorlage als Text („1. Vorläufe – Mehrspieler-K.-o., 4 je Lauf“). */
export function stageLines(stages = []) {
  return stages.map((stage, index) => {
    const parts = [STAGE_TYPE_LABELS[stage.stage_type] || stage.stage_type];
    const size = stage.settings?.match_size;
    if (stage.match_type === "ffa" && size) parts.push(`${size} je Lauf`);
    const up = stage.settings?.qualifiers_per_match;
    if (stage.match_type === "ffa" && up) parts.push(`${up} kommen weiter`);
    return `${stage.number || index + 1}. ${stage.name} – ${parts.join(", ")}`;
  });
}

/** Zeiten der Vorlage als Abstand zum Beginn - auf der Karte und im Formular. */
export function timingLines(timing = {}) {
  const lines = [];
  if (timing.check_in_opens_minutes) lines.push(`Check-in ab ${minutesText(timing.check_in_opens_minutes)} vor Beginn`);
  if (timing.duration_minutes) lines.push(`Dauer ${minutesText(timing.duration_minutes)}`);
  if (timing.registration_closes_minutes) lines.push(`Anmeldeschluss ${minutesText(timing.registration_closes_minutes)} vor Beginn`);
  return lines;
}
