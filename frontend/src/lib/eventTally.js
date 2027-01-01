// Getränke-Strichliste am Event (#2616): kleine Helfer für Event-Seite, Terminal und Verwaltung. Gerechnet wird am Server
// (Summen, „bezahlt“, wer was darf) - hier wird nur beschriftet, gesucht und je Tipp eine Kennung gemacht.

import { formatWhen } from "@/lib/datetime";
import { formatCents } from "@/lib/pricing";

/** So lange steht die Bestätigung am Terminal, bevor es von selbst zu den Namen zurückgeht. */
export const TERMINAL_CONFIRM_MS = 5000;
/** So oft laden Verwaltung, Kasse, Terminal und Handy nach, solange die Seite sichtbar ist - neue Anmeldungen, ein Getränk
 *  mehr, der Bestand aus Dolibarr (#2655; älter als eine Minute liest ihn der Server dabei frisch). */
export const TALLY_REFRESH_MS = 30000;
export const TERMINAL_REFRESH_MS = TALLY_REFRESH_MS;

/** Wann der Bestand zuletzt aus Dolibarr gelesen wurde (#2655): „gerade eben“, „vor 20 s“, heute die Uhrzeit („15:13“),
 *  sonst Tag und Uhrzeit. */
export function readAgo(value, now = new Date()) {
  if (!value) return "";
  const at = new Date(value);
  if (Number.isNaN(at.getTime())) return "";
  const seconds = Math.round((now.getTime() - at.getTime()) / 1000);
  if (seconds < 5) return "gerade eben";
  if (seconds < 60) return `vor ${seconds} s`;
  const when = formatWhen(value, { now });
  return when.startsWith("heute ") ? when.slice("heute ".length) : when;
}

/** Eine Kennung je Tipp: ein Doppeltipp oder eine wiederholte Anfrage schickt dieselbe - der Server zählt sie einmal. */
export function newTapId() {
  const crypto = typeof globalThis !== "undefined" ? globalThis.crypto : undefined;
  if (crypto?.randomUUID) return crypto.randomUUID();
  const part = () => Math.random().toString(36).slice(2, 10);
  return `t${Date.now().toString(36)}${part()}${part()}`.slice(0, 40);
}

/** So lange gilt eine Tipp-Kennung ohne Antwort weiter (Review #2616-2): ein Doppeltipp oder ein schneller zweiter
 *  Versuch nach einem Netzfehler zählt einmal - ein Tipp eine Minute später ist ein neuer Strich. */
export const TAP_REUSE_MS = 60000;

/** Die Kennung für einen Tipp an einer Stelle (Getränk, am Terminal Gast und Getränk): dieselbe, solange der letzte
 *  Tipp dort noch keine Antwort hat und jünger als `TAP_REUSE_MS` ist - sonst eine neue. */
export function tapFor(store, slot, now = Date.now()) {
  const open = store[slot];
  if (open && now - open.at < TAP_REUSE_MS) return open.id;
  const id = newTapId();
  store[slot] = { id, at: now };
  return id;
}

/** Der Tipp ist entschieden (Antwort da, zurück zu den Namen): der nächste bekommt eine neue Kennung. Ohne `slot` alle. */
export function forgetTaps(store, slot) {
  if (slot === undefined) {
    Object.keys(store).forEach((key) => delete store[key]);
  } else {
    delete store[slot];
  }
}

/** „3,50 €“ - immer mit zwei Stellen. */
export function euro(cents) {
  return formatCents(Number(cents) || 0);
}

/** Schild für den Stand je Person: Guthaben oder bezahlt (Haken, ruhig), offen (wartet), keine Striche. */
export function payChip(guest) {
  if (Number(guest?.overpaid_cents) > 0) return { kind: "joined", variant: "quiet", label: "Guthaben" };
  if (guest?.pay_status === "paid" && Number(guest.invoiced_cents) > 0 && !guest.invoice?.paid) return { kind: "waiting", label: "Auf Rechnung" };
  if (guest?.pay_status === "paid" && Number(guest.moved_cents) > 0) return { kind: "joined", variant: "quiet", label: "Übertragen" };
  if (guest?.pay_status === "paid") return { kind: "joined", variant: "quiet", label: "Bezahlt" };
  if (guest?.pay_status === "open") return { kind: "waiting", label: "Offen" };
  return { kind: "soon", label: "Keine Striche" };
}

/** Schild für die Liste: offen oder abgeschlossen. */
export function listChip(status) {
  return status === "closed" ? { kind: "done", label: "Abgeschlossen" } : { kind: "free", label: "Offen" };
}

