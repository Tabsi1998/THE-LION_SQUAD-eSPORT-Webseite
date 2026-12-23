// Seitenwechsel über die eingebaute Übergangs-Funktion der Browser (View Transitions, #1073).
//
// Wo der Browser sie kann, blendet er den Inhalt der alten Seite in die neue über; Kopf und untere Leiste stehen
// still (index.css). Sonst bleibt das einfache Einblenden des Inhalts (PublicLayout, .tls-route). Nur nach einem
// Klick auf einen Link der Seite - Weiterleitungen, Zurück und Vor laufen wie bisher. Nicht im Admin, nicht auf den
// TV- und Einrichtungsseiten, nicht mit „Bewegung reduzieren“.
//
// Ablauf: Der Klick merkt sich das Ziel. Startet der Router danach genau diese Navigation, läuft sie im Übergang;
// der Browser hält das alte Bild, bis die neue Seite steht (`routeCommitted`), höchstens WAIT_MS lang.
//
// Geteilte Elemente (#1678): trägt der angeklickte Link ein Element mit `data-vt-morph="<schlüssel>"` und die neue
// Seite eines mit demselben Schlüssel, wächst das eine ins andere (Karte → Turnierkopf, Spielerbild → Profilbild).
// Fehlt das Ziel (Seite lädt noch), bleibt es beim Überblenden. Geht der Weg nach oben (/tournaments/x →
// /tournaments) oder trägt der Link `data-vt-back`, läuft der Wechsel rückwärts. Ein neuer Klick mitten im
// Übergang bricht den laufenden sauber ab (`skipTransition`): Namen und Klassen werden aufgeräumt.

export const WAIT_MS = 400;
/** So lange sucht der Übergang nach dem Ziel des geteilten Elements, wenn die neue Seite schon steht. */
export const MORPH_WAIT_MS = 160;
export const MORPH_NAME = "tls-morph";
const QUIET = /^\/(?:admin|display|setup|tv)(?:\/|$)/;

export function quietPath(pathname) {
  return QUIET.test(pathname || "");
}

/** Pfad und Suche eines Router-Ziels (String oder {pathname, search, hash}); null bei Sprungmarke. */
export function routeKey(to, base = "http://local") {
  if (!to) return null;
  if (typeof to === "string") {
    const url = new URL(to, base);
    return url.hash ? null : `${url.pathname}${url.search}`;
  }
  if (to.hash && to.hash !== "#") return null;
  return `${to.pathname || "/"}${to.search || ""}`;
}

/**
 * Das Ziel eines Klicks, wenn er eine Seite dieser Website öffnet und der Router ihn übernimmt; sonst null.
 * Neuer Tab, Download, andere Seite, Sprungmarke und Links mit `data-route-plain` zählen nicht.
 */
export function clickTarget(event, win) {
  if (!event || event.defaultPrevented || event.button !== 0) return null;
  if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return null;
  const anchor = event.target && typeof event.target.closest === "function" ? event.target.closest("a[href]") : null;
  if (!anchor || anchor.hasAttribute("download") || anchor.hasAttribute("data-route-plain")) return null;
  const target = anchor.getAttribute("target");
  if (target && target !== "_self") return null;
  let url;
  try {
    url = new URL(anchor.href, win.location.href);
  } catch {
    return null;
  }
  if (url.origin !== win.location.origin || url.hash) return null;
  const here = `${win.location.pathname}${win.location.search}`;
  const there = `${url.pathname}${url.search}`;
  if (there === here || quietPath(url.pathname) || quietPath(win.location.pathname)) return null;
  return there;
}

/** Läuft der Weg von `from` nach `to` nach oben (Elternseite)? Dann gleitet der Wechsel rückwärts. */
export function isBackward(from, to) {
  const strip = (value) => String(value || "").split("?")[0].replace(/\/+$/, "") || "/";
  const a = strip(from);
  const b = strip(to);
  // Die Startseite zählt nicht: das Logo ist kein Zurück.
  if (a === b || b === "/") return false;
  return a.startsWith(`${b}/`);
}

/**
 * Das geteilte Element im angeklickten Link (oder der Link selbst); null ohne. Genommen wird das Element aus genau
 * diesem Link - steht dasselbe Turnier zweimal auf der Seite, wächst die angeklickte Karte, nicht die erste.
 */
export function morphSource(event) {
  const anchor = event && event.target && typeof event.target.closest === "function" ? event.target.closest("a[href]") : null;
  if (!anchor) return null;
  if (anchor.getAttribute("data-vt-morph")) return anchor;
  const inner = typeof anchor.querySelector === "function" ? anchor.querySelector("[data-vt-morph]") : null;
  return inner && inner.getAttribute("data-vt-morph") ? inner : null;
}

/** Schlüssel des geteilten Elements im angeklickten Link; null ohne. */
export function morphKey(event) {
  const node = morphSource(event);
  return node ? node.getAttribute("data-vt-morph") : null;
}

/** Ausdrücklich als Zurück markierter Link (`data-vt-back`)? */
export function backLink(event) {
  const anchor = event && event.target && typeof event.target.closest === "function" ? event.target.closest("a[href]") : null;
  return Boolean(anchor && anchor.hasAttribute("data-vt-back"));
}

