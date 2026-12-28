/**
 * LogoTicker — ein nahtloses Logo-Laufband (#968), gemeinsam für Sponsoren und Partner.
 * Bekommt fertige Einträge (Name, Logo, Ziel) und die Kastengröße; läuft erst ab `minForMarquee`
 * Logos, darunter stehen sie zentriert. Hover und Tastaturfokus halten an, „Bewegung reduzieren“ auch (index.css).
 * Jedes Logo ist genau einmal ein Ziel (#937): die nahtlose Kopie ist Deko - ohne Tab-Stopp und für Vorleseprogramme
 * verborgen.
 * Jedes Logo ist höchstens einmal im Bild (TAB-745), und das Band läuft trotzdem immer: Es läuft genau eine Runde plus
 * Kopie, und die Runde ist mindestens so breit wie das Band samt breitestem Logo. Wenige Logos verteilen sich darin gleichmäßig.
 * Mit „Bewegung reduzieren“ stehen sie zentriert, wenn alle hineinpassen.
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
function measureRound(band, row) {
  const bandWidth = band?.clientWidth || 0;
  const logos = row ? [...row.children].filter((child) => child.title) : [];
  if (!bandWidth || !logos.length) return null;
  const gap = Number.parseFloat(window.getComputedStyle(row).columnGap) || 0;
  const widths = logos.map((logo) => logo.offsetWidth);
  return { bandWidth, gap, widest: Math.max(...widths), roundWidth: widths.reduce((sum, width) => sum + width, 0) + gap * (logos.length - 1) };
}

/**
 * Passt eine Runde Logos ins Band? `bandRef` an das Band, `rowRef` an die Reihe mit einer Runde (still: die Reihe,
 * laufend: die erste Gruppe). `true`/`false` nach Messung, `null` ohne Layout. Misst neu, wenn sich die Breite ändert.
 * `round` sind die Maße dazu (Band, Runde, breitestes Logo, Abstand).
 */
export function useBandFit(count, padding = 0) {
  const bandRef = useRef(null);
  const rowRef = useRef(null);
  const [round, setRound] = useState(null);
  const measure = useCallback(() => setRound(measureRound(bandRef.current, rowRef.current)), []);
  useLayoutEffect(() => {
    measure();
    if (typeof window.ResizeObserver !== "function") return undefined;
    const observer = new window.ResizeObserver(() => measure());
    if (bandRef.current) observer.observe(bandRef.current);
    return () => observer.disconnect();
  }, [measure, count]);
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
  // Verschwindet ein Logo links, kommt seine Kopie rechts erst danach herein: Die Runde ist also mindestens Band plus
  // breitestes Logo. Die Dauer wächst im selben Maß mit, damit das Tempo gleich bleibt.
  const naturalWidth = round ? round.roundWidth + round.gap : 0;
  const minWidth = round ? Math.ceil(round.bandWidth + round.widest) : 0;
  const stretch = naturalWidth && minWidth > naturalWidth ? minWidth / naturalWidth : 1;
  const speed = Math.round(marqueeDuration(items.length, secondsPerItem, minSeconds) * stretch);
  const groupClass = `flex shrink-0 items-center justify-around ${gapClass} ${groupPaddingClass}`;
  const groupStyle = stretch > 1 ? { minWidth: `${minWidth}px` } : undefined;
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
            <div ref={rowRef} className={groupClass} style={groupStyle}>
              {items.map((item, i) => renderLogo(item, i, 0))}
            </div>
            <div className={groupClass} style={groupStyle} aria-hidden="true">
              {items.map((item, i) => renderLogo(item, i, 1, true))}
            </div>
          </>
        ) : items.map((item, i) => renderLogo(item, i))}
      </div>
    </div>
  );
}
