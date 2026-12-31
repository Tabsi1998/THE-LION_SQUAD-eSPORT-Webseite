import { TOUR_STEPS, formatLap, stepDone, tourStep, tourTargetMatch } from "./practiceTour";

const start = {
  matches: [
    { id: "m1", round: 1, station_id: "s1", status: "done" },
    { id: "m2", round: 1, station_id: "s2", status: "done" },
    { id: "m3", round: 1, station_id: "s1", status: "next" },
    { id: "m4", round: 1, station_id: "s2", status: "next" },
  ],
  laps: [],
  drawn: false,
};

const withStatus = (status) => ({ ...start, matches: start.matches.map((m) => (m.id === "m3" ? { ...m, status } : m)) });

test("die Tour folgt dem Turniertag: Aufrufen, Starten, Ergebnis, Fast Lap, Auslosung", () => {
  expect(TOUR_STEPS.map((step) => step.key)).toEqual(["intro", "call", "start", "result", "fastlap", "draw", "end"]);
  expect(tourStep(-3).key).toBe("intro");
  expect(tourStep(99).key).toBe("end");
  expect(tourStep(2)).toMatchObject({ key: "start", index: 2, total: 7 });
});

test("ein Schritt gilt als geschafft, sobald der Stand der Übung ihn zeigt", () => {
  expect(stepDone(1, start)).toBe(false);
  expect(stepDone(1, withStatus("called"))).toBe(true);
  expect(stepDone(2, withStatus("called"))).toBe(false);
  expect(stepDone(2, withStatus("running"))).toBe(true);
  expect(stepDone(3, withStatus("done"))).toBe(true);
  expect(stepDone(4, { ...start, laps: [{ driver_id: "d1", time_ms: 84587, attempt: 1 }] })).toBe(true);
  expect(stepDone(5, start)).toBe(false);
  expect(stepDone(5, { ...start, drawn: true })).toBe(true);
});

test("hervorgehoben wird der Knopf beim ersten passenden Spiel - Aufrufen nur bei freier Station", () => {
  expect(tourTargetMatch(start, "call")).toBe("m3");
  expect(tourTargetMatch(withStatus("called"), "call")).toBe("m4");
  expect(tourTargetMatch(withStatus("called"), "start")).toBe("m3");
  expect(tourTargetMatch(withStatus("running"), "result")).toBe("m3");
  expect(tourTargetMatch(start, "draw")).toBe("");
});

test("Rundenzeiten stehen wie in der Fast Lap", () => {
  expect(formatLap(84587)).toBe("1:24,587");
  expect(formatLap(9005)).toBe("0:09,005");
  expect(formatLap(undefined)).toBe("0:00,000");
});
