// Browser-Benachrichtigungen (Web-Push, #1163): Meldungen auch bei geschlossener Website - am PC und im Handy-Browser, am
// iPhone nur mit der Website auf dem Home-Bildschirm. Der Server schaltet es frei (GET /web-push/config: ohne Schlüssel
// aus - dann kein Knopf und keine Frage).
//
// Gefragt wird nie beim ersten Besuch und erst im richtigen Moment (#1208): nach einer Turnier- oder Event-Anmeldung -
// erst die eigene Erklärung, bei „Ja, rufen“ dann der Browser. „Später“ fragt frühestens bei der nächsten Anmeldung wieder.
// Wurde das Team angemeldet, kommt die Frage beim nächsten Öffnen der Übersicht (neue Anmeldung, die dieser Browser noch
// nicht kannte - gemerkt je Konto im Browser, nicht am Server). Fällt die Anmeldung in den ersten Besuch, kommt die Frage
// beim nächsten Besuch. Am iPhone ohne Home-Bildschirm erscheint statt der Frage einmal ein Hinweis, wie es geht. Hat der
// Browser abgelehnt, fragt die Seite nie wieder; Turnier- und Event-Seiten zeigen dann leise „Aufrufe sind aus“.
//
// Die Anmeldung gehört dem Konto, das sie im Browser angelegt hat (OWNER_KEY). Meldet sich jemand anderes im selben Browser
// an, endet sie; Abmelden vom Konto beendet sie auch (forgetWebPush, der Server löscht seine Seite mit der Sitzung).
import { api } from "@/lib/api";

export const WEB_PUSH_EVENT = "tls:web-push-ask";
const ASK_KEY = "tls-web-push-ask";
const FIRST_VISIT_KEY = "tls-web-push-first-visit";
const VISIT_KEY = "tls-web-push-visit";
const OWNER_KEY = "tls-web-push-owner";
const PRIVATE_KEY = "tls-web-push-private";
const SEEN_PREFIX = "tls-web-push-seen:";
/** Höchstens so viele Anmeldungen merkt sich der Browser je Konto (die neuesten). */
export const SEEN_MAX = 80;
const READY_TIMEOUT_MS = 5000;

function local(win) {
  try {
    return win?.localStorage || null;
  } catch {
    return null;
  }
}

function session(win) {
  try {
    return win?.sessionStorage || null;
  } catch {
    return null;
  }
}

function read(storage, key) {
  try {
    return storage?.getItem(key) || "";
  } catch {
    return "";
  }
}

function write(storage, key, value) {
  try {
    if (value) storage?.setItem(key, value);
    else storage?.removeItem(key);
  } catch {
    // privates Fenster - dann eben ohne Merken
  }
}

const currentWindow = () => (typeof window === "undefined" ? null : window);

/** Was dieser Browser kann. */
export function pushEnvironment(win = currentWindow()) {
  const nav = win?.navigator || {};
  const ua = String(nav.userAgent || "");
  const ios = /iPhone|iPad|iPod/.test(ua) || (nav.platform === "MacIntel" && Number(nav.maxTouchPoints) > 1);
  let standalone = nav.standalone === true;
  try {
    standalone = standalone || Boolean(win?.matchMedia?.("(display-mode: standalone)")?.matches);
  } catch {
    // ohne matchMedia
  }
  const supported = Boolean(win && "serviceWorker" in nav && "PushManager" in win && "Notification" in win);
  const permission = supported ? String(win.Notification.permission || "default") : "unsupported";
  return { supported, ios, standalone, permission };
}

/** Am iPhone geht Web-Push nur von der Website auf dem Home-Bildschirm aus. */
export const needsHomeScreen = (env) => Boolean(env?.ios && !env?.standalone && !env?.supported);

/** Den Besuch zählen: Der erste Besuch ist die Browser-Sitzung, in der die Seite den Browser zum ersten Mal sah. */
export function markVisit(win = currentWindow()) {
  const store = local(win);
  const tab = session(win);
  let visit = read(tab, VISIT_KEY);
  if (!visit) {
    visit = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
    write(tab, VISIT_KEY, visit);
  }
  if (!read(store, FIRST_VISIT_KEY)) write(store, FIRST_VISIT_KEY, visit);
  return read(store, FIRST_VISIT_KEY) === visit;
}

