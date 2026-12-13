import { api } from "@/lib/api";
import { invalidationMatches, subscribeApiInvalidation } from "@/lib/apiInvalidation";

// Ein gemeinsamer Abruf von /settings/public für alle Bausteine einer Seite (#1804). Vorher holten Kopf,
// Logo, Statistik und Seitenrahmen die Einstellungen je einzeln – fünf gleiche Anfragen je Seitenaufruf.
// Gleichzeitige Aufrufe teilen sich eine Anfrage; eine frische Antwort gilt kurz für weitere Aufrufe.
// Meldet der Änderungsstrom „settings“ oder „branding“, ist der Stand sofort veraltet.
export const PUBLIC_SETTINGS_REUSE_MS = 30_000;

let generation = 0;
let inflight = null; // { generation, promise }
let cached = null; // { generation, at, data }

export function markPublicSettingsStale() {
  generation += 1;
  cached = null;
}

subscribeApiInvalidation((event) => {
  if (invalidationMatches(event, ["settings", "branding"])) markPublicSettingsStale();
});

/** Liefert die öffentlichen Einstellungen; höchstens eine Anfrage gleichzeitig. */
export function loadPublicSettings() {
  const now = Date.now();
  if (cached && cached.generation === generation && now - cached.at < PUBLIC_SETTINGS_REUSE_MS) {
    return Promise.resolve(cached.data);
  }
  if (inflight && inflight.generation === generation) return inflight.promise;
  const startedFor = generation;
  const promise = api
    .get("/settings/public")
    .then(({ data }) => {
      const value = data || {};
      if (startedFor === generation) cached = { generation: startedFor, at: Date.now(), data: value };
      return value;
    })
    .finally(() => {
      if (inflight?.promise === promise) inflight = null;
    });
  inflight = { generation: startedFor, promise };
  return promise;
}

/** Nur für Tests: Zwischenspeicher leeren. */
export function resetPublicSettingsForTests() {
  generation = 0;
  inflight = null;
  cached = null;
}
