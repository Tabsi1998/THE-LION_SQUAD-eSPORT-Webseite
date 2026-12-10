import { formatCents } from "@/lib/pricing";
import { formatClock, formatOfficialDate, formatWeekday } from "@/lib/datetime";

// Startgeld vor Ort (#2869): Zahlweise, Zahlart und die Texte der Kasse an einem Ort - Check-in, Kasse, Anmeldung und der
// Startgeld-Block im Turnier nutzen dieselben Wörter.

export const PAYMENT_MODES = Object.freeze([
  ["invoice", "Rechnung vorab", "Nach der verbindlichen Anmeldung kommt die Rechnung (wie bisher)."],
  ["onsite", "Vor Ort (bar oder Karte)", "Keine Rechnung vorab – bezahlt wird beim Check-in, danach gibt es den Beleg."],
  ["choice", "Beides wählbar", "Wer sich anmeldet, wählt: Rechnung vorab oder vor Ort zahlen."],
]);

const METHOD_LABELS = { cash: "bar", card: "Karte" };

export function paymentMode(offer) {
  const mode = offer?.payment_mode;
  return PAYMENT_MODES.some(([key]) => key === mode) ? mode : "invoice";
}

export function methodLabel(method) {
  return METHOD_LABELS[method] || "";
}

/** Was im Anmeldeformular zur Zahlweise steht - leer bei Rechnung vorab (dort gilt der bekannte Haken). */
export function onsiteNotice(offer) {
  const mode = paymentMode(offer);
  if (mode === "onsite") return "Bezahlt wird vor Ort beim Check-in – bar oder mit Karte. Vorab kommt keine Rechnung.";
  if (mode === "choice") return "Du kannst vor Ort beim Check-in zahlen (bar oder Karte) oder vorab eine Rechnung bekommen.";
  return "";
}

/** Zahlt diese eigene Anmeldung vor Ort? Mit Preis sagt es der Server, sonst die Wahl an der Anmeldung; ohne beides offen. */
export function ownPayOnsite(registration) {
  if (registration?.price) return Boolean(registration.price.pay_onsite);
  if (registration?.fee_payment) return registration.fee_payment === "onsite";
  return undefined;
}

/** Der Satz unter dem Startgeld der Turnierseite (#2902): wer zahlt und wie - je Zahlweise, bei „wählbar“ nach der Wahl. */
export function offerPaymentNote(offer, { team = false, payOnsite } = {}) {
  const mode = paymentMode(offer);
  if (mode === "onsite" || (mode === "choice" && payOnsite === true)) {
    return team
      ? "Die Teamleitung zahlt das Startgeld für das Team beim Check-in vor Ort – bar oder mit Karte. Vorab kommt keine Rechnung."
      : "Bezahlt wird beim Check-in vor Ort – bar oder mit Karte. Vorab kommt keine Rechnung.";
  }
  if (mode === "choice" && payOnsite == null) {
    return `${team ? "Die Teamleitung wählt" : "Du wählst"} bei der Anmeldung: beim Check-in vor Ort zahlen (bar oder Karte) oder vorab eine Rechnung.`;
  }
  return `${team ? "Die Teamleitung übernimmt das Startgeld für das Team und bekommt die Rechnung." : "Die Rechnung geht an dich."} Bezahlt wird erst, wenn die Teilnahme bestätigt ist.`;
}

/** Der Text am Haken „Kosten übernehmen“ je nach Zahlweise. */
export function costsLabel(offer, { team = false, onsite = false } = {}) {
  const payOnsite = paymentMode(offer) === "onsite" || (paymentMode(offer) === "choice" && onsite);
  if (payOnsite) return team ? "Ich übernehme das Startgeld für das Team und zahle es vor Ort" : "Ich zahle das Startgeld vor Ort";
  return team ? "Ich übernehme das Startgeld für das Team (Rechnung an mich)" : "Ich übernehme das Startgeld (Rechnung an mich)";
}

/** „Bezahlt bar · 15,00 €“ bzw. „Zahlt vor Ort · 15,00 €“ für die Zeile im Check-in. */
export function onsiteChip(row) {
  const amount = row?.fee_cents != null ? formatCents(row.fee_cents, row.fee_currency || "EUR") : "";
  if (row?.fee_method) return `Bezahlt ${methodLabel(row.fee_method)}${amount ? ` · ${amount}` : ""}`;
  if (row?.fee === "onsite") return `Zahlt vor Ort${amount ? ` · ${amount}` : ""}`;
  return "";
}

/** Die Summen eines Tages, ohne Eintrag null. */
export function dayTotals(cash, day) {
  return (cash?.days || []).find((row) => row.day === day) || { day, cash_cents: 0, card_cents: 0, total_cents: 0, count: 0, closed: false };
}

export function dayLabel(day) {
  return day ? `${formatWeekday(day)} ${formatOfficialDate(day)}`.trim() : "";
}

/** Unterschied zwischen gezähltem und gebuchtem Bargeld: „stimmt“, „+0,50 € mehr“, „0,50 € fehlen“. */
export function differenceText(cents) {
  if (cents == null) return "";
  if (cents === 0) return "Kasse stimmt";
  return cents > 0 ? `${formatCents(cents)} mehr in der Kasse` : `${formatCents(-cents)} fehlen`;
}

const RECEIPT_LABELS = {
  booked: "Beleg gebucht",
  check: "Beleg da, Zahlung noch nicht gebucht",
  waiting: "Beleg folgt",
  problem: "Beleg hängt – Finanzverwaltung",
};

export function receiptLabel(state) {
  return RECEIPT_LABELS[state] || RECEIPT_LABELS.waiting;
}

/** Die Zeilen der gedruckten Quittung - ohne Konto-Kennung oder Mail-Adresse. */
export function receiptLines(payment, { tournamentTitle = "", clubName = "THE LION SQUAD - eSPORTS" } = {}) {
  return [
    clubName,
    "Quittung",
    `Startgeld ${tournamentTitle}`.trim(),
    `Für: ${payment.name}`,
    `Betrag: ${formatCents(payment.amount_cents, payment.currency || "EUR")} (${methodLabel(payment.method)})`,
    // Die Quittung ist ein Beleg - das amtliche Datum (#1307), dazu die Uhrzeit in Wien.
    `Erhalten am: ${formatOfficialDate(payment.paid_at)}, ${formatClock(payment.paid_at)}`,
    payment.invoice_ref ? `Beleg-Nr.: ${payment.invoice_ref}` : "Beleg-Nr.: folgt per Mail bzw. im Konto",
    "Betrag dankend erhalten.",
  ];
}

/** Kassiert das Turnier Startgeld vor Ort (vor Ort oder wählbar, nicht im Event enthalten)? Für Nachzügler der Leitung (#2903). */
export function collectsOnsite(tournament) {
  const offer = tournament?.billing;
  if (!offer?.enabled || !offer.positions?.length) return false;
  if (offer.included_in_event && tournament.event_id) return false;
  return paymentMode(offer) !== "invoice";
}
