import type { TournamentOffer, TournamentPrice } from "../types";

// Startgeld (#319): dieselbe Vorschau wie im Web - was gilt, sagt der Server beim Anmelden.
// Beträge sind ganze Cent; „je Person“ ist ein Spieler des Rosters, Solo eine Person.

export function formatCents(cents?: number | null, currency = "EUR"): string {
  const value = Number(cents || 0);
  const euros = Math.trunc(value / 100);
  const rest = Math.abs(value % 100);
  return `${euros},${String(rest).padStart(2, "0")} ${currency === "EUR" ? "€" : currency}`;
}

export function quoteTotal(offer: TournamentOffer | null | undefined, seats = 1, selected: string[] = []): number {
  if (!offer?.enabled || !offer.positions?.length) return 0;
  const chosen = new Set(selected);
  return offer.positions
    .filter((position) => !position.optional || chosen.has(position.key))
    .reduce((sum, position) => sum + Number(position.amount_cents || 0) * (position.basis === "per_person" ? Math.max(1, seats) : 1), 0);
}

export function basisLabel(basis?: string): string {
  if (basis === "per_person") return "je Spieler";
  if (basis === "per_team") return "je Team";
  return "je Anmeldung";
}

/** „10,00 € Startgeld“ (Solo) oder „10,00 € je Spieler · Team mit 5 Spielern 50,00 €“. */
export function startFeeSummary(offer: TournamentOffer | null | undefined, teamMode = "solo", teamSize = 1): string {
  if (!offer?.enabled) return "";
  const currency = offer.currency || "EUR";
  const single = formatCents(quoteTotal(offer, 1), currency);
  if (teamMode === "solo") return `${single} Startgeld`;
  const perPlayer = offer.positions.some((position) => !position.optional && position.basis === "per_person");
  const seats = Math.max(1, Number(teamSize) || 1);
  const parts = [`${single} ${perPlayer ? "je Spieler" : "je Team"}`];
  if (perPlayer && seats > 1) parts.push(`Team mit ${seats} Spielern ${formatCents(quoteTotal(offer, seats), currency)}`);
  return parts.join(" · ");
}

// Startgeld vor Ort (#2869, App #2881): dieselben Wörter wie im Web (frontend/src/lib/onsiteFees.js).
export type PaymentMode = "invoice" | "onsite" | "choice";
const PAYMENT_MODES: readonly PaymentMode[] = ["invoice", "onsite", "choice"];
const METHOD_LABELS: Record<string, string> = { cash: "bar", card: "mit Karte" };

export function paymentMode(offer: TournamentOffer | null | undefined): PaymentMode {
  const mode = offer?.payment_mode;
  return mode && PAYMENT_MODES.includes(mode) ? mode : "invoice";
}

/** Zahlt diese Anmeldung vor Ort? Bei „wählbar“ entscheidet die Wahl im Blatt. */
function paysOnsite(offer: TournamentOffer | null | undefined, onsite: boolean): boolean {
  const mode = paymentMode(offer);
  return mode === "onsite" || (mode === "choice" && onsite);
}

/** Was im Anmelde-Blatt zur Zahlweise steht - leer bei Rechnung vorab (dort gilt der bekannte Haken). */
export function onsiteNotice(offer: TournamentOffer | null | undefined): string {
  const mode = paymentMode(offer);
  if (mode === "onsite") return "Bezahlt wird vor Ort beim Check-in – bar oder mit Karte. Vorab kommt keine Rechnung.";
  if (mode === "choice") return "Du kannst vor Ort beim Check-in zahlen (bar oder Karte) oder vorab eine Rechnung bekommen.";
  return "";
}

/** Der Text am Haken „Kosten übernehmen“ je nach Zahlweise. */
export function costsLabel(offer: TournamentOffer | null | undefined, { team = false, onsite = false } = {}): string {
  if (paysOnsite(offer, onsite)) return team ? "Ich übernehme das Startgeld für das Team und zahle es vor Ort" : "Ich zahle das Startgeld vor Ort";
  return team ? "Ich übernehme das Startgeld für das Team (Rechnung an mich)" : "Ich übernehme das Startgeld (Rechnung an mich)";
}

