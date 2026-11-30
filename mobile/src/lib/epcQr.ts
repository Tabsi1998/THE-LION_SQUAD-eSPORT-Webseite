// Zahlungsangaben und Zahlungs-QR-Code (#1244) in der App - dieselben Regeln wie im Web (frontend/src/lib/epcQr.js): der
// Inhalt eines EPC-QR-Codes („GiroCode“, EPC069-12) aus den Überweisungsangaben, die der Server je offener Rechnung nennt
// (`transfer`: Empfänger, IBAN, BIC, offener Betrag, Rechnungsnummer). Den lesen die österreichischen Banking-Apps unter
// „Zahlen mit Code“. Version 002, Zeichensatz UTF-8, Kennung SCT; die Zeilen trennt "\n", die strukturierte Referenz
// bleibt leer - die Rechnungsnummer steht als Verwendungszweck (Text).

export type InvoiceTransfer = {
  name?: string | null;
  iban?: string | null;
  bic?: string | null;
  amount?: number | string | null;
  currency?: string | null;
  reference?: string | null;
};

export type TransferLine = { key: "name" | "iban" | "bic" | "amount" | "reference"; label: string; shown: string; copy: string };

const MAX_NAME = 70;
const MAX_REFERENCE = 140;
const MAX_BYTES = 331;
const MIN_AMOUNT = 0.01;
const MAX_AMOUNT = 999999999.99;

const oneLine = (value: unknown) => String(value ?? "").replace(/\s+/g, " ").trim();
const cut = (value: string, max: number) => [...value].slice(0, max).join("").trim();

/** Länge in UTF-8-Byte - ohne TextEncoder, den nicht jede JS-Umgebung der App kennt. */
export function utf8Bytes(value: string): number {
  let total = 0;
  for (const char of value) {
    const code = char.codePointAt(0) || 0;
    total += code < 0x80 ? 1 : code < 0x800 ? 2 : code < 0x10000 ? 3 : 4;
  }
  return total;
}

export function cleanIban(value: unknown): string {
  return String(value ?? "").replace(/\s+/g, "").toUpperCase();
}

/** „AT61 1904 3002 3457 3201“ - zum Lesen, nicht zum Kopieren. */
export function formatIban(value: unknown): string {
  return cleanIban(value).replace(/(.{4})(?=.)/g, "$1 ");
}

function cents(amount: unknown): number | null {
  if (amount === null || amount === undefined || amount === "") return null;
  const value = Number(amount);
  if (!Number.isFinite(value)) return null;
  const rounded = Math.round(value * 100) / 100;
  return rounded >= MIN_AMOUNT && rounded <= MAX_AMOUNT ? rounded : null;
}

/** „EUR12.50“ - mit Punkt, zwei Nachkommastellen; außerhalb von 0,01 bis 999.999.999,99 leer. */
export function epcAmount(amount: unknown): string {
  const value = cents(amount);
  return value === null ? "" : `EUR${value.toFixed(2)}`;
}

/** Der Text im QR-Code - oder null, wenn eine Angabe fehlt oder nicht ins Format passt. */
export function epcPayload(transfer: InvoiceTransfer | null | undefined): string | null {
  if (!transfer || String(transfer.currency || "EUR").toUpperCase() !== "EUR") return null;
  const name = cut(oneLine(transfer.name), MAX_NAME);
  const iban = cleanIban(transfer.iban);
  const bic = cleanIban(transfer.bic);
  const amount = epcAmount(transfer.amount);
  let reference = cut(oneLine(transfer.reference), MAX_REFERENCE);
  if (!name || !/^[A-Z]{2}\d{2}[A-Z0-9]{11,30}$/.test(iban) || !amount || !reference) return null;
  if (bic && !/^[A-Z]{6}[A-Z0-9]{2}([A-Z0-9]{3})?$/.test(bic)) return null;
  const build = () => ["BCD", "002", "1", "SCT", bic, name, iban, amount, "", "", reference].join("\n");
  // Höchstens 331 Byte: Umlaute zählen doppelt - dann wird der Verwendungszweck gekürzt, nie Empfänger oder IBAN.
  while (utf8Bytes(build()) > MAX_BYTES && [...reference].length > 1) reference = cut(reference, [...reference].length - 1);
  // Passt es selbst dann nicht (z. B. ein Name aus Emoji), gibt es keinen Code - lieber keiner als einer, den die Bank ablehnt.
  const payload = build();
  return utf8Bytes(payload) <= MAX_BYTES ? payload : null;
}

function decimalComma(amount: unknown): string {
  const value = cents(amount);
  return value === null ? "" : value.toFixed(2).replace(".", ",");
}

/** Die Angaben zum Abschreiben, je Zeile „Kopieren“: gezeigt lesbar, kopiert so, wie die Banking-App es will. */
export function transferLines(transfer: InvoiceTransfer | null | undefined): TransferLine[] {
  if (!transfer) return [];
  const amount = decimalComma(transfer.amount);
  const lines: TransferLine[] = [
    { key: "name", label: "Empfänger", shown: oneLine(transfer.name), copy: oneLine(transfer.name) },
    { key: "iban", label: "IBAN", shown: formatIban(transfer.iban), copy: cleanIban(transfer.iban) },
    { key: "bic", label: "BIC", shown: cleanIban(transfer.bic), copy: cleanIban(transfer.bic) },
    { key: "amount", label: "Betrag", shown: amount ? `${amount} €` : "", copy: amount },
    // „Verwendungszweck“ wie im Code (Zeile 11, unstrukturierter Text) und in den Banking-Apps.
    { key: "reference", label: "Verwendungszweck", shown: oneLine(transfer.reference), copy: oneLine(transfer.reference) },
  ];
  return lines.filter((line) => line.copy);
}

/** Für Screenreader und als Beschreibung des Codes: alle Angaben in einem Satz. */
export function transferSummary(transfer: InvoiceTransfer | null | undefined): string {
  return transferLines(transfer).map((line) => `${line.label}: ${line.shown}`).join(", ");
}
