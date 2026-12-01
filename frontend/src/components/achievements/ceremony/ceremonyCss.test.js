import { readFileSync } from "node:fs";
import path from "node:path";

// Gestaltung der Bühne (Review #2740), die jsdom nicht rechnen kann - deshalb am Stylesheet selbst geprüft: der Fall
// beschleunigt bis zum Boden, die Punkte haben ihren eigenen Takt, am Handy klebt die Aktionsleiste unten, zwischen
// Handy und PC werden die Banner schmaler, und die festen Dauern stehen nur dort, wo kein Token passt.

const css = readFileSync(path.join(process.cwd(), "src/components/achievements/ceremony/ceremony.css"), "utf8");

function block(selectorOrAt) {
  const start = css.indexOf(selectorOrAt);
  expect(start).toBeGreaterThan(-1);
  let depth = 0;
  for (let i = css.indexOf("{", start); i < css.length; i += 1) {
    if (css[i] === "{") depth += 1;
    if (css[i] === "}") { depth -= 1; if (depth === 0) return css.slice(start, i + 1); }
  }
  return "";
}

function bezier(name) {
  const match = css.match(new RegExp(`${name}:\\s*cubic-bezier\\(([^)]+)\\)`));
  return match[1].split(",").map(Number);
}

test("der Fall beschleunigt bis zum Aufsetzen und läuft erst danach aus - auch der Aufschlag bei Legendär", () => {
  const [x1, y1, x2, y2] = bezier("--cer-fall-ease");
  // Beschleunigend: am Anfang flach, am Ende steil (zweiter Kontrollpunkt unter der Diagonale).
  expect(y1).toBe(0);
  expect(x1).toBeGreaterThan(0.4);
  expect(y2).toBeLessThan(x2);
  const drop = block("@keyframes tls-cer-drop");
  expect(drop).toMatch(/0% \{[^}]*animation-timing-function: var\(--cer-fall-ease\)/);
  expect(drop).toMatch(/60% \{[^}]*animation-timing-function: var\(--cer-ease\)/);
  const slam = block("@keyframes tls-cer-slam");
  expect(slam).toMatch(/45% \{[^}]*animation-timing-function: var\(--cer-fall-ease\)/);
  expect(slam).toMatch(/78% \{[^}]*animation-timing-function: var\(--cer-ease\)/);
});

test("die Punkte kommen im eigenen Takt (+420 ms), die Zeile „Wofür“ kurz davor", () => {
  expect(css).toMatch(/--cer-points-at: var\(--tls-motion-slow\);/);
  expect(css).toMatch(/--cer-why-at: calc\(var\(--tls-motion-fast\) \* 2\);/);
  expect(css).toMatch(/\.tls-ceremony__text > \.tls-ceremony__points \{ animation-delay: calc\(var\(--t0, 0ms\) \+ var\(--cer-points-at\)\); \}/);
  expect(css).toMatch(/\.tls-ceremony__text > \.tls-ceremony__why \{ animation-delay: calc\(var\(--t0, 0ms\) \+ var\(--cer-why-at\)\); \}/);
});

test("am Handy klebt die Aktionsleiste unten, mit dunklem Verlauf dahinter", () => {
  const mobile = block("@media (max-width: 640px)");
  const actions = mobile.slice(mobile.indexOf(".tls-ceremony__actions"));
  expect(actions).toMatch(/position: sticky;/);
  expect(actions).toMatch(/bottom: 0;/);
  expect(actions).toMatch(/background: linear-gradient\(to top/);
});

test("zwischen 641 und 1024 px sind die Banner schmaler und kürzer", () => {
  const tablet = block("@media (min-width: 641px) and (max-width: 1024px)");
  expect(tablet).toMatch(/--cloth-h: 40vh/);
  expect(tablet).toMatch(/width: 72px/);
});

test("UI-Übergänge nehmen die Bewegungs-Tokens", () => {
  for (const name of ["--cer-in", "--cer-up", "--cer-step", "--cer-pop", "--cer-shake", "--cer-rod", "--cer-roll-out", "--cer-crest"]) {
    expect(css).toMatch(new RegExp(`${name}: [^;]*var\\(--tls-motion-`));
  }
});
