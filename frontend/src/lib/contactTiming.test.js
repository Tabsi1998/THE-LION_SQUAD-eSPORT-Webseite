import { describe, expect, it } from "vitest";
import { handlingTime } from "./contactTiming";

const NOW = new Date("2026-10-28T10:00:00Z");
const BASE = { created_at: "2026-10-27T10:00:00Z", status: "new" };

describe("handlingTime", () => {
  it("zeigt, wie lange eine offene Anfrage schon wartet", () => {
    expect(handlingTime(BASE, { now: NOW })).toBe("Wartet seit 1 Tag");
    expect(handlingTime({ ...BASE, status: "in_progress", replies: [{ team: false, at: "2026-10-27T11:00:00Z" }] }, { now: NOW })).toBe("Wartet seit 1 Tag");
  });

  it("misst bis zur ersten Antwort des Teams, nicht bis zur letzten", () => {
    const replies = [{ team: true, at: "2026-10-27T15:30:00Z" }, { team: false, at: "2026-10-27T11:00:00Z" }, { at: "2026-10-27T12:15:00Z" }];
    expect(handlingTime({ ...BASE, status: "answered", answered_at: "2026-10-27T15:30:00Z", replies }, { now: NOW })).toBe("Erste Antwort nach 2 Std. 15 Min.");
  });

  it("nimmt ohne Verlauf den Haken „beantwortet“", () => {
    expect(handlingTime({ ...BASE, status: "answered", answered_at: "2026-10-27T10:45:00Z" }, { now: NOW })).toBe("Erste Antwort nach 45 Min.");
  });

  it("sagt nichts zu Geschlossenem ohne Antwort, Spam oder fehlendem Datum", () => {
    expect(handlingTime({ ...BASE, status: "closed" }, { now: NOW })).toBe("");
    expect(handlingTime({ ...BASE, status: "spam" }, { now: NOW })).toBe("");
    expect(handlingTime({ status: "new" }, { now: NOW })).toBe("");
  });
});
