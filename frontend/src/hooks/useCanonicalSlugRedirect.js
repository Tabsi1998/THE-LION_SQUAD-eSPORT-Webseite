import { useCallback, useEffect, useRef, useSyncExternalStore } from "react";
import { useLocation, useNavigate } from "react-router-dom";

// Umbenannte Inhalte (#2709): Die alte Adresse leitet der Server weiter (301), der Browser folgt dem still - die Seite
// bekommt das Objekt mit seinem heutigen `slug`. Dann ersetzt sie die Adresszeile, damit niemand die alte Adresse
// weiterteilt. Unterseite (/bracket, /dienst ...), Suche (?tab=...) und Anker bleiben, „Zurück“ führt nicht zur alten
// Adresse (replace).
//
// Damit die Seite nach dem Tausch nicht noch einmal lädt (auch nicht, wenn sie dafür neu aufgebaut wird - Turnier), lädt
// sie weiter mit dem angefragten Slug („Alias“). Der Alias lebt nur im Speicher dieses Tabs: Im Verlaufseintrag steht
// bloß eine Nummer, nach dem Neuladen ist er weg und die Seite lädt über die neue Adresse. Ein alter Slug kann später
// einem anderen Objekt gehören (#2708) - liefert der Alias ein Objekt mit anderer `id`, gilt er nicht mehr.
const STATE_KEY = "canonicalSlug";
const aliases = new Map();
const listeners = new Set();
let version = 0;
let counter = 0;

function subscribe(listener) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const getVersion = () => version;

function dropAlias(nonce) {
  if (!aliases.delete(nonce)) return;
  version += 1;
  listeners.forEach((listener) => listener());
}

/** Nur für Tests: alle gemerkten Aliase vergessen - wie nach dem Neuladen der Seite. */
export function forgetSlugAliases() {
  aliases.clear();
  version += 1;
  listeners.forEach((listener) => listener());
}

/** Neue Adresse für `canonicalSlug` - der Teil nach dem Slug (Unterseite) kommt aus `pathname`, sonst aus `suffix`. */
export function canonicalSlugTarget({ pathname = "", search = "", hash = "" }, basePath, canonicalSlug, suffix = "") {
  const prefix = `${basePath}/`;
  let tail = suffix || "";
  if (pathname.startsWith(prefix)) {
    const rest = pathname.slice(prefix.length);
    const cut = rest.indexOf("/");
    tail = cut === -1 ? "" : rest.slice(cut);
  }
  return `${prefix}${encodeURIComponent(canonicalSlug)}${tail}${search || ""}${hash || ""}`;
}

function activeAlias(state, slug) {
  const nonce = state && typeof state === "object" ? state[STATE_KEY] : null;
  const alias = nonce ? aliases.get(nonce) : null;
  return alias && alias.to === slug && alias.from ? { ...alias, nonce } : null;
}

/**
 * Mit welchem Slug die Seite lädt (`requestSlug`) - nach dem Tausch der Adresse weiter der ursprünglich angefragte.
 * `accepts(data)`: gehört die Antwort zu dieser Adresse? Lieferte der Alias ein anderes Objekt, verwirft die Seite die
 * Antwort; der Alias fällt weg, die Seite lädt über die Adresse.
 */
export function useSlugAlias(slug) {
  const { state } = useLocation();
  useSyncExternalStore(subscribe, getVersion, getVersion);
  const alias = activeAlias(state, slug);
  const nonce = alias?.nonce || null;
  const aliasId = alias?.id || null;
  // `accepts` bleibt dieselbe Funktion - sonst lüde die Seite beim Setzen des Alias gleich noch einmal.
  const current = useRef({ nonce, aliasId });
  useEffect(() => { current.current = { nonce, aliasId }; }, [nonce, aliasId]);
  const accepts = useCallback((data) => {
    const { nonce: active, aliasId: expected } = current.current;
    if (!active || !expected || !data || data.id === expected) return true;
    dropAlias(active);
    return false;
  }, []);
  return { requestSlug: alias ? alias.from : slug, aliasId, accepts };
}

/** Mit diesem Slug lädt die Seite: nach dem Tausch der Adresse weiter der ursprünglich angefragte. */
export function useRequestSlug(slug) {
  return useSlugAlias(slug).requestSlug;
}

/**
 * Tauscht die Adresse gegen die mit dem heutigen Slug, sobald das geladene Objekt einen anderen hat.
 * `loadedFor`: mit welchem Slug die Daten geladen wurden. Gehören sie noch zur vorigen Adresse (Wechsel auf ein
 * anderes Objekt, Antwort steht noch aus), passiert nichts - sonst spränge die Seite zurück.
 * `id`: die `id` des geladenen Objekts - der Alias gilt nur für genau dieses Objekt.
 */
export function useCanonicalSlugRedirect(currentSlug, canonicalSlug, basePath, suffix = "", { loadedFor, id } = {}) {
  const navigate = useNavigate();
  const location = useLocation();
  const { requestSlug, accepts } = useSlugAlias(currentSlug);
  const checkLoaded = loadedFor !== undefined;

  useEffect(() => {
    if (!currentSlug || !canonicalSlug || currentSlug === canonicalSlug || !basePath) return;
    if (checkLoaded && loadedFor !== requestSlug) return;
    // Der Alias lieferte ein anderes Objekt (alter Slug neu vergeben): nicht dorthin tauschen, über die Adresse laden.
    if (!accepts(id ? { id } : null)) return;
    // Die Adresszeile kann schon still angepasst sein (Begleit-Link ohne ?access=, #2615) - im Browser gilt sie.
    const live = typeof window !== "undefined" && window.location.pathname === location.pathname ? window.location : location;
    const target = canonicalSlugTarget({ pathname: location.pathname, search: live.search, hash: live.hash }, basePath, canonicalSlug, suffix);
    const state = location.state && typeof location.state === "object" ? location.state : {};
    counter += 1;
    const nonce = `a${Date.now().toString(36)}${counter}`;
    aliases.set(nonce, { from: requestSlug, to: canonicalSlug, id: id || null });
    navigate(target, { replace: true, state: { ...state, [STATE_KEY]: nonce } });
  }, [accepts, basePath, canonicalSlug, checkLoaded, currentSlug, id, loadedFor, location, navigate, requestSlug, suffix]);
}
