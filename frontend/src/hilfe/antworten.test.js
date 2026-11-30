import { sucheAntworten } from "./antworten";
import { FRAGEN } from "./index";

// Antworten in der Suche (#1237): die öffentlichen Fragen der FAQ, mit Link auf die Frage.

test("findet eine öffentliche Frage mit Link auf ihren Anker", () => {
  const [erste] = sucheAntworten("Activision");
  expect(erste).toMatchObject({ kind: "faq", id: "activision-id", url: "/faq#frage-activision-id", title: "Wo trage ich meine Activision-ID ein?" });
  expect(erste.subtitle).toMatch(/Gaming & Spiel-IDs/);
});

test("höchstens drei, nur öffentliche, nichts unter zwei Zeichen", () => {
  expect(sucheAntworten("wie").length).toBeLessThanOrEqual(3);
  expect(sucheAntworten("w")).toEqual([]);
  const liste = [
    { id: "offen", frage: "Wo sind die Statuten?", antwort: "Hier.", sichtbar_fuer: "alle" },
    { id: "geheim", frage: "Wo sind die Statuten intern?", antwort: "Dort.", sichtbar_fuer: "mitglied" },
  ];
  expect(sucheAntworten("statuten", { liste }).map((treffer) => treffer.id)).toEqual(["offen"]);
});

test("jede öffentliche Frage ist über ihre eigenen Wörter auffindbar", () => {
  for (const frage of FRAGEN) {
    const ids = sucheAntworten(frage.frage, { limit: 50 }).map((treffer) => treffer.id);
    expect(ids, frage.id).toContain(frage.id);
  }
});
