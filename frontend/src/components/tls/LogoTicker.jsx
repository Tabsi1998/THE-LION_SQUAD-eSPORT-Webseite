/**
 * LogoTicker — ein nahtloses Logo-Laufband (#968), gemeinsam für Sponsoren und Partner.
 * Bekommt fertige Einträge (Name, Logo, Ziel) und die Kastengröße; läuft erst ab `minForMarquee`
 * Logos, darunter stehen sie zentriert. Hover und Tastaturfokus halten an, „Bewegung reduzieren“ auch (index.css).
 * Jedes Logo ist genau einmal ein Ziel (#937): die nahtlose Kopie ist Deko - ohne Tab-Stopp und für Vorleseprogramme
 * verborgen.
 * Das Band ist endlos und lückenlos: Passen alle Logos in die Breite, wiederholt sich die Runde, bis sie das Band füllt.
 * Auf breiten Bildschirmen steht ein Logo dann mehrfach im Bild, das ist gewollt (Fabian, 28.12.2026, löst TAB-745 ab).
 * Mit „Bewegung reduzieren“ stehen die Logos zentriert und einmal, wenn alle hineinpassen.
 */
import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { resolveMediaUrl } from "@/lib/api";
import { SmartLogo } from "@/components/tls/SmartLogo";
import { useReducedMotion } from "@/hooks/useLiveChanges";

export function marqueeDuration(itemCount, secondsPerItem, minSeconds) {
  return Math.max(minSeconds, itemCount * secondsPerItem);
}

const MASK = "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)";

// Seitenrand der stillen Reihe (px-4 links und rechts): so breit darf eine Runde höchstens sein, um still zu stehen.
const STILL_PADDING = 32;

// Breite einer Runde: die Kästen haben feste Breiten (boxClassFor), dazu die Abstände dazwischen. Gemessen an der
// ersten Gruppe bzw. der stillen Reihe - beide haben dieselben Kästen und Abstände, also kippt die Entscheidung nicht hin
// und her. Ohne Layout (Tests, noch nicht im Bild) gibt es keine Breite: dann `null`, das Band bleibt bei der Anzahl.
function measureRound(band, row, count) {
  const bandWidth = band?.clientWidth || 0;
  const logos = row ? [...row.children].filter((child) => child.title).slice(0, count) : [];
  if (!bandWidth || !logos.length) return null;
  const gap = Number.parseFloat(window.getComputedStyle(row).columnGap) || 0;
  const widths = logos.map((logo) => logo.offsetWidth);
  return { bandWidth, gap, roundWidth: widths.reduce((sum, width) => sum + width, 0) + gap * (logos.length - 1) };
}

/**
 * Passt eine Runde Logos ins Band? `bandRef` an das Band, `rowRef` an die Reihe mit einer Runde (still: die Reihe,
 * laufend: die erste Gruppe). `true`/`false` nach Messung, `null` ohne Layout. Misst neu, wenn sich die Breite ändert.
 * `round` sind die Maße dazu (Band, Runde, Abstand).
 */
export function useBandFit(count, padding = 0) {
  const bandRef = useRef(null);
  const rowRef = useRef(null);
  const [round, setRound] = useState(null);
  const measure = useCallback(() => setRound(measureRound(bandRef.current, rowRef.current, count)), [count]);
  useLayoutEffect(() => {
    measure();
    if (typeof window.ResizeObserver !== "function") return undefined;
    const observer = new window.ResizeObserver(() => measure());
    if (bandRef.current) observer.observe(bandRef.current);
    return () => observer.disconnect();
  }, [measure]);
  return { bandRef, rowRef, round, fits: round ? round.roundWidth <= round.bandWidth - padding : null };
}

// Kleine Überschrift über einem Band im Footer - dieselbe Schrift wie die Spaltenköpfe dort (Verein, eSports …).
export const BAND_HEADING_CLASS = "pb-3 tls-type-label text-brand";

export function LogoTicker({
  items,
  boxClassFor,
  minForMarquee = 3,
  secondsPerItem = 6,
  minSeconds = 20,
  gapClass = "gap-16",
  groupPaddingClass = "pr-16",
  verticalClass = "py-5",
  reverse = false,
  testId = "logo-ticker",
  className = "",
}) {
  const { bandRef, rowRef, round, fits } = useBandFit(items.length, STILL_PADDING);
  const reducedMotion = useReducedMotion();
  const shouldMarquee = items.length >= minForMarquee && !(reducedMotion && fits);
  // So oft, dass eine Gruppe allein das Band füllt: Dann ist beim Umspringen auf die Kopie nie eine Lücke zu sehen. Die
  // Dauer wächst mit, damit das Tempo gleich bleibt.
  const rounds = round ? Math.max(1, Math.ceil(round.bandWidth / (round.roundWidth + round.gap))) : 1;
  const filled = Array.from({ length: rounds }, () => items).flat();
  const speed = marqueeDuration(items.length, secondsPerItem, minSeconds) * rounds;
  const groupClass = `flex shrink-0 items-center ${gapClass} ${groupPaddingClass}`;
  const renderLogo = (item, i, groupIndex = 0, duplicate = false) => {
    const key = `${groupIndex}-${item.key}-${i}`;
    const decor = duplicate ? { tabIndex: -1, "aria-hidden": "true" } : {};
    const linkClass = `inline-flex items-center justify-center shrink-0 opacity-80 hover:opacity-100 transition ${boxClassFor(item)}`;
    // Jedes Logo füllt seinen Kasten (object-contain): eine kleine Vorlage wächst mit, eine große schrumpft. So stehen
    // alle Logos eines Bandes gleich hoch, egal wie groß die Datei ist, und folgen jeder Kastengröße.
    const logo = <SmartLogo src={resolveMediaUrl(item.logo_url)} alt={item.name} className="w-full h-full object-contain" />;
    if (item.to) {
      return <Link key={key} to={item.to} {...decor} className={linkClass} title={item.name}>{logo}</Link>;
    }
    return (
      <a key={key} href={item.href || undefined} target={item.href ? "_blank" : undefined} rel="noreferrer" {...decor} className={linkClass} title={item.name}>
        {logo}
      </a>
    );
  };
  return (
    <div
      ref={bandRef}
      className={`tls-logo-ticker relative max-w-full overflow-hidden ${className}`}
      style={shouldMarquee ? { maskImage: MASK, WebkitMaskImage: MASK } : undefined}
      data-testid={testId}
      data-marquee={shouldMarquee ? "1" : "0"}
    >
      <div
        ref={shouldMarquee ? undefined : rowRef}
        className={`flex items-center ${verticalClass} ${shouldMarquee ? `tls-logo-ticker__track whitespace-nowrap ${reverse ? "tls-logo-ticker__track--reverse" : ""}` : `justify-center flex-wrap px-4 ${gapClass}`}`}
        style={shouldMarquee ? { "--tls-logo-ticker-speed": `${speed}s` } : undefined}
      >
        {shouldMarquee ? (
          <>
            <div ref={rowRef} className={groupClass}>
              {filled.map((item, i) => renderLogo(item, i, 0, i >= items.length))}
            </div>
            <div className={groupClass} aria-hidden="true">
              {filled.map((item, i) => renderLogo(item, i, 1, true))}
            </div>
          </>
        ) : items.map((item, i) => renderLogo(item, i))}
      </div>
    </div>
  );
}
