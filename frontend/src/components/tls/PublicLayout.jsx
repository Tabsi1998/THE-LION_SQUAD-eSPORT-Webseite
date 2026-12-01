import { Link, useLocation, useNavigate } from "react-router-dom";
// Nur `m` mit dem kleinen Satz domAnimation (#2511): Das Handy-Menü blendet und gleitet nur. Das volle `motion` zöge Ziehen
// und Layout-Bewegung (Projection) in den Start, obwohl sie erst Seiten brauchen, die ohnehin nachgeladen werden.
import { AnimatePresence, LazyMotion, MotionConfig, domAnimation, m } from "framer-motion";
import { SOCIAL_ICONS, socialIconFor, socialInk } from "@/lib/socialIcons";
import { motionTransition } from "@/lib/motion";
import { takeTransitionShown, transitionPending } from "@/lib/viewTransition";
import { ChannelIcon } from "@/components/tls/ChannelIcon";
import { useAuth } from "@/context/AuthContext";
import { userMenuEntries, userMenuTestId } from "@/pages/user/profile/constants";
import { useUnreadChats } from "@/hooks/useChats";
import { Logo } from "@/components/tls/Logo";
import { MainNav, MobileNav } from "@/components/tls/MainNav";
import { InvitationBanner } from "@/components/tls/InvitationBanner";
import { CrownCelebration } from "@/components/tls/CrownCelebration";
import { LevelUpCelebration } from "@/components/tls/LevelUpCelebration";
import { SponsorTicker } from "@/components/tls/SponsorTicker";
import { PartnerTicker } from "@/components/tls/PartnerTicker";
import { GlobalSearch } from "@/components/tls/GlobalSearch";
import { openCookieSettings } from "@/components/tls/CookieConsent";
import { SeasonFooterSlot, SeasonMenuSlot, SeasonWidgetSlot } from "@/seasons/SeasonSlots";
import { countLogoClick } from "@/seasons/secretFinds";
import { DiscordLiveLine, useDiscordNow } from "@/components/tls/DiscordNow";
import { GuestDecoSwitch } from "@/seasons/DecoSwitch";
import { WhatsNewLink } from "@/components/tls/WhatsNewLink";
import { api } from "@/lib/api";
import { devWarn } from "@/lib/devWarn";
import { getCachedBranding, onBrandingUpdated, setCachedBranding } from "@/lib/brandingEvents";
import { contactLines, footerButtons, footerColumns } from "@/lib/siteFooter";
import { StoreButton } from "@/components/tls/StoreButton";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { Menu, X, LogOut, Shield, ShieldCheck, Megaphone, ArrowUp, Smartphone, ClipboardList, UserRound, Eye } from "lucide-react";
import { isAnyAdmin, mfaSetupPath, showsDutyEntry } from "@/lib/permissions";
import { UserMenu } from "@/components/tls/UserMenu";
import { Suspense, useCallback, useMemo, useRef, useState, useEffect } from "react";
import { OfflineBar } from "@/components/tls/OfflineBar";
import { RouteProgress } from "@/components/tls/RouteProgress";
import { useMobileMenu } from "@/lib/mobileMenu";
import { lazyPage } from "@/lib/chunkReload";
import { OptionalBoundary } from "@/components/tls/OptionalBoundary";

// Die Glocke gibt es nur angemeldet (#936): samt Liste, Abzeichen und Kronen-Abgleich lädt sie erst dann und hält bis
// dahin ihren Platz frei (gleich groß wie der Knopf), damit die Kopfzeile nicht springt. Derselbe Platzhalter bleibt
// stehen, wenn sie nicht lädt (Ladefehler oder Absturz).
function BellPlaceholder() {
  return <span className="w-10 h-10 shrink-0" aria-hidden="true" data-testid="notification-bell-placeholder" />;
}
const BELL_PLACEHOLDER = <BellPlaceholder />;
const NotificationBell = lazyPage(
  () => import("@/components/tls/NotificationBell").then((module) => ({ default: module.NotificationBell })),
  { optional: true, fallback: BellPlaceholder },
);

