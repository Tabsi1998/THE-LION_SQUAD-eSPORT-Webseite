import { splitTournamentTitle, titleParts } from "@/lib/tournamentTitle";

// Zusammengesetzte Turniertitel (#1314): Event-Teil, Tag, Spiel und der eigentliche Name.

test("mit Event, Spiel und Tag: jeder Teil an seinem Platz", () => {
  const parts = splitTournamentTitle({
    title: "Herbst-LAN • Mario Kart 8 Deluxe • Kleines Turnier | Samstag",
    event: { name: "Herbst-LAN" },
    game: { name: "Mario Kart 8 Deluxe" },
  });
  expect(parts).toEqual({ event: "Herbst-LAN", day: "Samstag", game: "Mario Kart 8 Deluxe", name: "Kleines Turnier" });
});

test("nur ein Name: bleibt ganz, ohne Event, Tag und Spiel", () => {
  expect(splitTournamentTitle({ title: "Kleines Turnier" })).toEqual({ event: "", day: "", game: "", name: "Kleines Turnier" });
  expect(splitTournamentTitle("Winter-Cup 2026")).toEqual({ event: "", day: "", game: "", name: "Winter-Cup 2026" });
});

test("ohne Event und ohne Tag: nur das Spiel fällt weg", () => {
  expect(splitTournamentTitle({ title: "FIFA 26 – Pokal der Löwen", game_name: "FIFA 26" }))
    .toEqual({ event: "", day: "", game: "FIFA 26", name: "Pokal der Löwen" });
});

test("alle Trennzeichen: • | – ·", () => {
  for (const sep of ["•", "|", "–", "·"]) {
    expect(splitTournamentTitle({ title: `Vereinsabend ${sep} Tetris Duell`, event: "Vereinsabend" }).name).toBe("Tetris Duell");
  }
});

test("Tag als Kurzform, „Tag 2“ oder Datum", () => {
  expect(splitTournamentTitle({ title: "Smash Cup | Sa" }).day).toBe("Sa");
  expect(splitTournamentTitle({ title: "Smash Cup · Tag 2" }).day).toBe("Tag 2");
  expect(splitTournamentTitle({ title: "Smash Cup – 23.05." }).day).toBe("23.05.");
});

test("Bindestriche im Wort trennen nicht, ein Wort, das nur wie ein Tag beginnt, bleibt Name", () => {
  expect(splitTournamentTitle({ title: "Herbst-LAN Kleines-Turnier" }).name).toBe("Herbst-LAN Kleines-Turnier");
  expect(splitTournamentTitle({ title: "Sommer-Cup • Sonntagsrunde" }))
    .toEqual({ event: "", day: "", game: "", name: "Sommer-Cup · Sonntagsrunde" });
});

test("Kurzform des Events am Anfang: „Herbst-LAN 2026“ zum Event „Herbst-LAN 2026 im Kulturhaus“", () => {
  const event = { name: "Herbst-LAN 2026 im Kulturhaus Großweikersdorf" };
  expect(splitTournamentTitle({ title: "Herbst-LAN 2026 • Kleines Turnier", event }))
    .toEqual({ event: "Herbst-LAN 2026", day: "", game: "", name: "Kleines Turnier" });
  // nur am Anfang, nur ganze Wörter und nie der ganze Titel
  expect(splitTournamentTitle({ title: "Kleines Turnier • Herbst-LAN 2026", event }).event).toBe("");
  expect(splitTournamentTitle({ title: "Herbst • Kleines Turnier", event: { name: "Herbst-LAN 2026" } }).event).toBe("");
  expect(splitTournamentTitle({ title: "Herbst-LAN 2026", event }).name).toBe("Herbst-LAN 2026");
});

test("besteht der Titel nur aus Event und Spiel, ist das Spiel der Name", () => {
  expect(splitTournamentTitle({ title: "Herbst-LAN • Tetris", event: "Herbst-LAN", game: "Tetris" }))
    .toEqual({ event: "Herbst-LAN", day: "", game: "Tetris", name: "Tetris" });
});

test("leer oder ohne Wert: leerer Name statt Fehler", () => {
  expect(splitTournamentTitle(null).name).toBe("");
  expect(splitTournamentTitle({ title: "  " }).name).toBe("");
});

// Karte und Turnierkopf (#1328, #1329): oben klein Event und Tag, darunter der Name.
test("titleParts: Event und Tag oben, das gezeigte Spiel fällt weg", () => {
  const t = {
    title: "Herbst-LAN 2026 • Mario Kart 8 Deluxe • Kleines Turnier | Samstag",
    event: { name: "Herbst-LAN 2026 im Kulturhaus Großweikersdorf" },
    game: { name: "Mario Kart 8 Deluxe", short_name: "MK8" },
  };
  expect(titleParts(t)).toEqual({ kicker: "Herbst-LAN 2026 · Samstag", name: "Kleines Turnier" });
});

test("titleParts: zeigt die Stelle das Spiel nicht, bleibt es im Namen", () => {
  const t = { title: "EA Sports FC 26 • Vereinsabend-Turnier • 2 gegen 2", game_name: "EA Sports FC 26" };
  // Fällt nichts weg, bleibt der Titel samt seinen Trennzeichen, wie er eingetippt ist.
  expect(titleParts(t, { gameShown: false })).toEqual({ kicker: "", name: "EA Sports FC 26 • Vereinsabend-Turnier • 2 gegen 2" });
  expect(titleParts(t)).toEqual({ kicker: "", name: "Vereinsabend-Turnier · 2 gegen 2" });
});

// Review K1: Besteht der Titel nur aus Event (und Tag), ist das Event der Name - oben steht es nicht noch einmal.
test("titleParts: Titel nur aus Event und Tag - das Event steht nicht doppelt", () => {
  const event = { name: "Herbst-LAN 2026 im Kulturhaus" };
  expect(titleParts({ title: "Herbst-LAN 2026 | Samstag", event })).toEqual({ kicker: "Samstag", name: "Herbst-LAN 2026" });
  expect(titleParts({ title: "Herbst-LAN 2026", event: { name: "Herbst-LAN 2026" } })).toEqual({ kicker: "", name: "Herbst-LAN 2026" });
  expect(titleParts({ title: "Herbst-LAN • Tetris | Sa", event: "Herbst-LAN", game: { name: "Tetris" } }))
    .toEqual({ kicker: "Herbst-LAN · Sa", name: "Tetris" });
});

test("titleParts: ohne Event und Tag kein Kopf, der Titel bleibt ganz", () => {
  expect(titleParts({ title: "Crossplay Cup", game: { name: "Rocket League" } })).toEqual({ kicker: "", name: "Crossplay Cup" });
  expect(titleParts("Smash Cup | Sa")).toEqual({ kicker: "Sa", name: "Smash Cup" });
  expect(titleParts(null)).toEqual({ kicker: "", name: "" });
});
