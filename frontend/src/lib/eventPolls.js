import { formatWhen } from "@/lib/datetime";

// Abstimmung im Event (#2612): Wörter und Regeln der Karte auf der Event-Seite. Die Zeiten kommen vom Server in UTC und
// stehen hier in Wiener Zeit (formatWhen). Der Server entscheidet, ob abgestimmt werden darf und ob das Ergebnis zu
// sehen ist - die Seite erklärt es nur.

// Live-Abstimmung am Event-Abend (#1670): die drei Arten, dieselben Namen wie am Server (event_polls.AUDIENCE).
export const AUDIENCE_KINDS = [
  { key: "game_of_night", label: "Spiel des Abends" },
  { key: "crowd_favourite", label: "Publikumsliebling" },
  { key: "best_action", label: "Beste Aktion" },
];

/** Läuft die Live-Abstimmung gerade? Dann lädt die Seite den Stand öfter nach. */
export function hasLivePoll(polls) {
  return (polls || []).some((poll) => poll?.audience && (poll.status === "open" || poll.status === "waiting"));
}

/** Das Schild der Karte: wartet, offen, schon abgestimmt oder beendet (Arten aus lib/statusKinds.js). */
export function pollChip(poll) {
  if (poll?.status === "closed") return { kind: "done", label: "Beendet" };
  if (poll?.status === "waiting") return { kind: "waiting", label: "Gleich offen" };
  const voted = (poll?.rights || []).some((right) => right?.state === "used");
  return voted ? { kind: "joined", label: "Abgestimmt" } : { kind: "soon", label: "Offen" };
}

/** Die Frist in einem Satz - offen bis …, beendet seit …, oder offen bis zum Beenden. */
export function pollDeadlineText(poll, now = new Date()) {
  if (poll?.status === "closed") {
    const end = poll.closed_at || poll.closes_at;
    return end ? `Beendet seit ${formatWhen(end, { now })}` : "Beendet";
  }
  if (poll?.status === "waiting") return "Die Leitung öffnet sie gleich – dann hier abstimmen";
  return poll?.closes_at ? `Abstimmen bis ${formatWhen(poll.closes_at, { now })}` : "Offen, bis die Verwaltung sie beendet";
}

/** Was die Abstimmung erlaubt: eine oder mehrere Antworten, Ergebnis sofort oder später. */
export function pollRuleText(poll) {
  if (poll?.audience) return "Live-Abstimmung · Eine Stimme je Person · Stand live am TV";
  const max = Number(poll?.max_choices) || 1;
  const choices = max > 1 ? `Bis zu ${max} Antworten` : "Eine Antwort";
  const result = poll?.results_visibility === "after_close"
    ? (poll?.closes_at ? "Ergebnis nach der Frist" : "Ergebnis nach dem Ende")
    : "Ergebnis sofort sichtbar";
  // Begleitpersonen (#2615): nur nennen, wenn sie mit abstimmen - sonst bleibt der Satz wie bisher.
  const voters = poll?.voters === "with_companions" ? " · Auch Begleitpersonen stimmen ab" : "";
  return `${choices} · ${result}${voters}`;
}

// Erinnerung vor der Frist (#2618): so viele Stunden vorher, 0 = keine. Dieselbe Vorgabe wie am Server
// (event_polls.REMINDER_DEFAULT_HOURS); dazu kommt eine gespeicherte Zahl, die nicht in der Auswahl steht.
export const REMINDER_DEFAULT_HOURS = 24;
export const REMINDER_CHOICES = [0, 1, 3, 6, 12, 24, 48];

/** Der Vorlauf in Worten: „1 Stunde vorher“, „1 Tag vorher“, „Keine Erinnerung“. */
export function reminderLabel(hours) {
  const value = Number(hours) || 0;
  if (value <= 0) return "Keine Erinnerung";
  if (value % 24 === 0) return value === 24 ? "1 Tag vorher" : `${value / 24} Tage vorher`;
  return value === 1 ? "1 Stunde vorher" : `${value} Stunden vorher`;
}

/** Die Auswahl der Maske - samt einer gespeicherten Zahl, die nicht in der Liste steht. */
export function reminderChoices(current) {
  const value = Number(current);
  const list = Number.isInteger(value) && value >= 0 && !REMINDER_CHOICES.includes(value) ? [...REMINDER_CHOICES, value] : REMINDER_CHOICES;
  return [...list].sort((a, b) => a - b);
}

/** Für die Verwaltung: ob und wann erinnert wird. Ohne Frist und nach dem Ende steht nichts da. */
export function pollReminderText(poll, now = new Date()) {
  if (!poll?.closes_at) return "";
  if (poll.reminded_at) return `Erinnert am ${formatWhen(poll.reminded_at, { now })}`;
  if (poll.status === "closed") return "";
  const hours = poll.reminder_hours ?? REMINDER_DEFAULT_HOURS;
  if (!Number(hours)) return "Keine Erinnerung vor der Frist";
  // Kürzer als der Vorlauf: Die Erinnerung läge vor dem Anlegen und entfällt (der Server schickt dann keinen Zeitpunkt).
  if (!poll.reminder_at) return "Keine Erinnerung – die Abstimmung ist kürzer als der Vorlauf";
  return `Erinnerung ${formatWhen(poll.reminder_at, { now })} an alle ohne Stimme`;
}

/** Warum das Ergebnis noch fehlt. */
export function pollHiddenText(poll, now = new Date()) {
  return poll?.closes_at
    ? `Das Ergebnis erscheint nach der Frist (${formatWhen(poll.closes_at, { now })}).`
    : "Das Ergebnis erscheint, sobald die Abstimmung beendet ist.";
}

/** Eine Antwort an- oder abwählen: bei einer Antwort ersetzt sie die alte, bei mehreren bis zur Grenze. */
export function toggleChoice(current, code, max = 1) {
  const list = Array.isArray(current) ? current : [];
  if (list.includes(code)) return list.filter((item) => item !== code);
  if ((Number(max) || 1) <= 1) return [code];
  return list.length >= max ? list : [...list, code];
}

/** Die eigene Stimme: das eine Stimmrecht der Person - als Angemeldete oder als Begleitperson (#2615). */
export function chosenOf(poll) {
  const choices = poll?.rights?.[0]?.choices;
  return Array.isArray(choices) ? choices : [];
}
