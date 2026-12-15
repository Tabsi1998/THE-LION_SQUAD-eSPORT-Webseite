import { afterEach, beforeEach, expect, test, vi } from "vitest";
import {
  HIDDEN_MS,
  IDLE_MS,
  LOOP_WINDOW_MS,
  UPDATE_STORAGE_KEY,
  createAutoUpdate,
  heldPath,
  isEditable,
  reloadDecision,
} from "./autoUpdate";

// Neue Website-Version ohne Klick (#3024): wann die Seite neu lädt und wann sie wartet.

const pending = { pending: true, pathname: "/news" };

test("ohne neue Version lädt nichts neu", () => {
  expect(reloadDecision({ navigated: true })).toEqual({ reload: false, reason: "no-update" });
});

test("beim Seitenwechsel lädt die neue Version", () => {
  expect(reloadDecision({ ...pending, navigated: true })).toEqual({ reload: true });
});

test("beim Seitenwechsel zählen Eingaben und Fokus der alten Seite nicht", () => {
  expect(reloadDecision({ ...pending, navigated: true, dirty: true, editing: true })).toEqual({ reload: true });
});

test("im Hintergrund lädt sie erst, wenn der Tab eine Weile weg ist", () => {
  expect(reloadDecision({ ...pending, hidden: true, hiddenMs: HIDDEN_MS - 1 }).reload).toBe(false);
  expect(reloadDecision({ ...pending, hidden: true, hiddenMs: HIDDEN_MS })).toEqual({ reload: true });
});

test("nach einer Weile ohne Eingabe lädt sie, vorher nicht", () => {
  expect(reloadDecision({ ...pending, idleMs: IDLE_MS - 1 })).toEqual({ reload: false, reason: "active" });
  expect(reloadDecision({ ...pending, idleMs: IDLE_MS })).toEqual({ reload: true });
});

test("ungespeicherte Eingaben halten das Update an - auch im Hintergrund und ohne Aktivität", () => {
  const dirty = { ...pending, dirty: true };
  expect(reloadDecision({ ...dirty, hidden: true, hiddenMs: HIDDEN_MS * 10 })).toEqual({ reload: false, reason: "unsaved" });
  expect(reloadDecision({ ...dirty, idleMs: IDLE_MS * 10 })).toEqual({ reload: false, reason: "unsaved" });
});

test("ein Feld mit Fokus hält das Update an", () => {
  expect(reloadDecision({ ...pending, editing: true, idleMs: IDLE_MS * 2 })).toEqual({ reload: false, reason: "editing" });
});

test("eine laufende Schreib-Anfrage oder ein Upload hält an - auch beim Seitenwechsel", () => {
  expect(reloadDecision({ ...pending, holds: 1, navigated: true })).toEqual({ reload: false, reason: "busy" });
});

test("ohne Netz wird nie neu geladen", () => {
  expect(reloadDecision({ ...pending, online: false, navigated: true })).toEqual({ reload: false, reason: "offline" });
});

test.each([
  "/admin/tournaments/abc123",
  "/admin/tournaments/abc123/aushang",
  "/admin/einlass",
  "/admin/stations",
  "/shop/kasse",
  "/display/event/e1/strichliste",
])("auf %s (Cockpit, Check-in, Bezahlen) lädt nichts neu - auch beim Wechsel dorthin", (pathname) => {
  expect(heldPath(pathname)).toBe(true);
  expect(reloadDecision({ pending: true, pathname, navigated: true })).toEqual({ reload: false, reason: "held-page" });
  expect(reloadDecision({ pending: true, pathname, hidden: true, hiddenMs: HIDDEN_MS * 10 }).reload).toBe(false);
});

test.each(["/admin/tournaments", "/tournaments/abc", "/shop", "/display/event/e1", "/admin/einlassliste"])(
  "%s ist keine geschützte Seite",
  (pathname) => {
    expect(heldPath(pathname)).toBe(false);
  },
);

test("Eingabefelder erkennt die Steuerung, Knöpfe nicht", () => {
  expect(isEditable({ tagName: "INPUT", type: "text" })).toBe(true);
  expect(isEditable({ tagName: "INPUT", type: "file" })).toBe(true);
  expect(isEditable({ tagName: "TEXTAREA" })).toBe(true);
  expect(isEditable({ tagName: "SELECT" })).toBe(true);
  expect(isEditable({ tagName: "DIV", isContentEditable: true })).toBe(true);
  expect(isEditable({ tagName: "INPUT", type: "submit" })).toBe(false);
  expect(isEditable({ tagName: "BUTTON" })).toBe(false);
  expect(isEditable(null)).toBe(false);
});

