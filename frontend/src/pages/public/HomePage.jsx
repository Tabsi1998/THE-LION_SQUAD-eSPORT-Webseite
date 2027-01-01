import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { numberItems } from "@/lib/clubNumbers";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { newsCategoryLabel } from "@/lib/newsCategories";
import { applyCspNonce } from "@/lib/csp";
import { boardContacts } from "@/lib/memberArea";
import { CountUp } from "@/components/tls/motion/CountUp";
import { formatCount } from "@/lib/countUp";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { PhaseBadge } from "@/components/tls/PhaseBadge";
import { Reveal } from "@/components/tls/Reveal";
import { MascotBadge } from "@/components/tls/Logo";
import { LazyImg } from "@/components/tls/LazyImg";
import { HomeTodayStrip } from "@/components/tls/HomeTodayStrip";
import { SponsorTicker } from "@/components/tls/SponsorTicker";
import { lazyPage } from "@/lib/chunkReload";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { useChangedKeys, useCountdown } from "@/hooks/useLiveChanges";
import { useCountdownDays } from "@/hooks/useCountdownDays";
import { isCountdownDue } from "@/lib/countdownRule";
import { liveCountLine, nextCountdownTarget, timelineSignature } from "@/lib/liveChanges";
import { SkeletonCards, SkeletonDetailHeader } from "@/components/tls/Skeleton";
import { ArrowRight, Flag, Trophy, Calendar, ListOrdered, Newspaper, Pin, Radio, Timer, Users } from "lucide-react";
import { leagueSeatsLine, leagueSortTime, leagueTimelineItem, periodLine } from "@/lib/leagueHome";
import { formatClock } from "@/lib/datetime";
import { DateTile } from "@/components/tls/DateTile";
import { KIND_COLORS, ROLE_COLORS } from "@/lib/categoryColors";
import { withoutRepeatedBanners } from "@/lib/newsCards";
import { NewsTextCard } from "@/components/tls/NewsTextCard";
import { NewsLead } from "@/components/tls/NewsLead";
import { RoleLine, splitRole } from "@/components/tls/BoardPortrait";
import { isLongTitle } from "@/lib/longTitle";
import { eventSortTime, scheduleLine } from "@/lib/eventDays";
import { childSummary, nestUnderEvents } from "@/lib/eventGroups";
import { LoadState, LoadStaleNotice } from "@/components/tls/LoadState";
import { useLoad } from "@/hooks/useLoad";
import { When } from "@/components/tls/When";
import { Surface } from "@/components/tls/Karten";

// Live-Streams, Clips und Jahreswertung (#2650): Sie holen ihre Daten selbst und stehen erst da, wenn es welche gibt - bis
// dahin ist an ihrer Stelle nichts. Darum laden sie mit der Startseite nach statt im Start; lädt einer nicht, fehlt nur er.
const LiveStreamSlider = lazyPage(() => import("@/components/tls/LiveStreamSlider").then((m) => ({ default: m.LiveStreamSlider })), { optional: true });
const TwitchClips = lazyPage(() => import("@/components/tls/TwitchClips").then((m) => ({ default: m.TwitchClips })), { optional: true });
// Liga-Hinweis (#2324) nur, wenn eine Anmeldung offen ist - lädt dann nach, samt Emblem und Anmeldetexten (Start-Bundle, #3119).
const HomeLeaguePromo = lazyPage(() => import("@/components/tls/HomeLeaguePromo").then((m) => ({ default: m.HomeLeaguePromo })), { optional: true });
const SeasonPassWidget = lazyPage(() => import("@/components/tls/SeasonPassWidget").then((m) => ({ default: m.SeasonPassWidget })), { optional: true });

const HOME_DESCRIPTION = "THE LION SQUAD - eSPORTS ist ein Gaming und eSports Verein aus Tirol mit Community, Turnieren, Fast-Lap-Challenges, Events, Mitgliedschaft und Vereinsleben.";

// Startseite (#407, #425, #431): Community zuerst - der Verein lebt von Leuten, die mitspielen und
// sich einbringen; Mitglied wird man nicht per Klick. Der Hero hat keine Knöpfe, „Mitglied werden“
// steht leise darunter; Discord und LionsAPP stehen im Footer. Zahlen und Ansprechpartner kommen
// aus echten Daten (`club_numbers`, `/board`), nie aus Platzhaltern - die Ansprechpartner als
// eigener Abschnitt unter den News.
// Bewegung (#832): Abschnitte blenden ihre Inhalte beim Hereinscrollen und nach dem Laden weich ein
// (`Reveal`, nur Deckkraft - Rahmen bleiben stehen, Saison-Deko hängt an ihnen), Karten zeigen Tiefe
// über Schatten statt Verschieben, der Countdown tickt weich, das Licht hinter dem Löwen folgt dem
// Zeiger. Mit „Bewegung reduzieren“ steht alles still und ist sofort da.

