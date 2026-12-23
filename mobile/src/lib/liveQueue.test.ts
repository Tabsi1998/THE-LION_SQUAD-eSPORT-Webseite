import {
  brokenOtherQuestion,
  busyText,
  callAllTargets,
  callAllText,
  callableFor,
  clearedText,
  moveTargets,
  movedText,
  appearedLine,
  calledLine,
  canOperateStation,
  delayText,
  nextAction,
  queueSummaryLine,
  queueWhat,
  queueWhen,
  releaseQuestion,
  stationDoneText,
  stationHolds,
  stationTone,
  stationWho,
  type QueueEntry,
  type QueueStation,
} from "./liveQueue";

// Stationen der Turnierleitung in der App (#1162, #2393): dieselben Wörter und Knöpfe wie die Kachel im Web
// (frontend/src/components/tls/live/StationTile.jsx). Namen erfunden.

const entry = (extra: Partial<QueueEntry> = {}): QueueEntry => ({ match_id: "m1", label: "Halbfinale", names: ["NeonFalke", "Jo"], state: "queued", ready: true, ...extra });
const tile = (extra: Partial<QueueStation> = {}): QueueStation => ({ id: "pc1", name: "PC 1", station_text: "PC 1 · PC", status: "free", running: null, next: null, ...extra });

test("Verzug erst ab 5 Minuten, früher als geplant in Worten", () => {
  expect(delayText(4)).toBe("");
  expect(delayText(5)).toBe("+5 Min.");
  expect(delayText(-12)).toBe("12 Min. früher");
  expect(delayText(null)).toBe("");
  expect(queueSummaryLine({ delay_minutes: 11, last: { label: "Finale", forecast_at: "2026-11-16T19:51:00Z" } })).toBe("+11 Min. · Finale jetzt ca. 20:51");
  expect(queueSummaryLine({ delay_minutes: 2, last: { label: "Finale", forecast_at: "2026-11-16T19:51:00Z" } })).toBe("Im Plan · Finale ca. 20:51");
  expect(queueSummaryLine(null)).toBe("");
});

test("wer spielt und was: Duell „gegen“, Lauf mit Durchgang, offene Plätze", () => {
  expect(stationWho(entry())).toBe("NeonFalke gegen Jo");
  expect(stationWho(entry({ names: ["A", "B", "C", "D", "E", "F"], heat: true }))).toBe("A · B · C · D +2");
  expect(stationWho(entry({ names: ["A"], open_slots: 1 }))).toBe("A · 1 Platz offen");
  expect(stationWho(entry({ names: [] }))).toBe("Teilnehmer offen");
  expect(queueWhat(entry({ label: "Loser Runde 1", match_key: "LA", heat: true }))).toBe("Loser Runde 1 · Durchgang LA");
  expect(queueWhat(entry({ match_key: "HF1" }))).toBe("Halbfinale");
  expect(queueWhen(entry({ forecast: true, forecast_at: "2026-11-16T13:40:00Z", delay_minutes: 11 }))).toBe("voraussichtlich ca. 14:40 · +11 Min.");
  expect(calledLine(entry({ state: "called", called_at: "2026-11-16T13:20:00Z", report_by: "2026-11-16T13:30:00Z" }))).toBe("Aufgerufen 14:20 · antreten bis 14:30");
});

test("Zustand der Kachel: defekt vor anderem Turnier vor läuft vor aufgerufen vor hängt", () => {
  expect(stationTone(tile({ status: "broken", running: entry() }))).toBe("broken");
  expect(stationTone(tile({ hold_issue: { kind: "other", tournament_title: "Mario Kart Cup" } }))).toBe("other");
  expect(stationTone(tile({ running: entry({ state: "running" }) }))).toBe("running");
  expect(stationTone(tile({ next: entry({ state: "called" }) }))).toBe("called");
  expect(stationTone(tile({ hold_issue: { kind: "stuck" } }))).toBe("stuck");
  expect(stationTone(tile())).toBe("free");
  expect(stationHolds(tile({ next: entry({ state: "called" }) }))?.match_id).toBe("m1");
  expect(stationHolds(tile({ next: entry() }))).toBeNull();
});

test("Knöpfe nur mit Recht: Aufrufen an freier Station, Starten nach dem Aufruf, nie an einer defekten", () => {
  const queue = { operate: { station_ids: ["pc1"] } };
  expect(canOperateStation(queue, tile())).toBe(true);
  expect(canOperateStation(queue, tile({ id: "pc2" }))).toBe(false);
  expect(canOperateStation({ operate: { all: true } }, tile({ id: "pc2" }))).toBe(true);
  expect(canOperateStation({}, tile())).toBe(false);

  expect(nextAction(tile({ next: entry() }), true)).toEqual({ kind: "call" });
  expect(nextAction(tile({ next: entry() }), false)).toBeNull();
  expect(nextAction(tile({ next: entry({ state: "called" }) }), true)).toEqual({ kind: "start" });
  expect(nextAction(tile({ status: "broken", next: entry({ state: "called" }) }), true)).toBeNull();
  expect(nextAction(tile({ running: entry({ state: "running" }), next: entry({ match_id: "m2" }) }), true)).toEqual({ kind: "hint", text: "Aufrufen nach dem laufenden Spiel." });
  expect(nextAction(tile({ next: entry({ ready: false, waiting_for: "draw" }) }), true)).toEqual({ kind: "waiting", text: "wartet auf die Auslosung" });
  expect(nextAction(tile({ next: entry({ ready: false }) }), true)).toEqual({ kind: "waiting", text: "wartet auf die Vorspiele" });
  expect(nextAction(tile(), true)).toBeNull();
});

