import { BILLING_FIELDS, SHIPPING_FIELDS, addressProblems, deliveryText, forgetOrderKey, orderBody, orderKey, pendingOrderKey, shippingFrom } from "./shopCheckout";

// Kasse (#1714): Anschriften, Bestellschlüssel für Doppelklick und Reload, Rumpf ohne Preise und Positionen.

const BILLING = { name: "Testperson Eins", street: "Probegasse 1", zip: "1010", city: "Wien" };

function memoryStorage() {
  const data = new Map();
  return { getItem: (key) => data.get(key) ?? null, setItem: (key, value) => data.set(key, value), removeItem: (key) => data.delete(key) };
}

test("fehlende Pflichtfelder und eine falsche PLZ werden je Feld genannt", () => {
  expect(addressProblems(BILLING, BILLING_FIELDS)).toEqual({});
  expect(addressProblems({ ...BILLING, street: " ", zip: "12345" }, BILLING_FIELDS)).toEqual({
    street: "Straße und Hausnummer fehlt.", zip: "Die PLZ hat in Österreich vier Ziffern." });
  expect(Object.keys(addressProblems({}, SHIPPING_FIELDS))).toEqual(["recipient", "street", "zip", "city"]);
});

test("ohne eigene Lieferanschrift geht die Lieferung an die Rechnungsanschrift", () => {
  expect(shippingFrom(BILLING, {}, false)).toMatchObject({ recipient: "Testperson Eins", street: "Probegasse 1", country: "AT" });
  expect(shippingFrom(BILLING, { recipient: "Testperson Zwei", street: "Musterweg 2", zip: "8010", city: "Graz" }, true))
    .toMatchObject({ recipient: "Testperson Zwei", city: "Graz", country: "AT" });
});

test("der Rumpf trägt nie Preis, Variante oder Art des Kaufs", () => {
  const body = orderBody({ key: "kasse-aaaaaaaa", billing: { ...BILLING, name: " Testperson Eins " }, shipping: {}, separate: false,
    termsVersion: "entwurf-1702", previewConfirmed: true, numberConsent: new Set([2, 1]), totalCents: 5570 });
  expect(Object.keys(body).sort()).toEqual(["billing_address", "expected_total_cents", "idempotency_key", "number_consent", "preview_confirmed", "shipping_address", "terms_version"]);
  expect(body.expected_total_cents).toBe(5570);
  expect(body.billing_address.name).toBe("Testperson Eins");
  expect(body.billing_address.country).toBe("AT");
  expect(body.number_consent).toEqual([1, 2]);
  expect(JSON.stringify(body)).not.toMatch(/price|variant|buyer_kind/);
});

test("Doppelklick und Reload nehmen denselben Schlüssel, nach der Bestellung gibt es einen neuen", () => {
  const storage = memoryStorage();
  expect(pendingOrderKey(storage)).toBeNull();
  const first = orderKey(storage);
  expect(pendingOrderKey(storage)).toBe(first);
  expect(first).toMatch(/^kasse-[0-9a-f]{24}$/);
  expect(orderKey(storage)).toBe(first);
  forgetOrderKey(storage);
  expect(orderKey(storage)).not.toBe(first);
});

test("die Lieferzeit von Printful steht als Wiener Tage da, sonst als Transporttage, ohne Schätzung leer (#1715)", () => {
  const now = new Date("2026-12-09T10:00:00Z");
  expect(deliveryText({ min_date: "2026-12-15", max_date: "2026-12-19", min_days: 3, max_days: 5 }, { now })).toBe("voraussichtlich Di 15. – Sa 19. Dezember");
  expect(deliveryText({ min_date: "2026-12-29", max_date: "2027-01-04" }, { now })).toBe("voraussichtlich Di 29. Dezember 2026 – Mo 4. Jänner 2027");
  expect(deliveryText({ min_date: "2026-12-19", max_date: "2026-12-19" }, { now })).toBe("voraussichtlich am Sa 19. Dezember");
  expect(deliveryText({ min_date: null, max_date: null, min_days: 3, max_days: 5 }, { now })).toBe("etwa 3 bis 5 Tage unterwegs");
  expect(deliveryText({ min_days: 4, max_days: 4 }, { now })).toBe("etwa 4 Tage unterwegs");
  expect(deliveryText({ min_date: "15.12.", max_date: "x" }, { now })).toBe("");
  expect(deliveryText(null)).toBe("");
});
