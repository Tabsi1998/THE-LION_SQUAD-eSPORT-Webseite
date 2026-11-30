import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { CalendarDays, Clock, FileText, HelpCircle, Newspaper, RotateCcw, ScrollText, Search, Trophy, UserRound, Users, X } from "lucide-react";
import { clearRecentSearches, forgetSearch, loadRecentSearches, rememberSearch } from "@/lib/recentSearches";
import { api, resolveMediaUrl } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
import { hervorheben } from "@/lib/searchMatch";
import { useLoad } from "@/hooks/useLoad";
import { useModalBehavior } from "@/hooks/useModalBehavior";

// `group`: Überschrift der Gruppe, sonst `label` (#1237: „Seiten“ und „Antworten“ in der Mehrzahl).
const KIND_META = {
  page: { label: "Seite", group: "Seiten", icon: FileText },
  tournament: { label: "Turnier", icon: Trophy },
  event: { label: "Event", icon: CalendarDays },
  news: { label: "News", icon: Newspaper },
  player: { label: "Spieler", icon: UserRound },
  team: { label: "Team", icon: Users },
  league_rules: { label: "Regeln", icon: ScrollText },
  faq: { label: "Antwort", group: "Antworten", icon: HelpCircle },
};

const QUICK_LINKS = [
  { label: "Turniere", to: "/tournaments", kind: "tournament" },
  { label: "Events", to: "/events", kind: "event" },
  { label: "News", to: "/news", kind: "news" },
  { label: "Spieler", to: "/players", kind: "player" },
  { label: "Teams", to: "/teams", kind: "team" },
];

const LIST_ID = "global-search-list";
// Taste wie in der Bilder-Übernahme (ResultImageImport).
const KBD = "px-1 py-px rounded-[3px] border border-white/15 bg-white/5 font-sans tls-type-small text-white/60";
const MAX_ANSWERS = 3;

function formatDate(value) {
  if (!value) return "";
  const date = asInstant(value);
  if (Number.isNaN(date.getTime())) return "";
  return formatWhen(date, { time: false });
}

/** Tippt jemand gerade in ein Feld? Dann gehören `/` und Strg+K dem Feld (#1237) - im Text-Editor ist Strg+K ein Link. */
export function isTyping(target) {
  if (!target || typeof target.closest !== "function") return false;
  return Boolean(target.isContentEditable || target.closest("input, textarea, select, [contenteditable=''], [contenteditable='true']"));
}

/**
 * Tastenkürzel, die die Suche öffnen (#1237): Strg+K bzw. Cmd+K, und `/` ohne Strg/Cmd (Umschalt erlaubt - auf deutschen
 * Tastaturen ist / Umschalt+7). Strg+Umschalt+K gehört dem Browser (Firefox: Konsole). Ohne Wiederholung beim Halten.
 */
export function opensSearch(event) {
  if (event.defaultPrevented || event.isComposing || event.repeat || event.altKey) return false;
  if (event.key === "/" && !event.ctrlKey && !event.metaKey) return true;
  return Boolean(event.ctrlKey || event.metaKey) && !event.shiftKey && String(event.key).toLowerCase() === "k";
}

function isMac() {
  return typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
}

// Öffentliche Antworten der FAQ (#1237): erst beim ersten Öffnen nachgeladen, damit der Start die Fragen nicht mitlädt.
let answersModule = null;
function loadAnswers() {
  answersModule ||= import("@/hilfe/antworten").catch(() => {
    answersModule = null;
    return null;
  });
  return answersModule;
}