// Die Steuerung im Browser (jsdom): Ereignisse, Zeit und Schleifenschutz.
let clock;
let apply;
let storage;
let updater;
let path;

function memoryStorage() {
  const data = new Map();
  return { getItem: (key) => data.get(key) ?? null, setItem: (key, value) => data.set(key, String(value)) };
}

beforeEach(() => {
  vi.useFakeTimers();
  clock = 1_000_000;
  apply = vi.fn();
  storage = memoryStorage();
  path = "/news";
  window.history.replaceState(null, "", path);
  updater = createAutoUpdate({ now: () => clock, storage });
  updater.start({ onStuck: vi.fn() });
});

afterEach(() => {
  vi.useRealTimers();
  document.body.innerHTML = "";
});

test("eine neue Version wartet, bis die Seite gewechselt wird", () => {
  updater.updateAvailable(apply);
  expect(apply).not.toHaveBeenCalled();
  updater.noteNavigation();
  expect(apply).toHaveBeenCalledTimes(1);
  expect(Number(storage.getItem(UPDATE_STORAGE_KEY))).toBe(clock);
});

test("Tippen in ein Feld hält das Update bis zum Seitenwechsel an", () => {
  const input = document.createElement("input");
  document.body.append(input);
  input.dispatchEvent(new Event("input", { bubbles: true }));
  updater.updateAvailable(apply);
  clock += IDLE_MS * 2;
  updater.check();
  expect(apply).not.toHaveBeenCalled();
  updater.noteNavigation();
  expect(apply).toHaveBeenCalledTimes(1);
});

test("nach einer Weile ohne Eingabe lädt die Prüfung im Takt neu", () => {
  updater.updateAvailable(apply);
  clock += IDLE_MS - 1000;
  window.dispatchEvent(new Event("pointerdown"));
  clock += IDLE_MS - 1000;
  updater.check();
  expect(apply).not.toHaveBeenCalled();
  clock += 2000;
  vi.advanceTimersByTime(30_000);
  expect(apply).toHaveBeenCalledTimes(1);
});

test("eine laufende Anfrage hält an; ist sie fertig, geht es beim nächsten sicheren Moment weiter", () => {
  updater.updateAvailable(apply);
  const release = updater.holdUpdate();
  updater.noteNavigation();
  expect(apply).not.toHaveBeenCalled();
  clock += IDLE_MS;
  release();
  release(); // zweimal freigeben zählt einmal
  expect(apply).toHaveBeenCalledTimes(1);
});

test("eben neu geladen und gleich wieder eine neue Version: nicht im Kreis laden, sondern einmal Hinweis", () => {
  const onStuck = vi.fn();
  storage.setItem(UPDATE_STORAGE_KEY, String(clock - 5000));
  const fresh = createAutoUpdate({ now: () => clock, storage });
  fresh.start({ onStuck });
  fresh.updateAvailable(apply);
  fresh.updateAvailable(apply);
  fresh.noteNavigation();
  expect(apply).not.toHaveBeenCalled();
  expect(onStuck).toHaveBeenCalledTimes(1);
});

test("ein späteres Update nach dem Schleifenfenster lädt wieder", () => {
  storage.setItem(UPDATE_STORAGE_KEY, String(clock - LOOP_WINDOW_MS));
  updater.updateAvailable(apply);
  updater.noteNavigation();
  expect(apply).toHaveBeenCalledTimes(1);
});

test("es wird je Seitenleben nur einmal neu geladen", () => {
  updater.updateAvailable(apply);
  updater.noteNavigation();
  updater.noteNavigation();
  updater.updateAvailable(apply);
  expect(apply).toHaveBeenCalledTimes(1);
});

test("liegt der Tab eine Weile im Hintergrund, lädt die neue Version dort", () => {
  updater.updateAvailable(apply);
  Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
  try {
    document.dispatchEvent(new Event("visibilitychange"));
    clock += HIDDEN_MS - 1000;
    updater.check();
    expect(apply).not.toHaveBeenCalled();
    clock += 1050;
    vi.advanceTimersByTime(HIDDEN_MS + 50);
    expect(apply).toHaveBeenCalledTimes(1);
  } finally {
    delete document.hidden;
  }
});