export function PublicLayout({ children }) {
  const { user, logout, isAdmin, adminNeedsSecondFactor, isClubMember } = useAuth();
  const location = useLocation();
  const routeFade = useRouteFade(location.pathname);
  // Geteilt mit dem Rahmen des Seitenwechsels (#1324) - ein Tipp aufs Menü während des Ladens geht nicht verloren.
  const [mobileOpen, setMobileOpen] = useMobileMenu(location.pathname);
  const [branding, setBranding] = useState(getCachedBranding());
  const [siteBanners, setSiteBanners] = useState([]);
  const [showScrollTop, setShowScrollTop] = useState(false);
  const [headerCompact, setHeaderCompact] = useState(false);
  const loadBranding = useCallback(async () => {
    try {
      const { data } = await api.get("/settings/public");
      setCachedBranding(data || {});
      setBranding(data || {});
    } catch (error) {
      // Das Branding aus dem Zwischenspeicher bleibt stehen - ein Fehlschlag soll keine Seite stören (#937).
      devWarn("Branding nicht nachgeladen", error);
    }
  }, []);
  const loadSiteBanner = useCallback(async () => {
    try {
      const { data } = await api.get("/settings/site-banners");
      setSiteBanners(Array.isArray(data?.items) ? data.items : []);
    } catch {
      setSiteBanners([]);
    }
  }, []);

  useEffect(() => {
    const unsubscribe = onBrandingUpdated((next) => setBranding(next || {}));
    loadBranding();
    return unsubscribe;
  }, [loadBranding]);
  useApiInvalidation(loadBranding, ["settings", "branding"]);
  useEffect(() => { loadSiteBanner(); }, [loadSiteBanner, user?.id, isClubMember, isAdmin]);
  useApiInvalidation(loadSiteBanner, ["settings", "branding"]);
  useEffect(() => {
    const updateScrollTopVisibility = () => {
      setShowScrollTop(window.scrollY > 520);
      // Kopfleiste (#1072): ab 24 px Scrollweg flacher, am Seitenanfang wieder in voller Höhe.
      setHeaderCompact(window.scrollY > 24);
    };
    updateScrollTopVisibility();
    window.addEventListener("scroll", updateScrollTopVisibility, { passive: true });
    return () => window.removeEventListener("scroll", updateScrollTopVisibility);
  }, []);
  const nav = useNavigate();
  // Die Zahl am Menü „Community“ (#1148): ungelesene Chats.
  const unreadChats = useUnreadChats(user?.id);
  const closeMobile = () => setMobileOpen(false);
  const scrollToTop = () => window.scrollTo({ top: 0, behavior: "smooth" });
  const clubName = branding?.club_name || "THE LION SQUAD";
  const tagline = branding?.tagline || "eSports";
  const footerContact = contactLines(branding);
  const footerCta = footerButtons(branding);
  // „Discord jetzt“ im Block „Dabei sein“ (#854): die Zahlen neben dem Knopf; ohne eigene Einladung die des Widgets.
  const discordNow = useDiscordNow();
  const widgetInvite = /^https:\/\//i.test(String(discordNow?.invite || "")) ? discordNow.invite : "";
  const discordHref = footerCta.discord || widgetInvite;
  const twitchUrl = getTwitchUrl(branding?.twitch_channel);
  const socialLinks = getFooterSocialLinks(branding, twitchUrl);

  return (
    // Ohne eigenen Hintergrund: das Schwarz kommt von <html> (index.css), damit der Winterhimmel hinter dem Inhalt liegt.
    <div className="min-h-screen max-w-full overflow-x-clip text-white flex flex-col">
      <a href="#main-content" className="tls-skip-link">Zum Inhalt springen</a>
      {/* Kopfleiste (#1072): beim Scrollen flacher - Fläche und Zeile rücken zusammen, der Kopf behält im Seitenfluss
          seine Höhe (index.css, .tls-header). Mit offenem Handy-Menü bleibt sie in voller Höhe. Die Unschärfe liegt
          auf der Fläche und nicht mehr am Kopf selbst: so öffnet die Suche ihr Fenster über die ganze Seite. */}
      <header className="tls-header sticky top-0 z-50" data-compact={headerCompact && !mobileOpen ? "1" : "0"} data-testid="site-header" data-chat-chrome="">
        <div className="relative">
        <div aria-hidden="true" className="tls-header__bg absolute inset-0 backdrop-blur-xl bg-[#0A0A0A]/80 border-b border-white/10" data-testid="site-header-bg" />
        <div className="tls-header__row relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-5 min-[1440px]:px-8 h-16 md:h-20 flex items-center justify-between gap-4 lg:gap-3 min-[1440px]:gap-4" data-testid="site-header-row">
          {/* Kompakte Kopfzeile (#1234): zwischen 1024 und 1439 px steht das ganze Menü in der Zeile - dort nur der Löwenkopf
              statt des Schriftzugs, Login als Personen-Symbol, „Beitreten“ statt „Mitglied werden“ und engere Menüpunkte
              (MainNav). Der Logo-Rahmen schrumpft nie; darunter und ab 1440 px bleibt alles wie bisher. Alles hängt an EINER Grenze:
              ab `lg` kompakt, ab `min-[1440px]` zurück - so ist bei Zoom/hoher DPI nie beides aus. */}
          <div className="flex items-center min-w-0 lg:shrink-0 min-[1440px]:shrink" data-testid="site-header-brand">
            <span className="inline-flex lg:hidden min-[1440px]:inline-flex" data-header-logo="wordmark"><span className="tls-header__logo"><Logo size="lg" onClick={countLogoClick} /></span></span>
            <span className="hidden lg:inline-flex min-[1440px]:hidden" data-header-logo="mascot"><span className="tls-header__logo"><Logo variant="mascot" size="lg" onClick={countLogoClick} /></span></span>
            <SeasonWidgetSlot />
          </div>
          <MainNav isClubMember={isClubMember} signedIn={Boolean(user)} badges={{ community: unreadChats }} />
          <div className="flex items-center gap-2">
            <GlobalSearch />
            {user ? (
              <>
                {/* Lädt die Glocke nicht, bleibt still ihr Platz frei - die Kopfzeile kippt nicht (#936). */}
                <OptionalBoundary quiet placeholder={BELL_PLACEHOLDER}>
                  <Suspense fallback={BELL_PLACEHOLDER}>
                    <NotificationBell />
                  </Suspense>
                </OptionalBoundary>
                {/* Benutzermenü statt sechs Knöpfen (#282, #2059): Dashboard, die Gruppen von „Mein Bereich“, Admin, Abmelden.
                    Die Chats stehen seit #1148 unter Community - kein zweiter Knopf dafür im Kopf. */}
                <UserMenu />
              </>
            ) : (
              <>
                <Link
                  to="/login"
                  data-testid="nav-login"
                  title="Anmelden"
                  className="tls-hit hidden md:inline-flex items-center px-3 py-2 lg:h-10 lg:w-10 lg:justify-center lg:p-0 lg:border lg:border-white/10 lg:rounded-sm min-[1440px]:h-auto min-[1440px]:w-auto min-[1440px]:justify-start min-[1440px]:px-3 min-[1440px]:py-2 min-[1440px]:border-0 min-[1440px]:rounded-none tls-type-label whitespace-nowrap text-white/80 hover:text-[#29B6E8] lg:hover:border-[#29B6E8]/50 lg:hover:bg-[#29B6E8]/10 min-[1440px]:hover:bg-transparent transition"
                >
                  <UserRound aria-hidden="true" className="hidden lg:block min-[1440px]:hidden w-4 h-4" />
                  <span className="lg:sr-only min-[1440px]:not-sr-only">Anmelden</span>
                </Link>
                <Link
                  to="/register"
                  data-testid="nav-register"
                  className="tls-btn tls-btn--primary inline-flex px-4 py-2 lg:px-3 min-[1440px]:px-4 tls-type-label lg:whitespace-nowrap min-[1440px]:whitespace-normal rounded-sm"
                >
                  <span className="lg:hidden min-[1440px]:inline">Mitglied werden</span>
                  <span className="hidden lg:inline min-[1440px]:hidden">Beitreten</span>
                </Link>
              </>
            )}
            <button
              data-testid="nav-mobile-toggle"
              className="tls-hit lg:hidden p-2 text-white"
              onClick={() => setMobileOpen((v) => !v)}
              aria-label={mobileOpen ? "Menü schließen" : "Menü öffnen"}
              aria-expanded={mobileOpen}
              aria-controls="mobile-navigation"
            >
              {mobileOpen ? <X className="w-5 h-5" /> : <Menu className="w-5 h-5" />}
            </button>
          </div>
        </div>
        </div>
        {/* Handy-Menü (#1072): gleitet herein und hinaus; mit „Bewegung reduzieren“ blendet es nur. Es liegt über dem
            Inhalt (absolut unter der Leiste), statt den Kopf zu vergrößern: so springt die Seite beim Öffnen nicht, und
            Saison-Deko, die an der Kopfzeile hängt, bleibt an ihrem Platz und verschwindet unter dem Menü. */}
        <LazyMotion features={domAnimation}>
        <MotionConfig reducedMotion="user">
        <AnimatePresence initial={false}>
        {mobileOpen && (
          <m.div id="mobile-navigation" key="mobile-navigation" initial={{ opacity: 0, y: -12 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, y: -12 }} transition={motionTransition("mid")}
            className="lg:hidden absolute inset-x-0 top-full border-t border-b border-white/10 bg-[#0A0A0A] shadow-2xl shadow-black/60 max-h-[calc(100vh-4rem)] overflow-y-auto">
            <div className="px-4 py-4 flex flex-col gap-1">
              <SeasonMenuSlot onClose={closeMobile} />
              <MobileNav isClubMember={isClubMember} signedIn={Boolean(user)} onClose={closeMobile} />
              <div className="border-t border-white/10 mt-3 pt-3 space-y-0.5">
                {user && isAdmin && adminNeedsSecondFactor && (
                  <Link to={mfaSetupPath("/admin")} onClick={closeMobile} data-testid="nav-mfa-setup-mobile" className="block px-3 py-2 tls-type-label text-[#29B6E8]">
                    <ShieldCheck className="w-3.5 h-3.5 inline mr-1.5" /> 2FA einrichten
                  </Link>
                )}
                {user && isAdmin && !adminNeedsSecondFactor && (
                  <Link to="/admin" onClick={closeMobile} className="block px-3 py-2 tls-type-label text-[#29B6E8]">
                    <Shield className="w-3.5 h-3.5 inline mr-1.5" /> Admin
                  </Link>
                )}
                {showsDutyEntry(user) && (
                  <Link to="/admin" onClick={closeMobile} data-testid="nav-duty-mobile" className="block px-3 py-2 tls-type-label text-[#29B6E8]">
                    <ClipboardList className="w-3.5 h-3.5 inline mr-1.5" /> Mein Dienst
                  </Link>
                )}
                {user ? (
                  <>
                    {/* Wie im Benutzermenü am PC (#2059): Dashboard und die Gruppen von „Mein Bereich“, dazu das öffentliche Profil. */}
                    {userMenuEntries({ mitglied: Boolean(user.is_club_member) || isAnyAdmin(user) }).map((entry) => (
                      <Link key={entry.key} to={entry.to} onClick={closeMobile} data-testid={userMenuTestId(entry.key, "-mobile")} className="block px-3 py-2 tls-type-label text-white/80">
                        <entry.icon className="w-3.5 h-3.5 inline mr-1.5" /> {entry.label}
                      </Link>
                    ))}
                    <Link to={`/u/${encodeURIComponent(user.username)}`} onClick={closeMobile} data-testid={userMenuTestId("profile", "-mobile")} className="block px-3 py-2 tls-type-label text-white/80">
                      <Eye className="w-3.5 h-3.5 inline mr-1.5" /> So sehen andere mich
                    </Link>
                    <button
                      type="button"
                      data-testid="nav-logout-mobile"
                      onClick={async () => {
                        if (await logout()) {
                          closeMobile();
                          nav("/");
                        }
                      }}
                      className="w-full text-left px-3 py-2 tls-type-small font-semibold uppercase tracking-wider text-quiet"
                    >
                      <LogOut className="w-3.5 h-3.5 inline mr-1.5" /> Abmelden
                    </button>
                  </>
                ) : (
                  <>
                    <Link to="/login" onClick={closeMobile} className="block px-3 py-2 tls-type-label text-white/80">Anmelden</Link>
                    <Link to="/register" onClick={closeMobile} className="block px-3 py-2 tls-type-label text-[#29B6E8]">Registrieren</Link>
                  </>
                )}
              </div>
              {/* Saison-Deko für Gäste (#1239): am Handy unten im Menü statt ganz unten in der Fußzeile. */}
              <div className="mt-3 empty:hidden"><GuestDecoSwitch variant="menu" /></div>
              <div className="mt-8">
                <SponsorTicker compact placement="footer" />
              </div>
            </div>
          </m.div>
        )}
        </AnimatePresence>
        </MotionConfig>
        </LazyMotion>
        {/* Laden im Vereinsstil (#1324): die dünne Linie unter dem Kopf, solange eine Seite lädt. */}
        <RouteProgress />
      </header>
      {/* Chat am Handy als Vollbild (#1243): alles mit data-chat-chrome - Kopf, Leisten über und unter dem Inhalt, Fußzeile -
          fällt weg, solange eine Unterhaltung offen ist (index.css, html[data-chat-fullscreen]). `contents`: ohne eigene Box. */}
      <div className="contents" data-chat-chrome="">
        {/* Ohne Netz (#1152): „Offline · Stand 14:05“ - der Inhalt darunter bleibt stehen. */}
        <OfflineBar />
        <SiteBannerSlot banners={siteBanners} pathname={location.pathname} slot="below_nav" />
        {/* Einladung zum Verein (#507): nur für angemeldete Konten, die noch nicht Mitglied sind. */}
        {user && !isClubMember ? <InvitationBanner pathname={location.pathname} /> : null}
      </div>
      {/* Seitenwechsel (#1073): der neue Inhalt blendet ein (index.css, .tls-route); der erste Aufbau bleibt ohne. */}
      <main id="main-content" tabIndex={-1} data-route-fade={routeFade || undefined} className="tls-route flex-1 min-w-0 max-w-full overflow-x-clip">{children}</main>
      <CrownCelebration />
      <LevelUpCelebration />
      <div className="contents" data-chat-chrome="">
        <SiteBannerSlot banners={siteBanners} pathname={location.pathname} slot="above_footer" />
        <SiteBannerSlot banners={siteBanners} pathname={location.pathname} slot="bottom_fixed" />
      </div>
      {/* Footer (#403, #431): Mitmach-Streifen mit Discord-Knopf und Play-Badge über den Sponsoren,
          Sponsoren-Streifen, drei Spalten mit den Hauptbereichen, Kontakt aus den Vereinsdaten,
          Bottom-Bar ohne Versionsnummer (die steht im Admin unter System). */}
      <footer className="relative border-t border-white/10 bg-[#0A0A0A] mt-24 min-w-0 max-w-full overflow-x-clip pb-16 lg:pb-0" data-chat-chrome="">
        <SeasonFooterSlot />
        <div className="border-b border-white/5 bg-[#0D0D0E]" data-testid="footer-cta">
          {/* Satz und Knöpfe (#1219): bis 1023 px untereinander - oben der Satz in voller Breite, darunter die Knöpfe,
              die bei Platzmangel umbrechen. Ab 1024 px nebeneinander; der Satz behält mindestens 18rem, die Knopfleiste
              bricht um, statt den Satz zu einer Wortsäule zu drücken. */}
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 flex flex-col lg:flex-row lg:items-center justify-between gap-4 min-w-0">
            <div className="min-w-0 lg:flex-1 lg:min-w-[18rem]" data-testid="footer-cta-text">
              <div className="tls-type-label text-[#29B6E8]">Dabei sein</div>
              <div className="mt-1 tls-type-small text-white/65">Auf Discord ist das Rudel jeden Tag da — mit der LionsAPP hast du Termine, Turniere und Chat am Handy.</div>
            </div>
            {/* Knopfleiste (#425): Discord als offizieller Knopf; die LionsAPP als eigene Store-Knöpfe (#1084) für Google
                Play und den App Store, je erst mit Link - sonst „bald …“ (für beide zusammen ein Chip). */}
            <div className="flex flex-wrap items-center gap-3 min-w-0 lg:justify-end" data-testid="footer-buttons">
              <DiscordLiveLine discord={discordNow} />
              {discordHref && (
                <a href={discordHref} target="_blank" rel="noreferrer" data-testid="footer-discord-button" className="inline-flex items-center gap-2 rounded-md bg-[#5865F2] px-4 py-2.5 tls-type-small font-bold text-white hover:bg-[#4752C4] transition">
                  <svg className="w-5 h-5" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d={SOCIAL_ICONS.discord.path} /></svg> Discord beitreten
                </a>
              )}
              {footerCta.playStoreUrl && <StoreButton href={footerCta.playStoreUrl} testId="footer-play-button" />}
              {footerCta.appStoreUrl && <StoreButton href={footerCta.appStoreUrl} small="Laden im" big="App Store" icon="apple" testId="footer-appstore-button" />}
              {!footerCta.playStoreUrl && !footerCta.appStoreUrl ? (
                <span data-testid="footer-apps-soon" className="inline-flex items-center gap-2 rounded-md border border-white/15 px-4 py-2.5 tls-type-small text-white/55">
                  <Smartphone className="w-4 h-4" /> {footerCta.bothSoonLabel}
                </span>
              ) : (
                <>
                  {!footerCta.playStoreUrl && (
                    <span data-testid="footer-play-soon" className="inline-flex items-center gap-2 rounded-md border border-white/15 px-4 py-2.5 tls-type-small text-white/55">
                      <Smartphone className="w-4 h-4" /> {footerCta.playSoonLabel}
                    </span>
                  )}
                  {!footerCta.appStoreUrl && (
                    <span data-testid="footer-appstore-soon" className="inline-flex items-center gap-2 rounded-md border border-white/15 px-4 py-2.5 tls-type-small text-white/55">
                      <Smartphone className="w-4 h-4" /> {footerCta.appSoonLabel}
                    </span>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
          {/* Sponsoren, darunter eine Stufe kleiner die Partner - jedes Band mit kleiner Überschrift wie die Spalten
              darunter, dazwischen klarer Abstand. Über den Sponsoren ist so viel Luft wie unter den Partnern (48 px).
              Ohne Sponsoren und ohne Partner fällt der Block samt Linie weg. */}
          <div className="pb-11 border-b border-white/5 empty:hidden" data-testid="footer-logo-bands">
            <SponsorTicker compact placement="footer" heading="Sponsoren" />
            <PartnerTicker className="[&:not(:first-child)]:mt-10" />
          </div>
          <div className="mt-10 grid grid-cols-2 md:grid-cols-4 gap-8 min-w-0" data-testid="footer-columns">
            {footerColumns(branding, { isMember: isClubMember }).map((column) => (
              // „Mitmachen“ steht am Handy allein in seiner Zeile: über die ganze Breite, Links in zwei Spalten (#2295) - kürzer statt länger.
              <nav key={column.key} aria-label={column.title} data-testid={`footer-column-${column.key}`} className={column.key === "join" ? "min-w-0 col-span-2 md:col-span-1" : "min-w-0"}>
                <div className="tls-type-label text-[#29B6E8]">{column.title}</div>
                <ul className={column.key === "join" ? "mt-4 grid grid-cols-2 md:grid-cols-1 gap-x-8 gap-y-2 tls-type-small text-white/65" : "mt-4 space-y-2 tls-type-small text-white/65"}>
                  {column.links.map((link) => (
                    <li key={link.label}>
                      {link.external ? (
                        <a href={link.href} target="_blank" rel="noreferrer" className="hover:text-white transition">{link.label}</a>
                      ) : (
                        <Link to={link.to} className="hover:text-white transition">{link.label}</Link>
                      )}
                    </li>
                  ))}
                </ul>
              </nav>
            ))}
            <div className="col-span-2 md:col-span-1 min-w-0" data-testid="footer-contact">
              <Logo size="lg" asLink={false} />
              {footerContact.any && (
                <address className="mt-4 not-italic tls-type-small text-white/65 space-y-1">
                  {footerContact.name && <div className="font-bold text-white/85">{footerContact.name}</div>}
                  {footerContact.address.map((line) => <div key={line}>{line}</div>)}
                  {footerContact.email && <div><a href={`mailto:${footerContact.email}`} className="hover:text-white transition">{footerContact.email}</a></div>}
                  {footerContact.zvr && <div className="text-white/45">{footerContact.zvr}</div>}
                </address>
              )}
              <div className="mt-4 flex flex-wrap gap-1.5" data-testid="footer-socials">
                {socialLinks.map((social, index) => (
                  <a key={`${social.platform}-${index}`} href={social.url} target="_blank" rel="noreferrer" data-testid={`footer-${social.platform}`} aria-label={social.label} className="tls-social"
                    style={{ "--tls-social": social.ink === "#0A0A0A" && social.color === "#FFFFFF" ? "#FFFFFF" : social.color }}>
                    <ChannelIcon kind={social.platform} className="w-4 h-4" />
                    <span className="tls-social__name" aria-hidden="true">{social.label}</span>
                  </a>
                ))}
              </div>
            </div>
          </div>
        </div>
        {/* Reihe 2 — Bottom Bar; der Strich darüber ist die Kante, auf der die Saison-Deko steht (#662) */}
        <div className="border-t border-white/5" data-season-line="footer">
          <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-5 flex flex-col md:flex-row items-center justify-between gap-3 tls-type-small text-quiet min-w-0">
            <span>
              © {new Date().getFullYear()} {clubName} — {tagline}. Alle Rechte vorbehalten.
              {/* Version der Website (aus package.json, pflegt release-please); heller wie „Status“ für den Kontrast. */}
              {import.meta.env.VITE_WEBSITE_VERSION && (
                <span className="text-white/60 whitespace-nowrap" data-testid="footer-version"> · Version {import.meta.env.VITE_WEBSITE_VERSION}</span>
              )}
            </span>
            <div className="flex flex-wrap items-center justify-center md:justify-end gap-x-2.5 gap-y-2 md:gap-4">
              <Link to="/imprint" className="hover:text-[#29B6E8] transition" data-testid="footer-imprint">Impressum</Link>
              <Link to="/privacy" className="hover:text-[#29B6E8] transition" data-testid="footer-privacy">Datenschutz</Link>
              <Link to="/terms" className="hover:text-[#29B6E8] transition">Nutzungsbedingungen</Link>
              {/* Statusseite (#1657): ob Website und Server gerade laufen. Heller als die Nachbarn, damit der Kontrast WCAG AA
                  erfüllt (die übrigen Links stehen als Bestand in e2e/prueftor-bekannt.json). */}
              <Link to="/status" className="text-white/60 hover:text-[#29B6E8] transition" data-testid="footer-status">Status</Link>
              <button type="button" onClick={openCookieSettings} className="hover:text-[#29B6E8] transition">Cookies</button>
              <WhatsNewLink className="hover:text-[#29B6E8] transition" />
              {/* Der Deko-Schalter (#634) steht hier nur für Gäste; Angemeldete stellen ihn unter Einstellungen →
                  Darstellung ein (#1146) - die Wahl gilt fürs Konto, auch in der App. Bis 1023 px steht er im Handy-Menü
                  (#1239), hier erst ab 1024 px. */}
              <GuestDecoSwitch className="hidden lg:inline-flex" />
            </div>
          </div>
        </div>
      </footer>
      {showScrollTop && (
        <button
          type="button"
          onClick={scrollToTop}
          className="tls-scroll-top fixed bottom-[calc(4rem+env(safe-area-inset-bottom,0px)+8px)] lg:bottom-5 right-4 z-50 inline-flex h-11 w-11 items-center justify-center rounded-sm border border-[#29B6E8]/45 bg-[#0A0A0A]/90 text-[#29B6E8] shadow-[0_0_18px_rgba(41,182,232,0.22)] backdrop-blur transition hover:bg-[#29B6E8] hover:text-black"
          aria-label="Nach oben"
          title="Nach oben"
          data-testid="scroll-top-btn"
          data-chat-chrome=""
        >
          <ArrowUp className="h-5 w-5" />
        </button>
      )}
    </div>
  );
}

function bannerMatchesPath(banner, pathname) {
  const path = pathname || "/";
  const scope = banner?.scope || "all";
  if (scope === "all") return true;
  if (scope === "tournaments") return path.startsWith("/esports") || path.startsWith("/tournaments") || path.startsWith("/tournament");
  if (scope === "fastlap") return path.startsWith("/esports") || path.startsWith("/fastlap") || path.startsWith("/f1");
  if (scope === "events") return path.startsWith("/events") || path.startsWith("/event");
  if (scope === "news") return path.startsWith("/news");
  if (scope === "community") return ["/community", "/players", "/teams", "/servers"].some((prefix) => path.startsWith(prefix));
  if (scope === "servers") return path.startsWith("/servers");
  if (scope === "members") return ["/members", "/membership", "/about", "/board", "/values", "/references"].some((prefix) => path.startsWith(prefix));
  if (scope === "custom") {
    const custom = String(banner?.path || "").trim();
    if (!custom) return false;
    const normalized = custom.startsWith("/") ? custom : `/${custom}`;
    return path === normalized || path.startsWith(`${normalized.replace(/\/+$/, "")}/`);
  }
  return false;
}

function SiteBannerSlot({ banners, pathname, slot }) {
  const visible = useMemo(
    () => (banners || []).filter((banner) => (banner.position || "below_nav") === slot && bannerMatchesPath(banner, pathname)).slice(0, slot === "bottom_fixed" ? 1 : 3),
    [banners, pathname, slot],
  );
  useEffect(() => {
    visible.forEach((banner) => {
      const key = `tls-banner-seen:${banner.id}`;
      if (!banner.id || sessionStorage.getItem(key)) return;
      sessionStorage.setItem(key, "1");
      // Bewusst still: nur die Zählung der Anzeige.
      api.post("/settings/site-banners/impression", { banner_id: banner.id }).catch(() => {});
    });
  }, [visible]);
  if (!visible.length) return null;
  return (
    <div className={slot === "bottom_fixed" ? "" : "space-y-0"}>
      {visible.map((banner) => <SiteBanner key={banner.id || banner.text} banner={banner} />)}
    </div>
  );
}

function SiteBanner({ banner }) {
  if (!banner?.enabled || !banner?.text) return null;
  const position = banner.position || "below_nav";
  const tone = banner.tone || "info";
  const style = banner.style || "neon";
  const isTicker = (banner.mode || "ticker") === "ticker";
  const text = String(banner.text || "").trim();
  const repeated = `${text}  •  `;
  const content = repeated.repeat(8);
  const speed = bannerTickerDuration(text, banner.speed_seconds);
  const linkUrl = String(banner.link_url || "");
  const linkLabel = banner.link_label || "Mehr";
  const trackClick = () => {
    // Bewusst still: nur die Zählung des Klicks.
    if (banner.id) api.post("/settings/site-banners/click", { banner_id: banner.id }).catch(() => {});
  };
  const link = linkUrl
    ? /^https?:\/\//i.test(linkUrl)
      ? <a href={linkUrl} target="_blank" rel="noreferrer" onClick={trackClick} className="tls-site-banner__link">{linkLabel}</a>
      : <Link to={linkUrl} onClick={trackClick} className="tls-site-banner__link">{linkLabel}</Link>
    : null;
  return (
    <div className={`tls-site-banner tls-site-banner--${tone} tls-site-banner--${style} tls-site-banner--pos-${position}`} style={{ "--tls-marquee-duration": `${speed}s` }}>
      <div className="tls-site-banner__inner">
        <Megaphone className="w-4 h-4 shrink-0" />
        <div className={`tls-site-banner__text ${isTicker ? "tls-site-banner__text--ticker" : ""}`}>
          {isTicker ? (
            <span className="tls-marquee-track" aria-label={text}>
              <span>{content}</span>
              <span aria-hidden="true">{content}</span>
            </span>
          ) : (
            <span>{text}</span>
          )}
        </div>
        {link}
      </div>
    </div>
  );
}

function bannerTickerDuration(text, configuredSpeed) {
  const saved = Number(configuredSpeed || 22);
  const automatic = Math.ceil(String(text || "").length / 3.6);
  return Math.max(8, Math.min(180, Math.max(saved, automatic)));
}

// Seitenwechsel (#1073): der neue Inhalt blendet ein, der erste Aufbau nach dem Laden nicht. Jede Seite baut ihren
// Rahmen selbst auf - deshalb merkt sich das Modul, ob in diesem Seitenaufruf schon eine Seite gezeigt wurde, und
// die nächste startet mit der Animation. Wechselt nur der Pfad derselben Seite, wechselt der Name zwischen zwei
// gleichen Animationen, damit sie neu startet.
let pageShown = false;

function useRouteFade(pathname) {
  // Blendet der Browser selbst über (#1073, lib/viewTransition), blendet der Inhalt nicht noch einmal ein.
  const [name, setName] = useState(() => (pageShown && !transitionPending() ? "a" : ""));
  const previous = useRef(pathname);
  // Nur beim ersten Aufbau (mit dem Pfad, mit dem die Seite kam) - danach zählt der Wechsel unten.
  const firstPath = useRef(pathname);
  useEffect(() => {
    pageShown = true;
    takeTransitionShown(firstPath.current);
  }, []);
  useEffect(() => {
    if (previous.current === pathname) return;
    previous.current = pathname;
    if (takeTransitionShown(pathname)) return;
    setName((value) => (value === "a" ? "b" : "a"));
  }, [pathname]);
  return name;
}

const DEFAULT_SOCIAL_LINKS = [
  { platform: "discord", label: "Discord", url: "https://discord.com/invite/thelionsquadesports" },
  { platform: "whatsapp", label: "WhatsApp Kanal", url: "https://whatsapp.com/channel/0029VaaWufTGU3BNG6VOxo1I" },
  { platform: "facebook", label: "Facebook", url: "https://www.facebook.com/thelionsquadesports" },
  { platform: "instagram", label: "Instagram", url: "https://instagram.com/thelionsquadesports" },
  { platform: "tiktok", label: "TikTok", url: "https://www.tiktok.com/@thelionsquadesports" },
  { platform: "youtube", label: "YouTube", url: "https://www.youtube.com/@TheLionSquadeSports" },
  { platform: "twitch", label: "Twitch", url: "https://www.twitch.tv/the_lion_squad_esports" },
];

function getFooterSocialLinks(branding, twitchUrl) {
  const source = Array.isArray(branding?.social_links) && branding.social_links.length
    ? branding.social_links
    : DEFAULT_SOCIAL_LINKS.map((social) => ({
      ...social,
      url:
        social.platform === "discord" ? branding?.discord_invite_url || social.url :
        social.platform === "whatsapp" ? branding?.whatsapp_channel_url || social.url :
        social.platform === "facebook" ? branding?.facebook_url || social.url :
        social.platform === "instagram" ? branding?.instagram_url || social.url :
        social.platform === "tiktok" ? branding?.tiktok_url || social.url :
        social.platform === "youtube" ? branding?.youtube_url || social.url :
        social.platform === "twitch" ? twitchUrl :
        social.url,
    }));
  return source
    .filter((social) => social?.enabled !== false && social?.url)
    .map((social) => {
      const platform = String(social.platform || "custom").toLowerCase();
      const icon = socialIconFor(platform);
      const merged = { color: icon.color, fill: icon.fill, hoverClass: icon.hoverClass, ...social, platform, label: social.label || platform };
      // Social-Logos (#1083): Logo und Winkel in der Markenfarbe; `ink` bleibt für Flächen in Markenfarbe (Partnerseiten).
      return { ...merged, ink: socialInk(merged.color) };
    });
}

function getTwitchUrl(value) {
  const fallback = "https://www.twitch.tv/the_lion_squad_esports";
  const raw = String(value || "").trim();
  if (!raw) return fallback;
  if (/^https?:\/\//i.test(raw)) return raw;
  return `https://www.twitch.tv/${raw.replace(/^@/, "")}`;
}