test("Rückfragen und Rückmeldungen wie im Web", () => {
  expect(releaseQuestion(tile({ running: entry({ state: "running" }) })).yes).toBe("Freigeben");
  expect(releaseQuestion(tile({ next: entry({ state: "called" }) })).yes).toBe("Zurücknehmen");
  expect(brokenOtherQuestion(tile({ hold_issue: { kind: "other", tournament_title: "Mario Kart Cup" } }))).toContain("„Mario Kart Cup“");
  expect(stationDoneText("call", {}, "PC 1")).toBe("Aufgerufen an PC 1 – die Spieler bekommen Bescheid.");
  expect(stationDoneText("call", { idempotent_replay: true }, "PC 1")).toBe("War schon an PC 1 aufgerufen.");
  expect(stationDoneText("start", {}, "PC 1")).toBe("Gestartet an PC 1 – die Uhr läuft.");
  expect(stationDoneText("release", { state: "running" }, "PC 1")).toBe("PC 1 ist frei – das Ergebnis trägst du unter „Ergebnisse“ ein.");
  expect(stationDoneText("release", { state: "called" }, "PC 1")).toContain("Aufruf ist zurückgenommen");
  expect(stationDoneText("broken", { holds: { other_tournament: "Mario Kart Cup" } }, "PC 1")).toBe("PC 1 ist als defekt gemeldet. Dort spielt gerade „Mario Kart Cup“ – dessen Leitung hat Bescheid bekommen.");
  expect(stationDoneText("ready", { idempotent_replay: true }, "PC 1")).toBe("PC 1 war schon bereit.");
});

// Teil 2 von #2393 (#1162): Umlegen, Räumen, anderes Spiel und alle aufrufen - dieselben Regeln wie im Web.
test("Umlegen nur auf freie Stationen ohne Aufruf, mit Recht", () => {
  const from = { id: "a", status: "busy", running: { match_id: "m1" } };
  const free = { id: "b", status: "free" };
  const called = { id: "c", status: "free", next: { match_id: "m2", state: "called" } };
  const broken = { id: "d", status: "broken" };
  const foreign = { id: "e", status: "free" };
  expect(moveTargets([from, free, called, broken, foreign], from, (station) => station.id !== "e").map((station) => station.id)).toEqual(["b"]);
  expect(movedText({ state: "running", to: "PC 4" }, "PC 1")).toBe("Von PC 1 an PC 4 umgelegt – die Uhr läuft weiter.");
  expect(movedText({ state: "called", to: "PC 4" }, "PC 1")).toBe("An PC 4 neu aufgerufen – die Spieler bekommen Bescheid.");
  expect(movedText({ idempotent_replay: true, to: "PC 4" }, "PC 1")).toBe("Schon an PC 4.");
  expect(clearedText({}, "PC 2")).toBe("PC 2 ist geräumt und wieder frei.");
  expect(clearedText({ idempotent_replay: true }, "PC 2")).toBe("PC 2 war schon frei.");
});

test("anderes Spiel: eigenes „Als Nächstes“ oben, Spieler anderswo am Ende, nur bereit und wartend", () => {
  const matches = {
    m1: { match_id: "m1", state: "queued", ready: true, forecast_at: "2026-12-15T10:30:00Z" },
    m2: { match_id: "m2", state: "queued", ready: true, forecast_at: "2026-12-15T10:00:00Z", busy_at: { state: "running", station_text: "PC 3" } },
    m3: { match_id: "m3", state: "queued", ready: true, forecast_at: "2026-12-15T10:10:00Z" },
    m4: { match_id: "m4", state: "called", ready: true },
    m5: { match_id: "m5", state: "queued", ready: false },
  };
  expect(callableFor({ id: "s", next: { match_id: "m1" } }, matches).map((entry) => entry.match_id)).toEqual(["m1", "m3", "m2"]);
  expect(busyText({ state: "running", station_text: "PC 3" })).toBe("spielt gerade an PC 3");
  expect(busyText({ state: "called" })).toBe("Spieler gerade an einer anderen Station aufgerufen");
});

test("alle aufrufen: nur freie Stationen mit bereitem Spiel; Meldung mit Absagen", () => {
  const stations = [
    { id: "a", status: "free", next: { match_id: "m1", state: "queued", ready: true } },
    { id: "b", status: "free", next: { match_id: "m2", state: "queued", ready: false } },
    { id: "c", status: "busy", running: { match_id: "m3" }, next: { match_id: "m4", state: "queued", ready: true } },
    { id: "d", status: "free", next: { match_id: "m5", state: "called", ready: true } },
  ];
  expect(callAllTargets(stations).map((station) => station.id)).toEqual(["a"]);
  expect(callAllText(2, ["PC 3: Spieler spielen gerade an PC 1"])).toBe("2 Stationen aufgerufen – die Spieler bekommen Bescheid. PC 3: Spieler spielen gerade an PC 1");
  expect(callAllText(1, [])).toBe("1 Station aufgerufen – die Spieler bekommen Bescheid.");
});

test("Selbst-Check-in (#1654): wer per QR angetreten ist und wie viele noch fehlen", () => {
  expect(appearedLine(entry({ state: "called", names: ["Lea", "Max"] }))).toBe("Noch niemand per QR angetreten");
  expect(appearedLine(entry({ state: "called", names: ["Lea", "Max"], appeared_names: ["Lea"] }))).toBe("Angetreten: Lea · es fehlen noch 1");
  expect(appearedLine(entry({ state: "called", names: ["Lea", "Max"], appeared_names: ["Lea", "Max"] }))).toBe("Angetreten: Lea, Max");
});
