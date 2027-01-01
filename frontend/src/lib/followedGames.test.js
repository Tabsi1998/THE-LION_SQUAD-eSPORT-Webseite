import { followableGames } from "./followedGames";

// Neue Turniere (#3298): Auswahl aus dem Spielekatalog - archivierte nur, wenn schon gewählt.
test("sortiert nach Namen und lässt archivierte weg", () => {
  const games = [
    { id: "kart", name: "Mario Kart World" },
    { id: "fc", name: "EA FC 26" },
    { id: "alt", name: "Altes Spiel", status: "archived" },
  ];
  expect(followableGames(games, [])).toEqual([
    { value: "fc", label: "EA FC 26" },
    { value: "kart", label: "Mario Kart World" },
  ]);
});

test("ein schon gewähltes archiviertes Spiel bleibt zum Abwählen", () => {
  const options = followableGames([{ id: "alt", name: "Altes Spiel", status: "archived" }], ["alt"]);
  expect(options).toEqual([{ value: "alt", label: "Altes Spiel – archiviert" }]);
});

test("ohne Katalog keine Auswahl", () => {
  expect(followableGames(undefined, undefined)).toEqual([]);
});
