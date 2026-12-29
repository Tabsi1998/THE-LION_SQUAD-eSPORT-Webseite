import { formatWhen } from "./format";

// Abstimmungen am Event (#2612) in der App - dieselben Wörter und Regeln wie im Web (frontend/src/lib/eventPolls.js und
// components/tls/ballot/BallotParts.jsx). Der Server entscheidet, ob abgestimmt werden darf (`can_vote`, `reason_text`)
// und ob das Ergebnis zu sehen ist (`result`, `result_hidden`) - die App erklärt es nur. Die Zeiten kommen in UTC und
// stehen hier in Wiener Zeit (formatWhen).

export type PollOption = { code: string; label: string };
export type PollRight = { right_id: string; for?: string; state?: string; choices?: string[]; can_use?: boolean };
export type PollResultRow = { code: string; label: string; count: number };
export type PollResult = { counts?: PollResultRow[]; valid?: number; winner?: string; winner_label?: string; outcome?: string; outcome_label?: string };
export type EventPoll = {
  id: string;
  question: string;
  options: PollOption[];
  max_choices?: number;
  multiple?: boolean;
  closes_at?: string | null;
  closed_at?: string | null;
  results_visibility?: string;
  voters?: string;
  status?: string;
  rights: PollRight[];
  can_vote?: boolean;
  reason?: string | null;
  reason_text?: string;
  result?: PollResult | null;
  result_hidden?: boolean;
  // Über die Pläne eines Standorts (#2636): der Standort und die abgesagten Pläne - durchgestrichen, nicht mehr wählbar.
  location_key?: string | null;
  cancelled_options?: CancelledOption[];
  // Live-Abstimmung am Event-Abend (#1670): Art und Name der Art - sie wartet (`status: "waiting"`), bis die Leitung öffnet.
  audience?: string | null;
  audience_label?: string;
};

export type CancelledOption = { code: string; label: string; reason?: string | null };

const isObject = (value: unknown): value is Record<string, unknown> => Boolean(value) && typeof value === "object" && !Array.isArray(value);

/** Eine Abstimmung in sicherer Form (#986, wie normalizeBallot im Web): ohne Kennung `null`, Kaputtes fällt heraus. */
export function normalizePoll(raw: unknown): EventPoll | null {
  if (!isObject(raw) || raw.id == null || raw.id === "") return null;
  const poll = raw as unknown as EventPoll;
  return {
    ...poll,
    id: String(raw.id),
    question: typeof raw.question === "string" ? raw.question : "",
    options: (Array.isArray(raw.options) ? raw.options : []).filter((option) => isObject(option) && option.code != null && option.code !== "") as PollOption[],
    rights: (Array.isArray(raw.rights) ? raw.rights : []).filter((right) => isObject(right) && right.right_id != null) as PollRight[],
    cancelled_options: (Array.isArray(raw.cancelled_options) ? raw.cancelled_options : [])
      .filter((option) => isObject(option) && option.code != null && option.code !== "") as CancelledOption[],
  };
}

/** Hinter einem abgesagten Plan unter der Abstimmung (#2636), wie im Web: „– abgesagt: Lift zu“. */
export function cancelledOptionText(option: CancelledOption): string {
  const reason = String(option.reason || "").trim();
  return ` – abgesagt${reason ? `: ${reason}` : ""}`;
}

/** Eine Liste von Abstimmungen in sicherer Form - Unbrauchbares fällt heraus. */
export function normalizePollList(list: unknown): EventPoll[] {
  return (Array.isArray(list) ? list : []).map(normalizePoll).filter((poll): poll is EventPoll => Boolean(poll));
}

/** Der Satz über den Abstimmungen - wie im Web, mit Begleitpersonen nur, wo eine Abstimmung sie mitnimmt. */
export function pollsIntro(polls: EventPoll[]): string {
  return polls.some((poll) => poll.voters === "with_companions")
    ? "Abstimmen können alle, die angemeldet sind – wo es dabeisteht, auch ihre Begleitpersonen mit eigenem Konto. Deine Stimme siehst nur du – angezeigt werden nur die Zahlen."
    : "Abstimmen können alle, die angemeldet sind. Deine Stimme siehst nur du – angezeigt werden nur die Zahlen.";
}

