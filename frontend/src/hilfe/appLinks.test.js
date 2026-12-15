import FRAGEN from "./fragen.json";
import { THEMEN } from "./index";
import { legacyTarget } from "@/lib/meinBereichAlt";

// Die Fragen und Anleitungen gehen als Kopie in die App (mobile/scripts/sync-faq.js). Seit der LionsAPP 1.7.15 kennt die
// App /mein-bereich (#2578), darum nennen die Links die neuen Adressen statt der alten (#2580). Die alten leiten im Web
// zwar weiter, die App würde damit aber einen Umweg gehen.

function linksIn(value, found = []) {
  if (Array.isArray(value)) value.forEach((item) => linksIn(item, found));
  else if (value && typeof value === "object") {
    if (typeof value.link?.to === "string") found.push(value.link.to);
    Object.values(value).forEach((item) => linksIn(item, found));
  }
  return found;
}

// /mein-bereich heißt im Web seit #2753 /einstellungen und leitet weiter. Die App kennt /einstellungen noch nicht -
// bis sie es tut, bleiben die Links der Kopie auf /mein-bereich und zählen hier nicht als alt.
function alteAdressen(links) {
  return links.filter((to) => {
    const url = new URL(to, "https://lionsquad.test");
    if (/^\/mein-bereich(\/|$)/.test(url.pathname)) return false;
    return legacyTarget({ pathname: url.pathname, search: url.search, hash: url.hash }) !== null;
  });
}

test("FAQ-Fragen verlinken Mein Bereich über /mein-bereich, nicht über die alten Adressen", () => {
  const links = linksIn(FRAGEN);
  expect(links.length).toBeGreaterThan(0);
  expect(alteAdressen(links)).toEqual([]);
  expect(links).toEqual(expect.arrayContaining(["/mein-bereich/rechnungen", "/mein-bereich/datenschutz"]));
});

test("die Anleitungen ebenso", () => {
  const links = linksIn(THEMEN);
  expect(links.length).toBeGreaterThan(0);
  expect(alteAdressen(links)).toEqual([]);
  expect(links).toContain("/mein-bereich/benachrichtigungen");
});

test("der Wächter erkennt eine alte Adresse", () => {
  expect(alteAdressen(["/account/invoices", "/profile?tab=privacy", "/members/helfen", "/faq", "/mein-bereich/konto"])).toEqual([
    "/account/invoices", "/profile?tab=privacy", "/members/helfen",
  ]);
});
