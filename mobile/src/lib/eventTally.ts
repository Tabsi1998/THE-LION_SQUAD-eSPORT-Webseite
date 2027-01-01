import * as Crypto from "expo-crypto";
import { formatCents } from "./startFee";
import type { StatusKindName, StatusVariant } from "./statusKinds";

// Getränke-Strichliste am Event (#2616) in der App - wie im Web (frontend/src/lib/eventTally.js): beschriften, je Tipp
// eine Kennung machen und die Antwort des Servers in feste Form bringen. Gerechnet wird am Server (services/event_tally.py:
// Summen, „bezahlt“, Zeitfenster, wer was darf) - die App zeigt nur, was er sagt.
// Getränkebilder (#2634): `image_url` am Getränk und `drink_image_url` am Strich - kommen sie (noch) nicht, steht ein
// Glas-Symbol da und nichts bricht.

// Bestand aus dem Lager (#2655): `sold_out` bei 0, `stock_left` nur ab 5 Stück abwärts - beide optional; ein Server ohne
// Bestand schickt sie nicht, dann steht die Kachel wie bisher.
export type TallyDrink = { id: string; name: string; price_cents: number; image_url: string | null; sold_out?: boolean; stock_left?: number | null };

export type StockHint = { soldOut: boolean; left: number | null; label: string };

/** Was die Kachel zum Bestand sagt (#2655, wie stockHint im Web): „Ausverkauft“, „Nur noch 3“ oder nichts. */
export function stockHint(drink: Pick<TallyDrink, "sold_out" | "stock_left"> | null | undefined): StockHint {
  if (drink?.sold_out === true) return { soldOut: true, left: 0, label: "Ausverkauft" };
  const raw = drink?.stock_left;
  const left = typeof raw === "number" && Number.isInteger(raw) && raw > 0 ? raw : null;
  return { soldOut: false, left, label: left === null ? "" : `Nur noch ${left}` };
}
export type TallyMark = {
  id: string;
  drink_id: string | null;
  drink_name: string;
  price_cents: number;
  created_at: string | null;
  via: string | null;
  via_label: string;
  can_revoke: boolean;
  drink_image_url: string | null;
};
/** Eine eigene Zahlung (#3317): `payout` ist ausgezahltes Guthaben; zurücknehmen nur, was man selbst am Handy eingetragen hat. */
export type TallyPayment = {
  id: string;
  cents: number;
  payout: boolean;
  /** Bar, vom letzten Mal, auf die nächste Liste oder auf Rechnung (#3328); ein älterer Server schickt nichts. */
  kind?: string;
  paid_at: string | null;
  via_label: string;
  can_revoke: boolean;
};
export type TallyGuest = {
  key: string;
  count: number;
  total_cents: number;
  paid_cents: number;
  /** Guthaben: bezahlt, aber noch nicht vertrunken. */
  overpaid_cents?: number;
  balance_cents: number;
  /** Getränkekonto und Rechnung (#3328): vom letzten Mal, auf die nächste Liste (+ offen, − Guthaben), auf Rechnung. */
  carry_cents?: number;
  moved_cents?: number;
  invoiced_cents?: number;
  invoice_paid?: boolean;
  pay_status: "none" | "open" | "paid";
  marks: TallyMark[];
  payments: TallyPayment[];
};
export type EventTally = {
  enabled: true;
  status: "open" | "closed";
  drinks: TallyDrink[];
  window: "open" | "before" | "after" | "none";
  window_text: string;
  can_mark: boolean;
  reason: string | null;
  reason_text: string;
  own: TallyGuest | null;
};

/** So lange gilt eine Tipp-Kennung ohne Antwort weiter (wie im Web, Review #2616-2): ein Doppeltipp oder ein schneller
 *  zweiter Versuch nach einem Netzfehler zählt einmal - ein Tipp eine Minute später ist ein neuer Strich. */
export const TAP_REUSE_MS = 60000;

export type TapStore = Record<string, { id: string; at: number }>;

