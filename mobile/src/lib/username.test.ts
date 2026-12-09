import { USERNAME_RULE_HINT, usernameProblem } from "./username";

// Dieselben Fälle wie die Regel im Server (services/usernames.py) und im Web (lib/username.js).
test.each(["neon", "lion_42", "a.b-c", "abc", "x".repeat(32), "_a_", "1-2"])("„%s“ passt", (name) => {
  expect(usernameProblem(name)).toBe("");
});

test.each(["ab", "x".repeat(33), "mit leer", "Löwe", "a/b", "a?b", "a#b", "___", "...", "-_-", "emoji🦁"])("„%s“ passt nicht", (name) => {
  expect(usernameProblem(name)).toBe(`Benutzername: ${USERNAME_RULE_HINT}`);
});

test("leer und Leerzeichen am Rand", () => {
  expect(usernameProblem("")).toBe("Bitte gib einen Benutzernamen ein.");
  expect(usernameProblem("   ")).toBe("Bitte gib einen Benutzernamen ein.");
  expect(usernameProblem(null)).toBe("Bitte gib einen Benutzernamen ein.");
  expect(usernameProblem("  neon  ")).toBe("");
});
