import { asInstant, dayBefore, dayNoon, viennaDate, viennaDay, viennaTime } from "./vienna";
export function displayName(user?: { display_name?: string | null; username?: string } | null) {
  return user?.display_name || user?.username || "Spieler";
}

const WEEKDAYS = ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"];
const DAY_MS = 24 * 60 * 60 * 1000;
const MINUTE_MS = 60 * 1000;
const HOUR_MS = 60 * MINUTE_MS;

type DateInput = string | number | Date | null | undefined;
type WhenOptions = { now?: DateInput; fallback?: string; time?: boolean; relative?: boolean };

const nextDay = (day: string) => new Date(dayNoon(day).getTime() + DAY_MS).toISOString().slice(0, 10);
// Ein reiner Kalendertag („2026-12-31“, etwa ein Ablauf- oder Stichtag) hat keine Uhrzeit - er steht ohne „· 01:00“ da.
const PURE_DAY = /^\d{4}-\d{2}-\d{2}$/;
const isPureDay = (value: DateInput): boolean => typeof value === "string" && PURE_DAY.test(value.trim());
// „2026-02-30“ gibt es nicht - Hermes liefe in den März über. Wie Web und Server: kein Datum.
const CALENDAR_DAY = /^(\d{4})-(\d{2})-(\d{2})/;
function noSuchDay(value: DateInput): boolean {
  const match = typeof value === "string" ? CALENDAR_DAY.exec(value.trim()) : null;
  if (!match) return false;
  const [year, month, date] = match.slice(1).map(Number);
  const check = new Date(Date.UTC(year, month - 1, date));
  return check.getUTCMonth() !== month - 1 || check.getUTCDate() !== date;
}
const missing = (value: DateInput) => value == null || value === "" || noSuchDay(value);
// Ein unlesbares `now` zählt wie keines - dann gilt die echte Uhr (wie Web und Server).
const todayOf = (now: DateInput) => viennaDay(now) || viennaDay(new Date());
const nowMsOf = (now: DateInput) => {
  const ms = now == null ? NaN : asInstant(now).getTime();
  return Number.isNaN(ms) ? Date.now() : ms;
};

/** Ein Wiener Kalendertag als „Sa 23. Mai“ - ohne Monat („Sa 23.“) für den Anfang eines Zeitraums, mit Jahr auf Wunsch. */
function dayText(day: string, { withMonth = true, withYear = false }: { withMonth?: boolean; withYear?: boolean } = {}) {
  const noon = dayNoon(day);
  const [year, , date] = day.split("-").map(Number);
  const month = withMonth ? ` ${viennaDate(noon, { month: "long" })}` : "";
  return `${WEEKDAYS[noon.getUTCDay()]} ${date}.${month}${withMonth && withYear ? ` ${year}` : ""}`;
}

/**
 * Wann etwas ist - ganz und kurz, wie auf der Website (frontend/src/lib/datetime.js → formatWhen, #1220, #1307): „Sa 23.
 * Mai · 18:00“, heute „heute 18:00“, morgen „morgen 18:00“; das Jahr nur, wenn es nicht das laufende ist. Mit
 * `time: false` nur der Tag („Sa 23. Mai“, „heute“); ein reiner Kalendertag („2026-05-23“) steht immer ohne Uhrzeit.
 * `relative: false` lässt „heute“ und „morgen“ weg - für Sätze mit „am“. Wiener Zeit; dieselben Fälle wie Web und Server
 * (docs/date-cases.json).
 */
export function formatWhen(value?: DateInput, { now = new Date(), fallback = "", time = true, relative = true }: WhenOptions = {}) {
  if (missing(value)) return fallback;
  const day = viennaDay(value);
  if (!day) return fallback;
  const withClock = time && !isPureDay(value);
  const clock = withClock ? formatClock(value) : "";
  const today = todayOf(now);
  if (relative && day === today) return withClock ? `heute ${clock}` : "heute";
  if (relative && day === nextDay(today)) return withClock ? `morgen ${clock}` : "morgen";
  const text = dayText(day, { withYear: day.slice(0, 4) !== today.slice(0, 4) });
  return withClock ? `${text} · ${clock}` : text;
}

