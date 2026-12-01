import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";

// Umbenannte Inhalte (#2709): Die alte Adresse leitet der Server weiter (301), der Browser folgt dem still - die Seite
// bekommt das Objekt mit seinem heutigen `slug`. Dann ersetzt sie die Adresszeile, damit niemand die alte Adresse
// weiterteilt. Unterseite (/bracket, /dienst ...), Suche (?tab=...) und Anker bleiben, „Zurück“ führt nicht zur alten
// Adresse (replace). Im Verlaufseintrag merkt sie sich, mit welchem Slug sie geladen hat: so lädt die Seite nach dem
// Tausch nicht noch einmal, auch nicht, wenn sie dafür neu aufgebaut wird (Turnier).
const STATE_KEY = "canonicalSlug";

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

/** Mit diesem Slug lädt die Seite: nach dem Tausch der Adresse weiter der ursprünglich angefragte. */
export function useRequestSlug(slug) {
  const { state } = useLocation();
  const alias = state && typeof state === "object" ? state[STATE_KEY] : null;
  return alias && alias.to === slug && alias.from ? alias.from : slug;
}

/**
 * Tauscht die Adresse gegen die mit dem heutigen Slug, sobald das geladene Objekt einen anderen hat.
 * `loadedFor`: mit welchem Slug die Daten geladen wurden. Gehören sie noch zur vorigen Adresse (Wechsel auf ein
 * anderes Objekt, Antwort steht noch aus), passiert nichts - sonst spränge die Seite zurück.
 */
export function useCanonicalSlugRedirect(currentSlug, canonicalSlug, basePath, suffix = "", { loadedFor } = {}) {
  const navigate = useNavigate();
  const location = useLocation();
  const requestSlug = useRequestSlug(currentSlug);
  const checkLoaded = loadedFor !== undefined;

  useEffect(() => {
    if (!currentSlug || !canonicalSlug || currentSlug === canonicalSlug || !basePath) return;
    if (checkLoaded && loadedFor !== requestSlug) return;
    // Die Adresszeile kann schon still angepasst sein (Begleit-Link ohne ?access=, #2615) - im Browser gilt sie.
    const live = typeof window !== "undefined" && window.location.pathname === location.pathname ? window.location : location;
    const target = canonicalSlugTarget({ pathname: location.pathname, search: live.search, hash: live.hash }, basePath, canonicalSlug, suffix);
    const state = location.state && typeof location.state === "object" ? location.state : {};
    navigate(target, { replace: true, state: { ...state, [STATE_KEY]: { from: requestSlug, to: canonicalSlug } } });
  }, [basePath, canonicalSlug, checkLoaded, currentSlug, loadedFor, location, navigate, requestSlug, suffix]);
}