// Kopf der Startseite (#2122 NW9): gepflegt unter Admin → Verein → Über uns; bis der Stand da ist und für leere Felder
// gilt die Vorgabe - dieselbe wie auf dem Server.
export const HOME_HERO_DEFAULT = {
  title: "Ein Rudel.",
  highlight: "Eine Familie.",
  text: "Gaming- und eSports-Verein aus Tirol. Bei uns geht es um Gemeinschaft: gemeinsam zocken, Turniere spielen, Events erleben — auf Discord und vor Ort. Wer mitspielt und sich einbringt, gehört dazu.",
};

export function homeHero(value) {
  const pick = (key) => (typeof value?.[key] === "string" && value[key].trim() ? value[key].trim() : HOME_HERO_DEFAULT[key]);
  return { title: pick("title"), highlight: pick("highlight"), text: pick("text") };
}

export default function HomePage() {
  const [board, setBoard] = useState([]);
  const [heroRef, glowRef] = useHeroGlow();
  useDocumentTitle("Startseite", HOME_DESCRIPTION);

  // Ein Fehler bei /home/state beendet das Laden (#983, #1152; über useLoad): ohne Stand Fehler mit „Nochmal versuchen“
  // statt ewiger Platzhalter; ein Fehler beim Nachladen lässt den letzten Stand stehen und sagt es.
  const home = useLoad("home/state", ({ signal }) => api.get("/home/state", { signal }).then(({ data }) => data), { isEmpty: () => false });
  const state = home.data;
  const load = home.reload;

  useEffect(() => {
    api.get("/board?active_only=true").then(({ data }) => setBoard(boardContacts(data, 4))).catch(() => setBoard([]));
  }, []);

  useApiInvalidation(load, ["home", "tournaments", "events", "news", "f1", "sponsors", "settings"]);
  useHomeStructuredData(state);
  // Ein Stand, eine Liste: sonst sähe der Änderungsvergleich in NextUp bei jedem Tick neue Objekte.
  // Ein Event mit seinen Turnieren und Fast Laps ist eine Zeile (#1182) - aus drei Karten wird eine.
  const timeline = useMemo(() => (state ? nestUnderEvents(buildHomeTimeline(state)).slice(0, 5) : []), [state]);
  const hero = homeHero(state?.home_hero);
  const leadNews = state?.featured_news?.[0] || state?.news?.[0] || null;
  // Dasselbe Bild nie zweimal nebeneinander (#1343): die Wiederholung bekommt die Text-Karte.
  const [primaryNews = null, ...newsItems] = withoutRepeatedBanners(leadNews ? [leadNews, ...homeNews(state, leadNews.id).slice(0, 3)] : []);
  const isEmptyHome = state && !state.has_live && !timeline.length && !primaryNews && !newsItems.length;

  return (
    <PublicLayout>
      {/* Live Banner — only when something is actually live */}
      {state?.has_live && <LiveBanner state={state} />}
      {/* Heute im Einsatz (#1753): nur an Renn- und Spieltagen der Serien, sonst fehlt der Streifen ganz. Wie das
          Live-Banner über dem Kopf, damit man ihn auch am Handy ohne Scrollen sieht. */}
      <HomeTodayStrip />

      {/* Hero */}
      <section ref={heroRef} className="relative overflow-hidden border-b border-white/10 bg-grid-dense">
        {/* Feine Körnung über dem Hintergrund (#1075): ein kleines Rauschbild, kein Video. */}
        <div aria-hidden="true" className="tls-hero-grain" data-testid="home-hero-grain" />
        <div className="absolute inset-0 pointer-events-none">
          {/* Animierter Hintergrund statt externem Bild */}
          <div className="absolute inset-0 bg-gradient-to-br from-brand/5 via-transparent to-[#9F7AEA]/5" />
          <div className="absolute inset-0 bg-[radial-gradient(ellipse_80%_50%_at_50%_-20%,rgba(35,170,225,0.12),transparent)]" />
          <div className="absolute inset-0 bg-gradient-to-b from-[#0A0A0A]/40 via-[#0A0A0A]/70 to-[#0A0A0A]" />
        </div>
        <div className="relative tls-container py-20 md:py-28">
          <div className="grid lg:grid-cols-12 gap-8 items-center min-w-0">
            <div className="lg:col-span-7 min-w-0 tls-hero-enter">
              <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-brand/10 border border-brand/30 rounded-sm mb-6" data-testid="hero-tag">
                <span className="w-2 h-2 rounded-full bg-brand animate-pulse" />
                <span className="tls-type-label normal-case text-brand">THE LION SQUAD - eSPORTS</span>
              </div>
              <h1 className="tls-type-hero leading-[0.95] text-white break-words" data-testid="hero-title">
                {hero.title}{hero.highlight && <><br /><span className="tls-gradient-text">{hero.highlight}</span></>}
              </h1>
              {hero.text && (
                <p className="mt-6 tls-type-body text-white/70 max-w-xl leading-relaxed" data-testid="hero-text">{hero.text}</p>
              )}
              {/* Keine Knöpfe im Hero (#425) und keine Extrazeile mehr (#947): der Weg zum Mitglied steht an
                  einer Stelle - „Mitglied werden“ in der Kopfzeile; Mitglieder finden ihren Bereich im Benutzermenü. */}
            </div>
            <div className="lg:col-span-5 flex items-center justify-center min-w-0 tls-hero-enter tls-hero-enter-delay">
              <div className="relative" data-season-anchor="lion">
                {/* Das Glühen wandert von selbst sehr langsam (#1075) - die Drift liegt auf der Hülle, der Zeiger lenkt das Glühen selbst. */}
                <div aria-hidden="true" className="tls-hero-drift absolute -inset-20 pointer-events-none" data-testid="home-hero-drift">
                  <div ref={glowRef} className="absolute inset-0 opacity-20 tls-hero-glow" data-testid="home-hero-glow" />
                </div>
                <MascotBadge sizes="(min-width: 768px) 320px, 256px" className="relative w-64 h-64 md:w-80 md:h-80 drop-shadow-[0_0_40px_rgba(35,170,225,0.3)]" />
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Liga-Anmeldung offen (#2324): direkt unter dem Kopf, solange das Fenster offen ist - danach fehlt der Block ganz. */}
      {state?.leagues?.length > 0 && <Suspense fallback={null}><HomeLeaguePromo leagues={state.leagues} /></Suspense>}

      <ClubNumbers numbers={state?.club_numbers} shown={state?.club_numbers_shown} />
      {/* Discord (#581): online und im Voice - nur Zahlen, nur bei eingeschaltetem Server-Widget. */}
      <Suspense fallback={null}><LiveStreamSlider /></Suspense>
      <Suspense fallback={null}><TwitchClips /></Suspense>
      {/* Sponsoren groß (#968). Die Partner stehen als kleineres Band im Footer direkt unter den Sponsoren. */}
      <SponsorTicker placement="home" spotlight />

      {home.status === "error" && (
        <div className="tls-container py-12">
          <LoadState load={home} errorTitle="Die Startseite konnte nicht geladen werden" />
        </div>
      )}
      {home.stale && (
        <div className="tls-container pt-6">
          <LoadStaleNotice load={home} />
        </div>
      )}
      {home.status === "loading" && (
        <section className="border-b border-white/10 bg-[#080808]/35">
          <div className="tls-container py-10 md:py-12 space-y-8">
            <SkeletonDetailHeader label="Lade Startseite" />
            <SkeletonCards count={3} label="Lade Termine" />
          </div>
        </section>
      )}

      {state && (primaryNews || timeline.length > 0) && (
        <Reveal as="section" className="border-b border-white/10 bg-[#080808]/35" data-testid="home-current">
          <div className="tls-container py-10 md:py-12 min-w-0">
            {/* Derselbe Aufmacher wie auf der News-Seite (#1342): die angepinnte News, sonst die neueste. */}
            {primaryNews && <NewsLead news={primaryNews} testId={`home-featured-news-${primaryNews.slug}`} />}
            <div className={`${primaryNews ? "mt-8 md:mt-10 border-t border-white/10 pt-8 md:pt-10" : ""}`}>
              <NextUp items={timeline} />
            </div>
          </div>
        </Reveal>
      )}

      {/* If nothing current is published, show a quiet fallback. */}
      {isEmptyHome && (
        <section className="tls-container tls-section">
          <div className="border border-dashed border-white/15 rounded-sm p-12 text-center">
            <Trophy className="w-10 h-10 mx-auto text-quiet mb-4" />
            <h2 className="tls-type-section">Aktuell ruht das Rudel</h2>
            <p className="mt-3 text-white/60 max-w-xl mx-auto">Keine laufenden oder anstehenden Events. Folge uns auf Discord oder schau bei den News, um keine Ankündigung zu verpassen.</p>
            <div className="mt-6 flex flex-wrap justify-center gap-3">
              <Link to="/news" className="tls-btn tls-btn--secondary px-5 py-2.5 font-bold uppercase tracking-wider rounded-sm">News lesen</Link>
              <Link to="/membership/join" className="tls-btn tls-btn--secondary px-5 py-2.5 font-bold uppercase tracking-wider rounded-sm">Mitglied werden</Link>
            </div>
          </div>
        </section>
      )}

      {/* Jahreswertung widget */}
      <Suspense fallback={null}><SeasonPassWidget /></Suspense>

      {newsItems.length > 0 && (
        <Reveal as="section" className="tls-container tls-section" data-testid="home-news">
          <SectionHeader icon={Newspaper} accent="#23AAE1" title="Aktuelle News" actionLabel="Alle News" actionTo="/news" />
          {/* Drei Spalten (#832): die große Karte links über zwei Zeilen, die kleinen rechts übereinander - ohne Lücke. */}
          <div className="grid lg:grid-cols-3 gap-5 mt-8" data-testid="home-news-grid">
            {newsItems.map((n, idx) => (
              <NewsCard key={n.id} news={n} featured={idx === 0} index={idx} count={newsItems.length} />
            ))}
          </div>
        </Reveal>
      )}

      {/* Ansprechpartner unter den News (#431), über die volle Breite - der App-Kasten daneben ist weg. */}
      {board.length > 0 && (
        <Reveal as="section" className="border-t border-white/10 bg-[#080808]/35">
          {/* Unten knapper (#832): die Fußzeile bringt ihren eigenen Abstand mit. */}
          <div className="tls-container pt-12 md:pt-16 pb-6 min-w-0">
            <BoardTeaser contacts={board} />
          </div>
        </Reveal>
      )}

    </PublicLayout>
  );
}

// Das Licht hinter dem Löwen folgt dem Zeiger ein wenig (#832) - nur mit Maus, nie mit „Bewegung reduzieren“.
// Bewegt wird nur das Licht; der Löwe bleibt, wo er ist, damit Saison-Hüte und -Ohren sitzen.
const GLOW_RANGE = { x: 28, y: 20 };

export function glowOffset(pointer, center, viewport, range = GLOW_RANGE) {
  const clamp = (value) => Math.max(-1, Math.min(1, value));
  const dx = clamp((pointer.x - center.x) / Math.max(1, viewport.width / 2));
  const dy = clamp((pointer.y - center.y) / Math.max(1, viewport.height / 2));
  return { x: Math.round(dx * range.x), y: Math.round(dy * range.y) };
}

function useHeroGlow() {
  const heroRef = useRef(null);
  const glowRef = useRef(null);
  useEffect(() => {
    const hero = heroRef.current;
    const glow = glowRef.current;
    if (!hero || !glow || typeof window.matchMedia !== "function") return undefined;
    let allowed = false;
    try {
      allowed = window.matchMedia("(pointer: fine)").matches && !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    } catch {
      allowed = false;
    }
    if (!allowed) return undefined;
    let frame = 0;
    let next = null;
    const apply = () => {
      frame = 0;
      if (!next) return;
      glow.style.setProperty("--tls-glow-x", `${next.x}px`);
      glow.style.setProperty("--tls-glow-y", `${next.y}px`);
    };
    const schedule = () => {
      if (!frame) frame = window.requestAnimationFrame(apply);
    };
    const move = (event) => {
      const box = (glow.parentElement || glow).getBoundingClientRect();
      next = glowOffset({ x: event.clientX, y: event.clientY }, { x: box.left + box.width / 2, y: box.top + box.height / 2 },
        { width: window.innerWidth, height: window.innerHeight });
      schedule();
    };
    const leave = () => {
      next = { x: 0, y: 0 };
      schedule();
    };
    hero.addEventListener("pointermove", move);
    hero.addEventListener("pointerleave", leave);
    // Außerhalb des Bildes steht das Glühen still (#1075) - kein Rechnen für etwas, das niemand sieht.
    let watcher = null;
    if (typeof window.IntersectionObserver === "function") {
      watcher = new window.IntersectionObserver((entries) => {
        hero.style.setProperty("--tls-hero-play", entries.some((entry) => entry.isIntersecting) ? "running" : "paused");
      });
      watcher.observe(hero);
    }
    return () => {
      hero.removeEventListener("pointermove", move);
      hero.removeEventListener("pointerleave", leave);
      watcher?.disconnect();
      window.cancelAnimationFrame(frame);
    };
  }, []);
  return [heroRef, glowRef];
}

function useHomeStructuredData(state) {
  useEffect(() => {
    const origin = window.location.origin;
    const nextItems = state ? buildHomeTimeline(state).slice(0, 6) : [];
    const newsItems = state ? (state.news || []).slice(0, 6) : [];
    const data = [
      {
        "@context": "https://schema.org",
        "@type": "Organization",
        name: "THE LION SQUAD - eSPORTS",
        url: origin,
        sameAs: [origin],
      },
      {
        "@context": "https://schema.org",
        "@type": "WebSite",
        name: "THE LION SQUAD - eSPORTS",
        url: origin,
        potentialAction: {
          "@type": "SearchAction",
          target: `${origin}/news?q={search_term_string}`,
          "query-input": "required name=search_term_string",
        },
      },
    ];
    if (nextItems.length) {
      data.push({
        "@context": "https://schema.org",
        "@type": "ItemList",
        name: "Kommende Events und eSports-Inhalte",
        itemListElement: nextItems.map((item, index) => ({
          "@type": "ListItem",
          position: index + 1,
          url: `${origin}${item.url}`,
          name: item.label,
        })),
      });
    }
    if (newsItems.length) {
      data.push({
        "@context": "https://schema.org",
        "@type": "ItemList",
        name: "Aktuelle News",
        itemListElement: newsItems.map((item, index) => ({
          "@type": "ListItem",
          position: index + 1,
          url: `${origin}/news/${item.slug}`,
          name: item.title,
        })),
      });
    }
    const script = document.createElement("script");
    script.type = "application/ld+json";
    script.dataset.tlsHomeStructuredData = "true";
    script.textContent = JSON.stringify(data);
    applyCspNonce(script);
    document.head.appendChild(script);
    return () => script.remove();
  }, [state]);
}

// Der Verein in Zahlen (#407, #425): nur Zähler über null, sonst gar keine Leiste. „Turnier-
// teilnahmen“ sind die Referenzen; die Zahlen zählen hoch, sobald der Block sichtbar wird.

function ClubNumbers({ numbers, shown }) {
  // Die Zähler, die der Betreiber gewählt hat (#621) - Einzahl, wenn es genau eins ist.
  const items = numberItems(numbers, shown);
  if (!items.length) return null;
  return (
    <section className="border-b border-white/10 bg-[#080808]/35" data-testid="home-numbers">
      <div className="tls-container py-6 grid grid-cols-2 md:grid-cols-4 gap-4">
        {items.map(({ key, label, value }) => <NumberTile key={key} id={key} label={label} value={value} />)}
      </div>
    </section>
  );
}

function NumberTile({ id, label, value }) {
  return (
    <div className="tls-hero-enter" data-testid={`home-number-${id}`}>
      <div className="tls-type-title tls-type-num text-white" aria-label={`${formatCount(value)} ${label}`}><CountUp value={value} format={formatCount} /></div>
      <div className="tls-type-label text-white/45">{label}</div>
    </div>
  );
}

// Ansprechpartner (#407, #431): die freigegebenen Namen aus dem Vorstand - dieselbe Auswahl wie im
// Mitgliederbereich; ohne besetzte Posten bleibt der Block weg. Größere Karten mit Bild, bis zu
// vier nebeneinander.
function BoardTeaser({ contacts }) {
  return (
    <div className="min-w-0" data-testid="home-board">
      <SectionHeader icon={Users} accent={ROLE_COLORS.honor} title="Ansprechpartner" actionLabel="Ganzer Vorstand" actionTo="/board" />
      <div className="mt-8 grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {contacts.map((contact, index) => (
          <Link key={contact.id} to={contact.profileUrl || "/board"} data-testid={`home-board-${contact.id}`} data-season-anchor="card" style={{ "--tls-i": index + 1 }}
            className="tls-card tls-card--gold group tls-reveal-item flex items-center gap-4 border border-white/10 rounded-sm bg-[#111] p-4 min-w-0">
            {contact.avatar ? (
              <span className="w-16 h-16 md:w-20 md:h-20 rounded-sm overflow-hidden shrink-0">
                <LazyImg src={contact.avatar} alt="" sizes="(min-width: 768px) 80px, 64px" className="w-full h-full object-cover tls-card__media" />
              </span>
            ) : (
              <span className="w-16 h-16 md:w-20 md:h-20 rounded-sm bg-honor/15 text-honor tls-type-section inline-flex items-center justify-center shrink-0">{(contact.name || "?").slice(0, 1).toUpperCase()}</span>
            )}
            <span className="min-w-0">
              {/* Lange Rollen in Etikett und Wort (#1314, wie auf „Vorstand“): „Stellvertretung“ / „Obmann“ statt „…“. */}
              <RoleLine {...splitRole(contact.title)} />
              <span className="block tls-type-card leading-tight break-words group-hover:text-honor transition">{contact.name}</span>
            </span>
          </Link>
        ))}
      </div>
    </div>
  );
}

