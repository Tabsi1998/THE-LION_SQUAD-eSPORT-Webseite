import { SEARCH_LIMIT_FALLBACK, searchLimitHint } from "./searchLimit";

// Suchgrenze (#2700): nur ein 429 ist ein Hinweis; der Satz kommt vom Server, ohne ihn ein kurzer Ersatz.
test("429 nennt den Satz des Servers, alles andere nichts", () => {
  expect(searchLimitHint({ response: { status: 429, data: { detail: "Zu viele Anfragen. Bitte warte noch 5 Sekunden." } } }))
    .toBe("Zu viele Anfragen. Bitte warte noch 5 Sekunden.");
  expect(searchLimitHint({ response: { status: 429, data: {} } })).toBe(SEARCH_LIMIT_FALLBACK);
  expect(searchLimitHint({ response: { status: 500, data: { detail: "kaputt" } } })).toBe("");
  expect(searchLimitHint(new Error("offline"))).toBe("");
});
