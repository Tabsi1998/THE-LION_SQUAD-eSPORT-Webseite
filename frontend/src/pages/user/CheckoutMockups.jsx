import { useCallback, useEffect, useRef, useState } from "react";
import { api, formatRequestError } from "@/lib/api";
import { LazyImg } from "@/components/tls/LazyImg";

// Gamertag-Mockup in der Kasse (#1710): je Position mit Gamertag ein Bild von Printful mit dem eigenen Namen. Die Kasse
// fordert es beim Öffnen an und fragt nach, bis alles fertig ist. Ohne fertiges Mockup bestellt der Server nicht – die
// Seite meldet nur, ob alles bereit ist (``onReadyChange``). Was zu sehen ist und was fehlt, sagt der Server.

export const POLL_MS = 5000;
const MAX_POLLS = 120; // zehn Minuten – danach hilft „noch einmal anfordern“

export default function CheckoutMockups({ onReadyChange }) {
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const polls = useRef(0);
  // Für die Anzeige: alle Nachfragen verbraucht (der Ref zählt im Zeitgeber, der State zeigt es an - #3188).
  const [pollsUsed, setPollsUsed] = useState(false);

  const apply = useCallback((data) => {
    setState(data);
    onReadyChange?.(Boolean(data?.ready));
  }, [onReadyChange]);

  const requestAll = useCallback(async () => {
    setBusy(true);
    setError("");
    polls.current = 0;
    setPollsUsed(false);
    try {
      const { data } = await api.post("/shop/checkout/mockups");
      apply(data);
    } catch (exc) {
      setError(formatRequestError(exc, "Die Vorschau lässt sich gerade nicht anfordern."));
    } finally {
      setBusy(false);
    }
  }, [apply]);

  useEffect(() => { requestAll(); }, [requestAll]);

  useEffect(() => {
    if (!state?.pending || polls.current >= MAX_POLLS) return undefined;
    let live = true;
    const timer = setTimeout(async () => {
      polls.current += 1;
      if (polls.current >= MAX_POLLS) setPollsUsed(true);
      try {
        const { data } = await api.get("/shop/checkout/mockups");
        if (live) apply(data);
      } catch (exc) {
        if (live) setError(formatRequestError(exc, "Der Stand der Vorschau lässt sich gerade nicht laden."));
      }
    }, POLL_MS);
    return () => { live = false; clearTimeout(timer); };
  }, [state, apply]);

  const again = (state?.items || []).some((item) => item.state === "failed" || item.state === "missing");

  return (
    <div className="space-y-3" data-testid="checkout-mockups" aria-live="polite">
      <p className="tls-type-small text-quiet">So sieht dein Artikel mit deinem Gamertag aus – erzeugt vom Druckdienst. Ohne diese Vorschau können wir nicht bestellen.</p>
      {!state && !error ? <p className="tls-type-small text-white/60">Vorschau wird angefordert …</p> : null}
      <ul className="space-y-4">
        {(state?.items || []).map((item) => (
          <li key={item.position} className="border border-white/10 rounded-sm p-3 space-y-2" data-testid={`checkout-mockup-${item.position}`} data-state={item.state}>
            <p className="tls-type-body">Position {item.position}: {item.product_title}{item.variant_label ? ` · ${item.variant_label}` : ""}</p>
            {item.images?.length ? (
              <div className="flex flex-wrap gap-3">
                {item.images.map((image) => (
                  <LazyImg key={image.view} src={image.src} srcSet={image.srcset} sizes="160px" width={160}
                    height={Math.round(160 * (image.height || 1) / (image.width || 1))} alt={image.alt} className="w-40 h-auto rounded-sm bg-black/30" />
                ))}
              </div>
            ) : null}
            {item.detail ? <p className={item.state === "failed" || item.state === "unavailable" ? "tls-type-small text-warn" : "tls-type-small text-white/60"}>{item.detail}</p> : null}
          </li>
        ))}
      </ul>
      {error ? <p role="alert" className="tls-type-small text-warn" data-testid="checkout-mockups-error">{error}</p> : null}
      {again || error || (state?.pending && pollsUsed) ? (
        <button type="button" onClick={requestAll} disabled={busy} data-testid="checkout-mockups-again" className="tls-btn tls-btn--secondary min-h-10 px-4 tls-type-label rounded-sm disabled:opacity-40">
          Vorschau noch einmal anfordern
        </button>
      ) : null}
    </div>
  );
}
