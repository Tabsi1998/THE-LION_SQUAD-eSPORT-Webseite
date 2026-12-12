import { feeLine, oneoffLine } from "./membershipFees";

// Einmaliger Zusatz im Eintrittsjahr (#2957): neben dem Beitrag, nie in ihm; ältere Module schicken ihn nicht.
const fee = { subscription_required: true, amount: 75, currency: "EUR", period_label: "je Jahr", prorated: true };

test("der Zusatz steht mit Betrag und Bezeichnung neben dem Beitrag", () => {
  const shirt = { ...fee, oneoff: { label: "Vereins-T-Shirt (einmalig)", amount: 25, prorated: false } };
  expect(oneoffLine(shirt)).toBe("einmalig 25,00 € Vereins-T-Shirt (einmalig) im Eintrittsjahr");
  expect(feeLine(shirt)).toBe("75,00 € je Jahr · einmalig 25,00 € Vereins-T-Shirt (einmalig) im Eintrittsjahr · Eintritt unterm Jahr anteilig");
});

test("anteilig gekürzt sagt er das dazu", () => {
  expect(oneoffLine({ ...fee, oneoff: { label: "Shirt", amount: 25, prorated: true } })).toBe("einmalig 25,00 € Shirt im Eintrittsjahr, anteilig wie der Beitrag");
});

test("ohne Zusatz, ohne Betrag oder ohne Beitrag bleibt alles wie bisher", () => {
  expect(oneoffLine(fee)).toBe("");
  expect(oneoffLine({ ...fee, oneoff: null })).toBe("");
  expect(oneoffLine({ ...fee, oneoff: { label: "Shirt", amount: 0 } })).toBe("");
  expect(oneoffLine({ subscription_required: false, oneoff: { label: "Shirt", amount: 25 } })).toBe("");
  expect(feeLine(fee)).toBe("75,00 € je Jahr · Eintritt unterm Jahr anteilig");
});
