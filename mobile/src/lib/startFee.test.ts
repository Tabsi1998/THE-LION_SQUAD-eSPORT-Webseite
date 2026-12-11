import { costsHint, costsLabel, formatCents, offerPaymentNote, onsiteNotice, ownPayOnsite, ownPriceLine, paymentMode, quoteTotal, startFeeSummary } from "./startFee";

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

// Startgeld vor Ort (#2869, App #2881): dieselben Wörter wie im Web (frontend/src/lib/onsiteFees.js).
test("Zahlweise: unbekannt oder leer heißt Rechnung vorab", () => {
  expect(paymentMode({ ...OFFER, payment_mode: "onsite" })).toBe("onsite");
  expect(paymentMode({ ...OFFER, payment_mode: "choice" })).toBe("choice");
  expect(paymentMode(OFFER)).toBe("invoice");
  expect(paymentMode({ ...OFFER, payment_mode: "bitcoin" as never })).toBe("invoice");
  expect(paymentMode(null)).toBe("invoice");
});

test("Anmelde-Blatt: Hinweis und Haken je nach Zahlweise", () => {
  const onsite = { ...OFFER, payment_mode: "onsite" as const };
  const choice = { ...OFFER, payment_mode: "choice" as const };
  expect(onsiteNotice(OFFER)).toBe("");
  expect(onsiteNotice(onsite)).toBe("Bezahlt wird vor Ort beim Check-in – bar oder mit Karte. Vorab kommt keine Rechnung.");
  expect(onsiteNotice(choice)).toContain("oder vorab eine Rechnung");
  expect(costsLabel(OFFER)).toBe("Ich übernehme das Startgeld (Rechnung an mich)");
  expect(costsLabel(OFFER, { team: true })).toBe("Ich übernehme das Startgeld für das Team (Rechnung an mich)");
  expect(costsLabel(onsite)).toBe("Ich zahle das Startgeld vor Ort");
  expect(costsLabel(onsite, { team: true })).toBe("Ich übernehme das Startgeld für das Team und zahle es vor Ort");
  expect(costsLabel(choice, { onsite: true })).toBe("Ich zahle das Startgeld vor Ort");
  expect(costsLabel(choice, { onsite: false })).toBe("Ich übernehme das Startgeld (Rechnung an mich)");
  expect(costsHint(onsite)).toContain("beim Check-in");
  expect(costsHint(choice, { onsite: false })).toContain("die Rechnung kommt");
});

test("eigener Preis vor Ort: offen sagt Check-in, bezahlt nennt die Zahlart", () => {
  expect(ownPriceLine({ total_cents: 1500, billing_status: "onsite", pay_onsite: true }))
    .toBe("Dein Startgeld: 15,00 € · zahlst du vor Ort beim Check-in – bar oder mit Karte");
  expect(ownPriceLine({ total_cents: 1500, billing_status: "paid", pay_onsite: true, onsite_method: "cash" }))
    .toBe("Dein Startgeld: 15,00 € · vor Ort bar bezahlt – danke! Den Beleg findest du unter „Meine Rechnungen“");
  expect(ownPriceLine({ total_cents: 1500, billing_status: "paid", pay_onsite: true, onsite_method: "card" })).toContain("mit Karte bezahlt");
  expect(ownPriceLine({ total_cents: 1500, billing_status: "cancelled", pay_onsite: true })).toContain("storniert");
});

test("Satz unter dem Startgeld je Zahlweise (#2902)", () => {
  const onsite = { ...OFFER, payment_mode: "onsite" as const };
  expect(offerPaymentNote(onsite)).toBe("Bezahlt wird beim Check-in vor Ort – bar oder mit Karte. Vorab kommt keine Rechnung.");
  expect(offerPaymentNote(onsite, true)).toMatch(/^Die Teamleitung zahlt/);
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" })).toBe("Du wählst bei der Anmeldung: beim Check-in vor Ort zahlen (bar oder Karte) oder vorab eine Rechnung.");
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" })).not.toMatch(/im Web/);
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" }, false, true)).toMatch(/beim Check-in vor Ort/);
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" }, false, false)).toBe("Die Rechnung geht an dich. Bezahlt wird erst, wenn die Teilnahme bestätigt ist.");
  expect(offerPaymentNote(OFFER)).toBe("Die Rechnung geht an dich. Bezahlt wird erst, wenn die Teilnahme bestätigt ist.");
});

test("eigene Wahl bei „wählbar“: auch ohne Preis aus der Anmeldung (#2902)", () => {
  expect(ownPayOnsite({ fee_payment: "onsite" })).toBe(true);
  expect(ownPayOnsite({ fee_payment: "invoice" })).toBe(false);
  expect(ownPayOnsite({ price: { total_cents: 1500, pay_onsite: true }, fee_payment: "invoice" })).toBe(true);
  expect(ownPayOnsite({})).toBeUndefined();
  expect(ownPayOnsite(null)).toBeUndefined();
  // Warteliste mit „vor Ort“: die Turnierseite nennt den Check-in, nicht mehr „Du wählst …“.
  expect(offerPaymentNote({ ...OFFER, payment_mode: "choice" }, false, ownPayOnsite({ fee_payment: "onsite" }))).toMatch(/^Bezahlt wird beim Check-in vor Ort/);
});
