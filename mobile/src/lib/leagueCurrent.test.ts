import { badgeLabel, currentPlace, nextMatchText } from "./leagueCurrent";

// Aktuelle Ligen (#2590, Web: frontend/src/lib/leagueBadge.js): dieselben Texte wie im Web.

test("Liga N mit Beiname", () => {
  expect(badgeLabel({ level: 1, nickname: " Elite " })).toBe("Liga 1 · Elite");
  expect(badgeLabel({ level: 2 })).toBe("Liga 2");
  expect(badgeLabel({ level: 1, name: "Premier Division", nickname: "Elite" })).toBe("Premier Division · Elite");
  expect(badgeLabel({ level: 0 })).toBe("");
  expect(badgeLabel(null)).toBe("");
});

test("Platz von N, sonst Stand oder „Noch ohne Ergebnis“", () => {
  expect(currentPlace({ rank: 3, of: 8 })).toBe("Platz 3 von 8");
  expect(currentPlace({ rank: 3 })).toBe("Platz 3");
  expect(currentPlace({ status_note: "Warteliste" })).toBe("Warteliste");
  expect(currentPlace({ of: 8 })).toBe("Noch ohne Ergebnis · 8 Teams");
  expect(currentPlace({})).toBe("Noch ohne Ergebnis");
});

test("nächstes Spiel: Gegner und Wiener Zeit, ohne Termin der Spieltag", () => {
  // 19:00 UTC im November ist 20:00 in Wien - in der einen Schreibweise (#1307), die Uhr steht im selben Jahr.
  jest.useFakeTimers({ now: new Date("2026-11-20T10:00:00Z") });
  try {
    expect(nextMatchText({ opponent: "Probe B", scheduled_at: "2026-11-25T19:00:00Z" })).toBe("gegen Probe B · Mi 25. November · 20:00");
    expect(nextMatchText({ opponent: "Probe B", scheduled_at: "2026-11-21T19:00:00Z" })).toBe("gegen Probe B · morgen 20:00");
  } finally {
    jest.useRealTimers();
  }
  expect(nextMatchText({ opponent: "Probe B", matchday: 4 })).toBe("gegen Probe B · Spieltag 4");
  expect(nextMatchText({ matchday: 4 })).toBe("Spieltag 4");
  expect(nextMatchText(null)).toBe("");
});
