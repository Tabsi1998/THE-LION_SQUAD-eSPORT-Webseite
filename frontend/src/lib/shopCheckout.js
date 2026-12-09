// Kasse des Shops (#1714): Bestellschlüssel, Anschriften und der Rumpf der Bestellung. Preise, Art des Kaufs und
// Positionen bestimmt der Server aus dem eigenen Warenkorb - der Browser schickt nie einen Preis und nie eine Variante.

import { formatRange } from "./datetime";

const KEY_STORE = "tls.shop.checkout.key";

// Felder je Anschrift; `autoComplete` mit Abschnitt („billing“, „shipping“), damit der Browser die richtige vorschlägt.
const LINES = [
  { key: "company", label: "Firma (optional)", token: "organization", max: 120 },
  { key: "street", label: "Straße und Hausnummer", required: true, token: "address-line1", max: 120 },
  { key: "street2", label: "Adresszusatz (optional)", token: "address-line2", max: 120 },
  { key: "zip", label: "PLZ", required: true, token: "postal-code", max: 12 },
  { key: "city", label: "Ort", required: true, token: "address-level2", max: 80 },
];

function fieldsFor(section, person) {
  return [person, ...LINES].map(({ token, ...field }) => ({ ...field, autoComplete: `${section} ${token}` }));
}

export const BILLING_FIELDS = fieldsFor("billing", { key: "name", label: "Name", required: true, token: "name", max: 120 });
export const SHIPPING_FIELDS = fieldsFor("shipping", { key: "recipient", label: "Empfänger", required: true, token: "name", max: 120 });

export const EMPTY_BILLING = { name: "", company: "", street: "", street2: "", zip: "", city: "", country: "AT" };
export const EMPTY_SHIPPING = { recipient: "", company: "", street: "", street2: "", zip: "", city: "", country: "AT" };

const ZIP_AT = /^\d{4}$/;

/** Fehlende oder falsche Angaben einer Anschrift - je Feld ein Satz. Österreichische PLZ: vier Ziffern. */
export function addressProblems(address, fields) {
  const problems = {};
  for (const field of fields) {
    const value = String(address?.[field.key] ?? "").trim();
    if (field.required && !value) problems[field.key] = `${field.label} fehlt.`;
  }
  const zip = String(address?.zip ?? "").trim();
  if (zip && !ZIP_AT.test(zip)) problems.zip = "Die PLZ hat in Österreich vier Ziffern.";
  return problems;
}

/** Die Lieferanschrift: dieselbe wie die Rechnung (Empfänger = Name) oder eine eigene. */
export function shippingFrom(billing, shipping, separate) {
  if (separate) return { ...EMPTY_SHIPPING, ...shipping, country: "AT" };
  const { name, ...rest } = billing || {};
  return { ...EMPTY_SHIPPING, ...rest, recipient: name || "", country: "AT" };
}

function trimmed(address) {
  return Object.fromEntries(Object.entries(address).map(([key, value]) => [key, String(value ?? "").trim()]));
}

/** Der Rumpf der Bestellung - nur, was der Server annimmt. */
export function orderBody({ key, billing, shipping, separate, termsVersion, previewConfirmed, numberConsent, totalCents }) {
  return {
    idempotency_key: key,
    billing_address: trimmed({ ...EMPTY_BILLING, ...billing, country: "AT" }),
    shipping_address: trimmed(shippingFrom(billing, shipping, separate)),
    terms_version: termsVersion,
    preview_confirmed: Boolean(previewConfirmed),
    number_consent: [...(numberConsent || [])].sort((a, b) => a - b),
    // Der Gesamtbetrag, der direkt vor dem Knopf stand (§ 8 FAGG) - weicht der Server ab, bestellt er nicht.
    expected_total_cents: Number.isInteger(totalCents) ? totalCents : null,
  };
}

function randomPart() {
  const bytes = new Uint8Array(12);
  globalThis.crypto.getRandomValues(bytes);
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** Der Bestellschlüssel dieses Bestellversuchs: Doppelklick und Reload nehmen denselben, damit keine zweite
 * Bestellung entsteht. Erst nach einer Bestellung gibt es einen neuen. */
export function orderKey(storage = globalThis.sessionStorage) {
  let key = null;
  try { key = storage?.getItem(KEY_STORE); } catch { key = null; }
  if (key && /^[A-Za-z0-9_.:-]{8,128}$/.test(key)) return key;
  key = `kasse-${randomPart()}`;
  try { storage?.setItem(KEY_STORE, key); } catch { /* ohne Speicher gilt der Schlüssel nur bis zum Neuladen */ }
  return key;
}

/** Der Schlüssel eines laufenden Versuchs, ohne einen neuen anzulegen - nach einem Reload fragt die Kasse damit, ob
 * die Bestellung schon da ist. */
export function pendingOrderKey(storage = globalThis.sessionStorage) {
  try {
    const key = storage?.getItem(KEY_STORE);
    return key && /^[A-Za-z0-9_.:-]{8,128}$/.test(key) ? key : null;
  } catch {
    return null;
  }
}

export function forgetOrderKey(storage = globalThis.sessionStorage) {
  try { storage?.removeItem(KEY_STORE); } catch { /* nichts zu tun */ }
}

const DAY_RE = /^\d{4}-\d{2}-\d{2}$/;

/** Die Lieferzeit von Printful (#1715) als Satzteil: die Wiener Tage (mit Produktion), sonst die Transporttage - ohne
 * Schätzung nichts. */
export function deliveryText(delivery, { now = new Date() } = {}) {
  if (!delivery) return "";
  const { min_date: from, max_date: to, min_days: fewest, max_days: most } = delivery;
  if (DAY_RE.test(from || "") && DAY_RE.test(to || "")) {
    const days = formatRange(from, to, { now });
    if (days) return `voraussichtlich ${from === to ? "am " : ""}${days}`;
  }
  if (Number.isInteger(fewest) && Number.isInteger(most)) {
    return fewest === most ? `etwa ${most} Tage unterwegs` : `etwa ${fewest} bis ${most} Tage unterwegs`;
  }
  return "";
}