/** Das Schild der Karte: offen, schon abgestimmt oder beendet. */
export function pollChip(poll: EventPoll | null | undefined): { kind: "done" | "joined" | "soon" | "waiting"; label: string } {
  if (poll?.status === "closed") return { kind: "done", label: "Beendet" };
  if (poll?.status === "waiting") return { kind: "waiting", label: "Gleich offen" };
  const voted = (poll?.rights || []).some((right) => right?.state === "used");
  return voted ? { kind: "joined", label: "Abgestimmt" } : { kind: "soon", label: "Offen" };
}

/** Die Frist in einem Satz - offen bis …, beendet seit …, oder offen bis zum Beenden. */
export function pollDeadlineText(poll: EventPoll | null | undefined, now = new Date()): string {
  if (poll?.status === "closed") {
    const end = poll.closed_at || poll.closes_at;
    return end ? `Beendet seit ${formatWhen(end, { now })}` : "Beendet";
  }
  if (poll?.status === "waiting") return "Die Leitung öffnet sie gleich – dann hier abstimmen";
  return poll?.closes_at ? `Abstimmen bis ${formatWhen(poll.closes_at, { now })}` : "Offen, bis die Verwaltung sie beendet";
}

/** Was die Abstimmung erlaubt: eine oder mehrere Antworten, Ergebnis sofort oder später, Begleitpersonen. */
export function pollRuleText(poll: EventPoll | null | undefined): string {
  if (poll?.audience) return "Live-Abstimmung · Eine Stimme je Person · Stand live am TV";
  const max = Number(poll?.max_choices) || 1;
  const choices = max > 1 ? `Bis zu ${max} Antworten` : "Eine Antwort";
  const result = poll?.results_visibility === "after_close"
    ? (poll?.closes_at ? "Ergebnis nach der Frist" : "Ergebnis nach dem Ende")
    : "Ergebnis sofort sichtbar";
  const voters = poll?.voters === "with_companions" ? " · Auch Begleitpersonen stimmen ab" : "";
  return `${choices} · ${result}${voters}`;
}

/** Warum das Ergebnis noch fehlt. */
export function pollHiddenText(poll: EventPoll | null | undefined, now = new Date()): string {
  return poll?.closes_at
    ? `Das Ergebnis erscheint nach der Frist (${formatWhen(poll.closes_at, { now })}).`
    : "Das Ergebnis erscheint, sobald die Abstimmung beendet ist.";
}

/** Eine Antwort an- oder abwählen: bei einer Antwort ersetzt sie die alte, bei mehreren bis zur Grenze. */
export function toggleChoice(current: string[], code: string, max = 1): string[] {
  const list = Array.isArray(current) ? current : [];
  if (list.includes(code)) return list.filter((item) => item !== code);
  if ((Number(max) || 1) <= 1) return [code];
  return list.length >= max ? list : [...list, code];
}

/** Die eigene Stimme: das eine Stimmrecht der Person - als Angemeldete oder als Begleitperson (#2615). */
export function chosenOf(poll: EventPoll | null | undefined): string[] {
  const choices = poll?.rights?.[0]?.choices;
  return Array.isArray(choices) ? choices : [];
}

export function sameChoices(a: string[], b: string[]): boolean {
  return a.length === b.length && a.every((code) => b.includes(code));
}

/** Anteil einer Antwort an den gültigen Stimmen, gerundet - 0 ohne Stimmen. */
export function sharePercent(count: unknown, valid: unknown): number {
  const total = Number(valid) || 0;
  return total > 0 ? Math.round(((Number(count) || 0) / total) * 100) : 0;
}

/** Braucht der Grund einen Weg zur Anmeldung? Wie im Web: ohne Konto, oder als Begleitung ohne Konto. */
export function pollNeedsSignIn(poll: EventPoll, signedIn: boolean): boolean {
  return poll.reason === "login" || (poll.reason === "companion_needs_account" && !signedIn);
}

/** Wartet oder läuft eine Live-Abstimmung (#1670)? Dann lädt die App nach, wie das Web (LIVE_POLL_MS). */
export function hasLivePoll(polls: readonly (EventPoll | null | undefined)[] | null | undefined): boolean {
  return (polls || []).some((poll) => Boolean(poll?.audience) && (poll?.status === "open" || poll?.status === "waiting"));
}
