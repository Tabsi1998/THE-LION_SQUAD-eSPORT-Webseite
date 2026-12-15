// Neue Website-Version ohne Klick (#3024): Meldet der Service Worker (oder `version.json`, oder ein fehlender Baustein)
// eine neue Version, lädt die Seite sich selbst neu - aber nur in einem sicheren Moment:
// - beim nächsten Seitenwechsel (die alte Seite ist dann ohnehin weg),
// - wenn der Tab eine Weile im Hintergrund liegt,
// - oder wenn eine Weile niemand etwas getan hat (auch Anzeigen im Saal holen sich so die neue Version).
// Nie, solange etwas läuft oder offen ist: eine Schreib-Anfrage oder ein Upload (holdUpdate), Eingaben seit dem letzten
// Seitenwechsel, ein Feld mit Fokus, ohne Netz - und nie auf den Seiten in HELD_PATHS (Turnier-Cockpit, Einlass,
// Stationen, Kasse, Strichliste am Terminal). Dort wartet das Update bis danach.
// Klappt das Neuladen nicht (gleich danach meldet sich wieder eine neue Version), lädt sie nicht noch einmal, sondern
// zeigt einmal einen dezenten Hinweis (onStuck) - keine Schleife.

export const IDLE_MS = 10 * 60_000;
export const HIDDEN_MS = 10_000;
export const LOOP_WINDOW_MS = 60_000;
export const CHECK_EVERY_MS = 30_000;
export const UPDATE_STORAGE_KEY = "tls-auto-update-at";

// Seiten, auf denen die Website nie von selbst neu lädt - erst, wenn die Person sie verlässt.
export const HELD_PATHS = [
  /^\/admin\/tournaments\/[^/]+(?:\/|$)/, // Turnier-Cockpit (auch der Aushang)
  /^\/admin\/einlass(?:\/|$)/, // Einlass und Check-in am Event
  /^\/admin\/stations(?:\/|$)/, // Stationen am Turniertag
  /^\/shop\/kasse(?:\/|$)/, // Bezahlen
  /^\/display\/event\/[^/]+\/strichliste(?:\/|$)/, // Strichliste am Terminal
];

export function heldPath(pathname) {
  return HELD_PATHS.some((pattern) => pattern.test(pathname || ""));
}

/**
 * Die Entscheidung allein, ohne Browser: `{ reload: true }` oder `{ reload: false, reason }`.
 * Erst die Gründe zu warten (offline, läuft etwas, geschützte Seite, Eingaben), dann die sicheren Momente.
 * Beim Seitenwechsel zählen Eingaben und Fokus nicht: sie gehörten zur alten Seite (ein Feld mit autoFocus auf der
 * neuen Seite ist noch leer).
 */
export function reloadDecision({
  pending = false,
  online = true,
  holds = 0,
  pathname = "/",
  navigated = false,
  dirty = false,
  editing = false,
  hidden = false,
  hiddenMs = 0,
  idleMs = 0,
}) {
  if (!pending) return { reload: false, reason: "no-update" };
  if (!online) return { reload: false, reason: "offline" };
  if (holds > 0) return { reload: false, reason: "busy" };
  if (heldPath(pathname)) return { reload: false, reason: "held-page" };
  if (navigated) return { reload: true };
  if (dirty) return { reload: false, reason: "unsaved" };
  if (editing) return { reload: false, reason: "editing" };
  if (hidden && hiddenMs >= HIDDEN_MS) return { reload: true };
  if (!hidden && idleMs >= IDLE_MS) return { reload: true };
  return { reload: false, reason: "active" };
}

const EDITABLE_INPUT = /^(?:text|search|email|url|tel|password|number|date|datetime-local|month|week|time|color|range|file|checkbox|radio)$/i;

/** Ein Feld, in dem die Person etwas eingibt oder auswählt. */
export function isEditable(element) {
  if (!element || typeof element !== "object") return false;
  if (element.isContentEditable) return true;
  const tag = String(element.tagName || "").toUpperCase();
  if (tag === "TEXTAREA" || tag === "SELECT") return true;
  if (tag === "INPUT") return EDITABLE_INPUT.test(element.type || "text");
  return false;
}

function sessionStore() {
  try {
    return window.sessionStorage;
  } catch {
    return null;
  }
}

const ACTIVITY_EVENTS = ["pointerdown", "pointermove", "keydown", "wheel", "touchstart", "scroll"];

