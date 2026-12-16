import { useEffect, useRef } from "react";
import { Link, useLocation } from "react-router-dom";
import { noteLostLion } from "@/seasons/secretFinds";
import { adminHome, areaList } from "@/lib/permissions";
import { reportablePath } from "@/lib/reportPath";
import { useOptionalAuth } from "@/context/AuthContext";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Home, ArrowLeft, Calendar, Trophy, Newspaper, Medal, LogIn, RefreshCw, ClipboardList, Mail, Bug, Search } from "lucide-react";
import { OPEN_SEARCH_EVENT } from "@/components/tls/GlobalSearch";
import { LionArt } from "@/components/tls/LionArt";
import { LION_ART_SIZE } from "@/components/tls/PublicEmptyState";
import { api } from "@/lib/api";
import { createRoundReporter, isRoundMessage } from "@/lib/loewenSprungRounds";
import { AWARDED_EVENT } from "@/seasons/SignalSync";

// Fehlerseiten mit dem Löwen (#1325): 404 mit Lupe, 403 schlafend, 500 mit Stecker. Ein Satz für Gäste, ein Knopf, der
// weiterhilft; die Nummer steht nur noch klein darunter.
const ERROR_DEFS = {
  "404": { code: "404", art: "search", title: "Hier ist kein Rudel", desc: "Diese Seite gibt es nicht (mehr). Vielleicht hilft die Suche oder einer der Wege unten." },
  "403": { code: "403", art: "sleep", title: "Nur für Mitglieder", desc: "Du bist nicht berechtigt, diese Seite zu sehen. Melde dich an - manche Seiten sind nur für Mitglieder." },
  "500": { code: "500", art: "offline", title: "Da ist uns ein Kabel rausgerutscht", desc: "Das liegt nicht an dir. Versuch es gleich noch einmal." },
};

const QUICK_LINKS = [
  { to: "/", label: "Start", icon: Home },
  { to: "/events", label: "Events", icon: Calendar },
  { to: "/tournaments", label: "Turniere", icon: Trophy },
  { to: "/news", label: "News", icon: Newspaper },
  { to: "/seasons/current", label: "Jahreswertung", icon: Medal },
];

// Löwen-Sprung (#3018): das Mini-Spiel liegt eigenständig unter public/spiel, damit dieselbe Datei auch auf einer
// statischen Ausfallseite läuft. Hier steht es im Rahmen (gleiche Herkunft, also erlaubt), eingebettet ohne eigenen Kopf.
export const GAME_SRC = "/spiel/loewen-sprung.html?eingebettet";

function bugReportPath(pathname) {
  return `/contact?topic=report_bug&subject=${encodeURIComponent("Fehler auf der Website")}&from=${encodeURIComponent(reportablePath(pathname) || "/")}`;
}

