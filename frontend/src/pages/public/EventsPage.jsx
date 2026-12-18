import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { eventTypeLabel } from "@/lib/eventTypes";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Reveal } from "@/components/tls/Reveal";
import { PhaseBadge } from "@/components/tls/PhaseBadge";
import { StatusChip } from "@/components/tls/StatusChip";
import { ownBadgeKind } from "@/lib/statusKinds";
import { PublicEmptyState } from "@/components/tls/PublicEmptyState";
import { PublicLoadingState } from "@/components/tls/PublicLoadingState";
import { LazyImg } from "@/components/tls/LazyImg";
import { useOptionalAuth } from "@/context/AuthContext";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { plainTextPreview } from "@/lib/textPreview";
import { FILTERS, LIST_MODES, LIST_MODE_STORAGE_KEY, buildCards, childSummary, isPast, listMode, playLabel } from "@/lib/eventGroups";
import { Calendar, ChevronDown, Flag, MapPin, Ticket, Trophy, Users as UsersIcon, Crown, Lock } from "lucide-react";
import { entryChip } from "@/lib/eventPage";
import { formatWhen } from "@/lib/datetime";
import { countText } from "@/lib/eventSeats";
import { KIND_COLORS } from "@/lib/categoryColors";
import { scheduleLine } from "@/lib/eventDays";
import { splitTournamentTitle } from "@/lib/tournamentTitle";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { toastLoadFailedOr } from "@/lib/loadProblem";

// Events (#1182): das Event als Klammer um seine Turniere und Fast Laps - eine Karte für die Herbst-LAN, darin jedes
// Turnier mit Tag, Uhrzeit, Spielart und dem eigenen Stand (aufklappbar). Turniere und Fast Laps ohne Event stehen für
// sich. Eine Filterzeile mit „Nur meine“ (#1189); „Turniere im Event“ oder „zusätzlich einzeln“ merkt sich das Gerät.

const VIS_ICON = { members: Crown, internal: Lock };

function storedMode() {
  try {
    return listMode(window.localStorage.getItem(LIST_MODE_STORAGE_KEY));
  } catch {
    return "nested";
  }
}

function rememberMode(mode) {
  try {
    window.localStorage.setItem(LIST_MODE_STORAGE_KEY, mode);
  } catch {
    // Ohne Speicher gilt die Wahl nur bis zum Neuladen.
  }
}

const asList = (data) => (Array.isArray(data) ? data : data?.items || []);