export const askState = (win = currentWindow()) => read(local(win), ASK_KEY);
export const rememberAsk = (state, win = currentWindow()) => write(local(win), ASK_KEY, state);

/**
 * Was nach einer Anmeldung passiert: "ask" (fragen), "ios-hint" (Hinweis), "pending" (beim nächsten Besuch) oder null.
 * Entscheidet der Browser (erlaubt oder abgelehnt), fragt die Seite nicht mehr. „Später“ (later) und ein früheres „Nicht
 * jetzt“ (declined) halten die nächste Anmeldung nicht auf (#1208). Den Hinweis fürs iPhone gibt es nur einmal.
 */
export function askDecision({ config, env, state, firstVisit }) {
  if (!config?.enabled || !config?.public_key) return null;
  if (env?.permission === "granted" || env?.permission === "denied") return null;
  const hint = needsHomeScreen(env);
  if (!env?.supported && !hint) return null;
  if (hint && (state === "asked" || state === "ios-seen")) return null;
  if (firstVisit) return "pending";
  return hint ? "ios-hint" : "ask";
}

/** Die Kennung einer Anmeldung: Turnier oder Event. */
export function registrationKey(kind, id) {
  return id ? `${kind === "tournament" ? "t" : "e"}:${id}` : null;
}

/** Die Turniere, in denen das Team angemeldet ist (die Anmeldung trägt eine Team-Kennung). */
export function dashboardTeamKeys(me) {
  return (Array.isArray(me?.tournaments) ? me.tournaments : [])
    .filter((row) => Boolean(row?.my_registration?.team_id))
    .map((row) => registrationKey("tournament", row?.id))
    .filter(Boolean);
}

/** Die Anmeldungen der Übersicht (eigene und die des Teams, so wie der Server sie unter „Meine“ führt). */
export function dashboardRegistrationKeys(me) {
  const keys = [
    ...(Array.isArray(me?.tournaments) ? me.tournaments : []).map((row) => registrationKey("tournament", row?.id)),
    ...(Array.isArray(me?.events) ? me.events : []).map((row) => registrationKey("event", row?.id)),
  ];
  return [...new Set(keys.filter(Boolean))];
}

function seenKey(userId) {
  return `${SEEN_PREFIX}${String(userId)}`;
}

function readSeen(win, userId) {
  try {
    const parsed = JSON.parse(read(local(win), seenKey(userId)) || "null");
    if (parsed && Array.isArray(parsed.seen)) return { seen: parsed.seen.filter((key) => typeof key === "string"), fresh: parsed.fresh === true };
  } catch {
    // kaputter Merker: wie neu
  }
  return null;
}

function writeSeen(win, userId, { seen, fresh = false }) {
  const kept = seen.slice(-SEEN_MAX);
  write(local(win), seenKey(userId), JSON.stringify(fresh ? { seen: kept, fresh: true } : { seen: kept }));
}

const mergeKeys = (seen, keys) => [...seen.filter((key) => !keys.includes(key)), ...keys];

/**
 * Eigene Anmeldung: merken, damit die Übersicht sie nicht noch einmal als neu zählt. Gab es noch keinen Ausgangsstand,
 * wird die nächste Übersicht zum Ausgangsstand - ältere Anmeldungen sind kein neuer Anlass.
 */
export function rememberWebPushRegistration(userId, key, win = currentWindow()) {
  if (!userId || !key || !win) return;
  const stored = readSeen(win, userId);
  writeSeen(win, userId, stored ? { ...stored, seen: mergeKeys(stored.seen, [key]) } : { seen: [key], fresh: true });
}

/**
 * Die Übersicht meldet die aktuellen Anmeldungen. Zurück kommt der Anlass zu fragen - "team", wenn eine neue Anmeldung
 * die des Teams ist, sonst "own" (etwa in der App angemeldet) - oder null. Die erste Übersicht nach dem Login ist nur der
 * Ausgangsstand - keine Frage direkt nach dem Anmelden.
 */
export function noteWebPushRegistrations(userId, keys, { teamKeys = [], win = currentWindow() } = {}) {
  if (!userId || !win) return null;
  const stored = readSeen(win, userId);
  if (!stored) {
    writeSeen(win, userId, { seen: keys });
    return null;
  }
  const fresh = keys.filter((key) => !stored.seen.includes(key));
  if (!fresh.length && !stored.fresh) return null;
  writeSeen(win, userId, { seen: mergeKeys(stored.seen, fresh) });
  if (!fresh.length || stored.fresh) return null;
  return fresh.some((key) => teamKeys.includes(key)) ? "team" : "own";
}

