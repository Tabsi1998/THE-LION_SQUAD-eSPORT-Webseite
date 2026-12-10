import { formatCents, offerPaymentNote, ownPriceLine, quoteTotal, startFeeSummary } from "./startFee";

// Startgeld in der App (#319): dieselbe Vorschau wie im Web - Solo eine Person, Team der Roster.

const OFFER = {
  enabled: true,
  currency: "EUR",
  positions: [
    { key: "startgeld", label: "Startgeld", amount_cents: 1000, basis: "per_person", optional: false },
    { key: "shirt", label: "Shirt", amount_cents: 1550, basis: "per_registration", optional: true },
  ],
};

test("Summe: je Spieler mal Sitze, wählbare Positionen nur mit Haken", () => {
  expect(formatCents(1000)).toBe("10,00 €");
  expect(quoteTotal(OFFER, 1)).toBe(1000);
  expect(quoteTotal(OFFER, 5)).toBe(5000);
  expect(quoteTotal(OFFER, 5, ["shirt"])).toBe(6550);
  expect(quoteTotal(null)).toBe(0);
});

test("Satz am Turnier: Solo nur die Summe, Team mit Teamgröße", () => {
  expect(startFeeSummary(OFFER, "solo")).toBe("10,00 € Startgeld");
  expect(startFeeSummary(OFFER, "team", 5)).toBe("10,00 € je Spieler · Team mit 5 Spielern 50,00 €");
  expect(startFeeSummary({ ...OFFER, positions: [{ key: "s", label: "Startgeld", amount_cents: 5000, basis: "per_team" }] }, "team", 5)).toBe("50,00 € je Team");
  expect(startFeeSummary({ enabled: false, positions: [] })).toBe("");
});

test("eigener Preis: eingefroren, storniert oder bezahlt", () => {
  expect(ownPriceLine({ total_cents: 1000, billing_status: "pending" })).toBe("Dein Startgeld: 10,00 € · die Rechnung kommt in dein Konto unter „Meine Rechnungen“");
  expect(ownPriceLine({ total_cents: 1000, billing_status: "cancelled" })).toContain("storniert");
  expect(ownPriceLine({ total_cents: 1000, billing_status: "paid", invoice_ref: "FA2609-0007" })).toBe("Dein Startgeld: 10,00 € · Rechnung FA2609-0007 bezahlt – danke!");
  // „Meine Rechnungen“ wie im Web (#1139) - „Meine Mitgliedschaft“ gibt es nur für Vereinsmitglieder.
  expect(ownPriceLine({ total_cents: 1000, billing_status: "invoiced", invoice_ref: "FA2609-0007", invoice_status: "validated" }))
    .toBe("Dein Startgeld: 10,00 € · Rechnung FA2609-0007 offen – unter „Meine Rechnungen“");
  expect(ownPriceLine(null)).toBe("");
});

test("Startgeld vor Ort: keine Rechnung versprechen (#2902)", () => {
  expect(ownPriceLine({ total_cents: 1500, billing_status: "onsite", pay_onsite: true })).toBe("Dein Startgeld: 15,00 € · zahlst du beim Check-in vor Ort – bar oder mit Karte");
  expect(ownPriceLine({ total_cents: 1500, billing_status: "paid", pay_onsite: true, onsite_method: "cash" })).toBe("Dein Startgeld: 15,00 € · vor Ort bezahlt (bar) – danke!");
  const onsite = { ...OFFER, payment_mode: "onsite" as const };
  expect(offerPaymentNote(onsite)).toBe("Bezahlt wird beim Check-in vor Ort – bar oder mit Karte. Vorab kommt keine Rechnung.");
  expect(offerPaymentNote(onsite, true)).toMatch(/^Die Teamleitung zahlt/);
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" })).toMatch(/im Web/);
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" }, false, true)).toMatch(/beim Check-in vor Ort/);
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" }, false, false)).toBe("Die Rechnung geht an dich. Bezahlt wird erst mit der verbindlichen Teilnahme.");
  expect(offerPaymentNote(OFFER)).toBe("Die Rechnung geht an dich. Bezahlt wird erst mit der verbindlichen Teilnahme.");
});
