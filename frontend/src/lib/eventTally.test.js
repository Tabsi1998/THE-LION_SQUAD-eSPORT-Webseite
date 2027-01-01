import { TAP_REUSE_MS, afterPayment, amountCents, euro, filterGuests, forgetTaps, listChip, newTapId, normalizeAdminTally, tapFor, payChip, paymentLine, priceInputError, readAgo, stockHint, sumLine, tallyError } from "./eventTally";

// Getränke-Strichliste (#2616): Beschriftung, Suche und Kennung je Tipp - gerechnet wird am Server.

test("je Tipp eine eigene Kennung, die der Server annimmt", () => {
  const first = newTapId();
  const second = newTapId();
  expect(first).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  expect(first).not.toBe(second);
});

test("freier Betrag an der Kasse: gültig oder nicht, und was danach gilt", () => {
  expect(["20", "3,50", "3.5", " 500 "].map(amountCents)).toEqual([2000, 350, 350, 50000]);
  expect(["", "0", "0,00", "-5", "abc", "3,505", "500,01", "1000"].map(amountCents)).toEqual(Array(8).fill(null));
  const guest = { total_cents: 1200, paid_cents: 500 };
  expect(afterPayment(guest, 200)).toBe("Danach sind noch 5,00 € offen.");
  expect(afterPayment(guest, 700)).toBe("Danach ist alles bezahlt.");
  expect(afterPayment(guest, 2000)).toBe("Danach: 13,00 € Guthaben.");
  expect(payChip({ pay_status: "paid", overpaid_cents: 1300 }).label).toBe("Guthaben");
  expect(sumLine({ count: 2, total_cents: 700, paid_cents: 2000, balance_cents: 0, overpaid_cents: 1300 })).toBe("2 Striche · 7,00 € · bezahlt 20,00 € · Guthaben 13,00 €");
});

test("Schilder für Stand und Liste", () => {
  expect(payChip({ pay_status: "paid" })).toEqual({ kind: "joined", variant: "quiet", label: "Bezahlt" });
  expect(payChip({ pay_status: "open" })).toEqual({ kind: "waiting", label: "Offen" });
  expect(payChip({ pay_status: "none" }).label).toBe("Keine Striche");
  expect(listChip("closed")).toEqual({ kind: "done", label: "Abgeschlossen" });
  expect(listChip("open")).toEqual({ kind: "free", label: "Offen" });
});

test("ein Satz zur eigenen Summe - mit Bezahltem und Rest", () => {
  expect(euro(350)).toBe("3,50 €");
  expect(sumLine({ count: 1, total_cents: 350, paid_cents: 0 })).toBe("1 Strich · 3,50 €");
  expect(sumLine({ count: 3, total_cents: 900, paid_cents: 700, balance_cents: 200 })).toBe("3 Striche · 9,00 € · bezahlt 7,00 € · offen 2,00 €");
  expect(sumLine({ count: 2, total_cents: 700, paid_cents: 700, balance_cents: 0 })).toBe("2 Striche · 7,00 € · bezahlt 7,00 €");
});

test("Suche ohne Akzente, jedes Wort muss passen", () => {
  const guests = [{ key: "user:1", name: "Zoë Brünner" }, { key: "user:2", name: "Max Probe" }];
  expect(filterGuests(guests, "zoe").map((guest) => guest.key)).toEqual(["user:1"]);
  expect(filterGuests(guests, "brunner zo").map((guest) => guest.key)).toEqual(["user:1"]);
  expect(filterGuests(guests, "  ")).toHaveLength(2);
  expect(filterGuests(guests, "otto")).toEqual([]);
});

test("Preis-Eingabe und Fehlermeldungen", () => {
  expect(priceInputError("3,50")).toBe("");
  expect(priceInputError("0")).toBe("");
  expect(priceInputError("")).toMatch(/Preis/);
  expect(priceInputError("3,505")).toMatch(/3,50/);
  expect(priceInputError("150")).toMatch(/100/);
  expect(tallyError({ response: { data: { detail: "Die Liste ist zu." } } }, "x")).toBe("Die Liste ist zu.");
  expect(tallyError({}, "x")).toMatch(/Verbindung/);
  expect(tallyError({ response: { status: 500, data: {} } }, "Fallback")).toBe("Fallback");
});

test("eine Tipp-Kennung gilt ohne Antwort eine Minute, danach und nach dem Vergessen gibt es eine neue", () => {
  const store = {};
  const first = tapFor(store, "d1", 1000);
  expect(tapFor(store, "d1", 1000 + TAP_REUSE_MS - 1)).toBe(first);
  const later = tapFor(store, "d1", 1000 + TAP_REUSE_MS);
  expect(later).not.toBe(first);
  forgetTaps(store, "d1");
  expect(tapFor(store, "d1", 1000 + TAP_REUSE_MS)).not.toBe(later);
  tapFor(store, "x", 0);
  forgetTaps(store);
  expect(store).toEqual({});
});