// `title` und `primary` ersetzen Überschrift und ersten Knopf - für Angemeldete auf „Kein Zugriff“ (#1352), die keinen
// „Anmelden“-Knopf brauchen. `primary={null}` heißt: kein erster Knopf.
export function ErrorPage({ code = "404", detail = "", title = "", primary }) {
  const { pathname } = useLocation();
  const base = ERROR_DEFS[code] || ERROR_DEFS["404"];
  const def = title ? { ...base, title } : base;
  useEffect(() => {
    const previousTitle = document.title;
    let robots = document.head.querySelector('meta[name="robots"]');
    const createdRobots = !robots;
    const previousRobots = robots?.getAttribute("content");
    if (!robots) {
      robots = document.createElement("meta");
      robots.setAttribute("name", "robots");
      document.head.appendChild(robots);
    }
    robots.setAttribute("content", "noindex, nofollow");
    document.title = `${def.code} – ${def.title} | THE LION SQUAD - eSPORTS`;

    return () => {
      document.title = previousTitle;
      if (createdRobots) robots.remove();
      else if (previousRobots == null) robots.removeAttribute("content");
      else robots.setAttribute("content", previousRobots);
    };
  }, [def.code, def.title]);

  // Verlaufen (geheimer Erfolg, #615): auf der 404-Seite den Löwen anklicken. Bewusst kein Knopf - das Geheimnis soll
  // sich nicht ankündigen; der Klick hängt still am Bild.
  const lion = useRef(null);
  useEffect(() => {
    const node = lion.current;
    if (def.code !== "404" || !node) return undefined;
    node.addEventListener("click", noteLostLion);
    return () => node.removeEventListener("click", noteLostLion);
  }, [def.code]);

  // Löwen-Sprung, Teil 2 (#3018): Angemeldete melden Rundenstart und -ende an den Server - für „Verirrt, aber flink“.
  // Gäste spielen genauso, nur ohne Meldung.
  const frame = useRef(null);
  const userId = useOptionalAuth()?.user?.id || null;
  useEffect(() => {
    if (def.code !== "404" || !userId) return undefined;
    const handle = createRoundReporter({
      post: (path, body) => api.post(path, body, { skipInvalidation: true }),
      onAwarded: (count) => window.dispatchEvent(new CustomEvent(AWARDED_EVENT, { detail: { count, source: "loewen-sprung" } })),
    });
    const onMessage = (event) => {
      if (isRoundMessage(event, frame.current?.contentWindow, window.location.origin)) void handle(event.data);
    };
    window.addEventListener("message", onMessage);
    return () => window.removeEventListener("message", onMessage);
  }, [def.code, userId]);

  const goBack = () => {
    if (Number(window.history.state?.idx || 0) > 0) window.history.back();
    else window.location.assign("/");
  };

  return (
    <PublicLayout>
      <div className="min-h-[70vh] flex items-center justify-center px-4 py-16">
        <section className="max-w-3xl w-full" aria-labelledby={`error-heading-${def.code}`}>
          <div className="flex flex-col items-center gap-6 text-center lg:flex-row lg:items-center lg:gap-10 lg:text-left">
            <span ref={lion} className="inline-flex shrink-0" data-testid="error-lion">
              <LionArt art={def.art} className={`shrink-0 text-white/90 ${LION_ART_SIZE}`} />
            </span>
            <div className="min-w-0">
              <h1 id={`error-heading-${def.code}`} className="tls-type-title mb-3" data-testid={`error-title-${def.code}`}>
                {def.title}
              </h1>
              <p className="tls-type-body text-white/65" data-testid={`error-detail-${def.code}`}>{detail || def.desc}</p>
              <div className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-3 lg:justify-start">
                {primary !== undefined ? primary : def.code === "403" ? (
                  <Link to="/login" data-testid="error-login-btn" className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-5 py-2.5 rounded-sm font-bold uppercase tracking-wider tls-type-small">
                    <LogIn className="w-4 h-4" aria-hidden="true" /> Anmelden
                  </Link>
                ) : def.code === "500" ? (
                  <button type="button" onClick={() => window.location.reload()} data-testid="error-retry-btn" className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-5 py-2.5 rounded-sm font-bold uppercase tracking-wider tls-type-small">
                    <RefreshCw className="w-4 h-4" aria-hidden="true" /> Nochmal versuchen
                  </button>
                ) : null}
                <Link to="/" data-testid="error-home-btn" className={def.code === "404" ? "tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-5 py-2.5 rounded-sm tls-type-small font-bold uppercase tracking-wider" : "tls-hit inline-flex items-center gap-2 tls-type-small font-semibold text-brand hover:text-white"}>
                  <Home className="w-4 h-4" aria-hidden="true" /> Zur Startseite
                </Link>
                {def.code === "404" && (
                  <button type="button" onClick={() => window.dispatchEvent(new Event(OPEN_SEARCH_EVENT))} data-testid="error-search-btn" className="tls-hit inline-flex items-center gap-2 tls-type-small font-semibold text-brand hover:text-white">
                    <Search className="w-4 h-4" aria-hidden="true" /> Suchen
                  </button>
                )}
                <button type="button" onClick={goBack} data-testid="error-back-btn" className="tls-hit inline-flex items-center gap-2 tls-type-small font-semibold text-white/60 hover:text-white">
                  <ArrowLeft className="w-4 h-4" aria-hidden="true" /> Zurück
                </button>
                {/* Fehler melden (#2131): mit der Seite, auf der es passiert ist - nur der Pfad, nie eine Abfrage. */}
                {def.code !== "403" && (
                  <Link to={bugReportPath(pathname)} data-testid="error-report-btn" className="tls-hit inline-flex items-center gap-2 tls-type-small font-semibold text-white/60 hover:text-white">
                    <Bug className="w-4 h-4" aria-hidden="true" /> Fehler melden
                  </Link>
                )}
              </div>
              {def.code === "500" ? (
                // Statusseite (#1657): ob Website und Server gerade laufen.
                <p className="mt-5 tls-type-small text-white/55">
                  Läuft gerade etwas nicht? <Link to="/status" data-testid="error-status-link" className="tls-hit font-semibold text-brand hover:text-white">Status ansehen</Link>
                </p>
              ) : null}
              <p className="mt-6 tls-type-small text-quiet" data-testid="error-code">Fehler {def.code}</p>
            </div>
          </div>
          <div className="mt-8 grid grid-cols-2 sm:grid-cols-5 gap-2">
            {QUICK_LINKS.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.to}
                  to={item.to}
                  className="min-h-[70px] rounded-sm border border-white/10 bg-white/[0.04] px-3 py-3 flex flex-col items-center justify-center gap-2 tls-type-label text-white/70 hover:border-brand/50 hover:text-brand transition"
                >
                  <Icon className="w-4 h-4" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
          {def.code === "404" && (
            <section className="mt-10" aria-labelledby="error-game-heading" data-testid="error-game">
              <h2 id="error-game-heading" className="tls-type-label text-white/70 mb-3">Kurz verschnaufen? Spring mit dem Löwen</h2>
              <iframe
                ref={frame}
                src={GAME_SRC}
                title="Mini-Spiel Löwen-Sprung"
                loading="lazy"
                className="block w-full h-[272px] border-0"
                data-testid="error-game-frame"
              />
            </section>
          )}
        </section>
      </div>
    </PublicLayout>
  );
}

