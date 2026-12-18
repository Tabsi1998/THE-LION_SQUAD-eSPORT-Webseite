import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { Link } from "react-router-dom";
import { ArrowRight, Check, X } from "lucide-react";
import { hilfeThema, hilfePfad } from "@/hilfe";
import { tour, tourSchritte } from "@/hilfe/touren";
import { motionAllowed } from "@/lib/motion";
import { BALLOT_OVERLAY, GUIDE_OVERLAY, claimOverlay, releaseOverlay, useOverlayHeld } from "@/lib/overlayGate";
import "@/components/onboarding/onboarding.css";

// Tour-Ebene „Zeig mir wie“ (#2296) - lädt erst mit dem Klick. Sie sieht aus wie der Rundgang für neue Konten (#2690) und
// nutzt dessen Bausteine (onboarding.css: Abdunkeln, Ring, Karte; Bewegung über die Tokens, mit „Bewegung reduzieren“
// gleitet nichts). Anders als der Rundgang sperrt sie die Seite nicht: Wer den hervorgehobenen Knopf gleich drückt, darf
// das. Escape, das X oder „Fertig“ beenden sie jederzeit. Am Handy steht die Karte unten über der Leiste, am PC unter oder
// über der Stelle. Solange sie offen ist, warten die anderen Erst-Hinweise (lib/overlayGate); eine Abstimmung hat Vorrang -
// dann schließt die Tour.

const DESKTOP = 1024;
const EDGE = 16;
const GAP = 14;
const RING_PAD = 6;
const RING_EDGE = 2;
const CARD_WIDTH = 380;

const clamp = (value, low, high) => Math.min(Math.max(value, low), Math.max(low, high));

function findTarget(ziel) {
  if (!ziel || typeof document === "undefined") return null;
  // Erstes sichtbares Element - eine versteckte Fassung (z. B. nur fürs Handy) zählt nicht.
  return [...document.querySelectorAll(`[data-testid="${ziel}"]`)].find((el) => el.getClientRects().length > 0) || null;
}

/** Der Ring um die Stelle - mit etwas Luft, nie über den Rand des Fensters hinaus. */
export function ringBox(rect, viewport) {
  const left = Math.max(RING_EDGE, rect.left - RING_PAD);
  const top = Math.max(RING_EDGE, rect.top - RING_PAD);
  const right = Math.min(viewport.width - RING_EDGE, rect.right + RING_PAD);
  const bottom = Math.min(viewport.height - RING_EDGE, rect.bottom + RING_PAD);
  return { x: Math.round(left), y: Math.round(top), w: Math.round(Math.max(0, right - left)), h: Math.round(Math.max(0, bottom - top)) };
}

/** Wo die Karte am PC steht: unter der Stelle, sonst darüber; ohne Stelle mittig. Am Handy null - dann gilt das CSS (unten). */
export function cardPlace(rect, viewport, card = { width: CARD_WIDTH, height: 240 }) {
  const { width, height } = viewport;
  if (width < DESKTOP) return null;
  if (!rect) return { x: Math.round(Math.max(EDGE, (width - card.width) / 2)), y: Math.round(Math.max(EDGE, (height - card.height) / 2)) };
  const x = clamp(rect.left + rect.width / 2 - card.width / 2, EDGE, width - card.width - EDGE);
  let y = rect.bottom + RING_PAD + GAP;
  if (y + card.height > height - EDGE) y = Math.max(EDGE, rect.top - RING_PAD - GAP - card.height);
  return { x: Math.round(x), y: Math.round(y) };
}

