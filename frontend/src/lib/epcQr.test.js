import { epcAmount, epcPayload, formatIban, transferLines } from "./epcQr";

// Zahlungs-QR-Code (#1244): EPC-QR („GiroCode“) Version 002 - den lesen die Banking-Apps unter „Zahlen mit Code“.

const TRANSFER = { name: "THE LION SQUAD Test", iban: "AT611904300234573201", bic: "TESTAT21XXX", amount: 12.5, currency: "EUR", reference: "FA2609-0042" };

test("EPC-Inhalt Zeile für Zeile", () => {
  const lines = epcPayload(TRANSFER).split("\n");
  expect(lines).toEqual([
    "BCD",                  // Kennung
    "002",                  // Version
    "1",                    // Zeichensatz UTF-8
    "SCT",                  // SEPA-Überweisung
    "TESTAT21XXX",          // BIC
    "THE LION SQUAD Test",  // Empfänger
    "AT611904300234573201", // IBAN ohne Leerzeichen
    "EUR12.50",             // Betrag mit Punkt, zwei Nachkommastellen
    "",                     // Zweck (leer)
    "",                     // strukturierte Referenz (leer - es gilt der Text)
    "FA2609-0042",          // Verwendungszweck: Rechnungsnummer
  ]);
  expect(epcPayload(TRANSFER)).not.toContain("\r");
});

test("Betrag mit Punkt, höchstens zwei Nachkommastellen, nur im EPC-Rahmen", () => {
  expect(epcAmount(12.5)).toBe("EUR12.50");
  expect(epcAmount(60)).toBe("EUR60.00");
  expect(epcAmount(0.01)).toBe("EUR0.01");
  expect(epcAmount(1234.567)).toBe("EUR1234.57");
  expect(epcAmount(999999999.99)).toBe("EUR999999999.99");
  expect(epcAmount(0)).toBe("");
  expect(epcAmount(0.004)).toBe("");
  expect(epcAmount(1000000000)).toBe("");
  expect(epcAmount("abc")).toBe("");
});

test("ohne BIC bleibt die Zeile leer (bei 002 erlaubt), IBAN wird bereinigt", () => {
  const lines = epcPayload({ ...TRANSFER, bic: "", iban: "at61 1904 3002 3457 3201" }).split("\n");
  expect(lines[4]).toBe("");
  expect(lines[6]).toBe("AT611904300234573201");
});

test("Empfänger höchstens 70, Referenz höchstens 140 Zeichen, keine Zeilenumbrüche, gesamt höchstens 331 Byte", () => {
  const payload = epcPayload({ ...TRANSFER, name: "Ä".repeat(90), reference: `Rechnung\n${"ü".repeat(200)}` });
  const lines = payload.split("\n");
  expect(lines).toHaveLength(11);
  expect([...lines[5]]).toHaveLength(70);
  expect([...lines[10]].length).toBeLessThanOrEqual(140);
  expect(lines[10].startsWith("Rechnung ü")).toBe(true);
  expect(new TextEncoder().encode(payload).length).toBeLessThanOrEqual(331);
});

test("passt der Code trotz gekürztem Verwendungszweck nicht in 331 Byte, gibt es keinen (Emoji, CJK)", () => {
  expect(epcPayload({ ...TRANSFER, name: "😀".repeat(70) })).toBeNull();
  // CJK-Name passt noch - dann wird nur der Verwendungszweck gekürzt.
  const fits = epcPayload({ ...TRANSFER, name: "狮".repeat(70), reference: "狮".repeat(140) });
  expect(fits).not.toBeNull();
  expect(new TextEncoder().encode(fits).length).toBeLessThanOrEqual(331);
});

test("kein Code ohne Empfänger, mit falscher IBAN, ohne Betrag, ohne Referenz oder in fremder Währung", () => {
  expect(epcPayload(null)).toBeNull();
  expect(epcPayload({ ...TRANSFER, name: " " })).toBeNull();
  expect(epcPayload({ ...TRANSFER, iban: "AT61" })).toBeNull();
  expect(epcPayload({ ...TRANSFER, amount: 0 })).toBeNull();
  expect(epcPayload({ ...TRANSFER, reference: "" })).toBeNull();
  expect(epcPayload({ ...TRANSFER, currency: "CHF" })).toBeNull();
});

test("IBAN zum Lesen in Vierergruppen; Kopierzeilen mit den Werten ohne Leerzeichen", () => {
  expect(formatIban("AT611904300234573201")).toBe("AT61 1904 3002 3457 3201");
  const lines = transferLines(TRANSFER);
  expect(lines.map((line) => line.key)).toEqual(["name", "iban", "bic", "amount", "reference"]);
  expect(lines.find((line) => line.key === "iban")).toMatchObject({ label: "IBAN", shown: "AT61 1904 3002 3457 3201", copy: "AT611904300234573201" });
  expect(lines.find((line) => line.key === "amount")).toMatchObject({ label: "Betrag", copy: "12,50" });
  expect(lines.find((line) => line.key === "reference")).toMatchObject({ label: "Verwendungszweck", shown: "FA2609-0042", copy: "FA2609-0042" });
  expect(transferLines({ ...TRANSFER, bic: "" }).map((line) => line.key)).toEqual(["name", "iban", "amount", "reference"]);
});