/** Was auf dieser Liste wirklich bezahlt wurde: ohne Stand vom letzten Mal, Rechnung und Übertrag (#3328). */
export function cashOf(guest) {
  const of = (key) => Number(guest?.[key]) || 0;
  return of("paid_cents") - of("carry_cents") - of("invoiced_cents") - of("moved_cents");
}

/** Vom letzten Mal, auf Rechnung, auf die nächste Liste (#3328) - je ein Satzteil, nur was es gibt. */
export function accountParts(guest) {
  const carry = Number(guest?.carry_cents) || 0;
  const moved = Number(guest?.moved_cents) || 0;
  return [
    carry ? `vom letzten Mal ${euro(Math.abs(carry))} ${carry > 0 ? "Guthaben" : "offen"}` : "",
    Number(guest?.invoiced_cents) > 0 ? `auf Rechnung ${euro(guest.invoiced_cents)}` : "",
    moved ? `auf die nächste Liste ${euro(Math.abs(moved))} ${moved < 0 ? "Guthaben" : "offen"}` : "",
  ].filter(Boolean);
}

/** Eine Zeile der Zahlungen: bar, ausgezahlt, vom letzten Mal, auf Rechnung oder auf die nächste Liste. */
export function paymentLine(payment) {
  const amount = euro(Math.abs(payment.cents));
  if (payment.kind === "invoice") return `${amount} auf Rechnung`;
  if (payment.kind === "carry_in") return `${amount} ${payment.cents > 0 ? "Guthaben" : "offen"} vom letzten Mal`;
  if (payment.kind === "carry_out") return `${amount} ${payment.cents < 0 ? "Guthaben" : "offen"} auf die nächste Liste`;
  return `${amount} ${payment.payout ? "Guthaben ausgezahlt" : "bezahlt"}`;
}

/** Ein Satz zur eigenen Summe: „2 Striche · 5,50 €“, mit Bezahltem und Rest, wenn schon abgehakt wurde. */
export function sumLine(guest) {
  if (!guest) return "";
  const count = Number(guest.count) || 0;
  const parts = [`${count} ${count === 1 ? "Strich" : "Striche"}`, euro(guest.total_cents)];
  const cash = cashOf(guest);
  const more = accountParts(guest);
  if (cash > 0) parts.push(`bezahlt ${euro(cash)}`);
  parts.push(...more);
  if (cash > 0 || more.length) {
    if (Number(guest.balance_cents) > 0) parts.push(`offen ${euro(guest.balance_cents)}`);
    if (Number(guest.overpaid_cents) > 0) parts.push(`Guthaben ${euro(guest.overpaid_cents)}`);
  }
  return parts.join(" · ");
}

/** Für die Suche: klein, ohne Akzente - „Zoë“ findet man mit „zoe“. */
export function normalizeName(text) {
  return String(text || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLocaleLowerCase("de").trim();
}

/** Die Namen, die zur Suche passen (jedes Wort steht im Namen). */
export function filterGuests(guests, query) {
  const words = normalizeName(query).split(/\s+/).filter(Boolean);
  if (!words.length) return guests || [];
  return (guests || []).filter((guest) => {
    const name = normalizeName(guest.name);
    return words.every((word) => name.includes(word));
  });
}

/** Ab so vielen Namen bekommt das Terminal ein Suchfeld. */
export const TERMINAL_SEARCH_FROM = 13;

/** Die Fehlermeldung des Servers als Satz für die Seite (Fehler stehen in Warnfarbe, nie in Live-Rot). */
export function tallyError(err, fallback) {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) return detail;
  if (!err?.response) return "Keine Verbindung – bitte gleich noch einmal tippen.";
  return fallback;
}

/** Bestand eines Getränks für Terminal und Handy (#2655): der Server schickt `sold_out` und - erst ab 5 Stück - `stock_left`.
 *  Ohne Bestand (kein Lager, alte Antwort) fehlen beide: dann gibt es weder Hinweis noch Stempel. */
export function stockHint(drink) {
  if (drink?.sold_out === true) return { soldOut: true, left: 0, label: "Ausverkauft" };
  const left = Number.isInteger(drink?.stock_left) && drink.stock_left > 0 ? drink.stock_left : null;
  return { soldOut: false, left, label: left === null ? "" : `Nur noch ${left}` };
}

const NO_STOCK = { active: false, warehouse_id: null, warehouse_label: "", reason: "no_warehouse", reason_text: "", read_at: null,
  pending: 0, failed: 0, low_stock: 5, moves: [] };