// Countdown zum nächsten Termin und Live-Zahlen je Karte (#224). Kommt über den Strom eine
// Änderung für eine Karte, leuchtet sie kurz und trägt ein paar Sekunden „Neu“ - beim ersten
// Laden nicht. Mit „Bewegung reduzieren“ bleibt das Leuchten aus, das Kennzeichen nicht.
function NextUp({ items }) {
  const changed = useChangedKeys(items, timelineKey, timelineSignature);
  // Der große Countdown nur, wenn es bald so weit ist (#1264): innerhalb der Schwelle (Vorgabe 14 Tage, Branding).
  const days = useCountdownDays();
  // Eine Liga (#2324) läuft wochenlang - ihr Anmeldeschluss steht in der Plakette, der große Countdown bleibt Events und Turnieren.
  const next = nextCountdownTarget(items.filter((item) => item.kind !== "league"));
  const target = next && isCountdownDue(next.targetMs, { days }) ? next : null;
  const countdown = useCountdown(target?.targetMs || null, days);
  if (!items.length) return (
    <div className="border border-dashed border-white/15 rounded-sm p-6 text-white/45 min-w-0">
      <div className="tls-type-label text-quiet">Nächster Termin</div>
      <div className="mt-3 tls-type-card">Aktuell nichts geplant</div>
      <p className="mt-2 tls-type-body">Sobald News, Events, Turniere oder Fast-Laps gepflegt werden, erscheint hier automatisch der nächste relevante Eintrag.</p>
    </div>
  );
  return (
    // Kein Kasten im Kasten (#1310): eine Fläche ohne Rahmen, die Termine trennen Linien.
    <Surface className="tls-reveal-item p-5 min-w-0" style={{ "--tls-i": 1 }} data-testid="home-next-up">
      <div className="flex items-center justify-between gap-3 min-w-0">
        <div className="tls-type-label text-brand">Nächste Termine</div>
        <div className="shrink-0 flex items-center gap-3">
          <Link to="/calendar" data-testid="home-calendar-link" className="tls-type-label text-quiet hover:text-brand">Kalender</Link>
          <Link to="/events" className="tls-type-label text-quiet hover:text-brand">Alle Events</Link>
        </div>
      </div>
      {target && countdown && (
        <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1 min-w-0" data-testid="home-countdown">
          <span className="inline-flex items-center gap-1.5 tls-type-small text-quiet"><Timer className="w-3 h-3" /> {target.item.label}</span>
          <span key={countdown} className="tls-tick tls-type-section tls-type-num text-white" data-testid="home-countdown-value">{countdown}</span>
        </div>
      )}
      <div className="mt-3 divide-y divide-white/10">
        {items.map((item) => {
          const key = timelineKey(item);
          const isChanged = changed.has(key);
          const league = item.kind === "league";
          // Liga (#2324): freie Startplätze statt Live-Zahlen, der Zeitraum der Season statt eines Termins.
          const counts = league ? leagueSeatsLine(item) : liveCountLine(item);
          // Datums-Kachel (#1318): das Datum steht links als Kachel, rechts nur noch Uhrzeit bzw. der Stand mehrtägiger Events.
          const multi = league || Boolean(item.schedule?.multi_day);
          const when = league ? periodLine(item) : item.start_date && (multi ? multiDayLine(item.schedule) : formatClock(item.start_date));
          return (
            <Link
              key={key}
              to={item.url}
              data-testid={`home-next-${item.kind}-${item.slug || item.id}`}
              data-changed={isChanged ? "true" : undefined}
              className={`-mx-2 flex items-center gap-3 rounded-sm px-2 py-3 hover:bg-white/[0.04] focus-visible:bg-white/[0.04] transition duration-300 min-w-0 ${isChanged ? "tls-changed" : ""}`}
            >
              {/* Datums-Kachel (#1318) links über die ganze Zeile; daneben Titel und Stand - am Handy untereinander. */}
              <DateTile start={item.start_date} end={multi ? item.end_date : null} kind={item.kind} testId={`home-next-tile-${item.kind}-${item.slug || item.id}`} />
              <div className="min-w-0 flex-1 flex flex-col sm:flex-row sm:items-center gap-x-3 gap-y-2">
                <div className="min-w-0 flex-1">
                  <div className="font-bold leading-tight flex items-center gap-2 flex-wrap">
                    <KindIcon kind={item.kind} accent={item.accent_color} />
                    <span className="tls-wrap">{item.label}</span>
                    {isChanged && <span className="tls-new-chip" data-testid="home-next-new">Neu</span>}
                  </div>
                  {counts && <div className="mt-1 inline-flex items-center gap-1.5 tls-type-small text-white/55 tabular-nums" data-testid="home-live-counts"><Users className="w-3 h-3" /> {counts}</div>}
                  {item.children?.length > 0 && (
                    <div className="tls-wrap mt-1 tls-type-small text-white/55" data-testid={`home-next-children-${item.slug || item.id}`}>
                      {childSummary(item.children.map((child) => ({ kind: child.kind })))}: {item.children.map((child) => child.label).join(", ")}
                    </div>
                  )}
                </div>
                {/* Einzeilig (#832, #1306): das Schild bricht nie um, der Countdown steht daneben oder darunter. */}
                <div className="sm:shrink-0 sm:min-w-[12rem] flex flex-col gap-2 sm:items-start">
                  {when && <div className="tls-type-small text-white/45" data-testid={league ? `home-next-period-${item.slug}` : undefined}>{when}</div>}
                  {(item.public_phase || item.status) && <PhaseBadge phase={item.public_phase} status={item.status} className="self-start" />}
                </div>
              </div>
            </Link>
          );
        })}
      </div>
    </Surface>
  );
}

