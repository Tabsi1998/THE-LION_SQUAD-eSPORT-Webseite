// Check-in vor Ort durch die Turnierleitung (#1161, #2393): was der Reiter „Check-in“ zeigt und zählt - dieselben Regeln
// und Wörter wie im Web (frontend/src/lib/tournamentCheckin.js, tournamentFillIn.js, onsiteFees.js). Die Liste kommt
// vom Server (GET /tournaments/<slug>/lead/checkin), abgehakt wird über POST …/registrations/<rid>/checkin - Web und App
// gleich. Der Zähler rechnet aus dem angezeigten Stand, damit er beim Tippen sofort stimmt (optimistisch, mit Rücknahme).
import { formatCents } from "./startFee";

export type CheckinStatus = "pending" | "approved" | "checked_in" | "no_show";

export type CheckinMember = { id: string; name: string; role?: "starter" | "substitute" | "member"; leader?: boolean; present?: boolean };

export type CheckinRow = {
  id: string;
  name: string;
  ingame_name?: string | null;
  team_tag?: string | null;
  status: CheckinStatus | string;
  checked_in?: boolean;
  checked_in_at?: string | null;
  kind?: "solo" | "team";
  /** Startgeld: offen, bezahlt, zahlt vor Ort - oder nichts zu zahlen. Beträge nur, wenn der Server sie schickt. */
  fee?: "open" | "paid" | "onsite" | null;
  fee_cents?: number | null;
  fee_currency?: string | null;
  fee_method?: "cash" | "card" | null;
  onsite?: boolean;
  members?: CheckinMember[];
  lineup_set?: boolean;
  members_present?: number;
};

export type CheckinBoardData = {
  applies?: boolean;
  team_mode?: boolean;
  rows?: CheckinRow[];
  waitlist_moves_up?: boolean;
  tournament?: { id?: string; slug?: string; title?: string; self_checkin?: boolean };
};

export type CheckinFilter = "missing" | "present" | "all";
export type Pending = Record<string, CheckinStatus>;

// Groß/klein und Akzente egal, ß wie ss: „Strasse“ findet „Straße“ und umgekehrt.
const fold = (value: unknown) => String(value || "")
  .normalize("NFD")
  .replace(/[̀-ͯ]/g, "")
  .toLowerCase()
  .replace(/ß/g, "ss");

/** Der angezeigte Stand einer Zeile: was gerade gespeichert wird, sonst der Stand vom Server. */
export function shownStatus(row: Pick<CheckinRow, "id" | "status"> | null | undefined, pending: Pending = {}): string {
  return (row && pending[row.id]) || row?.status || "approved";
}

/** Suche nach Name, Spielname, Team-Kürzel und - bei Teams - den Namen der Mitglieder. */
export function checkinMatches(row: Partial<CheckinRow> | null | undefined, query: string): boolean {
  const words = fold(query).split(" ").filter(Boolean);
  if (!words.length) return true;
  const haystack = fold([
    row?.name, row?.ingame_name, row?.team_tag,
    ...(row?.members || []).map((member) => member.name),
  ].filter(Boolean).join(" "));
  return words.every((word) => haystack.includes(word));
}

/** Filter „Fehlen noch“, „Da“, „Alle“. */
export function checkinFilter(row: CheckinRow, filter: CheckinFilter, pending: Pending = {}): boolean {
  const status = shownStatus(row, pending);
  if (filter === "missing") return status === "approved" || status === "pending";
  if (filter === "present") return status === "checked_in";
  return true;
}

export type CheckinCounts = { total: number; present: number; noShow: number; missing: number; feeOpen: number; feeOnsite: number };

/** Zähler aus dem angezeigten Stand: „13 von 16 da“ - wer als nicht erschienen markiert ist, zählt weiter mit. */
export function checkinCounts(rows: CheckinRow[] = [], pending: Pending = {}): CheckinCounts {
  let present = 0;
  let noShow = 0;
  let feeOpen = 0;
  let feeOnsite = 0;
  for (const row of rows) {
    const status = shownStatus(row, pending);
    if (status === "checked_in") present += 1;
    if (status === "no_show") noShow += 1;
    if (row.fee === "open") feeOpen += 1;
    if (row.fee === "onsite") feeOnsite += 1;
  }
  return { total: rows.length, present, noShow, missing: rows.length - present - noShow, feeOpen, feeOnsite };
}

/** „13 von 16 da“ - auch für den Vorleser. */
export function checkinCounterText(counts: Pick<CheckinCounts, "present" | "total"> | null | undefined): string {
  return `${counts?.present ?? 0} von ${counts?.total ?? 0} da`;
}

/** Die kleine Zeile unter dem Zähler: „2 fehlen noch · 1 nicht erschienen · 3 Startgeld offen“. */
export function checkinSummary(counts: CheckinCounts | null | undefined): string {
  const parts: string[] = [];
  if (counts?.missing) parts.push(`${counts.missing} ${counts.missing === 1 ? "fehlt" : "fehlen"} noch`);
  if (counts?.noShow) parts.push(`${counts.noShow} nicht erschienen`);
  if (counts?.feeOpen) parts.push(`${counts.feeOpen} Startgeld offen`);
  if (counts?.feeOnsite) parts.push(`${counts.feeOnsite} ${counts.feeOnsite === 1 ? "zahlt" : "zahlen"} vor Ort`);
  if (!parts.length && counts?.total) return "Alle da.";
  return parts.join(" · ");
}