function findMorph(doc, key, except = null) {
  if (!key || !doc || typeof doc.querySelectorAll !== "function") return null;
  for (const node of doc.querySelectorAll("[data-vt-morph]")) {
    if (node !== except && node.getAttribute("data-vt-morph") === key) return node;
  }
  return null;
}

function setName(node, name) {
  if (node && node.style) node.style.viewTransitionName = name;
}

/**
 * Wartet bis zu `timeout` ms (alle 16 ms nachsehen), bis das Ziel des geteilten Elements da ist. Bewusst mit
 * setTimeout: solange der Browser im Übergang auf die neue Seite wartet, ruft er requestAnimationFrame nicht auf.
 */
export function waitForMorph(win, key, timeout = MORPH_WAIT_MS, except = null) {
  const found = findMorph(win.document, key, except);
  if (found || !key || timeout <= 0) return Promise.resolve(found);
  const frame = (fn) => setTimeout(fn, 16);
  const start = Date.now();
  return new Promise((resolve) => {
    const look = () => {
      const node = findMorph(win.document, key, except);
      if (node || Date.now() - start >= timeout) resolve(node);
      else frame(look);
    };
    frame(look);
  });
}

export function transitionsAvailable(win) {
  if (!win || !win.document || typeof win.document.startViewTransition !== "function") return false;
  try {
    return !win.matchMedia || !win.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return true;
  }
}

// Ein Übergang wartet auf genau eine neue Seite; die zuletzt so gezeigte merkt sich PublicLayout (kein zweites
// Einblenden).
let pending = null;
let shownByTransition = null;

/** Läuft gerade ein Übergang, der auf eine neue Seite wartet? Dann blendet PublicLayout nicht noch selbst ein. */
export function transitionPending() {
  return pending !== null;
}

/** Die neue Seite steht (Router-Wechsel festgeschrieben, Scrollen erledigt): den wartenden Übergang loslassen. */
export function routeCommitted(key) {
  if (!pending || pending.key !== key) return false;
  const { resolve, timer } = pending;
  pending = null;
  shownByTransition = key.split("?")[0];
  clearTimeout(timer);
  resolve(true);
  return true;
}

/** Kam diese Seite über einen Übergang? Einmal abfragbar - danach gilt wieder das eigene Einblenden. */
export function takeTransitionShown(pathname) {
  if (shownByTransition === null || shownByTransition !== pathname) return false;
  shownByTransition = null;
  return true;
}

export function waitForRoute(key, timeout = WAIT_MS) {
  return new Promise((resolve) => {
    const entry = { key, resolve, timer: null };
    entry.timer = setTimeout(() => {
      if (pending === entry) pending = null;
      resolve(false);
    }, timeout);
    pending = entry;
  });
}

let running = null;

/** Bricht den laufenden Übergang ab (neuer Klick mitten drin): die Seite springt sauber ans Ende. */
export function skipRunning() {
  const current = running;
  running = null;
  if (current && typeof current.skipTransition === "function") {
    try {
      current.skipTransition();
    } catch {
      // schon vorbei
    }
  }
}

/**
 * Startet `go` (die Navigation) im Übergang; ohne Übergangs-Funktion sofort.
 * `options.morph`: Schlüssel des geteilten Elements, `options.source`: das Element im angeklickten Link (sonst das
 * erste mit dem Schlüssel), `options.back`: rückwärts gleiten.
 */
export function navigateWithTransition(win, key, go, options = {}) {
  skipRunning();
  const doc = win.document;
  const root = doc.documentElement;
  const { morph = null, back = false } = options;
  const given = options.source && options.source.isConnected !== false ? options.source : null;
  const source = given && given.getAttribute("data-vt-morph") === morph ? given : findMorph(doc, morph);
  let target = null;
  root.classList.add("tls-vt");
  root.classList.toggle("tls-vt-back", Boolean(back));
  setName(source, MORPH_NAME);
  const cleanup = () => {
    root.classList.remove("tls-vt", "tls-vt-back");
    setName(source, "");
    setName(target, "");
  };
  let transition;
  try {
    transition = doc.startViewTransition(async () => {
      go();
      const arrived = await waitForRoute(key);
      if (!source) return arrived;
      // Das alte Element hat seinen Namen fürs alte Bild abgegeben; jetzt trägt ihn das Ziel (falls schon da).
      setName(source, "");
      // Bleibt der Link selbst stehen (Liste neben der Seite), zählt er nicht als Ziel.
      target = arrived ? await waitForMorph(win, morph, MORPH_WAIT_MS, source) : null;
      if (target) setName(target, MORPH_NAME);
      return arrived;
    });
  } catch {
    cleanup();
    go();
    return null;
  }
  running = transition;
  const done = () => {
    setName(source, "");
    setName(target, "");
    // Hat schon ein neuer Übergang begonnen, gehören die Klassen ihm.
    if (running !== transition && running !== null) return;
    running = null;
    cleanup();
  };
  Promise.resolve(transition.finished).then(done, done);
  return transition;
}