/** Die Steuerung im Browser. `env` ersetzt in Tests Fenster, Uhr und Speicher. */
export function createAutoUpdate({
  win = typeof window !== "undefined" ? window : null,
  doc = typeof document !== "undefined" ? document : null,
  now = Date.now,
  storage = sessionStore(),
  defaultReload = () => win?.location.reload(),
} = {}) {
  let pending = null; // die Funktion, die die neue Version lädt
  let holds = 0;
  let dirty = false;
  let lastActivity = now();
  let hiddenSince = doc?.hidden ? now() : null;
  let reloading = false;
  let stuckShown = false;
  let started = false;
  let hiddenTimer = null;
  let onStuck = () => {};

  const readMarker = () => {
    try {
      return Number(storage?.getItem(UPDATE_STORAGE_KEY)) || 0;
    } catch {
      return 0;
    }
  };

  const recentlyReloaded = () => {
    const last = readMarker();
    const age = now() - last;
    return Boolean(last) && age >= 0 && age < LOOP_WINDOW_MS;
  };

  function stuck() {
    if (stuckShown) return;
    stuckShown = true;
    onStuck();
  }

  function state(navigated) {
    const current = now();
    return {
      pending: Boolean(pending),
      online: win?.navigator?.onLine !== false,
      holds,
      pathname: win?.location?.pathname || "/",
      navigated,
      dirty,
      editing: isEditable(doc?.activeElement),
      hidden: Boolean(doc?.hidden),
      hiddenMs: hiddenSince == null ? 0 : current - hiddenSince,
      idleMs: current - lastActivity,
    };
  }

  /** Prüft, ob jetzt ein sicherer Moment ist, und lädt dann neu. true: lädt neu. */
  function check({ navigated = false } = {}) {
    if (reloading || !pending) return reloading;
    if (!reloadDecision(state(navigated)).reload) return false;
    reloading = true;
    try {
      storage?.setItem(UPDATE_STORAGE_KEY, String(now()));
    } catch {
      // ohne Speicher kein Schleifenschutz über das Neuladen hinweg - der Schutz in chunkReload bleibt
    }
    pending();
    return true;
  }

  /** Eine neue Version ist da. `apply` lädt sie (Standard: die Seite neu laden). */
  function updateAvailable(apply = defaultReload) {
    if (reloading) return;
    if (recentlyReloaded()) {
      // Eben erst neu geladen und schon wieder „neu“: Neuladen hilft hier nicht (Cache, Proxy) - nicht im Kreis laden.
      stuck();
      return;
    }
    pending = apply;
    check();
  }

  /** Etwas läuft (Schreib-Anfrage, Upload, Zahlung): bis zum Aufruf der Rückgabe wird nicht neu geladen. */
  function holdUpdate() {
    holds += 1;
    let released = false;
    return () => {
      if (released) return;
      released = true;
      holds -= 1;
      if (holds === 0) check();
    };
  }

  /** Der Router hat die Seite gewechselt: Eingaben der alten Seite zählen nicht mehr - und jetzt ist ein guter Moment. */
  function noteNavigation() {
    dirty = false;
    check({ navigated: true });
  }

  function onInput(event) {
    if (isEditable(event.target)) dirty = true;
  }
  function onFileClick(event) {
    // Die Dateiauswahl schiebt die Seite am Handy in den Hintergrund - die Auswahl darf das Neuladen nicht auslösen.
    const target = event.target;
    if (target && String(target.tagName).toUpperCase() === "INPUT" && String(target.type).toLowerCase() === "file") dirty = true;
  }
  function onActivity() {
    lastActivity = now();
  }
  function onVisibility() {
    if (doc.hidden) {
      hiddenSince = now();
      win.clearTimeout(hiddenTimer);
      hiddenTimer = win.setTimeout(() => check(), HIDDEN_MS + 50);
    } else {
      hiddenSince = null;
      lastActivity = now();
      win.clearTimeout(hiddenTimer);
    }
  }
  const onOnline = () => check();

  function start({ onStuck: stuckHandler } = {}) {
    if (stuckHandler) onStuck = stuckHandler;
    if (started || !win || !doc) return;
    started = true;
    doc.addEventListener("input", onInput, true);
    doc.addEventListener("change", onInput, true);
    doc.addEventListener("click", onFileClick, true);
    for (const name of ACTIVITY_EVENTS) win.addEventListener(name, onActivity, { capture: true, passive: true });
    doc.addEventListener("visibilitychange", onVisibility);
    win.addEventListener("online", onOnline);
    win.setInterval(() => check(), CHECK_EVERY_MS);
  }

  return { start, updateAvailable, holdUpdate, noteNavigation, check, isPending: () => Boolean(pending) };
}

export const autoUpdate = createAutoUpdate();
export const holdUpdate = () => autoUpdate.holdUpdate();
