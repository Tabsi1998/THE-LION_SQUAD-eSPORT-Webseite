import { useCallback, useEffect, useInsertionEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from "react";
import { ArrowRight, Check } from "lucide-react";
import { toast } from "sonner";
import { useOptionalAuth } from "@/context/AuthContext";
import { useCookieConsent } from "@/components/tls/CookieConsent";
import { ceremonyQueue } from "@/components/achievements/ceremony/queue";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { MOTION, motionAllowed } from "@/lib/motion";
import { BALLOT_OVERLAY, TOUR_OVERLAY, claimOverlay, overlayBusy, releaseOverlay, useOverlayHeld, useOverlays } from "@/lib/overlayGate";
import { finishOnboarding, markOnboardingSeen, onboardingFields } from "@/lib/onboarding";
import { TOUR_KEYS, TOUR_STEPS, findTarget } from "./steps";
import "./onboarding.css";

// Der Rundgang selbst (#2690) - lädt erst, wenn er kommt; wann das ist, entscheidet OnboardingHost.
//
// Nie zwei Fenster zugleich: Er wartet, bis die Cookie-Wahl getroffen ist, keine Zeremonie läuft, kein anderer Erst-Hinweis
// (Abo-Hinweis, Push-Frage, Kronen-Feier - lib/overlayGate) und kein anderes Fenster (aria-modal) offen ist - dann noch
// einen Augenblick, damit die Seite steht. Solange er läuft, warten die anderen. Nur eine Abstimmung hat Vorrang: Für sie
// pausiert er und kommt danach beim selben Schritt wieder.
//
// Ein Fenster mit Fokus (useModalBehavior): Escape überspringt, Tab bleibt darin, der Rest der Seite ist gesperrt. Je Schritt
// leuchtet der Bereich auf (Ring mit Abdunkelung drumherum), am PC steht die Karte daneben, am Handy über der Leiste unten -
// so verdeckt sie weder die Leiste noch die Kopfzeile. Bewegt wird nur über transform und opacity; mit „Bewegung reduzieren“
// gleitet nichts (onboarding.css).

export const AWARDED_EVENT = "tls:achievements-awarded";
export const SETTLE_MS = 600;
const DESKTOP = "(min-width: 1024px)";
const EDGE = 16;
const GAP = 14;
const RING_PAD = 6;
const RING_EDGE = 2;

const clamp = (value, low, high) => Math.min(Math.max(value, low), Math.max(low, high));

function foreignModalOpen() {
  return typeof document !== "undefined" && Boolean(document.querySelector('[aria-modal="true"]'));
}

function isDesktop() {
  if (typeof window === "undefined") return true;
  try {
    return window.matchMedia(DESKTOP).matches;
  } catch {
    return window.innerWidth >= 1024;
  }
}

/** Ist gerade frei für den Rundgang? Cookie-Wahl getroffen, keine Zeremonie, kein anderer Hinweis, kein offenes Fenster. */
function useFreeToShow(active) {
  const { hasChoice } = useCookieConsent();
  useOverlays();
  const ceremony = useSyncExternalStore(ceremonyQueue.subscribe, ceremonyQueue.getCurrent, () => null);
  const [noModal, setNoModal] = useState(() => !foreignModalOpen());
  useEffect(() => {
    if (!active) return undefined;
    const check = () => setNoModal(!foreignModalOpen());
    check();
    const timer = window.setInterval(check, 500);
    return () => window.clearInterval(timer);
  }, [active]);
  return Boolean(hasChoice && !ceremony && !overlayBusy(TOUR_OVERLAY) && noModal);
}

/** Der Ring um einen Bereich - mit etwas Luft, aber nie über den Rand des Fensters hinaus (Review N4): Er zeichnet seinen
 *  Strich `RING_EDGE` px außen herum, so bleibt er auch an Kopfzeile und unterer Leiste ganz zu sehen. */
function ringBox(rect, width, height) {
  const left = Math.max(RING_EDGE, rect.left - RING_PAD);
  const top = Math.max(RING_EDGE, rect.top - RING_PAD);
  const right = Math.min(width - RING_EDGE, rect.right + RING_PAD);
  const bottom = Math.min(height - RING_EDGE, rect.bottom + RING_PAD);
  return { x: Math.round(left), y: Math.round(top), w: Math.round(Math.max(0, right - left)), h: Math.round(Math.max(0, bottom - top)) };
}

function sameLayout(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** Wo Ring, Karte und Spitze stehen - aus dem Ziel des Schritts, der Fenstergröße und der Größe der Karte. */
function computeLayout(step, card) {
  const width = window.innerWidth;
  const height = window.innerHeight;
  const desktop = isDesktop();
  const target = findTarget(step);
  const rect = target?.getBoundingClientRect() || null;
  const ring = rect ? ringBox(rect, width, height) : null;
  const cardWidth = card?.offsetWidth || 380;
  const cardHeight = card?.offsetHeight || 240;
  let place = null;
  let caret = null;
  if (desktop) {
    if (rect) {
      const x = clamp(rect.left + rect.width / 2 - cardWidth / 2, EDGE, width - cardWidth - EDGE);
      let y = rect.bottom + RING_PAD + GAP;
      let side = "top";
      if (y + cardHeight > height - EDGE) {
        y = Math.max(EDGE, rect.top - RING_PAD - GAP - cardHeight);
        side = "bottom";
      }
      place = { x: Math.round(x), y: Math.round(y) };
      caret = { side, x: Math.round(clamp(rect.left + rect.width / 2 - x, 22, cardWidth - 22)) };
    } else {
      place = { x: Math.round(Math.max(EDGE, (width - cardWidth) / 2)), y: Math.round(Math.max(EDGE, (height - cardHeight) / 2)) };
    }
  } else if (rect && card) {
    // Am Handy steht die Karte fest über der Leiste - die Spitze zeigt zum Ziel darunter oder darüber.
    const box = card.getBoundingClientRect();
    const below = rect.top + rect.height / 2 > box.top + box.height / 2;
    caret = { side: below ? "bottom" : "top", x: Math.round(clamp(rect.left + rect.width / 2 - box.left, 22, box.width - 22)) };
  }
  return { desktop, ring, place, caret };
}

export function OnboardingTour({ onClose, returnTo = null }) {
  const auth = useOptionalAuth();
  const setUser = auth?.setUser;
  const [open, setOpen] = useState(false);
  const free = useFreeToShow(!open);
  const [index, setIndex] = useState(0);
  const [dir, setDir] = useState(0);
  // Gehen: „close“ schließt (überspringen oder fertig), „pause“ macht Platz für eine Abstimmung und kommt danach wieder.
  const [leaving, setLeaving] = useState(null);
  const [busy, setBusy] = useState(false);
  const [layout, setLayout] = useState(null);
  const [rings, setRings] = useState({});
  const [settled, setSettled] = useState(false);
  const [announce, setAnnounce] = useState("");
  const cardRef = useRef(null);
  const nextRef = useRef(null);
  const step = TOUR_STEPS[index];
  const last = index === TOUR_STEPS.length - 1;

  // Warten, bis frei ist - dann noch einen Augenblick, damit die Seite nach der Anmeldung steht.
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (open || !free) return undefined;
    const timer = window.setTimeout(() => {
      // Kam in diesem Augenblick doch etwas dazwischen, wartet er weiter und schaut gleich noch einmal.
      if (overlayBusy(TOUR_OVERLAY) || foreignModalOpen() || ceremonyQueue.getCurrent()) {
        setAttempt((value) => value + 1);
        return;
      }
      claimOverlay(TOUR_OVERLAY);
      setOpen(true);
    }, SETTLE_MS);
    return () => window.clearTimeout(timer);
  }, [open, free, attempt]);

  useEffect(() => () => releaseOverlay(TOUR_OVERLAY), []);

  // Erschienen: Der Server merkt es sich, von selbst kommt der Rundgang danach nicht mehr - auf keinem Gerät. Nach einer
  // Pause (Abstimmung) nicht noch einmal.
  const seenSent = useRef(false);
  useEffect(() => {
    if (!open || seenSent.current) return;
    seenSent.current = true;
    markOnboardingSeen()
      .then((data) => setUser?.((current) => (current ? { ...current, ...onboardingFields(data) } : current)))
      // Bewusst still: Geht das Merken schief, kommt der Rundgang beim nächsten Mal eben noch einmal.
      .catch(() => null);
  }, [open, setUser]);

  const close = useCallback(() => {
    if (leaving) return;
    setLeaving("close");
    window.setTimeout(() => {
      releaseOverlay(TOUR_OVERLAY);
      onClose?.();
    }, motionAllowed() ? MOTION.fast : 0);
  }, [leaving, onClose]);

  // Eine Abstimmung (#844) hat Vorrang: Der Rundgang blendet aus, ohne Abschluss, und gibt den Platz frei (erst dann
  // erscheint sie). Der Schritt bleibt; ist die Abstimmung zu, kommt er beim selben Schritt wieder (Warten oben).
  const ballotWaiting = useOverlayHeld(BALLOT_OVERLAY);
  const pauseTimer = useRef(0);
  useEffect(() => () => window.clearTimeout(pauseTimer.current), []);
  useEffect(() => {
    if (!open || leaving || busy || !ballotWaiting) return;
    setLeaving("pause");
    // Der Zeitgeber läuft zu Ende, auch wenn die Abstimmung inzwischen weg ist - der Rundgang kommt dann gleich wieder.
    pauseTimer.current = window.setTimeout(() => {
      setOpen(false);
      setLeaving(null);
      setSettled(false);
      releaseOverlay(TOUR_OVERLAY);
    }, motionAllowed() ? MOTION.fast : 0);
  }, [open, leaving, busy, ballotWaiting]);

  const skip = useCallback(() => { if (!busy) close(); }, [busy, close]);
  const modalRef = useModalBehavior(open, skip);

  // Fokus danach (Review N5): useModalBehavior (oben, räumt zuerst auf) gibt ihn dem Auslöser zurück. Ist der weg - der
  // Hinweis in Mein Bereich verschwindet, sobald der Rundgang erschienen ist -, landet er auf einem sinnvollen Ziel: dem,
  // das der Start mitgibt, sonst der Überschrift von Mein Bereich oder dem Inhalt der Seite - nie auf <body>.
  // Wie useLatestRef, aber als eigener useRef: der Aufräumer liest bewusst den neuesten Wert (#3188).
  const returnRef = useRef(returnTo);
  useInsertionEffect(() => {
    returnRef.current = returnTo;
  });
  useEffect(() => {
    if (!open) return undefined;
    return () => {
      const active = document.activeElement;
      if (active && active !== document.body && active.isConnected) return;
      const target = returnRef.current?.() || document.querySelector("[data-mein-bereich-titel]") || document.getElementById("main-content");
      target?.focus?.({ preventScroll: true });
    };
  }, [open]);

  const measure = useCallback(() => {
    if (!open) return;
    const next = computeLayout(step, cardRef.current);
    setLayout((current) => (sameLayout(current, next) ? current : next));
    if (next.ring) setRings((current) => (sameLayout(current[step.key], next.ring) ? current : { ...current, [step.key]: next.ring }));
  }, [open, step]);

  useLayoutEffect(() => { measure(); }, [measure, index]);

  // Erst nach dem ersten Platz gleitet die Karte - sonst flöge sie beim Erscheinen aus der Ecke herein.
  useEffect(() => {
    if (!open || settled || !layout) return undefined;
    const frame = window.requestAnimationFrame(() => setSettled(true));
    return () => window.cancelAnimationFrame(frame);
  }, [open, settled, layout]);

  // Solange der Rundgang offen ist, steht die Seite still (Review N3): Beim Scrollen wird die Kopfzeile flacher und der Ring
  // säße daneben. Gesperrt über ein Merkmal an <html> (onboarding.css) - die Bildlaufleiste behält ihren Platz.
  // Beim Gehen ist sie sofort wieder frei.
  const locked = open && !leaving;
  useEffect(() => {
    if (!locked) return undefined;
    const root = document.documentElement;
    root.setAttribute("data-tour-open", "");
    return () => root.removeAttribute("data-tour-open");
  }, [locked]);

  // Neu messen bei Größenänderung, Scrollen (falls doch) und wenn Kopfzeile, untere Leiste oder Ziel sich noch setzen: Die
  // Kopfzeile wird beim Scrollen flacher (Übergang) - erst an dessen Ende stimmt die Lage.
  useEffect(() => {
    if (!open) return undefined;
    let frame = 0;
    const schedule = () => {
      window.cancelAnimationFrame(frame);
      frame = window.requestAnimationFrame(measure);
    };
    window.addEventListener("resize", schedule);
    window.addEventListener("scroll", schedule, { passive: true });
    const header = document.querySelector('[data-testid="site-header"]');
    header?.addEventListener("transitionend", schedule);
    const observer = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(schedule);
    [header, document.querySelector('[data-testid="bottom-nav"]'), findTarget(step)].forEach((node) => { if (node) observer?.observe(node); });
    return () => {
      window.cancelAnimationFrame(frame);
      window.removeEventListener("resize", schedule);
      window.removeEventListener("scroll", schedule);
      header?.removeEventListener("transitionend", schedule);
      observer?.disconnect();
    };
  }, [open, measure, step]);

  // Fokus auf „Weiter“ - Vorleseprogramme nennen dabei den Namen des Fensters (Titel des Schritts).
  useEffect(() => {
    if (open) nextRef.current?.focus();
  }, [open]);

  const go = useCallback((target, direction) => {
    const bounded = clamp(target, 0, TOUR_STEPS.length - 1);
    setDir(direction);
    setIndex(bounded);
    const next = TOUR_STEPS[bounded];
    setAnnounce(`Schritt ${bounded + 1} von ${TOUR_STEPS.length}: ${next.title}. ${next.text}`);
  }, []);

  // „Zurück“ verschwindet auf dem ersten Schritt: Fiele der Fokus dabei aus dem Rundgang, steht er sofort wieder auf „Weiter“
  // - noch vor dem nächsten Tastendruck.
  const shownIndex = useRef(index);
  useLayoutEffect(() => {
    if (shownIndex.current === index) return;
    shownIndex.current = index;
    if (!cardRef.current?.contains(document.activeElement)) nextRef.current?.focus();
  }, [index]);

  const finish = useCallback(async () => {
    setBusy(true);
    try {
      const data = await finishOnboarding(TOUR_KEYS);
      setUser?.((current) => (current ? { ...current, ...onboardingFields(data) } : current));
      const count = Number(data?.newly_awarded) || 0;
      if (count > 0) window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count, source: "onboarding" } }));
      else toast.success("Rundgang beendet.", { description: "Wiederholen kannst du ihn jederzeit unter Einstellungen → Profil → Grunddaten." });
      setBusy(false);
      close();
    } catch {
      setBusy(false);
      toast.error("Das hat nicht geklappt. Versuch es noch einmal.");
    }
  }, [close, setUser]);

  const forward = useCallback(() => {
    if (busy) return;
    if (last) void finish();
    else go(index + 1, 1);
  }, [busy, last, finish, go, index]);
  const backward = useCallback(() => { if (!busy && index > 0) go(index - 1, -1); }, [busy, index, go]);

  // Pfeiltasten blättern - nur, solange der Fokus im Rundgang steht; der letzte Schritt schließt nur über „Fertig“ ab.
  useEffect(() => {
    if (!open) return undefined;
    const onKeyDown = (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey || !cardRef.current?.contains(document.activeElement)) return;
      if (event.key === "ArrowRight" && !last) {
        event.preventDefault();
        forward();
      } else if (event.key === "ArrowLeft") {
        event.preventDefault();
        backward();
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, last, forward, backward]);

  if (!open) return null;
  const Icon = step.icon;
  const ring = layout?.ring ? rings[step.key] : null;
  const placeStyle = layout?.desktop && layout.place ? { transform: `translate3d(${layout.place.x}px, ${layout.place.y}px, 0)` } : undefined;
  const caret = layout?.caret;
  return (
    <div className="tls-tour" data-state={leaving ? "closing" : "open"} data-testid="onboarding-tour" data-step={step.key}>
      <div className="tls-tour__dim" data-on={ring ? "0" : "1"} aria-hidden="true" />
      {TOUR_STEPS.filter((item) => rings[item.key]).map((item) => {
        const box = rings[item.key];
        return (
          <div key={item.key} className="tls-tour__spot" aria-hidden="true" style={{ width: box.w, height: box.h, transform: `translate3d(${box.x}px, ${box.y}px, 0)` }}>
            <span className="tls-tour__ring" data-on={item.key === step.key && ring ? "1" : "0"} data-testid={item.key === step.key && ring ? "onboarding-ring" : undefined} />
          </div>
        );
      })}
      <div className="tls-tour__place" data-settled={settled ? "1" : "0"} style={placeStyle}>
        <section
          ref={(node) => { cardRef.current = node; modalRef.current = node; }}
          role="dialog"
          aria-modal="true"
          aria-labelledby="onboarding-title"
          aria-describedby="onboarding-text"
          tabIndex={-1}
          className="tls-tour__card"
          data-testid="onboarding-card"
        >
          <div className="flex items-center justify-between gap-3">
            <span className="tls-type-label text-brand">Rundgang</span>
            <span className="tls-type-small text-white/55 tabular-nums" data-testid="onboarding-progress">{index + 1} von {TOUR_STEPS.length}</span>
          </div>
          <div key={step.key} className="tls-tour__body" data-dir={String(dir)}>
            <div className="mt-3 flex items-start gap-3">
              <span className="tls-tour__icon" aria-hidden="true"><Icon className="w-5 h-5" /></span>
              <div className="min-w-0">
                <h2 id="onboarding-title" className="tls-type-card text-white" data-testid="onboarding-title">{step.title}</h2>
                <p id="onboarding-text" className="mt-1 tls-type-small text-white/70">{step.text}</p>
              </div>
            </div>
            <div className="mt-3 tls-tour__way" data-testid="onboarding-way">
              <span className="tls-type-small text-white/45">So kommst du hin:</span>
              <ol className="mt-1 flex flex-wrap items-center gap-x-1 gap-y-1 tls-type-small text-white/85">
                {step.path.map((part, at) => (
                  <li key={part} className="inline-flex items-center gap-1">
                    {at > 0 ? <span aria-hidden="true" className="text-white/35">›</span> : null}
                    <span className="tls-tour__crumb">{part}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
          <div className="mt-4 tls-tour__dots" aria-hidden="true">
            {TOUR_STEPS.map((item, at) => (
              <span key={item.key} className="tls-tour__dot" data-state={at < index ? "done" : at === index ? "now" : "next"} />
            ))}
          </div>
          <div className="mt-4 flex items-center justify-between gap-2">
            <button type="button" onClick={skip} disabled={busy} data-testid="onboarding-skip" className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center px-3 py-2 rounded-sm tls-type-label">
              Überspringen
            </button>
            <div className="flex items-center gap-2">
              {index > 0 ? (
                <button type="button" onClick={backward} disabled={busy} data-testid="onboarding-back" className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center px-3 py-2 rounded-sm tls-type-label">
                  Zurück
                </button>
              ) : null}
              <button ref={nextRef} type="button" onClick={forward} disabled={busy} aria-busy={busy || undefined} data-testid={last ? "onboarding-finish" : "onboarding-next"} className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-4 py-2 rounded-sm tls-type-label">
                {last ? (busy ? "Einen Moment …" : "Fertig") : "Weiter"}
                {last ? <Check className="w-4 h-4" aria-hidden="true" /> : <ArrowRight className="w-4 h-4" aria-hidden="true" />}
              </button>
            </div>
          </div>
          <p className="sr-only" aria-live="polite" data-testid="onboarding-announce">{announce}</p>
        </section>
        {/* Die Spitze neben der Karte, nicht in ihr: Die Karte scrollt bei wenig Höhe und schnitte sie sonst ab (Review M2). */}
        {caret ? <span className="tls-tour__caret" data-side={caret.side} style={{ transform: `translateX(${caret.x - 6}px) rotate(45deg)` }} aria-hidden="true" /> : null}
      </div>
    </div>
  );
}
