import { Suspense, useCallback, useEffect, useState } from "react";
import { useAuth } from "@/context/AuthContext";
import { lazyPage } from "@/lib/chunkReload";
import { CALL_OVERLAY, MATCH_CALL_EVENT, claimOverlay, releaseOverlay } from "@/lib/overlayGate";
import { OptionalBoundary } from "@/components/tls/OptionalBoundary";

// Aufruf-Karte der offenen Website (#1164): Die Glocke meldet einen Aufruf über das Ereignis "tls-match-call"
// (lib/matchCallAlert.callEventFrom). Dann steht groß über der Seite, an welche Station es geht und wie lange noch -
// derselbe Countdown wie auf der Matchseite und am TV, nach der Serverzeit. Mit „Töne“ (Profil → Zeremonien-Ton) gongt
// sie einmal, sofern der Browser Ton erlaubt (erst nach einem Klick auf die Seite). Solange sie steht, bleibt der
// Bildschirm an. Zurückgenommen oder gestartet: Die Karte geht von selbst zu.
// Ein Aufruf ist zeitkritisch - er wartet nicht auf den Rundgang oder andere Hinweise, meldet sich aber an, damit die
// anderen warten. Der Hörer hier bleibt klein und sofort da; die Karte (MatchCallAlertCard.jsx) lädt erst beim ersten
// Aufruf.
const MatchCallAlertCard = lazyPage(() => import("./MatchCallAlertCard"), { optional: true });

export function MatchCallAlert() {
  const { user } = useAuth();
  const [card, setCard] = useState(null);
  const close = useCallback(() => setCard(null), []);
  const soundOn = user?.ceremony_sound !== false;

  useEffect(() => {
    const onEvent = (event) => {
      const detail = event.detail || {};
      setCard((current) => {
        if (detail.show) return detail.show;
        return current && (detail.close || []).includes(current.matchId) ? null : current;
      });
    };
    window.addEventListener(MATCH_CALL_EVENT, onEvent);
    return () => window.removeEventListener(MATCH_CALL_EVENT, onEvent);
  }, []);

  // Abgemeldet: kein Aufruf mehr über der Seite.
  useEffect(() => {
    if (!user) setCard(null);
  }, [user]);

  const visible = Boolean(card);
  useEffect(() => {
    if (!visible) return undefined;
    claimOverlay(CALL_OVERLAY);
    return () => releaseOverlay(CALL_OVERLAY);
  }, [visible]);

  if (!card) return null;
  return (
    // Lädt die Karte nicht, bleibt der Aufruf in der Glocke und auf der Matchseite.
    <OptionalBoundary quiet>
      <Suspense fallback={null}>
        <MatchCallAlertCard card={card} onClose={close} soundOn={soundOn} />
      </Suspense>
    </OptionalBoundary>
  );
}