/** Abmelden: die gemerkten Anmeldungen aller Konten gehen - nach dem nächsten Login ist die Übersicht Ausgangsstand. */
function forgetSeen(win) {
  const store = local(win);
  try {
    for (let index = (store?.length || 0) - 1; index >= 0; index -= 1) {
      const key = store.key(index);
      if (key && key.startsWith(SEEN_PREFIX)) store.removeItem(key);
    }
  } catch {
    // privates Fenster - dann ist ohnehin nichts gemerkt
  }
}

export async function loadWebPushConfig() {
  try {
    const { data } = await api.get("/web-push/config");
    return data?.enabled && data?.public_key ? data : { enabled: false };
  } catch {
    return { enabled: false };
  }
}

/** Nach einer Turnier- oder Event-Anmeldung (oder beim nächsten Besuch): fragen, wenn es so weit ist. */
export async function offerWebPush(win = currentWindow(), { firstVisit, reason = "own" } = {}) {
  if (!win) return null;
  const state = askState(win);
  const env = pushEnvironment(win);
  if (env.permission === "granted" || env.permission === "denied") return null;
  if (!env.supported && !needsHomeScreen(env)) return null;
  const config = await loadWebPushConfig();
  const decision = askDecision({ config, env, state, firstVisit: firstVisit ?? markVisit(win) });
  if (decision === "pending") rememberAsk("pending", win);
  if (decision === "ask" || decision === "ios-hint") win.dispatchEvent(new CustomEvent(WEB_PUSH_EVENT, { detail: { mode: decision, config, reason } }));
  return decision;
}

/** Der öffentliche Schlüssel (base64url) als Bytes für pushManager.subscribe. */
export function keyBytes(base64url) {
  const text = String(base64url || "").replaceAll("-", "+").replaceAll("_", "/");
  const padded = text + "=".repeat((4 - (text.length % 4)) % 4);
  const raw = atob(padded);
  return Uint8Array.from(raw, (char) => char.charCodeAt(0));
}

function sameKey(subscription, publicKey) {
  const current = subscription?.options?.applicationServerKey;
  if (!current) return true;
  const wanted = keyBytes(publicKey);
  const bytes = new Uint8Array(current);
  return bytes.length === wanted.length && bytes.every((value, index) => value === wanted[index]);
}

async function workerRegistration(win) {
  const container = win?.navigator?.serviceWorker;
  if (!container) return null;
  const ready = container.ready.catch(() => null); // Bewusst still: ohne Service Worker gibt es nichts anzumelden.
  const timeout = new Promise((resolve) => { win.setTimeout(() => resolve(null), READY_TIMEOUT_MS); });
  return Promise.race([ready, timeout]);
}

async function currentSubscription(win) {
  const registration = await workerRegistration(win);
  if (!registration?.pushManager) return { registration: null, subscription: null };
  return { registration, subscription: await registration.pushManager.getSubscription() };
}

async function register(registration, subscription, config, userId, win) {
  let current = subscription;
  if (current && !sameKey(current, config.public_key)) {
    // Neue Schlüssel am Server: alte Anmeldung weg, neue her.
    await current.unsubscribe().catch(() => false); // Bewusst still: gleich folgt ohnehin die neue Anmeldung.
    current = null;
  }
  if (!current) {
    current = await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(config.public_key) });
  }
  const { data } = await api.post("/web-push/subscriptions", current.toJSON());
  write(local(win), OWNER_KEY, String(userId || ""));
  write(local(win), PRIVATE_KEY, data?.private ? "1" : "");
  return current;
}

/** „Inhalt verbergen“ für diesen Browser: so, wie der Server es zuletzt bestätigt hat. */
export const webPushPrivate = (win = currentWindow()) => read(local(win), PRIVATE_KEY) === "1";

/** „Inhalt verbergen“ umschalten - der Server schickt diesem Browser dann nur „Neue Benachrichtigung“. */
export async function setWebPushPrivate(value, win = currentWindow()) {
  const { subscription } = await currentSubscription(win);
  if (!subscription) return false;
  const { data } = await api.post("/web-push/subscriptions", { ...subscription.toJSON(), private: Boolean(value) });
  const stored = Boolean(data?.private);
  write(local(win), PRIVATE_KEY, stored ? "1" : "");
  return stored;
}

