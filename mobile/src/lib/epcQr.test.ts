import { epcAmount, epcPayload, formatIban, transferLines, transferSummary, utf8Bytes } from "./epcQr";
import { qrRows } from "./qr";

// Zahlungsangaben und Zahlungs-QR-Code (#1244): dieselben Fälle wie im Web (frontend/src/lib/epcQr.test.js). Testdaten
// synthetisch (Test-IBAN, Test-BIC).

const TRANSFER = { name: "THE LION SQUAD Test", iban: "AT611904300234573201", bic: "TESTAT21XXX", amount: 12.5, currency: "EUR", reference: "FA2609-0042" };

test("EPC-Inhalt Zeile für Zeile", () => {
  expect(epcPayload(TRANSFER)?.split("\n")).toEqual([
    "BCD", "002", "1", "SCT", "TESTAT21XXX", "THE LION SQUAD Test", "AT611904300234573201", "EUR12.50", "", "", "FA2609-0042",
  ]);
  expect(epcPayload(TRANSFER)).not.toContain("\r");
});

test("Betrag mit Punkt, höchstens zwei Nachkommastellen, nur im EPC-Rahmen", () => {
  expect(epcAmount(12.5)).toBe("EUR12.50");
  expect(epcAmount("60")).toBe("EUR60.00");
  expect(epcAmount(0.01)).toBe("EUR0.01");
  expect(epcAmount(1234.567)).toBe("EUR1234.57");
  expect(epcAmount(999999999.99)).toBe("EUR999999999.99");
  expect(epcAmount(0)).toBe("");
  expect(epcAmount(0.004)).toBe("");
  expect(epcAmount(1000000000)).toBe("");
  expect(epcAmount("abc")).toBe("");
  expect(epcAmount(null)).toBe("");
});

test("ohne BIC bleibt die Zeile leer, IBAN wird bereinigt", () => {
  const lines = epcPayload({ ...TRANSFER, bic: "", iban: "at61 1904 3002 3457 3201" })?.split("\n") || [];
  expect(lines[4]).toBe("");
  expect(lines[6]).toBe("AT611904300234573201");
});

test("Empfänger höchstens 70, Referenz höchstens 140 Zeichen, gesamt höchstens 331 Byte - Umlaute zählen doppelt", () => {
  const payload = epcPayload({ ...TRANSFER, name: "Ä".repeat(90), reference: `Rechnung\n${"ü".repeat(200)}` }) || "";
  const lines = payload.split("\n");
  expect(lines).toHaveLength(11);
  expect([...lines[5]]).toHaveLength(70);
  expect([...lines[10]].length).toBeLessThanOrEqual(140);
  expect(lines[10].startsWith("Rechnung ü")).toBe(true);
  expect(utf8Bytes(payload)).toBeLessThanOrEqual(331);
  expect(utf8Bytes(payload)).toBe(Buffer.byteLength(payload, "utf8"));
});

test("passt der Code nicht in 331 Byte, gibt es keinen (Emoji); CJK kürzt nur den Verwendungszweck", () => {
  expect(epcPayload({ ...TRANSFER, name: "😀".repeat(70) })).toBeNull();
  const fits = epcPayload({ ...TRANSFER, name: "狮".repeat(70), reference: "狮".repeat(140) });
  expect(fits).not.toBeNull();
  expect(utf8Bytes(fits || "")).toBeLessThanOrEqual(331);
});

test("kein Code ohne Empfänger, mit falscher IBAN oder BIC, ohne Betrag, ohne Referenz oder in fremder Währung", () => {
  expect(epcPayload(null)).toBeNull();
  expect(epcPayload({ ...TRANSFER, name: " " })).toBeNull();
  expect(epcPayload({ ...TRANSFER, iban: "AT61" })).toBeNull();
  expect(epcPayload({ ...TRANSFER, bic: "X1" })).toBeNull();
  expect(epcPayload({ ...TRANSFER, amount: 0 })).toBeNull();
  expect(epcPayload({ ...TRANSFER, reference: "" })).toBeNull();
  expect(epcPayload({ ...TRANSFER, currency: "CHF" })).toBeNull();
});

test("IBAN zum Lesen in Vierergruppen; Kopierzeilen mit den Werten ohne Leerzeichen; leere Zeilen fallen weg", () => {
  expect(formatIban("AT611904300234573201")).toBe("AT61 1904 3002 3457 3201");
  const lines = transferLines(TRANSFER);
  expect(lines.map((line) => line.key)).toEqual(["name", "iban", "bic", "amount", "reference"]);
  expect(lines.find((line) => line.key === "iban")).toMatchObject({ label: "IBAN", shown: "AT61 1904 3002 3457 3201", copy: "AT611904300234573201" });
  expect(lines.find((line) => line.key === "amount")).toMatchObject({ label: "Betrag", shown: "12,50 €", copy: "12,50" });
  expect(transferLines({ ...TRANSFER, bic: "" }).map((line) => line.key)).toEqual(["name", "iban", "amount", "reference"]);
  expect(transferLines(null)).toEqual([]);
  expect(transferSummary(TRANSFER)).toBe("Empfänger: THE LION SQUAD Test, IBAN: AT61 1904 3002 3457 3201, BIC: TESTAT21XXX, Betrag: 12,50 €, Verwendungszweck: FA2609-0042");
});

test("der Code lässt sich mit der QR-Bibliothek der App bauen - auch mit Umlauten", () => {
  const payload = epcPayload({ ...TRANSFER, name: "Löwen Österreich", reference: "Rechnung für Jänner" }) || "";
  expect(qrRows(payload).size).toBeGreaterThan(20);
});
