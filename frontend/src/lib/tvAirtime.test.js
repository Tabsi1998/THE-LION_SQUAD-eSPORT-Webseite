import { createAirtimeMeter, shownSponsors } from "./tvAirtime";

describe("Bildzeit am TV (#1955)", () => {
  test("shownSponsors: nur Sponsoren mit Kennung, jeder je Art einmal", () => {
    expect(shownSponsors([
      { sponsor: { id: "a" }, kind: "moment" },
      { sponsor: { id: "a" }, kind: "moment" },
      { sponsor: { id: "a" }, kind: "presented" },
      { sponsor: null, kind: "moment" },
      { sponsor: { id: "b" } },
    ])).toEqual([{ sponsorId: "a", kind: "moment" }, { sponsorId: "a", kind: "presented" }]);
  });

  test("zählt die Zeit im Bild je Sponsor und Art, Reste bleiben für die nächste Meldung", () => {
    const meter = createAirtimeMeter(0);
    meter.show([{ sponsorId: "a", kind: "moment" }], 0);
    meter.show([], 12500);
    meter.show([{ sponsorId: "b", kind: "presented" }], 20000);
    expect(meter.drain(30000)).toEqual([
      { sponsor_id: "a", kind: "moment", seconds: 12 },
      { sponsor_id: "b", kind: "presented", seconds: 10 },
    ]);
    meter.show([], 30000);
    meter.show([{ sponsorId: "a", kind: "moment" }], 40000);
    expect(meter.drain(40600)).toEqual([{ sponsor_id: "a", kind: "moment", seconds: 1 }]);
    expect(meter.drain(40600)).toEqual([]);
  });

  test("ein verdeckter Tab zählt nicht", () => {
    const meter = createAirtimeMeter(0);
    meter.show([{ sponsorId: "a", kind: "moment" }], 0, false);
    expect(meter.drain(30000)).toEqual([]);
    meter.show([{ sponsorId: "a", kind: "moment" }], 30000, true);
    expect(meter.drain(45000)).toEqual([{ sponsor_id: "a", kind: "moment", seconds: 15 }]);
  });

  test("ohne Sponsor im Bild gibt es nichts zu melden", () => {
    const meter = createAirtimeMeter(0);
    expect(meter.drain(30000)).toEqual([]);
  });
});
