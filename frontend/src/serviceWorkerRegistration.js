const isLocalhost = Boolean(
  window.location.hostname === "localhost" ||
    window.location.hostname === "[::1]" ||
    window.location.hostname.match(/^127(?:\.(?:25[0-5]|2[0-4]\d|[01]?\d\d?)){3}$/),
);

// Hinweise des Service Workers nur hinter einem Schalter (#1908): im Browser localStorage „tls_sw_debug“ auf „true“
// setzen. Ohne Schalter bleibt die Konsole still - auch auf localhost, wo der fertige Build sonst bei jedem Laden schrieb.
export function swNote(message) {
  let on = false;
  try {
    on = window.localStorage.getItem("tls_sw_debug") === "true";
  } catch {
    on = false;
  }
  // eslint-disable-next-line no-console -- nur mit bewusst gesetztem Schalter, sonst still (siehe oben)
  if (on) console.info(`[TLS PWA] ${message}`);
}

const VERSION_PATTERN = /^[a-f0-9]{20}$/;
const CHECK_EVERY_MS = 5 * 60 * 1000;

function fetchVersion() {
  return fetch(`${import.meta.env.BASE_URL}version.json`, { cache: "no-store" })
    .then((response) => (response.ok ? response.json() : null))
    .catch(() => null) // Bewusst still: die Versionsprüfung läuft in fünf Minuten wieder.
    .then((manifest) => (typeof manifest?.version === "string" && VERSION_PATTERN.test(manifest.version) ? manifest.version : null));
}

/** Neue Version ohne Service Worker (#3024): `version.json` beim Start merken und später vergleichen. */
export function watchVersion(onChange, { read = fetchVersion } = {}) {
  let base = null;
  let done = false;
  const compare = () => {
    if (done || document.hidden || !navigator.onLine) return;
    read().then((version) => {
      if (done || !version) return;
      if (!base) {
        base = version;
      } else if (version !== base) {
        done = true;
        onChange();
      }
    });
  };
  compare();
  window.addEventListener("online", compare);
  document.addEventListener("visibilitychange", compare);
  window.setInterval(compare, CHECK_EVERY_MS);
  return compare;
}

/** Im Entwicklungsserver gibt es weder Service Worker noch `version.json`. Mit dem Schalter „tls_version_watch“ in
 *  localStorage prüft die Seite trotzdem `version.json` - so stellt der Browser-Test e2e/auto-update.spec.js einen
 *  Versionswechsel nach (#3024). Ohne Schalter bleibt der Entwicklungsserver ohne diese Abrufe. */
function devVersionWatch() {
  try {
    return window.localStorage.getItem("tls_version_watch") === "true";
  } catch {
    return false;
  }
}

export function register(config) {
  if (!import.meta.env.PROD) {
    if (devVersionWatch()) window.addEventListener("load", () => watchVersion(() => config?.onUpdate?.(null)));
    return;
  }
  if (!("serviceWorker" in navigator)) {
    window.addEventListener("load", () => watchVersion(() => config?.onUpdate?.(null)));
    return;
  }

  window.addEventListener("load", () => {
    const swUrl = `${import.meta.env.BASE_URL}service-worker.js`;

    if (isLocalhost) {
      checkValidServiceWorker(swUrl, config);
      navigator.serviceWorker.ready.then(() => {
        swNote("Cache auf localhost aktiv.");
      });
      return;
    }

    registerValidSW(swUrl, config);
  });
}

/** Ein wartender Service Worker: Läuft diese Seite schon mit der Version, die der Server jetzt ausliefert (sie wurde
 *  nach dem Deploy geladen, nur der Worker war noch alt), übernimmt er still. Sonst ist eine neue Version da (onUpdate).
 *  Die Adresse des Workers (`?v=`) hilft dabei nicht: `registration.update()` holt neue Inhalte unter der alten Adresse. */
export function announceWaiting(registration, pageVersion, config, { read = fetchVersion } = {}) {
  if (!registration?.waiting) return Promise.resolve();
  return (pageVersion ? read() : Promise.resolve(null)).then((serverVersion) => {
    const waiting = registration.waiting;
    if (!waiting) return;
    if (pageVersion && serverVersion === pageVersion) {
      waiting.postMessage({ type: "SKIP_WAITING" });
      return;
    }
    config?.onUpdate?.(registration);
  });
}

function registerValidSW(swUrl, config) {
  let pageVersion = null;
  fetchVersion()
    .then((version) => {
      pageVersion = version;
      const url = version ? `${swUrl}?v=${version}` : swUrl;
      return navigator.serviceWorker.register(url, { updateViaCache: "none" });
    })
    .then((registration) => {
      announceWaiting(registration, pageVersion, config);
      const checkUpdate = () => {
        // Bewusst still: Hintergrund-Update - das nächste Sichtbarwerden der Seite versucht es wieder.
        if (!document.hidden && navigator.onLine) registration.update().catch(() => {});
      };
      window.addEventListener("online", checkUpdate);
      document.addEventListener("visibilitychange", checkUpdate);
      window.setInterval(checkUpdate, CHECK_EVERY_MS);
      registration.onupdatefound = () => {
        const installingWorker = registration.installing;
        if (!installingWorker) return;

        installingWorker.onstatechange = () => {
          if (installingWorker.state !== "installed") return;
          if (navigator.serviceWorker.controller) {
            announceWaiting(registration, pageVersion, config);
          } else {
            config?.onSuccess?.(registration);
          }
        };
      };
    })
    .catch((error) => {
      console.error("TLS service worker registration failed:", error);
    });
}

function checkValidServiceWorker(swUrl, config) {
  fetch(swUrl, { headers: { "Content-Type": "text/javascript" } })
    .then((response) => {
      const contentType = response.headers.get("content-type");
      if (response.status === 404 || (contentType && !contentType.includes("javascript"))) {
        navigator.serviceWorker.ready
          .then((registration) => registration.unregister())
          .then(() => window.location.reload());
        return;
      }
      registerValidSW(swUrl, config);
    })
    .catch(() => {
      swNote("Offline - die App läuft mit dem vorhandenen Cache.");
    });
}