export default function EventsPage() {
  useDocumentTitle("Events", "Gaming Events, Vereinsabende, LAN-Partys, Messen und öffentliche Termine von THE LION SQUAD - eSPORTS in Tirol.");
  const auth = useOptionalAuth();
  const signedIn = Boolean(auth?.user);
  const [searchParams, setSearchParams] = useSearchParams();
  const [data, setData] = useState({ events: [], tournaments: [], fastlaps: [] });
  const [mine, setMine] = useState(null);
  const [meta, setMeta] = useState({ types: [], statuses: [] });
  const [typeFilter, setTypeFilter] = useState(searchParams.get("type") || "");
  const [tab, setTab] = useState(searchParams.get("view") === "past" ? "past" : "upcoming"); // upcoming | past
  const [filter, setFilter] = useState(() => (FILTERS.some((f) => f.key === searchParams.get("show")) ? searchParams.get("show") : "all"));
  const [onlyMine, setOnlyMine] = useState(false);
  const [mode, setMode] = useState(storedMode);
  const [loading, setLoading] = useState(true);

  // Bewusst still: nur Filter und Namen der Arten; die Liste selbst meldet ihren Ladefehler.
  useEffect(() => { api.get("/events/meta").then(({ data: body }) => setMeta(body)).catch(() => {}); }, []);

  const load = useCallback(() => {
    setLoading(true);
    const params = new URLSearchParams({ compact: "true", limit: "90" });
    if (tab === "upcoming") params.set("upcoming", "true");
    Promise.all([
      api.get(`/events?${params.toString()}`).then(({ data: body }) => asList(body)).catch(toastLoadFailedOr([], "Ein Teil des Kalenders konnte nicht geladen werden.", "events-page:events")),
      api.get("/tournaments?compact=true&limit=200&league=exclude").then(({ data: body }) => asList(body)).catch(toastLoadFailedOr([], "Ein Teil des Kalenders konnte nicht geladen werden.", "events-page:tournaments")),
      api.get("/f1/challenges?compact=true&limit=200").then(({ data: body }) => asList(body)).catch(toastLoadFailedOr([], "Ein Teil des Kalenders konnte nicht geladen werden.", "events-page:fastlaps")),
    ])
      .then(([events, tournaments, fastlaps]) => setData({ events, tournaments, fastlaps }))
      .finally(() => setLoading(false));
  }, [tab]);

  useEffect(() => {
    load();
  }, [load]);

  // Der eigene Stand (#1189) - nur mit Konto, und nur für die Person selbst.
  const loadMine = useCallback(() => {
    if (!signedIn) {
      setMine(null);
      return;
    }
    api.get("/calendar/mine").then(({ data: body }) => setMine(body && typeof body === "object" ? body : null)).catch(() => setMine(null));
  }, [signedIn]);
  useEffect(() => { loadMine(); }, [loadMine]);

  useApiInvalidation(load, ["events", "tournaments", "f1"]);

  useEffect(() => {
    const nextTab = searchParams.get("view") === "past" ? "past" : "upcoming";
    const nextType = searchParams.get("type") || "";
    if (nextTab !== tab) setTab(nextTab);
    if (nextType !== typeFilter) setTypeFilter(nextType);
  }, [searchParams, tab, typeFilter]);

  const updateEventFilters = (patch) => {
    const nextTab = Object.prototype.hasOwnProperty.call(patch, "view") ? patch.view : tab;
    const nextType = Object.prototype.hasOwnProperty.call(patch, "type") ? patch.type : typeFilter;
    const nextShow = Object.prototype.hasOwnProperty.call(patch, "show") ? patch.show : filter;
    setTab(nextTab);
    setTypeFilter(nextType);
    setFilter(nextShow);
    setSearchParams((current) => {
      const params = new URLSearchParams(current);
      if (nextTab === "past") params.set("view", "past");
      else params.delete("view");
      if (nextType) params.set("type", nextType);
      else params.delete("type");
      if (nextShow && nextShow !== "all") params.set("show", nextShow);
      else params.delete("show");
      return params;
    }, { replace: true });
  };

  const chooseMode = (value) => {
    setMode(value);
    rememberMode(value);
  };

  const cards = useMemo(() => {
    const events = data.events.filter((e) => {
      if (typeFilter && e.event_type !== typeFilter) return false;
      const phaseState = e.public_phase?.state || e.event_phase?.state || e.status;
      if (tab === "past" && !["completed", "archived", "results_published"].includes(phaseState)) return false;
      return true;
    });
    // Eine Event-Art gewählt: dann geht es um Events - Turniere und Fast Laps ohne Event treten zurück.
    const keep = (item) => !typeFilter && (tab === "past" ? isPast(item) : !isPast(item));
    return buildCards({ events, tournaments: data.tournaments, fastlaps: data.fastlaps }, { mode, filter, onlyMine: signedIn && onlyMine, mine, keep });
  }, [data, filter, mine, mode, onlyMine, signedIn, tab, typeFilter]);
  const filterTypes = (meta.types || []).filter((t) => !meta.primary_types || meta.primary_types.includes(t.k));

  return (
    <PublicLayout>
      <section className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <span className="tls-type-label text-[#9F7AEA]">VEREINSEVENTS</span>
        <h1 className="mt-2 tls-type-title wrap-break-word"><ShortCaps>Events</ShortCaps></h1>
        <p className="mt-3 text-white/60 max-w-2xl">
          LAN-Partys, Vereinsabende, Messen, Turniere und Fast Laps. Was zu einem Event gehört, steht in seiner Karte.
        </p>

        <div className="mt-8 flex flex-col md:flex-row gap-3 md:items-center md:justify-between min-w-0">
          <div className="flex flex-wrap gap-2 min-w-0">
            <button onClick={() => updateEventFilters({ view: "upcoming" })} data-testid="events-tab-upcoming" className={`px-4 py-2 tls-type-label rounded-sm transition ${tab === "upcoming" ? "bg-[#9F7AEA] text-black" : "border border-white/10 text-white/60 hover:text-white"}`}>Kommend</button>
            <button onClick={() => updateEventFilters({ view: "past" })} data-testid="events-tab-past" className={`px-4 py-2 tls-type-label rounded-sm transition ${tab === "past" ? "bg-white/15 text-white" : "border border-white/10 text-white/60 hover:text-white"}`}>Vergangen</button>
            <Link to="/calendar" data-testid="events-tab-calendar" aria-label="Kalender" title="Kalender" className="tls-btn tls-btn--quiet px-3 py-2 tls-type-label rounded-sm inline-flex items-center gap-1.5"><Calendar className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Kalender</span></Link>
          </div>
          <select value={typeFilter} onChange={(e) => updateEventFilters({ type: e.target.value })} data-testid="events-type-filter" aria-label="Event-Typ" className="bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm max-w-full">
            <option value="">Alle Typen</option>
            {filterTypes.map((t) => <option key={t.k} value={t.k}>{t.l}</option>)}
          </select>
        </div>

        {/* Eine Filterzeile (#1182): Alle · Events · Turniere · Fast Laps · Nur meine. */}
        <div className="mt-4 flex flex-wrap items-center gap-2 min-w-0" role="group" aria-label="Was zeigen" data-testid="events-filter">
          {FILTERS.map((f) => (
            <button key={f.key} type="button" onClick={() => updateEventFilters({ show: f.key })} aria-pressed={filter === f.key} data-testid={`events-filter-${f.key}`} className={`tls-type-label tls-btn ${filter === f.key ? "tls-btn--secondary" : "tls-btn--quiet"} px-3 py-1.5 rounded-sm`}>
              {f.label}
            </button>
          ))}
          {signedIn && (
            <button type="button" onClick={() => setOnlyMine((value) => !value)} aria-pressed={onlyMine} data-testid="events-only-mine" className={`tls-type-label tls-btn ${onlyMine ? "tls-btn--primary" : "tls-btn--quiet"} px-3 py-1.5 rounded-sm`}>
              Nur meine
            </button>
          )}
          {filter === "all" && (
            <div role="group" aria-label="Turniere eines Events" className="inline-flex gap-1 sm:ml-auto" data-testid="events-mode">
              {LIST_MODES.map((m) => (
                <button key={m.key} type="button" onClick={() => chooseMode(m.key)} aria-pressed={mode === m.key} data-testid={`events-mode-${m.key}`} className={`tls-type-small tls-btn ${mode === m.key ? "tls-btn--secondary" : "tls-btn--quiet"} px-2.5 py-1.5 rounded-sm font-bold`}>
                  {m.label}
                </button>
              ))}
            </div>
          )}
        </div>

        {loading ? (
          <PublicLoadingState cards={6} className="mt-10" />
        ) : cards.length === 0 ? (
          onlyMine && signedIn ? (
            <PublicEmptyState
              title="Hier bist du nirgends dabei"
              description="„Nur meine“ zeigt, wofür du selbst oder dein Team angemeldet bist."
              primaryAction={{ label: "Alle zeigen", onClick: () => setOnlyMine(false) }}
              className="mt-10"
            />
          ) : (
            <PublicEmptyState
              title={tab === "upcoming" ? "Aktuell nichts geplant" : "Nichts Vergangenes in dieser Auswahl"}
              description={tab === "upcoming" ? "Sobald neue Vereinsabende, LANs, Turniere oder Messe-Termine geplant sind, landen sie hier automatisch." : "Ändere die Auswahl oder wechsle zur kommenden Ansicht."}
              primaryAction={tab === "upcoming" ? { to: "/tournaments", label: "Turniere ansehen" } : { label: "Kommende Events", onClick: () => updateEventFilters({ view: "upcoming" }) }}
              secondaryAction={{ to: "/news", label: "News lesen" }}
              className="mt-10"
            />
          )
        ) : (
          <Reveal className="tls-reveal-grid mt-8 grid sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4 gap-5 items-start min-w-0" data-testid="events-list">
            {cards.map((card) => (card.kind === "event"
              ? <EventCard key={card.key} card={card} meta={meta} />
              : <SingleCard key={card.key} card={card} />))}
          </Reveal>
        )}
      </section>
    </PublicLayout>
  );
}

