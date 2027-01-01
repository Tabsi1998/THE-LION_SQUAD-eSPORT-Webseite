import {
  PAY_IN_MAX_CENTS, TAP_REUSE_MS, amountCents, answered, euro, forgetTaps, listChip, needsAdminHint, newTapId, normalizeTally, payChip, paymentLine, refusedByServer, sumLine, tallyError, tapFor,
  windowNotice, type TapStore,
} from "./eventTally";

// Getränke-Strichliste (#2616) in der App: Beschriftung und Tipp-Kennungen wie im Web (lib/eventTally.js), die Antwort
// des Servers in fester Form - auch ohne die Bildfelder aus #2634.

test("Tipp-Kennung: passt zur Regel des Servers (8-64 Zeichen, Buchstaben, Ziffern, - und _)", () => {
  for (let i = 0; i < 20; i += 1) expect(newTapId()).toMatch(/^[A-Za-z0-9_-]{8,64}$/);
  expect(newTapId()).not.toBe(newTapId());
});

test("Doppeltipp: dieselbe Kennung, solange keine Antwort da ist - danach oder nach einer Minute eine neue", () => {
  const store: TapStore = {};
  const first = tapFor(store, "d1", 1000);
  expect(tapFor(store, "d1", 1200)).toBe(first);
  // Ein anderes Getränk ist ein anderer Tipp.
  expect(tapFor(store, "d2", 1200)).not.toBe(first);
  // Älter als eine Minute ohne Antwort: ein neuer Strich.
  expect(tapFor(store, "d1", 1000 + TAP_REUSE_MS)).not.toBe(first);
  const again = tapFor(store, "d1", 5000 + TAP_REUSE_MS);
  forgetTaps(store, "d1");
  expect(tapFor(store, "d1", 5001 + TAP_REUSE_MS)).not.toBe(again);
  forgetTaps(store);
  expect(store).toEqual({});
});

test("Beträge, Schilder und Summensatz wie im Web", () => {
  expect(euro(350)).toBe("3,50 €");
  expect(euro(null)).toBe("0,00 €");
  expect(payChip({ pay_status: "paid" })).toEqual({ kind: "joined", variant: "quiet", label: "Bezahlt" });
  expect(payChip({ pay_status: "open", overpaid_cents: 0 })).toEqual({ kind: "waiting", label: "Offen" });
  expect(payChip({ pay_status: "paid", overpaid_cents: 200 })).toEqual({ kind: "joined", variant: "quiet", label: "Guthaben" });
  expect(payChip({ pay_status: "none" })).toEqual({ kind: "soon", label: "Keine Striche" });
  expect(listChip("closed")).toEqual({ kind: "done", label: "Abgeschlossen" });
  expect(listChip("open")).toEqual({ kind: "free", label: "Offen" });
  expect(sumLine({ count: 1, total_cents: 350, paid_cents: 0, balance_cents: 350 })).toBe("1 Strich · 3,50 €");
  expect(sumLine({ count: 3, total_cents: 900, paid_cents: 550, balance_cents: 350 })).toBe("3 Striche · 9,00 € · bezahlt 5,50 € · offen 3,50 €");
  expect(sumLine({ count: 2, total_cents: 700, paid_cents: 700, balance_cents: 0 })).toBe("2 Striche · 7,00 € · bezahlt 7,00 €");
  expect(sumLine({ count: 2, total_cents: 700, paid_cents: 2000, balance_cents: 0, overpaid_cents: 1300 })).toBe("2 Striche · 7,00 € · bezahlt 20,00 € · Guthaben 13,00 €");
  expect(payChip({ pay_status: "paid", overpaid_cents: 1300 }).label).toBe("Guthaben");
  expect(sumLine(null)).toBe("");
});

test("Fehler: der Satz des Servers, ohne Antwort „keine Verbindung“, sonst der Rückfall", () => {
  expect(tallyError({ response: { status: 409, data: { detail: "Die Strichliste ist zu." } } }, "x")).toBe("Die Strichliste ist zu.");
  expect(tallyError(new Error("Network Error"), "x")).toBe("Keine Verbindung – bitte gleich noch einmal tippen.");
  expect(tallyError({ response: { status: 500, data: {} } }, "Rückfall")).toBe("Rückfall");
  expect(answered({ response: { status: 409 } })).toBe(true);
  expect(answered(new Error("offline"))).toBe(false);
});

const RAW = {
  enabled: true, status: "open", status_label: "Offen", window: "open", window_text: "", can_mark: true, reason: null, reason_text: "",
  drinks: [{ id: "d1", name: "Cola", price_cents: 250, image_url: "/api/static/uploads/cola.png" }, { id: "d2", name: "Wasser", price_cents: 0 }],
  guests: [{
    key: "user:u1", kind: "user", self: true, name: "", count: 2, total_cents: 500, paid_cents: 0, balance_cents: 500, pay_status: "open",
    marks: [
      { id: "m2", drink_id: "d1", drink_name: "Cola", price_cents: 250, created_at: "2026-12-31T20:10:00Z", via: "web", via_label: "Handy/Website", can_revoke: true, drink_image_url: "/api/static/uploads/cola.png" },
      { id: "m1", drink_id: "d1", drink_name: "Cola", price_cents: 250, created_at: "2026-12-31T20:00:00Z", via: "terminal", via_label: "Terminal", can_revoke: false },
    ],
  }],
};

test("Antwort in fester Form: Getränke, eigene Liste, Bilder optional", () => {
  const tally = normalizeTally(RAW)!;
  expect(tally.can_mark).toBe(true);
  expect(tally.drinks.map((drink) => [drink.name, drink.image_url])).toEqual([["Cola", "/api/static/uploads/cola.png"], ["Wasser", null]]);
  expect(tally.own?.pay_status).toBe("open");
  expect(tally.own?.marks.map((mark) => [mark.id, mark.can_revoke, mark.drink_image_url])).toEqual([["m2", true, "/api/static/uploads/cola.png"], ["m1", false, null]]);
  expect(needsAdminHint(tally)).toBe(true);
});