/** Eine Kennung je Tipp - der Server nimmt 8 bis 64 Zeichen aus Buchstaben, Ziffern, „-“ und „_“. */
export function newTapId(): string {
  try {
    const id = Crypto.randomUUID();
    if (/^[A-Za-z0-9_-]{8,64}$/.test(id)) return id;
  } catch {
    // ohne Krypto-Modul weiter mit Zufall
  }
  const part = () => Math.random().toString(36).slice(2, 10);
  return `t${Date.now().toString(36)}${part()}${part()}`.slice(0, 40);
}

/** Die Kennung für einen Tipp auf ein Getränk: dieselbe, solange der letzte Tipp dort noch keine Antwort hat und jünger
 *  als `TAP_REUSE_MS` ist - sonst eine neue. */
export function tapFor(store: TapStore, slot: string, now = Date.now()): string {
  const open = store[slot];
  if (open && now - open.at < TAP_REUSE_MS) return open.id;
  const id = newTapId();
  store[slot] = { id, at: now };
  return id;
}

/** Der Tipp ist entschieden (Antwort da): der nächste bekommt eine neue Kennung. Ohne `slot` alle. */
export function forgetTaps(store: TapStore, slot?: string): void {
  if (slot === undefined) Object.keys(store).forEach((key) => delete store[key]);
  else delete store[slot];
}

/** „3,50 €“ - immer mit zwei Stellen. */
export function euro(cents: unknown): string {
  return formatCents(Number(cents) || 0);
}

type TallyChip = { kind: StatusKindName; label: string; variant?: StatusVariant };

/** Schild je Person wie im Web (#1306): bezahlt ruhig mit Haken, offen wartet, sonst keine Striche. */
export function payChip(guest: Pick<TallyGuest, "pay_status" | "overpaid_cents" | "invoiced_cents" | "moved_cents" | "invoice_paid"> | null | undefined): TallyChip {
  if (Number(guest?.overpaid_cents) > 0) return { kind: "joined", variant: "quiet", label: "Guthaben" };
  if (guest?.pay_status === "paid" && Number(guest.invoiced_cents) > 0 && !guest.invoice_paid) return { kind: "waiting", label: "Auf Rechnung" };
  if (guest?.pay_status === "paid" && Number(guest.moved_cents) > 0) return { kind: "joined", variant: "quiet", label: "Übertragen" };
  if (guest?.pay_status === "paid") return { kind: "joined", variant: "quiet", label: "Bezahlt" };
  if (guest?.pay_status === "open") return { kind: "waiting", label: "Offen" };
  return { kind: "soon", label: "Keine Striche" };
}

/** Schild der Liste wie im Web: offen (grüner Rahmen wie „Frei“) oder abgeschlossen. */
export function listChip(status: string | null | undefined): TallyChip {
  return status === "closed" ? { kind: "done", label: "Abgeschlossen" } : { kind: "free", label: "Offen" };
}

/** Ein Satz zur eigenen Summe: „2 Striche · 5,50 €“, mit Bezahltem und Rest, wenn schon abgehakt wurde. */
export function sumLine(guest: Pick<TallyGuest, "count" | "total_cents" | "paid_cents" | "balance_cents" | "overpaid_cents" | "carry_cents" | "moved_cents" | "invoiced_cents"> | null | undefined): string {
  if (!guest) return "";
  const count = Number(guest.count) || 0;
  const parts = [`${count} ${count === 1 ? "Strich" : "Striche"}`, euro(guest.total_cents)];
  const carry = Number(guest.carry_cents) || 0;
  const moved = Number(guest.moved_cents) || 0;
  const invoiced = Number(guest.invoiced_cents) || 0;
  const cash = (Number(guest.paid_cents) || 0) - carry - moved - invoiced;
  if (cash > 0) parts.push(`bezahlt ${euro(cash)}`);
  if (carry) parts.push(`vom letzten Mal ${euro(Math.abs(carry))} ${carry > 0 ? "Guthaben" : "offen"}`);
  if (invoiced > 0) parts.push(`auf Rechnung ${euro(invoiced)}`);
  if (moved) parts.push(`auf die nächste Liste ${euro(Math.abs(moved))} ${moved < 0 ? "Guthaben" : "offen"}`);
  if (cash > 0 || carry || invoiced > 0 || moved) {
    if (Number(guest.balance_cents) > 0) parts.push(`offen ${euro(guest.balance_cents)}`);
    if (Number(guest.overpaid_cents) > 0) parts.push(`Guthaben ${euro(guest.overpaid_cents)}`);
  }
  return parts.join(" · ");
}