/**
 * Zustimmung holen und den Browser anmelden - nur aus einem Klick heraus (der Browser verlangt es).
 * Gibt { ok, reason } zurück: reason "denied" (abgelehnt), "unsupported", "no-worker" oder "error".
 */
export async function enableWebPush(user, config, win = currentWindow()) {
  const env = pushEnvironment(win);
  if (!env.supported || !config?.enabled) return { ok: false, reason: "unsupported" };
  let permission = env.permission;
  if (permission !== "granted") {
    try {
      permission = await win.Notification.requestPermission();
    } catch {
      permission = "default";
    }
  }
  if (permission !== "granted") {
    rememberAsk("declined", win);
    return { ok: false, reason: permission === "denied" ? "denied" : "dismissed" };
  }
  rememberAsk("asked", win);
  try {
    const { registration, subscription } = await currentSubscription(win);
    if (!registration) return { ok: false, reason: "no-worker" };
    await register(registration, subscription, config, user?.id, win);
    return { ok: true };
  } catch {
    return { ok: false, reason: "error" };
  }
}

/** Diesen Browser abmelden (Schalter in den Einstellungen). */
export async function disableWebPush(win = currentWindow()) {
  try {
    const { subscription } = await currentSubscription(win);
    if (subscription) {
      // Bewusst still: der Browser meldet sich trotzdem ab; ein toter Eintrag am Server verfällt beim nächsten Senden.
      await api.delete("/web-push/subscriptions", { data: { endpoint: subscription.endpoint } }).catch(() => null);
      await subscription.unsubscribe().catch(() => false);
    }
  } finally {
    write(local(win), OWNER_KEY, "");
    write(local(win), PRIVATE_KEY, "");
  }
  return true;
}

/**
 * Beim Laden mit Konto: eine bestehende Anmeldung dieses Kontos beim Server auffrischen (neue Sitzung, neue Schlüssel).
 * Gehört die Anmeldung einem anderen Konto, endet sie - nie bekommt jemand die Meldungen eines anderen.
 */
export async function syncWebPush(user, win = currentWindow()) {
  const env = pushEnvironment(win);
  if (!user?.id || !env.supported || env.permission !== "granted") return "skipped";
  const { registration, subscription } = await currentSubscription(win);
  if (!registration || !subscription) return "none";
  const owner = read(local(win), OWNER_KEY);
  if (owner !== String(user.id)) {
    await subscription.unsubscribe().catch(() => false); // Bewusst still: fremde Anmeldung - der Server prüft das Konto ohnehin.
    write(local(win), OWNER_KEY, "");
    return "foreign";
  }
  const config = await loadWebPushConfig();
  if (!config.enabled) return "off";
  try {
    await register(registration, subscription, config, user.id, win);
    return "synced";
  } catch {
    return "error";
  }
}

/** Abmelden vom Konto: die Anmeldung dieses Browsers endet. Bleibt still, wenn es nichts zu tun gibt. */
export async function forgetWebPush(win = currentWindow()) {
  try {
    if (!pushEnvironment(win).supported) return;
    const { subscription } = await currentSubscription(win);
    await subscription?.unsubscribe?.().catch(() => false); // Bewusst still: der Server löscht seine Seite beim Abmelden.
  } catch {
    // still - der Server löscht seine Seite beim Abmelden ohnehin
  } finally {
    write(local(win), OWNER_KEY, "");
    write(local(win), PRIVATE_KEY, "");
    forgetSeen(win);
  }
}

/** Hat der Browser Benachrichtigungen für diese Website abgelehnt? Dann zeigt die Seite leise „Aufrufe sind aus“ (#1208). */
export const webPushBlocked = (win = currentWindow()) => {
  const env = pushEnvironment(win);
  return env.supported && env.permission === "denied";
};

/** Zustand für die Einstellungen: "subscribed", "available", "denied", "ios-hint" oder "unsupported". */
export async function browserPushStatus(user, win = currentWindow()) {
  const env = pushEnvironment(win);
  if (needsHomeScreen(env)) return "ios-hint";
  if (!env.supported) return "unsupported";
  if (env.permission === "denied") return "denied";
  if (env.permission !== "granted") return "available";
  const { subscription } = await currentSubscription(win);
  return subscription && read(local(win), OWNER_KEY) === String(user?.id || "") ? "subscribed" : "available";
}