/** Betrag fürs Etikett - nur, wenn der Server ihn schickt (Bereich Finanzen bzw. vor Ort). */
export function feeAmount(row: Pick<CheckinRow, "fee_cents" | "fee_currency"> | null | undefined): string {
  if (row?.fee_cents == null) return "";
  return formatCents(row.fee_cents, row.fee_currency || "EUR");
}

/** Vor Ort (#2869): „Zahlt vor Ort · 15,00 €“ bzw. „Bezahlt bar · 15,00 €“. Kassiert wird im Web. */
export function onsiteChip(row: Pick<CheckinRow, "fee" | "fee_cents" | "fee_currency" | "fee_method"> | null | undefined): string {
  const amount = feeAmount(row);
  if (row?.fee_method) return `Bezahlt ${row.fee_method === "card" ? "mit Karte" : "bar"}${amount ? ` · ${amount}` : ""}`;
  if (row?.fee === "onsite") return `Zahlt vor Ort${amount ? ` · ${amount}` : ""}`;
  return "";
}

/** Team-Zeile: „Spielt“, „Ersatz“ oder schlicht Mitglied. */
export function memberGroups(row: Pick<CheckinRow, "members" | "lineup_set"> | null | undefined): Array<{ key: string; label: string; members: CheckinMember[] }> {
  const members = row?.members || [];
  if (!row?.lineup_set) return [{ key: "member", label: "", members }];
  return [
    { key: "starter", label: "Spielt", members: members.filter((member) => member.role === "starter") },
    { key: "substitute", label: "Ersatz", members: members.filter((member) => member.role === "substitute") },
  ].filter((group) => group.members.length);
}

export type CheckinAnswer = {
  status?: string;
  checked_in_at?: string | null;
  waitlist_moved_up?: string[];
  waitlist_moved_up_names?: Array<string | null | undefined>;
  placement?: { ok?: boolean; kind?: string; detail?: string } | null;
};

/**
 * Die Meldung nach einem Tipp. Bei „Nicht erschienen“ mit Nachrücken nennt sie, wer von der Warteliste nachgerückt ist -
 * der Server schickt die Namen mit (`waitlist_moved_up_names`, nur für die Turnierleitung).
 */
export function checkinStatusText(status: string, data: CheckinAnswer | null | undefined): string {
  if (status === "checked_in") return "Check-in gesetzt.";
  if (status !== "no_show") return "Check-in zurückgenommen.";
  const moved = data?.waitlist_moved_up || [];
  if (!moved.length) return "Nicht erschienen gesetzt.";
  const names = moved.map((_, index) => String(data?.waitlist_moved_up_names?.[index] || "").trim()).filter(Boolean);
  if (names.length === moved.length) return `Nicht erschienen gesetzt – Nachrücker: ${names.join(", ")}.`;
  return `Nicht erschienen gesetzt – ${moved.length === 1 ? "1 Person rückt" : `${moved.length} Personen rücken`} von der Warteliste nach.`;
}

/** Nach dem Check-in-Ende (#1551): ist ein Platz im Baum frei geworden, sagt der Server, wohin jemand nachrückt. */
export function placementMessage(placement: CheckinAnswer["placement"]): { tone: "success" | "warning"; text: string } | null {
  if (!placement) return null;
  if (!placement.ok) return { tone: "warning", text: placement.detail || "Im Turnierbaum ist kein Platz frei." };
  if (placement.kind === "bye") return { tone: "success", text: "Rückt auf einen Platz mit Freilos nach – dieses Spiel wird jetzt gespielt." };
  if (placement.kind === "heat_seat") return { tone: "success", text: "Rückt auf einen freien Platz in einem Lauf nach, der noch nicht begonnen hat." };
  return { tone: "success", text: "Rückt auf den Platz einer Person „Nicht erschienen“ nach." };
}

/**
 * Lehnt der Server ab, weil das Turnier voll ist (#2938, 409 mit `code: "tournament_full"`)? Dann fragt die Zeile nach
 * und schickt erst nach „Trotzdem eintragen“ `allow_overbooking`. Gibt die Meldung des Servers zurück, sonst "".
 */
export function tournamentFullMessage(error: unknown): string {
  const response = (error as { response?: { status?: number; data?: { detail?: unknown } } } | null)?.response;
  const detail = response?.data?.detail as { code?: string; message?: string } | undefined;
  if (response?.status !== 409 || !detail || typeof detail !== "object" || detail.code !== "tournament_full") return "";
  return detail.message || "Das Turnier ist voll.";
}

/**
 * Wo die Leitung eine ausstehende Anmeldung freigibt: in der Turnierverwaltung im Web, Reiter Teilnehmer - die Freigabe
 * prüft Platz und Startgeld und schickt die Bestätigung. Abhaken geht danach in der App.
 */
export function approvePath(tournamentId: string): string {
  return `/admin/tournaments/${encodeURIComponent(tournamentId)}?tab=participants`;
}

/** Der Server übernimmt: die Zeile bekommt seinen Stand (kein Zurückspringen dazwischen). */
export function applyAnswer(board: CheckinBoardData | null, rowId: string, status: string, data: CheckinAnswer | null | undefined): CheckinBoardData | null {
  if (!board) return board;
  const next = data?.status || status;
  return {
    ...board,
    rows: (board.rows || []).map((row) => (row.id === rowId
      ? { ...row, status: next, checked_in: next === "checked_in", checked_in_at: next === "checked_in" ? data?.checked_in_at || row.checked_in_at || null : null }
      : row)),
  };
}