test("ohne Strichliste, ausgeschaltet oder kaputt: nichts - kaputte Teile fallen weg statt zu brechen", () => {
  expect(normalizeTally(undefined)).toBeNull();
  expect(normalizeTally({ enabled: false })).toBeNull();
  expect(normalizeTally("kaputt")).toBeNull();
  const odd = normalizeTally({ enabled: true, drinks: [null, { name: "ohne Kennung" }, { id: "d1", price_cents: "abc" }], guests: "nein", window: "später" })!;
  expect(odd.drinks).toEqual([{ id: "d1", name: "Getränk", price_cents: 0, image_url: null }]);
  expect(odd.own).toBeNull();
  expect(odd.window).toBe("open");
  expect(odd.can_mark).toBe(false);
});

test("nicht angemeldet: keine eigene Liste, der Grund des Servers bleibt", () => {
  const tally = normalizeTally({ ...RAW, can_mark: false, reason: "login", reason_text: "Striche setzen können nur Angemeldete – melde dich zuerst an.", guests: [] })!;
  expect(tally.own).toBeNull();
  expect(tally.reason).toBe("login");
  expect(needsAdminHint(tally)).toBe(false);
});

test("Zeitfenster: der Satz nur außerhalb und nur, solange die Liste offen ist", () => {
  expect(windowNotice({ status: "open", window: "before", window_text: "Die Strichliste öffnet morgen um 17:00 – zwei Stunden vor Beginn." })).toMatch(/öffnet/);
  expect(windowNotice({ status: "open", window: "after", window_text: "zu" })).toBe("zu");
  expect(windowNotice({ status: "open", window: "open", window_text: "" })).toBe("");
  expect(windowNotice({ status: "closed", window: "after", window_text: "zu" })).toBe("");
});

test("Selbst einzahlen (#3317): Betrag wie im Web lesen, eigene Zahlungen übernehmen, Absage von Störung trennen", () => {
  expect(amountCents("20")).toBe(2000);
  expect(amountCents(" 3,50 ")).toBe(350);
  expect(amountCents("3.5")).toBe(350);
  expect(amountCents("500")).toBe(PAY_IN_MAX_CENTS);
  for (const bad of ["", "0", "0,00", "500,01", "1000", "-5", "3,505", "abc", null]) expect(amountCents(bad)).toBeNull();
  const raw = { enabled: true, guests: [{ self: true, key: "user:u1", payments: [
    { id: "p1", cents: 500, payout: false, paid_at: "2026-12-31T20:40:00Z", via_label: "Handy/Website", can_revoke: true },
    { id: "", cents: 100 },
    { id: "p0", cents: -300, payout: true, via_label: "Kasse" },
  ] }] };
  const own = normalizeTally(raw)?.own;
  expect(own?.payments).toEqual([
    { id: "p1", cents: 500, payout: false, paid_at: "2026-12-31T20:40:00Z", via_label: "Handy/Website", can_revoke: true },
    { id: "p0", cents: -300, payout: true, paid_at: null, via_label: "Kasse", can_revoke: false },
  ]);
  // Ein älterer Server ohne Zahlungen: leere Liste, nichts bricht.
  expect(normalizeTally({ enabled: true, guests: [{ self: true }] })?.own?.payments).toEqual([]);
  expect(paymentLine({ cents: 500, payout: false })).toBe("5,00 € bezahlt");
  expect(paymentLine({ cents: -300, payout: true })).toBe("3,00 € Guthaben ausgezahlt");
  expect(refusedByServer({ response: { status: 409 } })).toBe(true);
  expect(refusedByServer({ response: { status: 502 } })).toBe(false);
  expect(refusedByServer(new Error("Network Error"))).toBe(false);
});

test("Getränkekonto und Rechnung (#3328): bezahlt heißt nur, was wirklich kassiert ist", () => {
  const invoiced = { count: 3, total_cents: 1050, paid_cents: 1050, balance_cents: 0, overpaid_cents: 0, invoiced_cents: 650, pay_status: "paid" as const };
  expect(sumLine(invoiced)).toBe("3 Striche · 10,50 € · bezahlt 4,00 € · auf Rechnung 6,50 €");
  expect(payChip(invoiced).label).toBe("Auf Rechnung");
  expect(payChip({ ...invoiced, invoice_paid: true }).label).toBe("Bezahlt");
  const debt = { count: 1, total_cents: 350, paid_cents: -350, balance_cents: 700, overpaid_cents: 0, carry_cents: -350, pay_status: "open" as const };
  expect(sumLine(debt)).toBe("1 Strich · 3,50 € · vom letzten Mal 3,50 € offen · offen 7,00 €");
  const credit = { count: 1, total_cents: 350, paid_cents: 350, balance_cents: 0, overpaid_cents: 0, moved_cents: -650, pay_status: "paid" as const };
  expect(sumLine(credit)).toBe("1 Strich · 3,50 € · bezahlt 10,00 € · auf die nächste Liste 6,50 € Guthaben");
  expect(payChip({ pay_status: "paid", moved_cents: 350 }).label).toBe("Übertragen");
  expect(paymentLine({ kind: "carry_in", cents: -350, payout: false })).toBe("3,50 € offen vom letzten Mal");
  expect(paymentLine({ kind: "carry_out", cents: -650, payout: false })).toBe("6,50 € Guthaben auf die nächste Liste");
  expect(paymentLine({ kind: "invoice", cents: 650, payout: false })).toBe("6,50 € auf Rechnung");
});