// Der eigene Stand als Zustands-Schild (#1306): Art aus lib/statusKinds.js (ownBadgeKind), Wort vom Server, das Team
// steht neben dem Schild - so bricht kein langer Teamname das Schild um.
function MineChip({ state, testId }) {
  if (!state) return null;
  return (
    <StatusChip
      kind={ownBadgeKind(state.state)}
      label={state.label || "Du bist dabei"}
      testId={testId}
      meta={state.team_name ? `mit ${state.team_name}` : null}
      metaTestId={testId ? `${testId}-team` : undefined}
    />
  );
}

// Ein Datumsformat (#1307): „Sa 23. Mai · 18:00“, „heute 18:00“.
function whenLine(item) {
  return formatWhen(item.start_date, { fallback: "Termin folgt" });
}

function EventCard({ card, meta }) {
  const e = card.item;
  const [open, setOpen] = useState(false);
  const VIcon = VIS_ICON[e.visibility];
  const typeLabel = eventTypeLabel(e.event_type, meta.types);
  const descriptionPreview = plainTextPreview(e.description);
  const ownChild = card.children.some((row) => row.mine);
  // Abgesagt (#2127, EV3): die Karte bleibt bis zum Termin stehen - gedämpft, mit Kennzeichen, ohne Zahl der Plätze.
  const cancelled = (e.public_phase?.state || e.status) === "cancelled";
  // Externer Anmeldelink (#2127, EV11): Plätze zählt die andere Seite, hier stünde immer 0.
  const showsSeats = !cancelled && !e.registration_url;
  const entry = cancelled ? "" : entryChip(e);
  // Die Saison-Deko an Karten (Ketten, Eier) braucht unten ein freies Band: ein Link über die ganze Karte zählt dort als
  // Bedienung. Ohne Turniere ist die Karte darum selbst der Link (wie bisher), mit Turnieren hält sie Link und Knopf.
  const shell = {
    "data-testid": `event-card-${e.slug}`,
    "data-season-perch": "card",
    "data-live": e.public_phase?.state === "live" ? "1" : undefined,
    "data-cancelled": cancelled ? "1" : undefined,
    className: `tls-card tls-reveal-item tls-card--purple group min-w-0 border border-white/10 rounded-sm bg-[#121212] overflow-hidden flex flex-col ${e.public_phase?.state === "live" ? "tls-live-frame" : ""}`,
  };
  const content = (
    <>
      {e.banner_url ? (
        <div className={`aspect-video bg-[#0A0A0A] overflow-hidden ${cancelled ? "opacity-40 grayscale" : ""}`}>
          <LazyImg src={e.banner_url} alt="" sizes="(min-width: 1024px) 33vw, (min-width: 640px) 50vw, 100vw" className="w-full h-full object-contain group-hover:scale-[1.02] transition duration-500" />
        </div>
      ) : (
        <div className="aspect-video bg-linear-to-br from-[#9F7AEA]/20 via-[#0A0A0A] to-[#0A0A0A] flex items-center justify-center">
          <Calendar className="w-10 h-10 text-[#9F7AEA]/40" />
        </div>
      )}
      <div className="p-5 flex-1 flex flex-col min-w-0">
        <div className="flex items-center gap-2 flex-wrap tls-type-label">
          <span className="text-[#9F7AEA]">{typeLabel}</span>
          <PhaseBadge phase={e.public_phase || e.event_phase} status={e.status} />
          {VIcon && <VIcon className="w-3 h-3 text-honor" />}
        </div>
        <h3 className={`tls-card__title mt-2 tls-type-card wrap-break-word ${cancelled ? "text-white/60 line-through decoration-white/40" : ""}`}>{e.name}</h3>
        {card.mine && <div className="mt-2"><MineChip state={card.mine} testId={`event-card-mine-${e.slug}`} /></div>}
        {e.start_date && (
          <div className="mt-2 flex min-w-0 items-start gap-1.5 tls-type-small text-white/60">
            <Calendar className="mt-0.5 w-3 h-3 shrink-0" />
            <span className="tls-wrap" data-testid={e.schedule?.multi_day ? "event-card-days" : undefined}>{scheduleLine(e.schedule) || formatWhen(e.start_date)}</span>
          </div>
        )}
        {e.location && (
          <div className="mt-1 flex min-w-0 items-start gap-1.5 tls-type-small text-white/60">
            <MapPin className="mt-0.5 w-3 h-3 shrink-0" /> <span className="tls-wrap">{e.location}</span>
          </div>
        )}
        {/* Eintritt beim fremden Veranstalter (#1689): „ab 12 €“ bzw. „frei“; solange unbekannt, steht nichts. */}
        {entry && (
          <div className="mt-1 flex min-w-0 items-start gap-1.5 tls-type-small text-white/60" data-testid={`event-card-entry-${e.slug}`}>
            <Ticket className="mt-0.5 w-3 h-3 shrink-0" aria-hidden="true" /> <span className="tls-wrap">Eintritt {entry}</span>
          </div>
        )}
        {/* Dieselben Wörter wie die Kopfzeile der Event-Seite (#2676): Plätze samt Begleitung „belegt“, Personen als Anmeldungen. */}
        {showsSeats && e.max_participants && (
          <div className="mt-1 inline-flex items-center gap-1.5 tls-type-small text-white/50" data-testid={`event-card-seats-${e.id}`}>
            <UsersIcon className="w-3 h-3" /> {e.registration_summary?.reserved_seats || 0}/{e.max_participants} Plätze belegt
          </div>
        )}
        {showsSeats && e.has_registration && !e.max_participants && (
          <div className="mt-1 inline-flex items-center gap-1.5 tls-type-small text-white/50" data-testid={`event-card-seats-${e.id}`}>
            <UsersIcon className="w-3 h-3" /> {countText(e.registration_summary?.registered_count, "Anmeldung", "Anmeldungen")}
          </div>
        )}
        {descriptionPreview && <p className="mt-3 tls-type-body text-white/65 line-clamp-2 flex-1">{descriptionPreview}</p>}
      </div>
    </>
  );
  if (!card.children.length) return <Link to={`/events/${e.slug}`} {...shell}>{content}</Link>;
  return (
    <article {...shell}>
      <Link to={`/events/${e.slug}`} data-testid={`event-card-link-${e.slug}`} className="flex flex-col min-w-0 flex-1">
        {content}
      </Link>
      {card.children.length > 0 && (
        <div className="border-t border-white/10">
          <button type="button" onClick={() => setOpen((value) => !value)} aria-expanded={open} data-testid={`event-card-toggle-${e.slug}`} className="tls-btn tls-btn--quiet w-full rounded-none border-0 px-5 py-3 flex items-center justify-between gap-2 tls-type-small font-bold">
            <span className="tls-wrap text-left">{childSummary(card.children)}</span>
            <span className="inline-flex items-center gap-2 shrink-0">
              {ownChild && !open && <span className="text-brand">Du bist dabei</span>}
              <ChevronDown className={`w-4 h-4 transition-transform ${open ? "rotate-180" : ""}`} />
            </span>
          </button>
          {open && (
            <ul className="px-3 pb-3 space-y-1.5" data-testid={`event-card-children-${e.slug}`}>
              {card.children.map((row) => <li key={row.key}><ChildRow row={row} event={e} /></li>)}
            </ul>
          )}
        </div>
      )}
    </article>
  );
}

