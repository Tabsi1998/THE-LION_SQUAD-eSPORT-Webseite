import { CHOOSE_USERNAME_FIRST, USERNAME_RULE_HINT, usernameChoicePath, usernameProblem } from "./username";

// Dieselbe Regel wie im Server (backend/services/usernames.py, #2126).
test.each(["abc", "x".repeat(32), "Max_Mustermann", "a.b-c_1", "  rund  "])("%s ist gültig", (name) => {
  expect(usernameProblem(name)).toBeNull();
});

test.each(["ab", "x".repeat(33), "mit leerzeichen", "a/b", "a#b", "Jörg", "a?b", "---", "...", "_._"])("%s ist nicht gültig", (name) => {
  expect(usernameProblem(name)).toBe(`Benutzername: ${USERNAME_RULE_HINT}`);
});

test("leer sagt, dass der Name fehlt", () => {
  expect(usernameProblem("   ")).toBe("Bitte gib einen Benutzernamen ein.");
});

// Automatisch benannte Altkonten (#2700): nur genau diese Antwort führt zur Wahl, mit dem Rückweg.
test("409 „erst den Benutzernamen wählen“ führt zur Wahl und zurück", () => {
  const error = (status, detail) => ({ response: { status, data: { detail } } });
  expect(usernameChoicePath(error(409, CHOOSE_USERNAME_FIRST), "/tournaments/cup?access=x")).toBe("/benutzername?next=%2Ftournaments%2Fcup%3Faccess%3Dx");
  expect(usernameChoicePath(error(409, "Du bist für dieses Event bereits angemeldet"), "/events/lan")).toBe("");
  expect(usernameChoicePath(error(400, CHOOSE_USERNAME_FIRST), "/events/lan")).toBe("");
  expect(usernameChoicePath(new Error("offline"), "/events/lan")).toBe("");
});
