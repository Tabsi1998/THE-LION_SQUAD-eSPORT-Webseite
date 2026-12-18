import { activeSites, siteLabel, siteTimeLine } from "@/lib/eventSites";

// „Komme nur zu …“ (#2636): Die Anmeldung gilt für das ganze Event; wer will, wählt einzelne Standorte ab. Begleitpersonen
// folgen der Auswahl. Über die Pläne eines Standorts stimmt nur ab, wer dort dabei ist. Ein Standort bleibt immer gewählt.
// Nur bei mindestens zwei Standorten, die stattfinden - sonst gibt es nichts zu wählen.

/** Zeigt das Formular die Auswahl? */
export function offersSiteChoice(event) {
  return activeSites(event?.locations).length >= 2;
}

/**
 * Was als `skipped_locations` an den Server geht: nur Standorte, die gerade stattfinden. Gibt es keine Auswahl mehr (nach
 * einer Absage nur noch ein Standort) oder bliebe keiner übrig, gilt die Anmeldung für alle - leere Liste. Sonst lehnte
 * der Server eine Auswahl ab, die das Formular gar nicht mehr zeigt.
 */
export function skippedPayload(event, skipped) {
  if (!offersSiteChoice(event)) return [];
  const active = activeSites(event?.locations).map((site) => site.key).filter(Boolean);
  const kept = (skipped || []).filter((key) => active.includes(key));
  return kept.length >= active.length ? [] : kept;
}

export function EventSiteChoice({ event, skipped = [], onChange, testId = "event-site-choice", disabled = false }) {
  const sites = activeSites(event?.locations);
  if (sites.length < 2) return null;
  const out = new Set(skipped);
  const chosen = sites.filter((site) => !out.has(site.key));
  const toggle = (key, on) => {
    const next = new Set(out);
    if (on) next.delete(key);
    else next.add(key);
    // Mindestens einer bleibt: den letzten gewählten Standort abzuwählen geht nicht.
    if (sites.every((site) => next.has(site.key))) return;
    onChange(sites.filter((site) => next.has(site.key)).map((site) => site.key));
  };
  return (
    <fieldset className="border border-white/10 rounded-sm p-3" data-testid={testId} disabled={disabled}>
      <legend className="tls-type-label text-white/50 px-1">Wo bist du dabei?</legend>
      <p className="tls-type-small text-white/55 mb-1">Die Anmeldung gilt für das ganze Event. Kommst du nur zu einem Teil, nimm den Haken weg – deine Begleitung zählt mit dir.</p>
      {sites.map((site, index) => {
        const on = !out.has(site.key);
        const last = on && chosen.length === 1;
        return (
          <label key={site.key} className={`flex min-h-11 items-center gap-2 tls-type-small py-1 ${last ? "opacity-70" : ""}`}>
            <input type="checkbox" checked={on} disabled={last || disabled} onChange={(ev) => toggle(site.key, ev.target.checked)} data-testid={`${testId}-${site.key}`} />
            <span className="min-w-0 wrap-break-word">
              <span className="font-bold text-white">{siteLabel(site, index)}</span>
              {siteTimeLine(site) ? <span className="text-white/50"> · {siteTimeLine(site)}</span> : null}
            </span>
          </label>
        );
      })}
    </fieldset>
  );
}

export default EventSiteChoice;
