import { describe, expect, it } from "vitest";
import {
  costsLabel, dayLabel, offerPaymentNote, ownPayOnsite, dayTotals, differenceText, methodLabel, onsiteChip, onsiteNotice, paymentMode, receiptLabel, receiptLines,
} from "./onsiteFees";

describe("Startgeld vor Ort (#2869)", () => {
  it("kennt drei Zahlweisen - Unbekanntes und alte Turniere gelten als Rechnung vorab", () => {
    expect(paymentMode({ payment_mode: "onsite" })).toBe("onsite");
    expect(paymentMode({ payment_mode: "choice" })).toBe("choice");
    expect(paymentMode({})).toBe("invoice");
    expect(paymentMode({ payment_mode: "paypal" })).toBe("invoice");
    expect(paymentMode(null)).toBe("invoice");
  });

  it("sagt im Anmeldeformular, wie bezahlt wird", () => {
    expect(onsiteNotice({ payment_mode: "onsite" })).toMatch(/vor Ort beim Check-in/);
    expect(onsiteNotice({ payment_mode: "choice" })).toMatch(/oder vorab eine Rechnung/);
    expect(onsiteNotice({ payment_mode: "invoice" })).toBe("");
    expect(costsLabel({ payment_mode: "onsite" })).toBe("Ich zahle das Startgeld vor Ort");
    expect(costsLabel({ payment_mode: "choice" }, { onsite: false, team: true })).toMatch(/Rechnung an mich/);
    expect(costsLabel({ payment_mode: "choice" }, { onsite: true, team: true })).toMatch(/Team und zahle es vor Ort/);
  });

  it("beschriftet die Zeile im Check-in", () => {
    expect(onsiteChip({ fee: "onsite", fee_cents: 1500 })).toBe("Zahlt vor Ort · 15,00 €");
    expect(onsiteChip({ fee: "paid", fee_method: "card", fee_cents: 1500 })).toBe("Bezahlt Karte · 15,00 €");
    expect(onsiteChip({ fee: "open", fee_cents: 1500 })).toBe("");
    expect(methodLabel("cash")).toBe("bar");
  });

  it("rechnet die Kasse je Tag und den Unterschied beim Zählen", () => {
    const cash = { days: [{ day: "2027-01-31", cash_cents: 4500, card_cents: 1500, total_cents: 6000, count: 4, closed: false }] };
    expect(dayTotals(cash, "2027-01-31").total_cents).toBe(6000);
    expect(dayTotals(cash, "2027-02-01")).toMatchObject({ total_cents: 0, count: 0, closed: false });
    expect(differenceText(0)).toBe("Kasse stimmt");
    expect(differenceText(-50)).toBe("0,50 € fehlen");
    expect(differenceText(200)).toBe("2,00 € mehr in der Kasse");
    expect(differenceText(null)).toBe("");
    expect(dayLabel("2027-01-31")).toBe("So 31.01.2027");
    expect(receiptLabel("booked")).toBe("Beleg gebucht");
    expect(receiptLabel("unbekannt")).toBe("Beleg folgt");
  });

  it("druckt die Quittung in Wiener Zeit, mit Belegnummer, sobald es sie gibt", () => {
    const payment = { name: "Paula", amount_cents: 1500, method: "cash", paid_at: "2027-01-31T09:05:00Z", invoice_ref: "" };
    const lines = receiptLines(payment, { tournamentTitle: "Lions Cup" });
    expect(lines).toContain("Startgeld Lions Cup");
    expect(lines).toContain("Betrag: 15,00 € (bar)");
    expect(lines).toContain("Erhalten am: 31.01.2027, 10:05");
    expect(lines).toContain("Beleg-Nr.: folgt per Mail bzw. im Konto");
    expect(receiptLines({ ...payment, invoice_ref: "FA2701-0007" })).toContain("Beleg-Nr.: FA2701-0007");
  });

  it("sagt auf der Turnierseite je Zahlweise, wie bezahlt wird (#2902)", () => {
    const solo = (mode, payOnsite) => offerPaymentNote({ payment_mode: mode }, { payOnsite });
    expect(solo("invoice")).toBe("Die Rechnung geht an dich. Bezahlt wird erst, wenn die Teilnahme bestätigt ist.");
    expect(solo("onsite")).toMatch(/beim Check-in vor Ort – bar oder mit Karte/);
    expect(solo("onsite")).not.toMatch(/Rechnung geht an dich/);
    expect(solo("choice")).toMatch(/Du wählst bei der Anmeldung/);
    expect(solo("choice", true)).toMatch(/beim Check-in vor Ort/);
    expect(solo("choice", false)).toMatch(/Die Rechnung geht an dich/);
    expect(offerPaymentNote({ payment_mode: "onsite" }, { team: true })).toMatch(/^Die Teamleitung zahlt/);
    expect(offerPaymentNote(null)).toMatch(/Rechnung geht an dich/);
  });

  it("liest die eigene Wahl aus Preis oder Anmeldung", () => {
    expect(ownPayOnsite({ price: { pay_onsite: true } })).toBe(true);
    expect(ownPayOnsite({ price: { pay_onsite: false }, fee_payment: "onsite" })).toBe(false);
    expect(ownPayOnsite({ fee_payment: "onsite" })).toBe(true);
    expect(ownPayOnsite({ fee_payment: "invoice" })).toBe(false);
    expect(ownPayOnsite(null)).toBeUndefined();
  });
});
