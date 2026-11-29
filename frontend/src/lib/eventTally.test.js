import { TAP_REUSE_MS, euro, filterGuests, forgetTaps, listChip, newTapId, normalizeAdminTally, tapFor, payChip, priceInputError, sumLine, tallyError } from "./eventTally";

// Getränke-Strichliste (#2616): Beschriftung, Suche und Kennung je Tipp - gerechnet wird am Server.

test("je Tipp eine eigene Kennung, die der Server annimmt", () => {
  const first = newTapId();
  const second = newTapId();
  expect(first).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  expect(first).not.toBe(second);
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