const NO_TOTALS = { total_cents: 0, paid_cents: 0, open_cents: 0, credit_cents: 0, credit_guests: 0, cash_cents: 0, invoiced_cents: 0, moved_debt_cents: 0, moved_credit_cents: 0, marks: 0, guests: 0, open_guests: 0 };

/** Die Antwort der Verwaltung in fester Form - fehlt etwas, ist es leer statt kaputt. */
export function normalizeAdminTally(data) {
  const value = data && typeof data === "object" ? data : {};
  return {
    enabled: value.enabled === true,
    status: value.status === "closed" ? "closed" : "open",
    closed_at: value.closed_at || null,
    closed_by_name: value.closed_by_name || "",
    // Turnierleitung: Getränke, Terminals, Korrekturen. Ohne (nur Finanzen): ansehen, „bezahlt“, CSV.
    can_manage: value.can_manage === true,
    // Bereich Finanzen: Barverkauf in Dolibarr (#2633).
    can_book: value.can_book === true,
    window: ["before", "after", "none"].includes(value.window) ? value.window : "open",
    window_text: value.window_text || "",
    event: value.event && typeof value.event === "object" ? value.event : null,
    drinks: Array.isArray(value.drinks) ? value.drinks : [],
    guests: Array.isArray(value.guests) ? value.guests : [],
    terminals: Array.isArray(value.terminals) ? value.terminals : [],
    totals: { ...NO_TOTALS, ...(value.totals && typeof value.totals === "object" ? value.totals : {}) },
    // Bestand aus dem Dolibarr-Lager (#2655): Lager, ob mit Bestand gezählt wird (sonst warum), offene Buchungen.
    stock: (() => {
      const stock = value.stock && typeof value.stock === "object" ? value.stock : {};
      return { ...NO_STOCK, ...stock, active: stock.active === true, moves: Array.isArray(stock.moves) ? stock.moves : [] };
    })(),
  };
}

/** Höchstens so viel nimmt die Kasse auf einmal an (Cent) - wie am Server. */
export const PAY_IN_MAX_CENTS = 50000;

/** Ein eingetippter Betrag in Cent: „20“, „3,50“, „3.5“ - sonst (leer, 0, Unsinn, zu hoch) `null`. */
export function amountCents(value) {
  const text = String(value ?? "").trim();
  if (!/^\d{1,3}(?:[.,]\d{1,2})?$/.test(text)) return null;
  const cents = Math.round(Number(text.replace(",", ".")) * 100);
  return cents > 0 && cents <= PAY_IN_MAX_CENTS ? cents : null;
}

/** Ein Satz zum Stand beim Zahlen: „Offen: 3,50 €“, „Guthaben: 6,50 €“ oder „Alles bezahlt“ - ohne Stand leer. */
export function balanceLine(state) {
  if (!Number.isFinite(state?.balance_cents)) return "";
  if (state.balance_cents > 0) return `Offen: ${euro(state.balance_cents)}`;
  return state.overpaid_cents > 0 ? `Guthaben: ${euro(state.overpaid_cents)}` : "Alles bezahlt";
}

/** Eine klare Absage des Servers (4xx) - bei Störung kann die Zahlung schon gebucht sein, dann bleibt die Kennung. */
export function refusedByServer(err) {
  const status = Number(err?.response?.status) || 0;
  return status >= 400 && status < 500;
}

/** Was nach dieser Zahlung gilt: „bleiben 3,50 € offen“, „genau bezahlt“ oder „13,00 € Guthaben“. */
export function afterPayment(guest, cents) {
  const rest = (Number(guest?.paid_cents) || 0) + (Number(guest?.account_cents) || 0) + cents - (Number(guest?.total_cents) || 0);
  if (rest < 0) return `Danach sind noch ${euro(-rest)} offen.`;
  return rest === 0 ? "Danach ist alles bezahlt." : `Danach: ${euro(rest)} Guthaben.`;
}

/** Ist ein Preis eine gültige Eingabe („3,50“, „2“, „0“)? Leer heißt: fehlt. */
export function priceInputError(value) {
  const text = String(value ?? "").trim();
  if (!text) return "Bitte einen Preis angeben (0 geht auch).";
  if (!/^\d{1,3}(?:[.,]\d{1,2})?$/.test(text)) return "Preis wie 3,50 eingeben.";
  if (Number(text.replace(",", ".")) > 100) return "Höchstens 100 € je Getränk.";
  return "";
}