function LiveBanner({ state }) {
  const live = state.live;
  const all = [
    ...(live.tournaments || []).map((x) => ({ ...x, kind: "tournament", url: `/tournaments/${x.slug}` })),
    ...(live.challenges || []).map((x) => ({ ...x, kind: "fastlap", url: `/fastlap/${x.slug}` })),
    ...(live.events || []).map((x) => ({ ...x, kind: "event", url: `/events/${x.slug}` })),
  ];
  if (!all.length) return null;
  return (
    <div className="relative bg-gradient-to-r from-live via-live/80 to-live border-b border-live/40">
      <div className="tls-container py-3 flex items-center gap-4 flex-wrap">
        <div className="flex items-center gap-2 text-[#0A0A0A]">
          <Radio className="w-4 h-4 animate-pulse" />
          <span className="tls-type-label">LIVE JETZT</span>
        </div>
        <div className="flex-1 flex items-center gap-3 flex-wrap">
          {all.slice(0, 3).map((x) => (
            <Link key={x.id} to={x.url} data-testid={`live-banner-${x.kind}-${x.slug}`} className="inline-flex items-center gap-2 px-3 py-1.5 bg-black/30 hover:bg-black/50 text-white border border-white/20 rounded-sm transition tls-type-small">
              <span className="font-bold">{x.title || x.name}</span>
              {x.kind === "fastlap" && <Flag className="w-3 h-3" />}
              {x.kind === "tournament" && <Trophy className="w-3 h-3" />}
              {x.kind === "event" && <Calendar className="w-3 h-3" />}
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}

// Wie die Karte im Raster steht (#832): eine allein über die ganze Breite, zwei nebeneinander (2:1),
// drei mit der großen links über zwei Zeilen - die große Karte füllt dann die Höhe, ihr Bild wächst mit.
export function newsCardSpan(featured, count) {
  if (!featured) return "";
  if (count >= 3) return "lg:col-span-2 lg:row-span-2";
  return count === 2 ? "lg:col-span-2" : "lg:col-span-3";
}

function NewsCard({ news, featured = false, index = 0, count = 1 }) {
  const tall = featured && count >= 3;
  const media = tall ? "aspect-[16/8] lg:aspect-auto lg:flex-1 lg:min-h-[16rem]" : featured ? "aspect-[16/8]" : "aspect-video";
  return (
    <Link
      to={`/news/${news.slug}`}
      data-testid={`home-news-${news.slug}`}
      data-season-anchor="card"
      style={{ "--tls-i": index + 1 }}
      className={`tls-card group tls-reveal-item border border-white/10 rounded-sm bg-[#121212] overflow-hidden flex flex-col ${newsCardSpan(featured, count)}`}
    >
      {news.banner_url ? (
        <div className={`${media} relative bg-[#0A0A0A] overflow-hidden`} data-testid={tall ? "home-news-tall-media" : undefined}>
          {/* Hohe Karte (Desktop): das ganze Banner, kein Logo abgeschnitten - die freie Fläche füllt dasselbe Bild, unscharf und gedämpft. */}
          {tall && (
            <LazyImg src={news.banner_url} alt="" aria-hidden="true" sizes="(min-width: 1024px) 66vw, 100vw"
              className="hidden lg:block absolute inset-0 w-full h-full object-cover scale-110 blur-2xl opacity-40" />
          )}
          <LazyImg src={news.banner_url} alt="" sizes={featured ? "(min-width: 1024px) 66vw, 100vw" : "(min-width: 1024px) 33vw, (min-width: 768px) 50vw, 100vw"}
            className={`relative w-full h-full ${tall ? "object-cover lg:object-contain" : "object-cover"} tls-card__media`} />
        </div>
      ) : (
        <div className={`${media} relative bg-[#0A0A0A] overflow-hidden`}><NewsTextCard news={news} size={featured ? "lg" : "md"} /></div>
      )}
      <div className={`p-4 ${tall ? "" : "flex-1"}`}>
        <div className="flex items-center gap-1.5 tls-type-label text-brand">
          {newsCategoryLabel(news.category)}
          {news.pinned && <Pin className="w-3 h-3 text-white" aria-label="Angepinnt" />}
        </div>
        <h3 className={`tls-card__title mt-2 leading-tight tls-wrap ${featured && !isLongTitle(news.title) ? "tls-type-section" : "tls-type-card"}`}>{news.title}</h3>
        {(news.published_at || news.created_at) && <div className="mt-2 tls-type-small text-quiet"><When value={news.published_at || news.created_at} ago /></div>}
        {news.excerpt && <p className="mt-2 tls-type-small text-white/60 line-clamp-3">{news.excerpt}</p>}
      </div>
    </Link>
  );
}

function timelineKey(item) {
  return `${item.kind}-${item.id || item.slug}`;
}

function KindIcon({ kind, accent }) {
  // Farbe je Art (#1305): Turnier Cyan, Fast Lap Türkis, Event Violett - wie im Kalender. Liga (#2324): das Liga-Zeichen
  // in der Akzentfarbe der Liga, ohne sie in der Turnierfarbe.
  if (kind === "league") return <ListOrdered className="w-3.5 h-3.5" style={{ color: accent || KIND_COLORS.tournament }} />;
  if (kind === "tournament") return <Trophy className="w-3.5 h-3.5" style={{ color: KIND_COLORS.tournament }} />;
  if (kind === "fastlap") return <Flag className="w-3.5 h-3.5" style={{ color: KIND_COLORS.fastlap }} />;
  return <Calendar className="w-3.5 h-3.5" style={{ color: KIND_COLORS.event }} />;
}

function SectionHeader({ icon: Icon, accent, title, actionLabel, actionTo }) {
  return (
    <div className="tls-reveal-text flex items-end justify-between gap-4 flex-wrap">
      <div>
        <div className="tls-type-label flex items-center gap-2" style={{ color: accent }}>
          <Icon className="w-3.5 h-3.5" /> {title}
        </div>
      </div>
      {actionTo && (
        <Link to={actionTo} className="group/more inline-flex items-center gap-2 tls-type-label text-white/60 hover:text-brand transition">
          {actionLabel} <ArrowRight className="w-3 h-3 transition-transform duration-300 group-hover/more:translate-x-0.5" />
        </Link>
      )}
    </div>
  );
}

function normalizeTimelineItem(item, kind, source, sourcePriority) {
  const slug = item.slug || item.id;
  const label = kind === "event" ? item.name : item.title;
  const url = kind === "event" ? `/events/${slug}` : kind === "tournament" ? `/tournaments/${slug}` : `/fastlap/${slug}`;
  return { ...item, kind, source, sourcePriority, url, label };
}

/**
 * Neben der Datums-Kachel (#1318) ein mehrtägiges Event ohne zweites Datum: „3 Tage“, läuft es, dazu der Stand
 * („3 Tage · Tag 2 läuft“). Ohne Zahl der Tage bleibt die ganze Zeile vom Server.
 */
function multiDayLine(schedule) {
  if (!schedule?.count) return scheduleLine(schedule);
  const now = ["running", "break"].includes(schedule.now?.state) ? schedule.now.text : "";
  return [`${schedule.count} Tage`, now].filter(Boolean).join(" · ");
}

const MAX_LEAGUE_ROWS = 2;

function buildHomeTimeline(state) {
  if (!state) return [];
  const groups = [
    ["live", state.live || {}, 0],
    ["today", state.today || {}, 1],
    ["soon", state.soon || {}, 2],
    ["upcoming", state.upcoming || {}, 3],
  ];
  const byKey = new Map();
  for (const [source, group, sourcePriority] of groups) {
    const rows = [
      ...(group.events || []).map((x) => normalizeTimelineItem(x, "event", source, sourcePriority)),
      ...(group.tournaments || []).map((x) => normalizeTimelineItem(x, "tournament", source, sourcePriority)),
      ...(group.challenges || []).map((x) => normalizeTimelineItem(x, "fastlap", source, sourcePriority)),
    ];
    for (const item of rows) {
      const key = `${item.kind}-${item.id || item.slug}`;
      const existing = byKey.get(key);
      if (!existing || item.sourcePriority < existing.sourcePriority) {
        byKey.set(key, item);
      }
    }
  }
  // Liga-Seasons (#2324): wie ein Event, einsortiert nach dem nächsten Datum, das zählt (Anmeldeschluss, Start, Spielwoche).
  // Höchstens zwei, damit laufende Seasons Events und Turniere nicht verdrängen; offene Anmeldungen zuerst.
  const signupFirst = (row) => (["open", "upcoming"].includes(row?.application?.state) ? 0 : 1);
  const leagueRows = [...(state.leagues || [])].sort((a, b) => signupFirst(a) - signupFirst(b)).slice(0, MAX_LEAGUE_ROWS);
  for (const row of leagueRows) {
    const item = leagueTimelineItem(row);
    byKey.set(`${item.kind}-${item.id}`, item);
  }
  const sortTime = (item) => (item.kind === "league" ? leagueSortTime(item) : eventSortTime(item));
  return [...byKey.values()].sort((a, b) => {
    const liveRankA = a.public_phase?.state === "live" ? 0 : 1;
    const liveRankB = b.public_phase?.state === "live" ? 0 : 1;
    if (liveRankA !== liveRankB) return liveRankA - liveRankB;
    const da = sortTime(a);
    const db = sortTime(b);
    if (da !== db) return da - db;
    return a.sourcePriority - b.sourcePriority;
  });
}

function homeNews(state, excludeId) {
  if (!state?.news?.length) return [];
  const featuredId = excludeId || state.featured_news?.[0]?.id;
  return state.news.filter((n) => n.id !== featuredId).slice(0, 8);
}