/** Der kleine Satz unter dem Haken: wann bezahlt wird und wo der Beleg liegt. */
export function costsHint(offer: TournamentOffer | null | undefined, { onsite = false } = {}): string {
  return paysOnsite(offer, onsite)
    ? "Bezahlt wird beim Check-in; den Beleg bekommst du danach in dein Konto unter „Meine Rechnungen“."
    : "Bezahlt wird erst mit der verbindlichen Teilnahme; die Rechnung kommt in dein Konto unter „Meine Rechnungen“.";
}

/** Der Satz zur eigenen Anmeldung: eingefrorener Betrag und wo die Rechnung liegt. */
export function ownPriceLine(price: TournamentPrice | null | undefined): string {
  if (!price) return "";
  const amount = formatCents(price.total_cents, price.currency || "EUR");
  if (price.billing_status === "cancelled") return `Dein Startgeld: ${amount} · storniert`;
  if (price.pay_onsite) {
    if (price.billing_status === "paid") {
      const method = METHOD_LABELS[price.onsite_method || ""];
      return `Dein Startgeld: ${amount} · vor Ort ${method ? `${method} ` : ""}bezahlt – danke! Den Beleg findest du unter „Meine Rechnungen“`;
    }
    return `Dein Startgeld: ${amount} · zahlst du vor Ort beim Check-in – bar oder mit Karte`;
  }
  if (price.billing_status === "paid") return `Dein Startgeld: ${amount} · Rechnung ${price.invoice_ref || ""} bezahlt – danke!`.replace("  ", " ");
  // Rechnungen liegen für alle unter „Meine Rechnungen“ (#1139) - „Meine Mitgliedschaft“ gibt es nur für Vereinsmitglieder.
  if (price.invoice_ref && price.invoice_status !== "draft") return `Dein Startgeld: ${amount} · Rechnung ${price.invoice_ref} offen – unter „Meine Rechnungen“`;
  return `Dein Startgeld: ${amount} · die Rechnung kommt in dein Konto unter „Meine Rechnungen“`;
}

/** Die eigene Wahl bei „wählbar“ (#2902) wie im Web (``ownPayOnsite``): erst der Preis, sonst ``fee_payment`` der Anmeldung
 * (Warteliste, ausstehend - noch ohne Preis); ``undefined`` heißt „noch nicht gewählt“. */
export function ownPayOnsite(registration: { price?: TournamentPrice | null; fee_payment?: string | null } | null | undefined): boolean | undefined {
  if (registration?.price) return Boolean(registration.price.pay_onsite);
  if (registration?.fee_payment) return registration.fee_payment === "onsite";
  return undefined;
}

/** Der Satz unter dem Startgeld (#2902): wer zahlt und wie - je Zahlweise; bei „wählbar“ nach der eigenen Wahl (``payOnsite``). */
export function offerPaymentNote(offer: TournamentOffer | null | undefined, team = false, payOnsite?: boolean): string {
  const mode = paymentMode(offer);
  if (mode === "onsite" || (mode === "choice" && payOnsite === true)) {
    return team
      ? "Die Teamleitung zahlt das Startgeld für das Team beim Check-in vor Ort – bar oder mit Karte. Vorab kommt keine Rechnung."
      : "Bezahlt wird beim Check-in vor Ort – bar oder mit Karte. Vorab kommt keine Rechnung.";
  }
  if (mode === "choice" && payOnsite === undefined) {
    // Gewählt wird im Anmeldeblatt der App wie im Web (#2881); dieselben Wörter wie frontend/src/lib/onsiteFees.js.
    return `${team ? "Die Teamleitung wählt" : "Du wählst"} bei der Anmeldung: beim Check-in vor Ort zahlen (bar oder Karte) oder vorab eine Rechnung.`;
  }
  return `${team ? "Die Teamleitung übernimmt das Startgeld für das Team und bekommt die Rechnung." : "Die Rechnung geht an dich."} Bezahlt wird erst, wenn die Teilnahme bestätigt ist.`;
}
