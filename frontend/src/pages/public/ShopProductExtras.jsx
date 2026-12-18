import { useEffect, useId, useState } from "react";
import { api } from "@/lib/api";
import { blobErrorText, previewCacheKey, sizeChartView } from "@/lib/shopStorefront";

// Rest der Shop-Seiten (#1712): Größentabelle und Vorschau des Druckbilds auf der Produktseite.
// - Größentabelle: Maße in cm aus dem Admin, als echte Tabelle (Kopfzeilen, Beschriftung) hinter einem aufklappbaren
//   Abschnitt - mit Tastatur bedienbar, ohne Bewegung. Die gewählte Größe ist markiert.
// - Vorschau: je Fläche mit Gamertag bzw. Vereinsnummer das Druckbild vom Server (POST, der Name steht im Rumpf, nie in
//   der Adresse), gerendert wie die Bestelldatei. Nach einer kurzen Tipp-Pause neu; der Server drosselt je Konto.

const PREVIEW_DELAY_MS = 450;
const PREVIEW_PX = 360;

export function SizeChart({ chart, selected }) {
  const view = sizeChartView(chart, selected);
  const captionId = useId();
  if (!view) return null;
  return (
    <details className="rounded-sm border border-white/10" data-testid="shop-size-chart">
      <summary className="flex min-h-11 cursor-pointer items-center px-3 tls-type-label text-white focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand">
        Größentabelle (cm)
      </summary>
      <div className="overflow-auto px-3 pb-3">
        <table className="w-full min-w-[16rem] border-collapse tls-type-small" aria-describedby={view.note ? captionId : undefined}>
          <caption className="sr-only">Maße je Größe in Zentimetern</caption>
          <thead>
            <tr>
              <th scope="col" className="py-2 pr-3 text-left text-white/60">Größe</th>
              {view.measures.map((name) => <th key={name} scope="col" className="py-2 pr-3 text-right text-white/60">{name}</th>)}
            </tr>
          </thead>
          <tbody>
            {view.rows.map((row) => (
              <tr key={row.size} className={`border-t border-white/10 ${row.selected ? "text-brand" : "text-white/85"}`}
                aria-current={row.selected ? "true" : undefined} data-testid={`shop-size-row-${row.size}`}>
                <th scope="row" className="py-2 pr-3 text-left font-semibold">{row.size}{row.selected ? <span className="sr-only"> (gewählt)</span> : null}</th>
                {row.cells.map((cell, index) => <td key={view.measures[index]} className="py-2 pr-3 text-right tabular-nums">{cell}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
        {view.note ? <p id={captionId} className="mt-2 tls-type-small text-white/60">{view.note}</p> : null}
      </div>
    </details>
  );
}

// Schnelle Vorschau (#3100): schon gezeichnete Druckbilder dieser Seite bleiben im Speicher - Farbe hin und zurück oder
// derselbe Gamertag noch einmal zeigt sofort das Bild, ohne den Server zu fragen. Höchstens PREVIEW_KEEP Bilder. Der
// Schlüssel trägt den Stempel des Servers (Konto, Produktstand, Vereinsnummer), sonst käme nach einem Kontowechsel oder
// einer Produktänderung ohne Neuladen das alte Bild (#3133).
const PREVIEW_KEEP = 24;
const drawn = new Map();

function remember(key, blob) {
  if (drawn.has(key)) return drawn.get(key);
  const url = URL.createObjectURL(blob);
  drawn.set(key, url);
  while (drawn.size > PREVIEW_KEEP) {
    const [oldest, oldUrl] = drawn.entries().next().value;
    drawn.delete(oldest);
    URL.revokeObjectURL(oldUrl);
  }
  return url;
}

function AreaPreview({ slug, area, color, gamertag, stamp, onResult }) {
  const [state, setState] = useState({ url: "", error: "", loading: true });

  useEffect(() => {
    let live = true;
    const key = previewCacheKey({ slug, area: area.key, color, gamertag, stamp });
    if (drawn.has(key)) {
      setState({ url: drawn.get(key), error: "", loading: false });
      onResult(area.key, "");
      return () => { live = false; };
    }
    setState((prev) => ({ ...prev, loading: true }));
    const timer = window.setTimeout(async () => {
      try {
        const { data } = await api.post(`/shop/products/${encodeURIComponent(slug)}/preview`,
          { placement: area.key, color, gamertag: gamertag.trim() || null }, { responseType: "blob" });
        if (!live) return;
        setState({ url: remember(key, data), error: "", loading: false });
        onResult(area.key, "");
      } catch (exc) {
        const error = await blobErrorText(exc, "Die Vorschau lässt sich gerade nicht laden.");
        if (!live) return;
        setState({ url: "", error, loading: false });
        onResult(area.key, error);
      }
    }, PREVIEW_DELAY_MS);
    return () => {
      live = false;
      window.clearTimeout(timer);
    };
  }, [slug, area.key, color, gamertag, stamp, onResult]);

  return (
    <figure className="space-y-2" data-testid={`shop-preview-${area.key}`}>
      <div className="relative aspect-square w-full max-w-sm overflow-hidden rounded-sm border border-white/10 bg-[#0A0A0A]">
        {state.url ? (
          <img src={state.url} width={PREVIEW_PX} height={PREVIEW_PX} alt={`Druckbild ${area.label}${gamertag.trim() ? ` mit „${gamertag.trim()}“` : ""}`}
            className="h-full w-full object-contain" data-testid={`shop-preview-image-${area.key}`} />
        ) : null}
        {state.loading ? <span className="absolute inset-x-0 bottom-0 bg-black/70 px-2 py-1 tls-type-small text-white/70">Vorschau wird gezeichnet …</span> : null}
      </div>
      <figcaption className="tls-type-small text-white/60">{area.label}{area.number ? " – mit deiner Vereinsnummer, wenn du an der Kasse zustimmst" : ""}</figcaption>
      {state.error ? <p role="alert" className="tls-type-small text-warn" data-testid={`shop-preview-error-${area.key}`}>{state.error}</p> : null}
    </figure>
  );
}

/** Das Druckbild je Fläche mit Gamertag bzw. Nummer. `onResult(key, fehler)` meldet je Fläche, ob es geklappt hat. */
export function PrintPreview({ slug, areas, color, gamertag, stamp, onResult }) {
  if (!areas?.length || !color) return null;
  return (
    <section aria-label="Vorschau des Druckbilds" className="space-y-3" data-testid="shop-print-preview">
      <h2 className="tls-type-label text-white/60">So wird gedruckt</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-1">
        {areas.map((area) => <AreaPreview key={area.key} slug={slug} area={area} color={color} gamertag={gamertag} stamp={stamp} onResult={onResult} />)}
      </div>
    </section>
  );
}
