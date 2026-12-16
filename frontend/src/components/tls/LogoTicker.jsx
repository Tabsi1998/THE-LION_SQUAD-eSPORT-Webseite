/**
 * LogoTicker — ein nahtloses Logo-Laufband (#968), gemeinsam für Sponsoren und Partner.
 * Bekommt fertige Einträge (Name, Logo, Ziel) und die Kastengröße; läuft erst ab `minForMarquee`
 * Logos, darunter stehen sie zentriert. Hover und Tastaturfokus halten an, „Bewegung reduzieren“ auch (index.css).
 * Jedes Logo ist genau einmal ein Ziel (#937): die nahtlose Kopie ist Deko - ohne Tab-Stopp und für Vorleseprogramme
 * verborgen.
 * Jedes Logo ist höchstens einmal im Bild (TAB-745): passen alle Logos in die Breite, steht das Band still; sonst läuft
 * genau eine Runde plus Kopie. Die Runde ist dann breiter als das Band, also steht kein Logo zweimal darin.
 */
import { useCallback, useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { resolveMediaUrl } from "@/lib/api";
import { SmartLogo } from "@/components/tls/SmartLogo";

export function marqueeDuration(itemCount, secondsPerItem, minSeconds) {
  return Math.max(minSeconds, itemCount * secondsPerItem);
}

const MASK = "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)";

// Seitenrand der stillen Reihe (px-4 links und rechts): so breit darf eine Runde höchstens sein, um still zu stehen.
const STILL_PADDING = 32;

// Breite einer Runde: die Kästen haben feste Breiten (boxClassFor), dazu die Abstände dazwischen. Gemessen an der
// ersten Gruppe bzw. der stillen Reihe - beide haben dieselben Kästen und Abstände, also kippt die Entscheidung nicht hin
// und her. Ohne Layout (Tests, noch nicht im Bild) gibt es keine Breite: dann `null`, das Band bleibt bei der Anzahl.
function measureFits(band, row, padding) {
  const bandWidth = band?.clientWidth || 0;
  const logos = row ? [...row.children].filter((child) => child.title) : [];
  if (!bandWidth || !logos.length) return null;
  const gap = Number.parseFloat(window.getComputedStyle(row).columnGap) || 0;
  const roundWidth = logos.reduce((sum, logo) => sum + logo.offsetWidth, 0) + gap * (logos.length - 1);
  return roundWidth <= bandWidth - padding;
}

/**
 * Passt eine Runde Logos ins Band? `bandRef` an das Band, `rowRef` an die Reihe mit einer Runde (still: die Reihe,
 * laufend: die erste Gruppe). `true`/`false` nach Messung, `null` ohne Layout. Misst neu, wenn sich die Breite ändert.
 */
export function useBandFit(count, padding = 0) {
  const bandRef = useRef(null);
  const rowRef = useRef(null);
  const [fits, setFits] = useState(null);
  const measure = useCallback(() => setFits(measureFits(bandRef.current, rowRef.current, padding)), [padding]);
  useLayoutEffect(() => {
    measure();
    if (typeof window.ResizeObserver !== "function") return undefined;
    const observer = new window.ResizeObserver(() => measure());
    if (bandRef.current) observer.observe(bandRef.current);
    return () => observer.disconnect();
  }, [measure, count]);
  return { bandRef, rowRef, fits };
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
  const { bandRef, rowRef, fits } = useBandFit(items.length, STILL_PADDING);
  const shouldMarquee = items.length >= minForMarquee && fits !== true;
  const speed = marqueeDuration(items.length, secondsPerItem, minSeconds);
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
            <div ref={rowRef} className={`flex shrink-0 items-center ${gapClass} ${groupPaddingClass}`}>
              {items.map((item, i) => renderLogo(item, i, 0))}
            </div>
            <div className={`flex shrink-0 items-center ${gapClass} ${groupPaddingClass}`} aria-hidden="true">
              {items.map((item, i) => renderLogo(item, i, 1, true))}
            </div>
          </>
        ) : items.map((item, i) => renderLogo(item, i))}
      </div>
    </div>
  );
}