/** Nur die Uhrzeit in Wien: „18:00“. Ohne gültigen Wert ein leerer Text. */
export function formatClock(value?: DateInput): string {
  if (missing(value)) return "";
  const date = asInstant(value as string | number | Date);
  if (Number.isNaN(date.getTime())) return "";
  return viennaTime(date, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
}

/**
 * Das amtliche Datum „23.05.2026“ (#1307) - nur für Rechnungen, Urkunden, Ausweise und Rechtstexte. Alles andere
 * schreibt formatWhen. Ein reiner Kalendertag bleibt dieser Tag. Wie formatOfficialDate im Web.
 */
export function formatOfficialDate(value?: DateInput): string {
  if (missing(value)) return "";
  const day = viennaDay(isPureDay(value) ? dayNoon(String(value).trim()) : value);
  if (!day) return "";
  const [year, month, date] = day.split("-");
  return `${date}.${month}.${year}`;
}

/**
 * Ein Zeitraum nach Tagen (#1307): „Fr 19. – Sa 20. Juni“, über den Monat „Mo 30. November – Mi 2. Dezember“, über den
 * Jahreswechsel mit beiden Jahren. An einem Tag oder ohne Ende nur der Tag. Wiener Tage.
 */
export function formatRange(start?: DateInput, end?: DateInput, { now = new Date(), fallback = "" }: { now?: DateInput; fallback?: string } = {}) {
  const first = missing(start) ? "" : viennaDay(start);
  if (!first) return fallback;
  const last = missing(end) ? first : viennaDay(end) || first;
  const thisYear = todayOf(now).slice(0, 4);
  if (last <= first) return dayText(first, { withYear: first.slice(0, 4) !== thisYear });
  const sameYear = first.slice(0, 4) === last.slice(0, 4);
  const sameMonth = first.slice(0, 7) === last.slice(0, 7);
  return `${dayText(first, { withMonth: !sameMonth, withYear: !sameYear })} – ${dayText(last, { withYear: !sameYear || last.slice(0, 4) !== thisYear })}`;
}

// Monate kurz für die Datums-Kachel (#1318) - österreichisch wie der lange Name („Jän“ zu „Jänner“).
const MONTHS_SHORT = ["Jän", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"];

/** Ein Wiener Kalendertag zum Vorlesen: „Freitag, 30. November“, in einem anderen Jahr mit Jahr. */
function spokenDay(day: string, thisYear: string): string {
  const noon = dayNoon(day);
  const [year, , date] = day.split("-").map(Number);
  return `${viennaDate(noon, { weekday: "long" })}, ${date}. ${viennaDate(noon, { month: "long" })}${day.slice(0, 4) !== thisYear ? ` ${year}` : ""}`;
}

export type DateTileParts = { start: string; multi: boolean; today: boolean; head: string; day: string; month: string; label: string };

/**
 * Die Teile der Datums-Kachel (#1318) - wie `dateTileParts` im Web (frontend/src/lib/datetime.js), dieselben Fälle
 * (frontend/src/lib/dateTile.cases.json): Kopf (Wochentag kurz, „heute“, wenn der Termin heute ist oder gerade läuft),
 * groß der Tag („30“, mehrtägig „30.–2.“), darunter der Monat („Nov“, über die Monatsgrenze „Nov–Dez“), dazu `label` zum
 * Vorlesen („Freitag, 30. November“). Wiener Tage; mehrtägig erst ab 24 Stunden, außer `multi` legt es fest.
 * Ohne gültigen Beginn `null`.
 */
export function dateTileParts(start?: DateInput, end?: DateInput, { now = new Date(), multi: forced = false }: { now?: DateInput; multi?: boolean } = {}): DateTileParts | null {
  const first = missing(start) ? "" : viennaDay(start);
  if (!first) return null;
  const endDay = missing(end) ? "" : viennaDay(end);
  // Mehrtägig erst ab 24 Stunden wie im Kalender - eine Nacht bis 1 Uhr bleibt ein Tag.
  const long = endDay > first && (forced || asInstant(end as string | number | Date).getTime() - asInstant(start as string | number | Date).getTime() >= DAY_MS);
  const last = long ? endDay : first;
  const today = todayOf(now);
  const thisYear = today.slice(0, 4);
  const multi = last !== first;
  const [, firstMonth, firstDate] = first.split("-").map(Number);
  const [, lastMonth, lastDate] = last.split("-").map(Number);
  const months = first.slice(0, 7) === last.slice(0, 7) ? [firstMonth] : [firstMonth, lastMonth];
  const isToday = first <= today && today <= last;
  return {
    start: first,
    multi,
    today: isToday,
    head: isToday ? "heute" : WEEKDAYS[dayNoon(first).getUTCDay()],
    day: multi ? `${firstDate}.–${lastDate}.` : String(firstDate),
    month: months.map((month) => MONTHS_SHORT[month - 1]).join("–"),
    label: multi ? `${spokenDay(first, thisYear)} bis ${spokenDay(last, thisYear)}` : spokenDay(first, thisYear),
  };
}

/**
 * Vergangenes in Listen (#1307) - Chats, Benachrichtigungen: „gerade eben“, „vor 12 Min.“, am selben Tag „vor 3 Std.“,
 * „gestern“, danach der Tag („Sa 16. Mai“). Was deutlich in der Zukunft liegt, steht wie bei formatWhen.
 */
export function formatAgo(value?: DateInput, { now = new Date(), fallback = "" }: { now?: DateInput; fallback?: string } = {}) {
  if (missing(value)) return fallback;
  const date = asInstant(value as string | number | Date);
  if (Number.isNaN(date.getTime())) return fallback;
  const nowMs = nowMsOf(now);
  const ref = new Date(nowMs);
  const today = todayOf(ref);
  // Ein reiner Tag hat keine Uhrzeit, also auch kein „vor 3 Std.“: heute, gestern, sonst der Tag (wie Web und Server).
  if (isPureDay(value)) return viennaDay(value) === dayBefore(today) ? "gestern" : formatWhen(value, { now: ref, time: false });
  const diff = nowMs - date.getTime();
  if (diff < -MINUTE_MS) return formatWhen(date, { now: ref });
  if (diff < MINUTE_MS) return "gerade eben";
  if (diff < HOUR_MS) return `vor ${Math.floor(diff / MINUTE_MS)} Min.`;
  const day = viennaDay(date);
  if (day === today) return `vor ${Math.floor(diff / HOUR_MS)} Std.`;
  if (day === dayBefore(today)) return "gestern";
  return formatWhen(date, { now: ref, time: false });
}

/**
 * „Mitglied seit“ nach der bekannten Genauigkeit - wie formatMemberSince im Web (frontend/src/lib/api.js): nur das Jahr
 * („2023“), Monat und Jahr („März 2023“), sonst der Tag („So 1. Jänner 2023“). Kein erfundener Wochentag.
 */
export function formatMemberSince(value?: string | null, precision?: string | null): string {
  if (!value) return "–";
  const day = missing(value) ? "" : viennaDay(isPureDay(value) ? dayNoon(value.trim()) : value);
  if (!day) return String(value);
  if (precision === "year") return day.slice(0, 4);
  if (precision === "month") return viennaDate(dayNoon(day), { month: "long", year: "numeric" });
  return formatWhen(value, { time: false });
}

// Die beiden alten Namen schreiben seit #1307 dieselbe Form wie formatWhen - wie im Web: formatDateTime
// „Sa 23. Mai · 18:00“, formatDate nur den Tag („Sa 23. Mai“). Ohne Wert kommt der Platzhalter, ein unlesbarer Wert
// bleibt, wie er ist. Für Sätze mit „am“ `relative: false`; amtliche Daten schreibt formatOfficialDate.
type LegacyOptions = { now?: DateInput; relative?: boolean; fallback?: string };
export function formatDateTime(value?: string | null, { now, relative, fallback }: LegacyOptions = {}) {
  if (!value) return fallback || "Noch offen";
  return formatWhen(value, { now: now ?? new Date(), relative, fallback: String(value) });
}

export function formatDate(value?: string | null, { now, relative, fallback }: LegacyOptions = {}) {
  if (!value) return fallback || "Noch offen";
  return formatWhen(value, { now: now ?? new Date(), relative, time: false, fallback: String(value) });
}

/**
 * Eine Dauer in Worten (#1304, #2597): „154 Tage 16 Std.“, „3 Std. 12 Min.“, „45 Min.“, unter einer Minute „42 Sek.“ -
 * höchstens zwei Einheiten, die größte zuerst, eine Einheit mit 0 fällt weg. Nie „154T 16h“. Negatives zählt als 0.
 * `round: "up"` rundet auf ganze Minuten auf (Restzeit bis zu einem Termin). Gegenstück zu formatDuration im Web
 * (frontend/src/lib/datetime.js), dieselben Fälle: docs/duration-cases.json.
 */
export function formatDuration(ms?: number | string | null, { round = "down" }: { round?: "down" | "up" } = {}): string {
  if (ms === null || ms === undefined || ms === "") return "";
  const value = Number(ms);
  if (!Number.isFinite(value)) return "";
  const safe = Math.max(0, value);
  const total = round === "up" ? Math.ceil(safe / MINUTE_MS) * 60 : Math.floor(safe / 1000);
  const days = Math.floor(total / 86400);
  const hours = Math.floor((total % 86400) / 3600);
  const minutes = Math.floor((total % 3600) / 60);
  const dayText = (count: number) => `${count} ${count === 1 ? "Tag" : "Tage"}`;
  if (days) return hours ? `${dayText(days)} ${hours} Std.` : dayText(days);
  if (hours) return minutes ? `${hours} Std. ${minutes} Min.` : `${hours} Std.`;
  if (minutes) return `${minutes} Min.`;
  return `${total % 60} Sek.`;
}

/**
 * In Großbuchstaben - im Text selbst, nicht über `textTransform` (#1296): Android misst die Zeile sonst mit den kleinen
 * Buchstaben und bricht die breiteren großen um, auf dem Tablet stand von „ANMELDUNG OFFEN“ nur „ANMELDUNG“. Deutsch:
 * aus „ß“ wird „SS“.
 */
export function upperDe(value?: string | null): string {
  return String(value || "").toLocaleUpperCase("de-DE");
}

export function formatStatus(value?: string | null) {
  if (!value) return "Offen";
  const key = String(value).trim().toLowerCase();
  // Unbekanntes behält seine Schreibweise (#2597): „Plan A · noch offen“ wird nicht zu „Plan a · noch offen“.
  return STATUS_LABELS[key] || humanizeStatus(String(value));
}

export function formatEventMode(value?: string | null) {
  const key = String(value || "").trim().toLowerCase();
  return EVENT_MODE_LABELS[key] || "";
}

export function formatResultEntryMode(value?: string | null) {
  const key = String(value || "").trim().toLowerCase();
  return RESULT_ENTRY_MODE_LABELS[key] || "";
}

export function formatScheduleMode(value?: string | null) {
  const key = String(value || "").trim().toLowerCase();
  return SCHEDULE_MODE_LABELS[key] || "";
}

/**
 * Event-Typ als Begriff statt Rohwert. Ältere Einträge tragen Schreibweisen ohne
 * Unterstrich ("clubevening"); die werden auf den bekannten Schlüssel gelegt.
 * "general" ist der Standardtyp und sagt nichts - dafür kommt nichts zurück.
 */
export function formatEventType(value?: string | null) {
  const key = normalizeEventType(value);
  if (!key || key === "general") return "";
  return EVENT_TYPE_LABELS[key] || humanizeStatus(key);
}

export function normalizeEventType(value?: string | null) {
  const key = String(value || "").trim().toLowerCase();
  if (!key) return "";
  if (EVENT_TYPE_LABELS[key]) return key;
  const squeezed = key.replace(/[^a-z0-9]/g, "");
  return Object.keys(EVENT_TYPE_LABELS).find((known) => known.replace(/_/g, "") === squeezed) || key;
}

export function formatNewsCategory(value?: string | null) {
  const key = String(value || "").trim().toLowerCase();
  if (!key) return "";
  return NEWS_CATEGORY_LABELS[key] || humanizeStatus(key);
}

/** Ort und Stadt, ohne Wiederholung, wenn beide gleich sind ("Telfs · Telfs"). */
export function placeParts(...values: Array<string | null | undefined>) {
  const seen = new Set<string>();
  const parts: string[] = [];
  for (const value of values) {
    const text = String(value || "").trim();
    const key = text.toLowerCase();
    if (!text || seen.has(key)) continue;
    seen.add(key);
    parts.push(text);
  }
  return parts;
}

/** Zeit einer Chat-Nachricht: heute nur die Uhrzeit, gestern „gestern 23:59“ (klein wie bei formatAgo), sonst Datum und Uhrzeit. */
export function formatChatTime(value?: string | null, now: Date = new Date()) {
  if (!value) return "";
  const date = asInstant(value);
  if (Number.isNaN(date.getTime())) return value;
  const time = viennaTime(date, { hour: "2-digit", minute: "2-digit" });
  // „Heute“ und „Gestern“ sind Wiener Tage - wie die Uhrzeit daneben.
  const day = viennaDay(date);
  const today = viennaDay(now);
  if (day === today) return time;
  if (day === dayBefore(today)) return `gestern ${time}`;
  // Sonst die eine Schreibweise (#1307): „Mi 20. Mai · 09:00“, morgen „morgen 00:10“.
  return formatWhen(value, { now });
}

type GroupableMessage = { user_id?: string | null; sender_id?: string | null; created_at?: string | null };

/** Folgt eine Nachricht kurz auf eine vom selben Absender, braucht sie keinen eigenen Kopf. */
export function continuesMessageGroup(previous: GroupableMessage | null | undefined, message: GroupableMessage, maxGapMs = 5 * 60 * 1000) {
  if (!previous) return false;
  const previousAuthor = previous.user_id || previous.sender_id;
  const author = message.user_id || message.sender_id;
  if (!previousAuthor || previousAuthor !== author) return false;
  // Serverzeiten ohne Zone sind Wiener Uhr (asInstant, #1049) - nie die Uhr des Geräts.
  const before = previous.created_at ? asInstant(previous.created_at).getTime() : Number.NaN;
  const after = message.created_at ? asInstant(message.created_at).getTime() : Number.NaN;
  if (Number.isNaN(before) || Number.isNaN(after)) return false;
  return after >= before && after - before <= maxGapMs;
}

const STATUS_LABELS: Record<string, string> = {
  accepted: "Angenommen",
  active: "Aktiv",
  announced: "Angekündigt",
  archived: "Archiviert",
  approved: "Bestätigt",
  auto_confirmed: "Automatisch bestätigt",
  awaiting_confirmation: "Wartet auf Bestätigung",
  awaiting_opponent: "Wartet auf Gegner",
  awaiting_result: "Wartet auf Ergebnis",
  broken: "Defekt",
  busy: "Belegt",
  cancelled: "Abgesagt",
  check_in: "Check-in offen",
  checkin_open: "Check-in offen",
  checked_in: "Eingecheckt",
  closed: "Geschlossen",
  community: "Community",
  completed: "Beendet",
  confirmed: "Bestätigt",
  conflict: "Klärung nötig",
  countered: "Gegenvorschlag",
  declined: "Abgelehnt",
  deleted: "Gelöscht",
  disputed: "In Klärung",
  // Ausgeschieden (#1553): nur über den Umbauplan der Turnierleitung - wie im Web (tournamentLabels.js).
  disqualified: "Disqualifiziert",
  draft: "Entwurf",
  escalated: "Turnierleitung nötig",
  finished: "Beendet",
  forfeit: "Wertung",
  free: "Frei",
  in_progress: "Läuft",
  inactive: "Inaktiv",
  internal: "Intern",
  live: "Live",
  locked: "Gesperrt",
  members: "Vereinsmitglieder",
  moderator: "Moderator",
  needs_review: "Prüfung nötig",
  no_show: "Nicht erschienen",
  offline: "Offline",
  online: "Online",
  organizer: "Turnierleitung",
  paused: "Pausiert",
  pending: "Ausstehend",
  player: "Spieler",
  player_confirmed: "Beide melden",
  player_reported: "Von Spieler gemeldet",
  proposed: "Vorschlag offen",
  public: "Öffentlich",
  ready: "Bereit",
  referee: "Schiedsrichter",
  registered: "Angemeldet",
  registration_closed: "Anmeldung geschlossen",
  registration_open: "Anmeldung offen",
  registration_pending: "Anmeldung geplant",
  rejected: "Abgelehnt",
  reported: "Gemeldet",
  reported_by_me: "Von dir gemeldet",
  reported_by_opponent: "Vom Gegner gemeldet",
  requires_admin: "Admin-Prüfung nötig",
  requires_staff: "Turnierleitung nötig",
  reserved: "Reserviert",
  result_conflict: "Ergebnis in Klärung",
  result_pending: "Ergebnis offen",
  result_reported: "Ergebnis gemeldet",
  results_published: "Ergebnisse veröffentlicht",
  scheduled: "Geplant",
  scorekeeper: "Ergebnis-Erfasser",
  staff_only: "Nur Turnierleitung",
  station_manager: "Station-Crew",
  stream_operator: "Stream-Team",
  superadmin: "Superadmin",
  tournament_admin: "Turnier-Admin",
  unpublished: "Unveröffentlicht",
  waitlist: "Warteliste",
  waiting_result: "Wartet auf Ergebnis",
  withdrawn: "Ausgetreten",
};

const EVENT_MODE_LABELS: Record<string, string> = {
  hybrid: "Hybrid",
  local: "Vor Ort",
  online: "Online",
};

const RESULT_ENTRY_MODE_LABELS: Record<string, string> = {
  hybrid: "Ergebnisse: Hybrid",
  player_confirmed: "Ergebnisse: beide melden",
  staff_only: "Ergebnisse: Turnierleitung",
};

const SCHEDULE_MODE_LABELS: Record<string, string> = {
  fixed_by_staff: "Termin: festgelegt",
  hybrid: "Termin: Hybrid",
  player_proposal: "Termin: Vorschläge",
};

// Wie /api/events/meta im Backend - dieselben Begriffe wie auf der Webseite.
const EVENT_TYPE_LABELS: Record<string, string> = {
  general: "Allgemein",
  public_event: "Öffentliches Event",
  club_evening: "Vereinsabend",
  lan_party: "LAN-Party",
  online_event: "Online Event",
  expo: "Messe / Expo",
  community_evening: "Community-Abend",
  grill_evening: "Grillabend",
  mario_kart_event: "Mario Kart Event",
  f1_event: "F1 Event",
  internal: "Interner Termin",
  sponsor_action: "Sponsorenaktion",
  tournament_finals: "Turnier-Finals",
};

// Wie /api/news/meta im Backend.
const NEWS_CATEGORY_LABELS: Record<string, string> = {
  club: "Verein",
  tournaments: "Turniere",
  events: "Events",
  community: "Community",
  sponsors: "Sponsoren",
  members: "Mitglieder",
  teams: "Teams",
  announcement: "Ankündigung",
  recap: "Rückblick",
  video: "Video",
  maintenance: "Wartung",
};

function humanizeStatus(value: string) {
  return value
    .replace(/_/g, " ")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/^\w/, (char) => char.toUpperCase());
}

// Turnierformate wie in frontend/src/lib/tournamentLabels.js. Der Schlüssel
// wird ohne Unterstriche und Großbuchstaben verglichen, weil ältere Turniere
// "ffacustombracket" oder "singleelim" tragen und so roh auf der Karte
// standen (#246). Glossar wie im Web (#2124 TP10, #2111 F1, #2173): K.-o.,
// Doppel-K.-o.; `league` heißt als Turnierformat „Jeder gegen jeden – Hin- und
// Rückrunde“, nur eine Liga-Staffel heißt „Liga“ (formatTournamentDisplay).
const TOURNAMENT_FORMAT_LABELS: Record<string, string> = {
  single_elim: "K.-o.",
  single_elimination: "K.-o.",
  double_elim: "Doppel-K.-o.",
  double_elimination: "Doppel-K.-o.",
  round_robin: "Jeder gegen jeden – einfach",
  round_robin_groups: "Jeder-gegen-jeden-Gruppen",
  swiss: "Schweizer System",
  groups: "Gruppenphase",
  ffa: "Mehrspieler frei",
  battle_royale: "Mehrspieler frei",
  league: "Jeder gegen jeden – Hin- und Rückrunde",
  ffa_league: "Mehrspieler-Liga",
  time_trial: "Zeitfahren",
  grand_prix: "Rennserie",
  custom_bracket: "Freier Turnierbaum",
  ffa_custom_bracket: "Mehrspieler freier Turnierbaum",
  ffa_single_elimination: "FFA Single Elimination",
  simple: "Einzelrunde",
};

const TOURNAMENT_FORMAT_BY_KEY: Record<string, string> = Object.fromEntries(
  Object.entries(TOURNAMENT_FORMAT_LABELS).map(([key, label]) => [normalizeKey(key), label]),
);

function normalizeKey(value: string) {
  return value.toLowerCase().replace(/[^a-z0-9]/g, "");
}

export function formatTournamentFormat(value?: string | null) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  return TOURNAMENT_FORMAT_BY_KEY[normalizeKey(raw)] || humanizeStatus(raw);
}