// Unter seinem Event steht ein Turnier ohne den Event-Teil im Titel (#1314): „Herbst-LAN • Kleines Turnier“ heißt dort
// „Kleines Turnier“ und darf zwei Zeilen haben, statt mit „…“ zu enden. Der volle Titel bleibt im `title`.
function ChildRow({ row, event }) {
  const item = row.item;
  const name = splitTournamentTitle({ ...item, event }).name;
  const Icon = row.kind === "fastlap" ? Flag : Trophy;
  const path = row.kind === "fastlap" ? `/fastlap/${item.slug || item.id}` : `/tournaments/${item.slug || item.id}`;
  const play = playLabel(row);
  return (
    <Link to={path} data-testid={`event-child-${row.kind}-${item.id}`} className="flex items-start gap-2.5 rounded-sm border border-white/5 bg-black/20 hover:border-white/25 px-3 py-2 transition min-w-0">
      <Icon className="mt-0.5 w-3.5 h-3.5 shrink-0" style={{ color: KIND_COLORS[row.kind === "fastlap" ? "fastlap" : "tournament"] }} />
      <span className="min-w-0 flex-1">
        <span className="tls-wrap block tls-type-label text-white/45">{[whenLine(item), play].filter(Boolean).join(" · ")}</span>
        <span className="tls-wrap block tls-type-small font-bold" title={name !== item.title ? item.title : undefined}>{name}</span>
        {row.mine && <span className="mt-1 block"><MineChip state={row.mine} testId={`event-child-mine-${item.id}`} /></span>}
      </span>
    </Link>
  );
}

