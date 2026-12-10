import { callEventFrom, callFromNotification, callRingShare } from "./matchCallAlert";

// Aufruf-Karte der offenen Website (#1164): aus den frischen Meldungen der Glocke wird höchstens eine Karte.

const NOW = Date.parse("2027-01-31T12:00:00Z");

function call(overrides = {}, meta = {}) {
  return {
    id: "n1",
    kind: "match_call",
    title: "Du bist dran: PC 3",
    body: "Weberei Lions Cup: Anna gegen Ben – bitte bis 13:02 an PC 3 antreten.",
    url: "/matches/m1",
    created_at: "2027-01-31T12:00:00+00:00",
    ...overrides,
    meta: { match_id: "m1", called_at: "2027-01-31T12:00:00+00:00", report_by: "2027-01-31T12:02:00+00:00", station_text: "PC 3", ...meta },
  };
}

test("eine Aufruf-Meldung wird zur Karte mit Station, Frist und Ziel", () => {
  expect(callFromNotification(call())).toEqual({
    id: "n1",
    matchId: "m1",
    station: "PC 3",
    body: "Weberei Lions Cup: Anna gegen Ben – bitte bis 13:02 an PC 3 antreten.",
    url: "/matches/m1",
    calledAt: Date.parse("2027-01-31T12:00:00Z"),
    dueAt: Date.parse("2027-01-31T12:02:00Z"),
    withdrawn: false,
  });
});

test("ältere Meldungen ohne Station in den Daten: die Station kommt aus dem Titel", () => {
  expect(callFromNotification(call({}, { station_text: undefined })).station).toBe("PC 3");
  expect(callFromNotification(call({ title: "Aufruf" }, { station_text: undefined })).station).toBe("deiner Station");
});

test("andere Meldungen und Aufrufe ohne Spiel sind keine Karte", () => {
  expect(callFromNotification({ kind: "match_station", meta: { match_id: "m1" } })).toBeNull();
  expect(callFromNotification(call({}, { match_id: undefined }))).toBeNull();
  expect(callFromNotification(null)).toBeNull();
});

test("der neueste offene Aufruf wird gezeigt", () => {
  const older = call({ id: "a", created_at: "2027-01-31T11:59:00+00:00" }, { match_id: "m0", station_text: "PC 1" });
  const newer = call({ id: "b" }, { station_text: "PC 3" });
  const event = callEventFrom([older, newer], NOW);
  expect(event.show.id).toBe("b");
  expect(event.close).toEqual([]);
});

test("zurückgenommen oder gestartet: kein Aufruf, die offene Karte dieses Spiels schließt", () => {
  const withdrawn = call({ id: "w", kind: "match_call", title: "Aufruf zurückgenommen" }, { withdrawn: true });
  expect(callEventFrom([withdrawn], NOW)).toEqual({ show: null, close: ["m1"] });
  const started = { id: "s", kind: "match_station", title: "Match startet jetzt", meta: { match_id: "m1" } };
  expect(callEventFrom([started], NOW)).toEqual({ show: null, close: ["m1"] });
  // Aufruf und Rücknahme im selben Abruf: keine Karte.
  expect(callEventFrom([call(), withdrawn], NOW).show).toBeNull();
});

test("Rücknahme und neuer Aufruf desselben Spiels im selben Abruf: der neue Aufruf kommt groß", () => {
  // Handy war gesperrt: Aufruf um 12:00, zurückgenommen, neu um 12:01 an PC 5 - alles kommt erst jetzt.
  const first = call({ id: "a", created_at: "2027-01-31T12:00:00+00:00" });
  const withdrawn = call(
    { id: "w", title: "Aufruf zurückgenommen", created_at: "2027-01-31T12:00:30+00:00" },
    { withdrawn: true, called_at: "2027-01-31T12:00:00+00:00", report_by: undefined, station_text: undefined },
  );
  const again = call(
    { id: "b", title: "Du bist dran: PC 5", created_at: "2027-01-31T12:01:00+00:00" },
    { called_at: "2027-01-31T12:01:00+00:00", report_by: "2027-01-31T12:03:00+00:00", station_text: "PC 5" },
  );
  for (const rows of [[first, withdrawn, again], [again, withdrawn, first]]) {
    const event = callEventFrom(rows, NOW + 60 * 1000);
    expect(event.show.id).toBe("b");
    expect(event.show.station).toBe("PC 5");
  }
});

test("Rücknahme ohne Zeitpunkt (ältere Meldung): nur Aufrufe bis zur Rücknahme gehen zu", () => {
  const withdrawn = call(
    { id: "w", title: "Aufruf zurückgenommen", created_at: "2027-01-31T12:00:30+00:00" },
    { withdrawn: true, called_at: undefined },
  );
  expect(callEventFrom([call(), withdrawn], NOW).show).toBeNull();
  const again = call({ id: "b", created_at: "2027-01-31T12:01:00+00:00" }, { called_at: "2027-01-31T12:01:00+00:00" });
  expect(callEventFrom([withdrawn, again], NOW).show.id).toBe("b");
});

test("alte Aufrufe (Frist lange vorbei) kommen nicht mehr groß", () => {
  const late = NOW + 8 * 60 * 1000;
  expect(callEventFrom([call()], late)).toBeNull();
  expect(callEventFrom([call()], NOW + 6 * 60 * 1000).show.id).toBe("n1");
  const noDue = call({}, { report_by: null });
  expect(callEventFrom([noDue], NOW + 9 * 60 * 1000).show.id).toBe("n1");
  expect(callEventFrom([noDue], NOW + 11 * 60 * 1000)).toBeNull();
});

test("ohne Aufrufe gibt es nichts zu tun", () => {
  expect(callEventFrom([], NOW)).toBeNull();
  expect(callEventFrom([{ id: "x", kind: "news" }], NOW)).toBeNull();
});

test("der Ring läuft von voll auf leer", () => {
  const card = callFromNotification(call());
  expect(callRingShare(card, card.calledAt)).toBe(1);
  expect(callRingShare(card, card.calledAt + 60 * 1000)).toBe(0.5);
  expect(callRingShare(card, card.dueAt + 5000)).toBe(0);
  expect(callRingShare({ ...card, dueAt: null }, NOW)).toBe(1);
});
