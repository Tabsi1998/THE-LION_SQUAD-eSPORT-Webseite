// Persönlicher Link einer Begleitperson (#2615, Review 9): Das Token soll nicht in der Adresszeile, im Verlauf und beim
// Teilen der Seite stehen bleiben. Sobald die Seite es gelesen hat und der Server es als Begleit-Link erkannt hat, hält sie es
// für diesen Tab in sessionStorage und nimmt es mit history.replaceState aus der Adresse. Ohne sessionStorage (privates
// Fenster, gesperrt) bleibt es eben in der Adresse - die Seite funktioniert trotzdem.

const key = (slug) => `tls_event_access:${slug}`;

/** Das gemerkte Token für dieses Event in diesem Tab - leer, wenn keins da ist. */
export function storedAccess(slug) {
  if (!slug) return "";
  try {
    return window.sessionStorage.getItem(key(slug)) || "";
  } catch {
    return "";
  }
}

/** Token merken und aus der Adresse nehmen. Gibt zurück, ob es aus der Adresse genommen wurde. */
export function hideAccessFromAddress(slug, token) {
  if (!slug || !token || typeof window === "undefined") return false;
  try {
    window.sessionStorage.setItem(key(slug), token);
  } catch {
    return false;
  }
  const url = new URL(window.location.href);
  if (!url.searchParams.has("access")) return false;
  url.searchParams.delete("access");
  window.history.replaceState(window.history.state, "", `${url.pathname}${url.search}${url.hash}`);
  return true;
}
