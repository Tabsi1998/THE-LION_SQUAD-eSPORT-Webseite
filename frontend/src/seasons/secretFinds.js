import { useEffect } from "react";
import { useLocation } from "react-router-dom";
import { recordSignal } from "./signals";

// Geheime Erfolge (#615), die die Website selbst erkennen muss: Konami, Verlaufen (404-Löwe), Löwenbändiger (Logo) und
// Entdecker (alle Bereiche). Der Katalog kannte sie, gemeldet hat sie aber nie jemand - sie waren nicht zu schaffen.
// Gemeldet wird wie bei den Saison-Signalen (signals.js): der Browser legt das Signal in den Ausgang, SignalSync schickt
// es, sobald jemand angemeldet ist. Deckel und Zählung entscheidet der Server.

// Neutral benannt (#3012): Signal und Motiv verraten den Erfolg im Bundle nicht. Der Server nimmt den alten Namen noch an.
export const KONAMI_SIGNAL = "key_sequence";
export const LOST_SIGNAL = "lost_404";
export const LOGO_SIGNAL = "logo_clicks";
export const EXPLORER_SIGNAL = "explorer_done";

/** Hoch, hoch, runter, runter, links, rechts, links, rechts, B, A - als `event.key` in Kleinbuchstaben. */
export const KONAMI = ["arrowup", "arrowup", "arrowdown", "arrowdown", "arrowleft", "arrowright", "arrowleft", "arrowright", "b", "a"];

/**
 * Der nächste Stand in der Tastenfolge: wie weit sie schon stimmt. Ein falscher Tastendruck fängt von vorn an - außer er
 * ist selbst wieder der Anfang („hoch“; nach „hoch, hoch“ bleibt ein drittes „hoch“ bei zwei).
 */
export function konamiStep(position, key) {
  const pressed = String(key || "").toLowerCase();
  if (pressed === KONAMI[position]) return position + 1;
  if (pressed === KONAMI[0]) return position === 2 ? 2 : 1;
  return 0;
}

/**
 * Die öffentlichen Bereiche der Website für „Entdecker“ - die Einträge der Hauptnavigation (MainNav), ohne Chats. Die Liga
 * zählt mit: Die Seite /liga gibt es immer, auch wenn das Menü sie ohne sichtbare Season ausblendet. /community ist seit
 * #1270 keine Seite mehr (sie öffnet den ersten Reiter) und zählt deshalb nicht.
 */
export const EXPLORER_AREAS = [
  "/", "/news", "/events", "/calendar", "/about", "/board", "/partners", "/sponsors", "/members", "/membership/join",
  "/galerie", "/references", "/esports", "/tournaments", "/liga", "/fastlap", "/servers", "/players", "/teams",
  "/seasons", "/achievements", "/contact", "/faq",
];
export const EXPLORER_KEY = "tls-explorer-areas";

/** Der Bereich einer Adresse - die Startseite nur genau, alles andere samt Unterseiten (`/news/…` ist „/news“). */
export function explorerArea(pathname) {
  const path = String(pathname || "").replace(/\/+$/, "") || "/";
  if (path === "/") return "/";
  return EXPLORER_AREAS.find((area) => area !== "/" && (path === area || path.startsWith(`${area}/`))) || null;
}

function readAreas(storage) {
  try {
    const parsed = JSON.parse(storage.getItem(EXPLORER_KEY) || "[]");
    return Array.isArray(parsed) ? parsed.filter((area) => EXPLORER_AREAS.includes(area)) : [];
  } catch {
    return [];
  }
}

/**
 * Einen Besuch merken. Sind alle Bereiche besucht, meldet jeder weitere Besuch „Entdecker“ - höchstens einmal am Tag
 * (`recordSignal`), damit ein Fund ohne Anmeldung nach dem Login noch nachkommt. Liefert true, wenn gemeldet wurde.
 */
export function noteExplorerVisit(pathname, { storage = globalThis.localStorage, now = new Date() } = {}) {
  const area = explorerArea(pathname);
  if (!area || !storage) return false;
  const seen = readAreas(storage);
  if (!seen.includes(area)) {
    seen.push(area);
    try {
      storage.setItem(EXPLORER_KEY, JSON.stringify(seen));
    } catch {
      return false;
    }
  }
  if (EXPLORER_AREAS.some((wanted) => !seen.includes(wanted))) return false;
  return recordSignal(EXPLORER_SIGNAL, { now });
}

/** Das Logo oben links angeklickt (Löwenbändiger: zwanzigmal). */
export function countLogoClick() {
  recordSignal(LOGO_SIGNAL, { onceIf: false });
}

/** Auf der 404-Seite den Löwen angeklickt (Verlaufen). */
export function noteLostLion() {
  recordSignal(LOST_SIGNAL);
}

function typing(target) {
  const tag = String(target?.tagName || "").toLowerCase();
  return tag === "input" || tag === "textarea" || tag === "select" || Boolean(target?.isContentEditable);
}

/** Still über jeder Seite: hört auf die Konami-Folge und merkt sich besuchte Bereiche. Zeigt nichts. */
export function SecretFinds() {
  const { pathname } = useLocation();

  useEffect(() => {
    noteExplorerVisit(pathname);
  }, [pathname]);

  useEffect(() => {
    let position = 0;
    const onKey = (event) => {
      if (event.repeat || typing(event.target)) return;
      position = konamiStep(position, event.key);
      if (position === KONAMI.length) {
        position = 0;
        recordSignal(KONAMI_SIGNAL);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return null;
}
