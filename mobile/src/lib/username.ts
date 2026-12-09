// Der Benutzername (#2173, #2126): dieselbe Regel und derselbe Hinweis wie im Server (backend/services/usernames.py) und auf
// der Website (frontend/src/lib/username.js). Sie gilt beim Anlegen; ältere Konten behalten ihren Namen. Der Server entscheidet.
const USERNAME_PATTERN = /^(?=.*[A-Za-z0-9])[A-Za-z0-9_.-]{3,32}$/;

export const USERNAME_RULE_HINT = "3 bis 32 Zeichen: Buchstaben ohne Umlaute, Ziffern und _ . - (keine Leerzeichen), mindestens ein Buchstabe oder eine Ziffer.";

/** Was am Namen nicht passt - leer, wenn er passt. */
export function usernameProblem(value?: string | null) {
  const name = String(value || "").trim();
  if (!name) return "Bitte gib einen Benutzernamen ein.";
  return USERNAME_PATTERN.test(name) ? "" : `Benutzername: ${USERNAME_RULE_HINT}`;
}