test("die Verwaltung darf nur, was der Server sagt", () => {
  expect(normalizeAdminTally({}).can_manage).toBe(false);
  expect(normalizeAdminTally({ can_manage: true, window: "after", window_text: "zu" })).toMatchObject({ can_manage: true, window: "after", window_text: "zu" });
  expect(normalizeAdminTally({ window: "kaputt" }).window).toBe("open");
  expect(normalizeAdminTally({ window: "none", window_text: "kein Beginn" }).window).toBe("none");
});
test("Bestand (#2655): „Nur noch X“ erst ab 5, „Ausverkauft“ bei 0, ohne Bestand nichts", () => {
  expect(stockHint({ sold_out: false, stock_left: 3 })).toEqual({ soldOut: false, left: 3, label: "Nur noch 3" });
  expect(stockHint({ sold_out: false, stock_left: 1 })).toEqual({ soldOut: false, left: 1, label: "Nur noch 1" });
  expect(stockHint({ sold_out: true, stock_left: 0 })).toEqual({ soldOut: true, left: 0, label: "Ausverkauft" });
  expect(stockHint({ sold_out: false, stock_left: null })).toEqual({ soldOut: false, left: null, label: "" });
  expect(stockHint({ id: "alt" })).toEqual({ soldOut: false, left: null, label: "" });
  expect(stockHint(null)).toEqual({ soldOut: false, left: null, label: "" });
});

test("Bestand in der Verwaltung: ohne Angabe ist er aus, nie kaputt", () => {
  const empty = normalizeAdminTally({}).stock;
  expect(empty).toMatchObject({ active: false, warehouse_id: null, pending: 0, failed: 0, moves: [] });
  const stock = normalizeAdminTally({ stock: { active: true, warehouse_id: 7, warehouse_label: "Bar", pending: 2, failed: 1, moves: [{ id: "x" }] } }).stock;
  expect(stock).toMatchObject({ active: true, warehouse_id: 7, warehouse_label: "Bar", pending: 2, failed: 1 });
  expect(stock.moves).toHaveLength(1);
});

test("Bestand gelesen (#2655): kurz danach in Sekunden, heute mit Uhrzeit, ohne Wert nichts", () => {
  const now = new Date("2026-12-31T14:13:30Z");
  expect(readAgo("2026-12-31T14:13:28Z", now)).toBe("gerade eben");
  expect(readAgo("2026-12-31T14:13:10Z", now)).toBe("vor 20 s");
  expect(readAgo("2026-12-31T14:13:00+00:00", now)).toBe("vor 30 s");
  expect(readAgo("2026-12-31T14:13:00Z", new Date("2026-12-31T14:20:00Z"))).toBe("15:13");
  expect(readAgo("2026-12-30T14:13:00Z", now)).toMatch(/15:13/);
  expect(readAgo("2026-12-30T14:13:00Z", now)).not.toMatch(/^heute/);
  expect(readAgo(null, now)).toBe("");
  expect(readAgo("kaputt", now)).toBe("");
});

test("Getränkekonto und Rechnung (#3328): bezahlt heißt nur, was wirklich kassiert ist", () => {
  const invoiced = { count: 3, total_cents: 1050, paid_cents: 1050, balance_cents: 0, overpaid_cents: 0, invoiced_cents: 650, pay_status: "paid" };
  expect(sumLine(invoiced)).toBe("3 Striche · 10,50 € · bezahlt 4,00 € · auf Rechnung 6,50 €");
  expect(payChip(invoiced).label).toBe("Auf Rechnung");
  expect(payChip({ ...invoiced, invoice: { paid: true } }).label).toBe("Bezahlt");
  const debt = { count: 1, total_cents: 350, paid_cents: -350, balance_cents: 700, overpaid_cents: 0, carry_cents: -350, pay_status: "open" };
  expect(sumLine(debt)).toBe("1 Strich · 3,50 € · vom letzten Mal 3,50 € offen · offen 7,00 €");
  const credit = { count: 1, total_cents: 350, paid_cents: 350, balance_cents: 0, overpaid_cents: 0, moved_cents: -650, pay_status: "paid" };
  expect(sumLine(credit)).toBe("1 Strich · 3,50 € · bezahlt 10,00 € · auf die nächste Liste 6,50 € Guthaben");
  expect(payChip({ pay_status: "paid", moved_cents: 350 }).label).toBe("Übertragen");
  expect(paymentLine({ kind: "carry_in", cents: -350, payout: false })).toBe("3,50 € offen vom letzten Mal");
  expect(paymentLine({ kind: "carry_out", cents: -650, payout: false })).toBe("6,50 € Guthaben auf die nächste Liste");
  expect(paymentLine({ kind: "invoice", cents: 650, payout: false })).toBe("6,50 € auf Rechnung");
});
