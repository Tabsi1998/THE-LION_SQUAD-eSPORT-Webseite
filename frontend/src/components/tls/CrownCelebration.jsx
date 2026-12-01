import { Suspense, useCallback, useEffect, useState } from "react";
import { lazyPage } from "@/lib/chunkReload";
import { CROWN_OVERLAY, claimOverlay, releaseOverlay, useTourOpen } from "@/lib/overlayGate";
import { OptionalBoundary } from "@/components/tls/OptionalBoundary";

// Kronen-Feier: Die Glocke meldet eine eroberte Krone über das Ereignis "tls-crown-celebration". Der Hörer bleibt
// klein und sofort da, damit kein Ereignis verloren geht; die Feier selbst (CrownCelebrationCard.jsx mit Kronen-Grafik
// und Konfetti) lädt erst mit dem ersten Ereignis (#936).
const CrownCelebrationCard = lazyPage(() => import("./CrownCelebrationCard"), { optional: true });

export function CrownCelebration() {
  const [event, setEvent] = useState(null);
  const close = useCallback(() => setEvent(null), []);
  // Nie zugleich mit dem Rundgang (#2690): Läuft er, hält die Feier ihr Ereignis zurück und kommt danach. Ihre zehn
  // Sekunden laufen erst, wenn sie zu sehen ist; solange sie steht, wartet der Rundgang (lib/overlayGate).
  const tourOpen = useTourOpen();
  const visible = Boolean(event) && !tourOpen;

  useEffect(() => {
    const onEvent = (e) => setEvent(e.detail || {});
    window.addEventListener("tls-crown-celebration", onEvent);
    return () => window.removeEventListener("tls-crown-celebration", onEvent);
  }, []);

  useEffect(() => {
    if (!visible) return undefined;
    claimOverlay(CROWN_OVERLAY);
    return () => releaseOverlay(CROWN_OVERLAY);
  }, [visible]);

  useEffect(() => {
    if (!visible) return undefined;
    const timer = setTimeout(() => setEvent(null), 10000);
    return () => clearTimeout(timer);
  }, [visible, event]);

  if (!visible) return null;
  return (
    // Lädt die Feier nicht, fehlt nur sie (#936).
    <OptionalBoundary quiet>
      <Suspense fallback={null}>
        <CrownCelebrationCard event={event} onClose={close} />
      </Suspense>
    </OptionalBoundary>
  );
}