type ErrorLike = { response?: { status?: number; data?: { detail?: unknown } } } | null | undefined;

/** Die Fehlermeldung des Servers als Satz (Fehler in Warnfarbe, nie in Live-Rot). Ohne Antwort: keine Verbindung. */
export function tallyError(err: unknown, fallback: string): string {
  const detail = (err as ErrorLike)?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (!(err as ErrorLike)?.response) return "Keine Verbindung – bitte gleich noch einmal tippen.";
  return fallback;
}

/** Ob der Server mit seiner Antwort entschieden hat (dann gilt die Kennung des Tipps nicht mehr). */
export function answered(err: unknown): boolean {
  return Boolean((err as ErrorLike)?.response);
}

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function cents(value: unknown): number {
  const n = Number(value);
  return Number.isFinite(n) ? Math.round(n) : 0;
}

function image(value: unknown): string | null {
  const url = text(value).trim();
  return url ? url : null;
}

function drinkOf(raw: unknown): TallyDrink | null {
  const row = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : null;
  if (!row || !text(row.id)) return null;
  const drink: TallyDrink = { id: text(row.id), name: text(row.name) || "Getränk", price_cents: cents(row.price_cents), image_url: image(row.image_url) };
  // Bestand (#2655): nur übernehmen, was wirklich da ist - eine alte Antwort bleibt ohne diese Felder.
  if (row.sold_out === true) drink.sold_out = true;
  if (typeof row.stock_left === "number" && Number.isInteger(row.stock_left) && row.stock_left >= 0) drink.stock_left = row.stock_left;
  return drink;
}

function markOf(raw: unknown): TallyMark | null {
  const row = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : null;
  if (!row || !text(row.id)) return null;
  return {
    id: text(row.id),
    drink_id: text(row.drink_id) || null,
    drink_name: text(row.drink_name) || "Getränk",
    price_cents: cents(row.price_cents),
    created_at: text(row.created_at) || null,
    via: text(row.via) || null,
    via_label: text(row.via_label),
    can_revoke: row.can_revoke === true,
    drink_image_url: image(row.drink_image_url),
  };
}

function paymentOf(raw: unknown): TallyPayment | null {
  const row = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : null;
  if (!row || !text(row.id)) return null;
  return {
    id: text(row.id),
    cents: cents(row.cents),
    payout: row.payout === true,
    ...(text(row.kind) && row.kind !== "cash" ? { kind: text(row.kind) } : {}),
    paid_at: text(row.paid_at) || null,
    via_label: text(row.via_label),
    can_revoke: row.can_revoke === true,
  };
}

/**
 * Die Strichliste aus `event.tally` (bzw. aus der Antwort auf Strich/Zurücknehmen) in fester Form - oder `null`, wenn das
 * Event keine hat. Die eigene Liste ist der Eintrag mit `self` (der Server schickt am Handy nur die eigene).
 */