/** Treffer des Servers und öffentliche Antworten in Gruppen: Seiten zuerst, Antworten zuletzt (#1237). */
export function groupResults(items, answers = []) {
  const seen = new Set();
  const all = [...items, ...answers].filter((item) => {
    const key = `${item.kind}:${item.url}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const map = new Map();
  all.forEach((item) => {
    const key = item.kind || "other";
    if (!map.has(key)) map.set(key, []);
    const rows = map.get(key);
    if (key !== "faq" || rows.length < MAX_ANSWERS) rows.push(item);
  });
  const rank = (kind) => (kind === "page" ? 0 : kind === "faq" ? 2 : 1);
  return [...map.entries()].sort(([a], [b]) => rank(a) - rank(b));
}

// Die Suche (#1145): dieselbe wie in der App - ab zwei Buchstaben, Treffer nach Art gruppiert. Neu sind die letzten fünf
// Suchen (im Browser, beim Abmelden gelöscht). Am Handy öffnet die Lupe im Kopf dieselbe Suche.
// #1237: findet auch Seiten („Mitgliedsbeitrag“, „Statuten“, „Kontakt“) und Antworten der FAQ, die Treffer-Wörter stehen
// fett. Am PC öffnen Strg+K (Mac: Cmd+K) und `/` die Suche von überall - nicht beim Tippen in einem Feld. Pfeiltasten
// wählen einen Treffer, Enter öffnet ihn, Escape schließt (Muster combobox + listbox).
export function GlobalSearch() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [recent, setRecent] = useState(() => loadRecentSearches());
  const [answerSearch, setAnswerSearch] = useState(null);
  const [active, setActive] = useState(0);
  const inputRef = useRef(null);
  const location = useLocation();
  const navigate = useNavigate();
  const trimmed = query.trim();
  const shortcut = useMemo(() => (isMac() ? "⌘K" : "Strg+K"), []);

  useEffect(() => {
    setOpen(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    if (open) setRecent(loadRecentSearches());
  }, [open]);

  useEffect(() => {
    if (!open || answerSearch) return undefined;
    let alive = true;
    loadAnswers().then((module) => {
      if (alive && module?.sucheAntworten) setAnswerSearch(() => module.sucheAntworten);
    });
    return () => { alive = false; };
  }, [open, answerSearch]);

  // Escape schließt, Tab bleibt in der Suche, danach steht der Fokus wieder auf der Lupe (#937).
  const panelRef = useModalBehavior(open, () => setOpen(false));

  // Strg+K / Cmd+K und `/` öffnen die Suche von überall (#1237). Ist sie offen, holt Strg+K den Fokus ins Suchfeld zurück.
  useEffect(() => {
    const onKeyDown = (event) => {
      if (!opensSearch(event)) return;
      if (open) {
        if (event.key === "/") return;
        event.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
        return;
      }
      if (isTyping(event.target)) return;
      // Ein anderes Fenster (Dialog, Blatt) ist offen: das bleibt vorne.
      if (document.querySelector('[aria-modal="true"]')) return;
      event.preventDefault();
      setOpen(true);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open]);

  useEffect(() => {
    if (!open) return undefined;
    const timer = window.setTimeout(() => inputRef.current?.focus(), 50);
    return () => window.clearTimeout(timer);
  }, [open]);

  // Nur die Antwort auf den aktuellen Begriff zählt (#985): ein neuer Begriff, Leeren oder Schließen lässt eine laufende
  // Suche verfallen (und bricht sie ab); Laden und Fehler gehören nur zur aktiven Suche.
  const search = useLoad(open && trimmed.length >= 2 ? ["search", trimmed] : null, ({ signal }) => (
    api.get("/search", { params: { q: trimmed, limit: 5 }, signal }).then(({ data }) => (Array.isArray(data?.items) ? data.items : []))
  ), { debounceMs: 180 });
  const items = useMemo(() => search.data || [], [search.data]);
  const loading = search.status === "loading";
  const error = search.status === "error" ? "Suche ist gerade nicht erreichbar." : "";
  const answers = useMemo(
    () => (answerSearch && trimmed.length >= 2 ? answerSearch(trimmed, { limit: MAX_ANSWERS }) : []),
    [answerSearch, trimmed],
  );

  const grouped = useMemo(() => (search.data ? groupResults(items, answers) : []), [search.data, items, answers]);
  const flat = useMemo(() => grouped.flatMap(([, rows]) => rows), [grouped]);
  const showResults = !loading && !error && trimmed.length >= 2 && flat.length > 0;

  useEffect(() => {
    setActive(0);
  }, [flat]);

  const optionId = (index) => `global-search-option-${index}`;
  useEffect(() => {
    if (!showResults) return;
    document.getElementById(optionId(active))?.scrollIntoView?.({ block: "nearest" });
  }, [active, showResults]);

  const close = () => setOpen(false);
  const remember = () => {
    if (trimmed.length >= 2) setRecent(rememberSearch(trimmed));
  };
  const choose = (item) => {
    remember();
    close();
    navigate(item.url);
  };

  const onInputKeyDown = (event) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      if (!showResults) return;
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      setActive((current) => (current + step + flat.length) % flat.length);
      return;
    }
    if (event.key === "Enter") {
      if (showResults && flat[active]) {
        event.preventDefault();
        choose(flat[active]);
        return;
      }
      remember();
    }
  };

  let index = -1;
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="tls-hit inline-flex h-10 w-10 items-center justify-center rounded-sm border border-white/10 text-white/70 transition hover:border-[#29B6E8]/50 hover:text-[#29B6E8] hover:bg-[#29B6E8]/10"
        aria-label="Suche öffnen"
        aria-keyshortcuts="Control+K Meta+K /"
        title={`Suche (${shortcut} oder /)`}
        data-testid="global-search-open"
      >
        <Search className="h-4 w-4" />
      </button>

      {open && (
        <div className="fixed inset-0 z-[120] bg-black/75 backdrop-blur-sm px-3 py-4 sm:py-10" role="dialog" aria-modal="true" aria-label="Website durchsuchen">
          {/* Klick daneben schließt - nur für die Maus; Tastatur und Vorleseprogramm nehmen Escape oder „Schließen“. */}
          <div className="absolute inset-0 cursor-default" aria-hidden="true" onClick={close} data-testid="global-search-backdrop" />
          <div ref={panelRef} className="relative mx-auto flex max-h-[calc(100dvh-2rem)] w-full max-w-2xl flex-col overflow-hidden rounded-sm border border-white/10 bg-[#0A0A0A] shadow-2xl shadow-black/80">
            <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3">
              <Search className="h-4 w-4 text-[#29B6E8]" aria-hidden="true" />
              <input
                ref={inputRef}
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                onKeyDown={onInputKeyDown}
                placeholder="Seiten, Turniere, News, Spieler suchen"
                aria-label="Suchbegriff"
                role="combobox"
                aria-expanded={showResults}
                aria-controls={showResults ? LIST_ID : undefined}
                aria-autocomplete="list"
                aria-activedescendant={showResults ? optionId(active) : undefined}
                enterKeyHint="search"
                autoComplete="off"
                spellCheck={false}
                className="min-w-0 flex-1 bg-transparent text-base text-white outline-none placeholder:text-white/35"
                data-testid="global-search-input"
              />
              <button type="button" onClick={close} className="p-2 text-white/50 transition hover:text-white" aria-label="Schließen" data-testid="global-search-close">
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="overflow-y-auto overscroll-contain p-3">
              {trimmed.length < 2 ? (
                <>
                {recent.length ? (
                  <section className="mb-3" data-testid="global-search-recent">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="tls-type-label text-quiet">Letzte Suchen</span>
                      <button type="button" onClick={() => { clearRecentSearches(); setRecent([]); }} className="tls-type-small font-bold text-[#29B6E8] hover:underline" data-testid="global-search-recent-clear">Alle löschen</button>
                    </div>
                    <div className="space-y-1">
                      {recent.map((entry) => (
                        <div key={entry} className="flex items-center gap-2 rounded-sm border border-white/10 bg-[#121212] px-3">
                          <button type="button" onClick={() => setQuery(entry)} className="flex min-h-11 flex-1 items-center gap-2 text-left tls-type-small text-white/80 hover:text-white" data-testid={`global-search-recent-${entry}`}>
                            <Clock className="h-3.5 w-3.5 text-white/40" /> {entry}
                          </button>
                          <button type="button" onClick={() => setRecent(forgetSearch(entry))} className="p-2 text-white/40 hover:text-white" aria-label={`„${entry}“ aus den letzten Suchen löschen`} data-testid={`global-search-recent-remove-${entry}`}>
                            <X className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      ))}
                    </div>
                  </section>
                ) : null}
                <div className="grid gap-2 sm:grid-cols-5">
                  {QUICK_LINKS.map((link) => {
                    const Icon = KIND_META[link.kind].icon;
                    return (
                      <Link
                        key={link.to}
                        to={link.to}
                        onClick={close}
                        className="flex min-h-20 flex-col items-center justify-center gap-2 rounded-sm border border-white/10 bg-white/[0.03] px-3 py-4 text-center tls-type-label text-white/70 transition hover:border-[#29B6E8]/45 hover:text-[#29B6E8]"
                      >
                        <Icon className="h-4 w-4" />
                        {link.label}
                      </Link>
                    );
                  })}
                </div>
                </>
              ) : loading ? (
                <div className="py-12 text-center tls-type-label text-quiet" role="status">Suche läuft...</div>
              ) : error ? (
                <div className="py-12 text-center tls-type-small" role="alert">
                  <p className="text-warn">{error}</p>
                  <button type="button" onClick={search.reload} className="tls-hit mt-3 inline-flex items-center gap-1.5 tls-type-label text-[#29B6E8] hover:underline">
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Nochmal versuchen
                  </button>
                </div>
              ) : grouped.length ? (
                <div id={LIST_ID} role="listbox" aria-label="Treffer" className="space-y-4">
                  {grouped.map(([kind, rows]) => (
                    <div key={kind} role="group" aria-labelledby={`global-search-group-${kind}`} data-testid={`global-search-group-${kind}`}>
                      <div id={`global-search-group-${kind}`} className="mb-2 tls-type-label text-quiet">{KIND_META[kind]?.group || KIND_META[kind]?.label || "Treffer"}</div>
                      <div className="space-y-1.5">
                        {rows.map((item) => {
                          index += 1;
                          const position = index;
                          return (
                            <SearchResult
                              key={`${item.kind}:${item.url}`}
                              id={optionId(position)}
                              item={item}
                              query={trimmed}
                              selected={position === active}
                              onHover={() => setActive(position)}
                              onClose={() => { remember(); close(); }}
                            />
                          );
                        })}
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="py-12 text-center tls-type-small text-white/45" role="status">Keine Treffer gefunden.</div>
              )}
              {showResults ? <div className="sr-only" role="status">{`${flat.length} Treffer`}</div> : null}
            </div>
            {/* Am PC: die Tasten der Suche. Am Handy gibt es keine Tastatur-Kürzel - die Zeile fehlt dort. */}
            <div className="hidden items-center gap-4 border-t border-white/10 px-4 py-2 tls-type-small text-white/40 md:flex" aria-hidden="true" data-testid="global-search-keys">
              <span><kbd className={KBD}>↑</kbd> <kbd className={KBD}>↓</kbd> wählen</span>
              <span><kbd className={KBD}>Enter</kbd> öffnen</span>
              <span><kbd className={KBD}>Esc</kbd> schließen</span>
              <span className="ml-auto"><kbd className={KBD}>{shortcut}</kbd> oder <kbd className={KBD}>/</kbd> öffnet die Suche</span>
            </div>
          </div>
        </div>
      )}
    </>
  );
}

/** Text mit fett gesetzten Treffer-Wörtern (#1237). */
function Highlighted({ text, query, hitClassName, wordStart = false }) {
  return hervorheben(text, query, { wortanfang: wordStart }).map((part, i) => (part.treffer
    ? <mark key={i} className={`bg-transparent font-bold ${hitClassName}`} data-testid="global-search-hit">{part.text}</mark>
    : <span key={i}>{part.text}</span>));
}

function SearchResult({ id, item, query, selected, onHover, onClose }) {
  const meta = KIND_META[item.kind] || {};
  const Icon = meta.icon || Search;
  const date = formatDate(item.date);
  const line = [item.subtitle, date].filter(Boolean).join(" · ");
  // Seiten und Antworten findet die Suche nach Wortanfängen - fett also auch nur dort (Review #1237).
  const wordStart = item.kind === "page" || item.kind === "faq";
  return (
    <Link
      id={id}
      to={item.url}
      onClick={onClose}
      onMouseMove={onHover}
      role="option"
      aria-selected={selected}
      className={`flex items-center gap-3 rounded-sm border p-3 transition-colors hover:border-[#29B6E8]/45 hover:bg-[#0F1D23] ${selected ? "border-[#29B6E8]/45 bg-[#0F1D23]" : "border-white/10 bg-[#121212]"}`}
    >
      <div className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-sm border border-white/10 bg-black/30 text-[#29B6E8]">
        {item.image ? (
          <img src={resolveMediaUrl(item.image)} alt="" className="h-full w-full object-cover" loading="lazy" />
        ) : (
          <Icon className="h-5 w-5" />
        )}
      </div>
      <div className="min-w-0 flex-1">
        <div className="tls-wrap tls-type-body leading-snug text-white/85"><Highlighted text={item.title} query={query} hitClassName="text-white" wordStart={wordStart} /></div>
        {line && item.kind === "faq" ? (
          // Antworten sind ganze Sätze: zwei Zeilen als Vorschau, die ganze Antwort steht in der FAQ.
          <div className="mt-0.5 tls-type-small text-white/45 line-clamp-2"><Highlighted text={line} query={query} hitClassName="text-white/75" wordStart={wordStart} /></div>
        ) : line ? (
          <div className="tls-wrap mt-0.5 tls-type-small text-white/45"><Highlighted text={line} query={query} hitClassName="text-white/75" wordStart={wordStart} /></div>
        ) : null}
      </div>
      <span className="hidden tls-type-label text-[#29B6E8] sm:inline">{meta.label}</span>
    </Link>
  );
}