function SingleCard({ card }) {
  const item = card.item;
  const isLap = card.kind === "fastlap";
  const Icon = isLap ? Flag : Trophy;
  const path = isLap ? `/fastlap/${item.slug || item.id}` : `/tournaments/${item.slug || item.id}`;
  const play = playLabel(card);
  // Mit „gehört zu …“ darunter fällt der Event-Teil im Titel weg (#1314).
  const name = card.event ? splitTournamentTitle({ ...item, event: card.event }).name : item.title;
  return (
    <Link
      to={path}
      data-testid={`${card.kind}-card-${item.slug || item.id}`}
      data-season-perch="card"
      className={`tls-card tls-reveal-item ${isLap ? "" : "tls-card--gold"} group min-w-0 border border-white/10 rounded-sm bg-[#121212] overflow-hidden flex flex-col p-5`}
    >
      <div className="flex items-center gap-2 flex-wrap tls-type-label">
        <span className="inline-flex items-center gap-1" style={{ color: KIND_COLORS[isLap ? "fastlap" : "tournament"] }}><Icon className="w-3 h-3" /> {isLap ? "Fast Lap" : "Turnier"}</span>
        <PhaseBadge phase={item.public_phase} status={item.status} />
      </div>
      <h3 className="tls-card__title tls-wrap mt-2 tls-type-card" title={name !== item.title ? item.title : undefined}>{name}</h3>
      {card.mine && <div className="mt-2"><MineChip state={card.mine} testId={`${card.kind}-card-mine-${item.id}`} /></div>}
      <div className="mt-2 flex min-w-0 items-start gap-1.5 tls-type-small text-white/60">
        <Calendar className="mt-0.5 w-3 h-3 shrink-0" /> <span className="tls-wrap">{[whenLine(item), play].filter(Boolean).join(" · ")}</span>
      </div>
      {card.event && (
        <div className="tls-wrap mt-1 tls-type-small text-white/50" data-testid={`${card.kind}-card-event-${item.id}`}>gehört zu {card.event.name}</div>
      )}
    </Link>
  );
}