export function normalizeTally(raw: unknown): EventTally | null {
  const value = raw && typeof raw === "object" ? (raw as Record<string, unknown>) : null;
  if (!value || value.enabled !== true) return null;
  const guests = Array.isArray(value.guests) ? value.guests : [];
  const self = (guests.find((row) => row && typeof row === "object" && (row as Record<string, unknown>).self) ?? guests[0]) as Record<string, unknown> | undefined;
  const own: TallyGuest | null = self && typeof self === "object" ? {
    key: text(self.key),
    count: cents(self.count),
    total_cents: cents(self.total_cents),
    paid_cents: cents(self.paid_cents),
    balance_cents: cents(self.balance_cents),
    overpaid_cents: cents(self.overpaid_cents),
    ...(cents(self.carry_cents) ? { carry_cents: cents(self.carry_cents) } : {}),
    ...(cents(self.moved_cents) ? { moved_cents: cents(self.moved_cents) } : {}),
    ...(cents(self.invoiced_cents) ? { invoiced_cents: cents(self.invoiced_cents), invoice_paid: (self.invoice as { paid?: unknown } | null)?.paid === true } : {}),
    pay_status: self.pay_status === "paid" ? "paid" : self.pay_status === "open" ? "open" : "none",
    marks: (Array.isArray(self.marks) ? self.marks : []).map(markOf).filter((mark): mark is TallyMark => Boolean(mark)),
    // Eigene Zahlungen (#3317) - ein älterer Server schickt keine, dann bleibt die Liste leer.
    payments: (Array.isArray(self.payments) ? self.payments : []).map(paymentOf).filter((payment): payment is TallyPayment => Boolean(payment)),
  } : null;
  const window = text(value.window);
  return {
    enabled: true,
    status: value.status === "closed" ? "closed" : "open",
    drinks: (Array.isArray(value.drinks) ? value.drinks : []).map(drinkOf).filter((drink): drink is TallyDrink => Boolean(drink)),
    window: window === "before" || window === "after" || window === "none" ? window : "open",
    window_text: text(value.window_text),
    can_mark: value.can_mark === true,
    reason: text(value.reason) || null,
    reason_text: text(value.reason_text),
    own,
  };
}

/** Der Satz zum Zeitfenster - nur, solange die Liste offen ist und das Fenster gerade zu (vorher, danach, ohne Beginn). */
export function windowNotice(tally: Pick<EventTally, "status" | "window" | "window_text">): string {
  if (tally.status === "closed" || tally.window === "open") return "";
  return tally.window_text;
}

/** Striche vom Terminal und von der Verwaltung nimmt nur die Verwaltung zurück - der Hinweis, sobald so einer dasteht. */
export function needsAdminHint(tally: Pick<EventTally, "can_mark" | "own">): boolean {
  return Boolean(tally.can_mark && tally.own?.marks.some((mark) => !mark.can_revoke));
}

// Selbst einzahlen (#3317), auf Vertrauen wie im Web (components/tls/TallyCash.jsx): Geld in die Kassa werfen, Betrag
// antippen. Der Server nimmt über 0 bis 500 € auf einmal; alles über dem Offenen wird Guthaben.

/** Höchstens so viel auf einmal - wie `PAY_IN_MAX_CENTS` am Server. */
export const PAY_IN_MAX_CENTS = 50000;

/** Die festen Beträge, wie im Web. */
export const PAY_IN_AMOUNTS = [500, 1000, 2000, 5000];

/** Ein eingetippter Betrag in Cent: „20“, „3,50“, „3.5“ - sonst (leer, 0, Unsinn, zu hoch) `null`. */
export function amountCents(value: unknown): number | null {
  const raw = String(value ?? "").trim();
  if (!/^\d{1,3}(?:[.,]\d{1,2})?$/.test(raw)) return null;
  const result = Math.round(Number(raw.replace(",", ".")) * 100);
  return result > 0 && result <= PAY_IN_MAX_CENTS ? result : null;
}

/** Eine klare Absage des Servers (4xx) - bei Störung kann die Zahlung schon gebucht sein, dann bleibt die Kennung. */
export function refusedByServer(err: unknown): boolean {
  const status = Number((err as ErrorLike)?.response?.status) || 0;
  return status >= 400 && status < 500;
}

/** Eine Zeile der eigenen Zahlungen: „3,50 € bezahlt“ oder „5,00 € Guthaben ausgezahlt“. */
export function paymentLine(payment: Pick<TallyPayment, "cents" | "payout" | "kind">): string {
  const amount = euro(Math.abs(payment.cents));
  if (payment.kind === "invoice") return `${amount} auf Rechnung`;
  if (payment.kind === "carry_in") return `${amount} ${payment.cents > 0 ? "Guthaben" : "offen"} vom letzten Mal`;
  if (payment.kind === "carry_out") return `${amount} ${payment.cents < 0 ? "Guthaben" : "offen"} auf die nächste Liste`;
  return `${euro(Math.abs(payment.cents))} ${payment.payout ? "Guthaben ausgezahlt" : "bezahlt"}`;
}
