/**
 * SponsorTicker — das Sponsoren-Laufband (Startseite groß mit Überschrift „Sponsoren“, Footer
 * kompakt, TV-Seiten mit Zeile). Das Band selbst ist der LogoTicker (#968), den auch die Partner nutzen.
 */
import { useCallback, useEffect, useState } from "react";
import { api, resolveMediaUrl } from "@/lib/api";
import { sponsorHref } from "@/lib/sponsorLink";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { SmartLogo } from "@/components/tls/SmartLogo";
import { BAND_HEADING_CLASS, LogoTicker, marqueeDuration, useBandFit } from "@/components/tls/LogoTicker";

const tierBox = {
  main: "h-16 w-64 md:w-80",
  platinum: "h-14 w-56 md:w-72",
  gold: "h-12 w-52 md:w-64",
  silver: "h-11 w-48 md:w-56",
  bronze: "h-10 w-44 md:w-52",
};

// Startseite (#968) und Footer: die Größe folgt der Stufe (#2928) - die Pakete versprechen Gold eine hervorgehobene und
// Platin die prominenteste Platzierung, wie schon auf /sponsors. Hauptsponsor und Platin haben die bisherige größte Box der
// Startseite; im Footer hat Gold die bisherige Box. Bronze im Footer bleibt mindestens so groß wie die Partner darunter
// (PartnerTicker, BOX).
const SPOTLIGHT_TIER_BOX = {
  main: "h-[5.5rem] w-[20rem] sm:h-[6.75rem] sm:w-[31.5rem] md:h-[7.75rem] md:w-[38rem]",
  platinum: "h-[5.5rem] w-[20rem] sm:h-[6.75rem] sm:w-[31.5rem] md:h-[7.75rem] md:w-[38rem]",
  gold: "h-[4.75rem] w-[17rem] sm:h-[5.75rem] sm:w-[27rem] md:h-[6.5rem] md:w-[32rem]",
  silver: "h-[4rem] w-[14.5rem] sm:h-[4.75rem] sm:w-[22.5rem] md:h-[5.5rem] md:w-[27rem]",
  bronze: "h-[3.5rem] w-[12.5rem] sm:h-[4.25rem] sm:w-[19.5rem] md:h-[4.75rem] md:w-[23.5rem]",
};
const COMPACT_TIER_BOX = {
  main: "h-12 w-44 sm:h-14 sm:w-52 md:h-16 md:w-72",
  platinum: "h-12 w-44 sm:h-14 sm:w-52 md:h-16 md:w-72",
  gold: "h-10 w-36 sm:h-11 sm:w-44 md:h-12 md:w-60",
  silver: "h-9 w-32 sm:h-10 sm:w-40 md:h-11 md:w-52",
  bronze: "h-8 w-28 sm:h-9 sm:w-36 md:h-10 md:w-48",
};

/** Die Box eines Sponsor-Logos im Band - nach Stufe, unbekannte und alte Stufen wie Bronze. */
export function sponsorBoxClass(tier, { compact = false, spotlight = false } = {}) {
  const boxes = compact ? COMPACT_TIER_BOX : spotlight ? SPOTLIGHT_TIER_BOX : tierBox;
  return boxes[tier] || boxes.bronze;
}

function sponsorKey(sponsor) {
  const logo = String(sponsor.logo_url || "").trim().toLowerCase();
  if (logo) return `logo:${logo}`;
  const id = String(sponsor.id || "").trim().toLowerCase();
  if (id) return `id:${id}`;
  return [
    sponsor.link || "",
    sponsor.name || "",
  ].join("|").toLowerCase();
}