export default function TourOverlay({ id, onClose }) {
  const def = tour(id);
  const schritte = tourSchritte(def, hilfeThema(def?.thema));
  const [index, setIndex] = useState(0);
  const [dir, setDir] = useState(0);
  const [layout, setLayout] = useState({ ring: null, place: null });
  // Erst nach dem ersten Platz gleitet die Karte von Stelle zu Stelle - sonst flöge sie beim Öffnen aus der Ecke herein.
  const [settled, setSettled] = useState(false);
  const cardRef = useRef(null);
  const nextRef = useRef(null);
  const targetRef = useRef(null);
  const schritt = schritte[index] || null;
  const last = index >= schritte.length - 1;

  const measure = useCallback(() => {
    const viewport = { width: window.innerWidth, height: window.innerHeight };
    const rect = targetRef.current?.isConnected ? targetRef.current.getBoundingClientRect() : null;
    const card = cardRef.current ? { width: cardRef.current.offsetWidth || CARD_WIDTH, height: cardRef.current.offsetHeight || 240 } : undefined;
    setLayout({ ring: rect ? ringBox(rect, viewport) : null, place: cardPlace(rect, viewport, card) });
  }, []);

  // Neuer Schritt: Stelle suchen, in den Blick holen, messen.
  useLayoutEffect(() => {
    const el = findTarget(schritt?.ziel);
    targetRef.current = el;
    if (el && typeof el.scrollIntoView === "function") el.scrollIntoView({ block: "center", behavior: motionAllowed() ? "smooth" : "auto" });
    measure();
  }, [schritt?.ziel, measure]);

  useEffect(() => {
    let frame = 0;
    const schedule = () => {
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(measure);
    };
    window.addEventListener("scroll", schedule, { passive: true, capture: true });
    window.addEventListener("resize", schedule);
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("scroll", schedule, { capture: true });
      window.removeEventListener("resize", schedule);
    };
  }, [measure]);

  useEffect(() => {
    const frame = window.requestAnimationFrame(() => setSettled(true));
    return () => window.cancelAnimationFrame(frame);
  }, []);

  useEffect(() => {
    claimOverlay(GUIDE_OVERLAY);
    return () => releaseOverlay(GUIDE_OVERLAY);
  }, []);

  const ballot = useOverlayHeld(BALLOT_OVERLAY);
  useEffect(() => {
    if (ballot) onClose();
  }, [ballot, onClose]);

  function go(target, direction) {
    setDir(direction);
    setIndex(clamp(target, 0, schritte.length - 1));
  }

  useEffect(() => {
    const onKey = (event) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      } else if (!event.altKey && !event.ctrlKey && !event.metaKey && cardRef.current?.contains(document.activeElement)) {
        // Pfeiltasten blättern, solange der Fokus in der Karte steht.
        if (event.key === "ArrowRight" && !last) go(index + 1, 1);
        else if (event.key === "ArrowLeft" && index > 0) go(index - 1, -1);
      }
    };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  });

  // Fokus auf „Weiter“ - beim Öffnen und bei jedem Schritt; der Titel des Fensters wird dabei vorgelesen.
  useEffect(() => {
    nextRef.current?.focus({ preventScroll: true });
  }, [index]);

  if (!def || !schritt) return null;
  const { ring, place } = layout;
  return createPortal(
    <div className="tls-tour" data-state="open" data-testid="tour-overlay" data-tour={id}>
      <div className="tls-tour__dim" data-on={ring ? "0" : "1"} aria-hidden="true" />
      {ring ? (
        <div className="tls-tour__spot" aria-hidden="true" style={{ width: ring.w, height: ring.h, transform: `translate3d(${ring.x}px, ${ring.y}px, 0)` }}>
          <span key={schritt.id} className="tls-tour__ring" data-on="1" data-testid="tour-highlight" />
        </div>
      ) : null}
      <div className="tls-tour__place" data-settled={settled ? "1" : "0"} style={place ? { transform: `translate3d(${place.x}px, ${place.y}px, 0)` } : undefined}>
        <section ref={cardRef} role="dialog" aria-modal="false" aria-labelledby="tour-title" aria-describedby="tour-text" tabIndex={-1}
          className="tls-tour__card" data-testid="tour-card">
          <div className="flex items-start justify-between gap-3">
            <span className="tls-type-label text-brand" data-testid="tour-count">{def.titel} · {index + 1} von {schritte.length}</span>
            <button type="button" onClick={onClose} aria-label="Tour beenden" data-testid="tour-close"
              className="-mr-3 -mt-3 inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-sm text-white/60 hover:text-white">
              <X className="h-5 w-5" aria-hidden="true" />
            </button>
          </div>
          <div key={schritt.id} className="tls-tour__body" data-dir={String(dir)}>
            <h2 id="tour-title" className="tls-type-card text-white">{schritt.titel}</h2>
            <p id="tour-text" className="mt-1 tls-type-small text-white/75" data-testid="tour-text">{schritt.text}</p>
            {schritt.hinweis ? <p className="mt-2 tls-type-small text-white/55">{schritt.hinweis}</p> : null}
          </div>
          <div className="mt-4 tls-tour__dots" aria-hidden="true">
            {schritte.map((item, at) => (
              <span key={item.id} className="tls-tour__dot" data-state={at < index ? "done" : at === index ? "now" : "next"} />
            ))}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
            <Link to={hilfePfad(def.thema, schritt.id)} target="_blank" rel="noopener" className="tls-hit tls-type-small text-brand underline underline-offset-2">
              In der FAQ lesen
            </Link>
            <div className="flex items-center gap-2">
              {index > 0 ? (
                <button type="button" onClick={() => go(index - 1, -1)} data-testid="tour-back"
                  className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-3 py-2 tls-type-label">Zurück</button>
              ) : null}
              <button ref={nextRef} type="button" onClick={last ? onClose : () => go(index + 1, 1)} data-testid={last ? "tour-done" : "tour-next"}
                className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
                {last ? "Fertig" : "Weiter"}
                {last ? <Check className="h-4 w-4" aria-hidden="true" /> : <ArrowRight className="h-4 w-4" aria-hidden="true" />}
              </button>
            </div>
          </div>
        </section>
      </div>
    </div>,
    document.body,
  );
}