export function NotFoundPage() { return <ErrorPage code="404" />; }
const PRIMARY_BTN = "tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 px-5 py-2.5 rounded-sm tls-type-label";

// Rechte nach Bereichen (#292): die Seite sagt, welcher Bereich fehlt und wer ihn vergibt. Angemeldete (#1352) sehen
// keinen „Anmelden“-Knopf: wer einen Dienst hat, liest genau den Bereich dieser Seite und kommt mit einem Tipp zu seiner
// Arbeit; wer gar keinen Dienst hat, liest statt einer Bereichsliste, wofür die Verwaltung da ist.
export function ForbiddenPage() {
  const state = useLocation().state || {};
  const user = useOptionalAuth()?.user || null;
  const areas = Array.isArray(state.areas) && state.areas.length ? state.areas : null;
  const areaText = areas ? `Dafür fehlt dir der Bereich ${areaList(areas)}. Vergeben kann ihn der Superadmin unter Admin → Alle Benutzer.` : "";
  if (!user) return <ErrorPage code="403" detail={areaText} />;

  const home = adminHome(user);
  if (state.noDuty || home === "none") {
    const detail = (
      <>
        Die Verwaltung ist für Vereinsdienste. Du möchtest mithelfen?{" "}
        <Link to="/contact" data-testid="error-contact-link" className="font-semibold text-brand hover:text-white underline underline-offset-2">Schreib uns.</Link>
      </>
    );
    const primary = (
      <Link to="/contact" data-testid="error-contact-btn" className={PRIMARY_BTN}>
        <Mail className="w-4 h-4" aria-hidden="true" /> Schreib uns
      </Link>
    );
    return <ErrorPage code="403" title="Nur für Vereinsdienste" detail={detail} primary={primary} />;
  }
  const primary = (
    <Link to="/admin" data-testid="error-duty-btn" className={PRIMARY_BTN}>
      <ClipboardList className="w-4 h-4" aria-hidden="true" /> {home === "dashboard" ? "Zur Verwaltung" : "Zu meinem Dienst"}
    </Link>
  );
  return <ErrorPage code="403" title="Nicht dein Bereich" detail={areaText || "Für diese Seite fehlt dir ein Recht."} primary={primary} />;
}
export function ServerErrorPage() { return <ErrorPage code="500" />; }
