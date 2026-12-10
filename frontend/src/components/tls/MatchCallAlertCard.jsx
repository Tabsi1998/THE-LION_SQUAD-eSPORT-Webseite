import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BellRing } from "lucide-react";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { callRingShare } from "@/lib/matchCallAlert";
import { countdown } from "@/lib/tvCalls";
import { createGong, pageActivated } from "@/lib/tvGong";
import { keepScreenAwake } from "@/lib/wakeLock";
import { serverNow } from "@/seasons/clock";
import { useSeason } from "@/seasons/SeasonContext";

// Die Aufruf-Karte selbst (#1164): Station, Countdown-Ring nach der Serverzeit, Gong und Wach-Sperre. Sie lädt erst mit
// dem ersten Aufruf (MatchCallAlert.jsx) - beim Start der öffentlichen Seiten braucht sie niemand (Bundle-Budget, #936).

const RADIUS = 44;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

// Kurze Stationen wie „PC 3“ sind die wichtigste Angabe - sie brechen nie in „PC / 3“ um. Lange Namen dürfen umbrechen.
const STATION_NOWRAP_MAX = 16;

function Station({ text }) {
  if (String(text).length > STATION_NOWRAP_MAX) return text;
  return <span className="whitespace-nowrap">{text}</span>;
}

// Ein Ton-Baukasten für alle Aufrufe der Seite: Browser begrenzen die Zahl offener AudioContexts, und ein neuer je Karte
// bliebe offen, bis die Seite zugeht.
let sharedGong = null;
function callGong() {
  if (!sharedGong) sharedGong = createGong();
  return sharedGong;
}

function CallCard({ card, onClose }) {
  const { serverOffset } = useSeason();
  const [tick, setTick] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setTick(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, []);
  const now = serverNow(serverOffset, tick);
  const left = countdown(card.dueAt, now);
  const share = callRingShare(card, now);
  const boxRef = useModalBehavior(true, onClose);

  return (
    // Im Querformat am Handy (740×360) ist die Karte höher als das Bild: Die Fläche scrollt, die Karte steht oben statt
    // abgeschnitten in der Mitte (min-h-full + items-center zentriert nur, solange Platz ist).
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions -- Escape und „Verstanden“ schließen; der Klick daneben ist nur eine Maus-Abkürzung.
    <div
      className="fixed inset-0 z-[90] overflow-y-auto overscroll-contain bg-black/80"
      role="alertdialog"
      aria-modal="true"
      aria-labelledby="match-call-alert-title"
      aria-describedby="match-call-alert-body"
      data-testid="match-call-alert"
      onClick={onClose}
    >
      <div className="flex min-h-full items-center justify-center p-4" data-testid="match-call-alert-scroll">
        {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions -- fängt nur den Klick ab, damit er die Karte nicht schließt */}
        <div
          ref={boxRef}
          tabIndex={-1}
          className="w-full max-w-md rounded-sm border border-brand/60 bg-[#0A0A0A] px-5 py-6 text-center shadow-[0_0_60px_rgba(35,170,225,0.25)] focus:outline-none sm:px-8 [@media(max-height:480px)]:py-4"
          onClick={(event) => event.stopPropagation()}
        >
          <div className="tls-type-label text-brand inline-flex items-center gap-2"><BellRing className="h-4 w-4" aria-hidden="true" /> Aufruf</div>
          <h2 id="match-call-alert-title" className="mt-2 tls-type-title text-white [overflow-wrap:anywhere]" data-testid="match-call-alert-station">
            Du bist dran: <Station text={card.station} />
          </h2>
          <div className="relative mx-auto mt-6 h-40 w-40 [@media(max-height:480px)]:mt-3 [@media(max-height:480px)]:h-24 [@media(max-height:480px)]:w-24" data-testid="match-call-alert-countdown" data-done={left.done ? "1" : undefined}>
            <svg viewBox="0 0 100 100" className="h-full w-full -rotate-90" aria-hidden="true">
              <circle cx="50" cy="50" r={RADIUS} fill="none" stroke="rgba(255,255,255,0.12)" strokeWidth="6" />
              <circle
                cx="50" cy="50" r={RADIUS} fill="none" stroke="currentColor" strokeWidth="6" strokeLinecap="round"
                className="text-brand"
                style={{ strokeDasharray: CIRCUMFERENCE, strokeDashoffset: CIRCUMFERENCE * (1 - share) }}
              />
            </svg>
            <div className="absolute inset-0 flex flex-col items-center justify-center" aria-live="off">
              {left.seconds === null ? (
                <span className="tls-type-card text-white">Jetzt</span>
              ) : left.done ? (
                <span className="tls-type-card text-brand">Los</span>
              ) : (
                <>
                  <span className="tls-type-label text-white/55">noch</span>
                  <span className="tls-type-title tls-type-num text-white" data-testid="match-call-alert-clock">{left.text}</span>
                </>
              )}
            </div>
          </div>
          <p className="mt-4 tls-type-card text-white" data-testid="match-call-alert-go">
            {left.done ? "Jetzt geht es los" : "Bitte jetzt zur Station"}
          </p>
          {card.body ? <p id="match-call-alert-body" className="mt-2 text-white/70 [overflow-wrap:anywhere]">{card.body}</p> : null}
          <div className="mt-6 flex flex-col gap-2 sm:flex-row sm:justify-center [@media(max-height:480px)]:mt-4">
            <Link to={card.url} onClick={onClose} className="tls-btn tls-btn--primary min-h-11 px-5 py-2.5 rounded-sm tls-type-label inline-flex items-center justify-center" data-testid="match-call-alert-open">
              Zum Spiel
            </Link>
            <button type="button" onClick={onClose} className="tls-btn tls-btn--secondary min-h-11 px-5 py-2.5 rounded-sm tls-type-label" data-testid="match-call-alert-close">
              Verstanden
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function MatchCallAlertCard({ card, onClose, soundOn }) {
  const gong = callGong();

  // Solange die Karte steht, bleibt der Bildschirm an.
  useEffect(() => keepScreenAwake(), []);

  // Einmal gongen je Aufruf - nur mit Ton und wenn der Browser es nach einem Klick auf die Seite erlaubt.
  useEffect(() => {
    if (!soundOn || !gong.supported || !pageActivated()) return;
    gong.unlock().then((ok) => {
      if (ok) gong.play();
    });
  }, [card.id, soundOn, gong]);

  return <CallCard key={card.id} card={card} onClose={onClose} />;
}