function uniqueLogoSponsors(sponsors) {
  const seen = new Set();
  return sponsors.filter((sponsor) => {
    if (!sponsor.logo_url) return false;
    const key = sponsorKey(sponsor);
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

// `heading`: kleine Überschrift über dem kompakten Band (Footer) - im Handy-Menü bleibt es ohne.
export function SponsorTicker({ className = "", compact = false, placement = "home", spotlight = false, heading = "" }) {
  const [sponsors, setSponsors] = useState([]);
  const load = useCallback(async () => {
    try {
      const url = placement === "all" ? "/sponsors" : `/sponsors?placement=${placement}`;
      const { data } = await api.get(url);
      setSponsors(Array.isArray(data) ? data : []);
    }
    catch { setSponsors([]); }
  }, [placement]);
  useEffect(() => {
    load();
  }, [load]);
  useApiInvalidation(load, ["sponsors"]);
  const logoSponsors = uniqueLogoSponsors(sponsors);
  // Hauptsponsor mit Banner aus dem Vereinsmodul (#880): auf der Startseite groß über dem Laufband.
  const mainBanner = spotlight ? sponsors.find((s) => s.tier === "main" && s.banner_url) : null;
  if (!logoSponsors.length && !mainBanner) return null;
  const items = logoSponsors.map((s) => ({ key: sponsorKey(s), name: s.name, logo_url: s.logo_url, href: sponsorHref(s, placement === "home" ? "home" : "footer"), tier: s.tier }));
  const boxClassFor = (item) => sponsorBoxClass(item.tier, { compact, spotlight });
  const shellClass = compact
    ? "bg-transparent"
    : spotlight
      ? "border-y border-brand/15 bg-black"
      : "border-y border-white/5 bg-[#070707]";
  return (
    <section className={`relative max-w-full overflow-hidden ${shellClass} ${className}`} aria-label={compact ? "Sponsoren" : undefined} data-testid="sponsor-ticker">
      {!compact && !spotlight && (
        <div className="max-w-7xl mx-auto px-4 pt-4 pb-1 text-right">
          <span className="tls-type-label text-quiet">Presented by our Partners</span>
        </div>
      )}
      {mainBanner ? (
        <div className="max-w-5xl mx-auto px-4 pt-7 pb-1" data-testid="sponsor-main-banner">
          <div className="pb-2 text-center">
            <span className="tls-type-label text-brand/70">Hauptsponsor</span>
          </div>
          <a href={sponsorHref(mainBanner, "banner")} target={mainBanner.link ? "_blank" : undefined} rel="noreferrer" aria-label={mainBanner.name}
            className="block rounded-sm overflow-hidden border border-brand/20 hover:border-brand/50 transition">
            <img src={resolveMediaUrl(mainBanner.banner_url)} alt={mainBanner.name} loading="lazy" className="block w-full h-auto max-h-60 object-contain bg-[#071114]" />
          </a>
        </div>
      ) : null}
      {spotlight && items.length > 0 && (
        <div className={`max-w-7xl mx-auto px-4 ${mainBanner ? "pt-5" : "pt-6"} pb-0 text-center`} data-testid="sponsor-ticker-title">
          <span className="tls-type-label text-brand/80">Sponsoren</span>
        </div>
      )}
      {compact && heading && items.length > 0 ? <div className={BAND_HEADING_CLASS} data-testid="sponsor-ticker-heading">{heading}</div> : null}
      {items.length > 0 && (
        <LogoTicker
          items={items}
          boxClassFor={boxClassFor}
          minForMarquee={compact ? 3 : spotlight ? 2 : 3}
          secondsPerItem={compact ? 7 : spotlight ? 8 : 6}
          gapClass={compact ? "gap-5 sm:gap-8 md:gap-12" : spotlight ? "gap-14" : "gap-16"}
          groupPaddingClass={compact ? "pr-5 sm:pr-8 md:pr-12" : spotlight ? "pr-14" : "pr-16"}
          verticalClass={compact ? (heading ? "py-1" : "py-2") : spotlight ? "py-5 md:py-6" : "py-5"}
          testId="sponsor-ticker-band"
        />
      )}
    </section>
  );
}

const STILL_PAGE_MS = 12000;

/**
 * SponsorGrid — die Sponsorenleiste der TV-Seiten. Mehr Sponsoren als Platz: als Laufband - oder, wenn sich am TV
 * nichts bewegen soll (`still`, #1110), seitenweise ohne Gleiten alle 12 Sekunden die nächsten. Die Größen kommen
 * aus components/tv/tv.css und wachsen mit dem Bildschirm (#1111). Das Laufband füllt nicht auf (TAB-745): eine Runde
 * plus Kopie, und passt die Runde doch ins Band, stehen alle still - kein Logo zweimal im Bild.
 */
export function SponsorGrid({ max = 4, placement = "tv", marquee = false, still = false, className = "" }) {
  const [sponsors, setSponsors] = useState([]);
  const [page, setPage] = useState(0);
  const load = useCallback(async () => {
    try { const { data } = await api.get(`/sponsors?placement=${placement}`); setSponsors(data || []); }
    catch { setSponsors([]); }
  }, [placement]);
  useEffect(() => {
    load();
  }, [load]);
  useApiInvalidation(load, ["sponsors"]);
  const logoSponsors = uniqueLogoSponsors(sponsors);
  const pageCount = still ? Math.max(1, Math.ceil(logoSponsors.length / max)) : 1;
  useEffect(() => {
    if (pageCount <= 1) return undefined;
    const timer = setInterval(() => setPage((current) => (current + 1) % pageCount), STILL_PAGE_MS);
    return () => clearInterval(timer);
  }, [pageCount]);
  const wantsMarquee = marquee && !still && logoSponsors.length > max;
  const { bandRef, rowRef, fits } = useBandFit(wantsMarquee ? logoSponsors.length : 0);
  if (!logoSponsors.length) return null;
  const shouldMarquee = wantsMarquee && fits !== true;
  const pageStart = (page % pageCount) * max;
  const items = wantsMarquee
    ? logoSponsors
    : still ? logoSponsors.slice(pageStart, pageStart + max) : logoSponsors.slice(0, max);
  const speed = marqueeDuration(items.length, 5.5, 20);
  const renderLogo = (s, index, groupIndex = 0, duplicate = false) => (
    <a key={`${groupIndex}-${sponsorKey(s)}-${index}`} href={sponsorHref(s, "tv")} target={s.link ? "_blank" : undefined} rel="noreferrer" tabIndex={duplicate ? -1 : undefined} className={`tv-sponsor ${s.tier === "main" ? "tv-sponsor--main" : ""}`} title={s.name}>
      <SmartLogo src={resolveMediaUrl(s.logo_url)} alt={s.name} className="max-h-full max-w-full w-auto h-auto" />
    </a>
  );
  return (
    <div
      ref={wantsMarquee ? bandRef : undefined}
      className={`min-w-0 ${shouldMarquee ? "relative overflow-hidden" : "flex items-center justify-end"} ${className}`}
      data-testid="sponsor-grid"
      data-mode={shouldMarquee ? "marquee" : still ? "pages" : "static"}
      style={shouldMarquee ? { maskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)", WebkitMaskImage: "linear-gradient(90deg, transparent, #000 8%, #000 92%, transparent)" } : undefined}
    >
      <div
        ref={wantsMarquee && !shouldMarquee ? rowRef : undefined}
        className={`flex items-center ${shouldMarquee ? "w-max whitespace-nowrap" : "gap-[calc(var(--tv-u)*2.4)]"}`}
        style={shouldMarquee ? { animation: `tls-marquee ${speed}s linear infinite` } : undefined}
      >
        {shouldMarquee ? (
          <>
            <div ref={rowRef} className="flex shrink-0 items-center gap-[calc(var(--tv-u)*2.4)] pr-[calc(var(--tv-u)*2.4)]">
              {items.map((s, index) => renderLogo(s, index, 0))}
            </div>
            <div className="flex shrink-0 items-center gap-[calc(var(--tv-u)*2.4)] pr-[calc(var(--tv-u)*2.4)]" aria-hidden="true">
              {items.map((s, index) => renderLogo(s, index, 1, true))}
            </div>
          </>
        ) : items.map((s, index) => renderLogo(s, index))}
      </div>
      {shouldMarquee && <style>{`@keyframes tls-marquee { 0% { transform: translateX(0); } 100% { transform: translateX(-50%); } }`}</style>}
    </div>
  );
}