// Wie TEAM_MODE_LABELS im Web (frontend/src/lib/tournamentLabels.js, Nachzug #2173): Einzelspieler oder Team.
export function formatTeamMode(value?: string | null) {
  if (!value || value === "solo") return "Einzelspieler";
  if (["team", "duo", "squad"].includes(value)) return "Team";
  return value.replace(/_/g, " ");
}

/**
 * Der Formatname eines Turniers wie `formatTournamentDisplay` im Web: ein eigener Name zuerst, eine Liga-Staffel heißt
 * „Liga“ (der lange Name gilt nur für Turniere, #2111 F1), sonst der Name des Formats.
 */
export function formatTournamentDisplay(tournament?: { format?: string | null; format_label?: string | null; format_display_name?: string | null; league_context?: unknown } | null) {
  if (!tournament) return "";
  const custom = String(tournament.format_label || tournament.format_display_name || "").trim();
  if (custom) return custom;
  if (tournament.league_context) return "Liga";
  return formatTournamentFormat(tournament.format);
}

// Nutzerarten aus dem Backend (models.UserType) und Rollen, wie sie in
// Spielerlisten stehen. "community_user" stand vorher roh unter dem Namen.
const ROLE_LABELS: Record<string, string> = {
  admin: "Admin",
  club_member: "Vereinsmitglied",
  community_user: "Community",
  guest: "Gast",
  member: "Vereinsmitglied",
  moderator: "Moderator",
  organizer: "Turnierleitung",
  player: "Spieler",
  staff: "Staff",
  superadmin: "Superadmin",
};

export function formatRole(value?: string | null) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  return ROLE_LABELS[raw.toLowerCase()] || formatStatus(raw);
}

// Mitgliedsarten und -status der Vereinsmitgliedschaft (membership_routes).
const MEMBERSHIP_TYPE_LABELS: Record<string, string> = {
  ordinary: "Ordentliches Mitglied",
  supporting: "Förderndes Mitglied",
  honorary: "Ehrenmitglied",
  youth: "Jugendmitglied",
  family: "Familienmitglied",
};

const MEMBERSHIP_STATUS_LABELS: Record<string, string> = {
  active: "Aktiv",
  honorary: "Ehrenmitglied",
  pending: "Beantragt",
  paused: "Ruhend",
  inactive: "Inaktiv",
  ended: "Beendet",
};

export function formatMembershipType(value?: string | null) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  return MEMBERSHIP_TYPE_LABELS[raw.toLowerCase()] || humanizeStatus(raw);
}

export function formatMembershipStatus(value?: string | null) {
  const raw = String(value || "").trim();
  if (!raw) return "";
  return MEMBERSHIP_STATUS_LABELS[raw.toLowerCase()] || formatStatus(raw);
}

