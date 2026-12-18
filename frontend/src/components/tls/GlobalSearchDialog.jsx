import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { CalendarDays, FileText, HelpCircle, Newspaper, RotateCcw, ScrollText, Search, Trophy, UserRound, Users } from "lucide-react";
import { rememberSearch } from "@/lib/recentSearches";
import { api, resolveMediaUrl } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { asInstant } from "@/lib/vienna";
import { hervorheben } from "@/lib/searchMatch";
import { groupStarts } from "@/lib/groupStarts";
import { useLoad } from "@/hooks/useLoad";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { SEARCH_INPUT_CLASS, SEARCH_PLACEHOLDER, SearchFrame, SearchIdle } from "@/components/tls/GlobalSearch";

// Der Suchdialog (#1145, #1237), erst beim ersten Öffnen geladen (#2650): Lupe, Tastenkürzel, Begriff und Ruhe-Ansicht
// stehen in GlobalSearch, hier die Suche selbst.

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

const LIST_ID = "global-search-list";
const MAX_ANSWERS = 3;

function formatDate(value) {
  if (!value) return "";
  const date = asInstant(value);
  if (Number.isNaN(date.getTime())) return "";
  return formatWhen(date, { time: false });
}

// Öffentliche Antworten der FAQ (#1237): erst beim ersten Öffnen nachgeladen, damit der Start die Fragen nicht mitlädt.
// Einmal geladen, steht die Suche darin auch beim nächsten Öffnen gleich bereit.
let answersModule = null;
let answerSearchLoaded = null;
function loadAnswers() {
  answersModule ||= import("@/hilfe/antworten").then((module) => {
    if (module?.sucheAntworten) answerSearchLoaded = module.sucheAntworten;
    return module;
  }).catch(() => {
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

/** Steht nur, solange die Suche offen ist. `idle`: Ruhe-Ansicht aus GlobalSearch (letzte Suchen, Schnellzugriffe). */
export function GlobalSearchDialog({ query, setQuery, inputRef, onClose, shortcut, idle, setRecent }) {
  const [answerSearch, setAnswerSearch] = useState(() => answerSearchLoaded);
  const [active, setActive] = useState(0);
  const navigate = useNavigate();
  const trimmed = query.trim();

  useEffect(() => {
    if (answerSearch) return undefined;
    let alive = true;
    loadAnswers().then((module) => {
      if (alive && module?.sucheAntworten) setAnswerSearch(() => module.sucheAntworten);
    });
    return () => { alive = false; };
  }, [answerSearch]);

  // Escape schließt, Tab bleibt in der Suche, danach steht der Fokus wieder auf der Lupe (#937).
  const panelRef = useModalBehavior(true, onClose);

  // Fokus ins Suchfeld, die Einfügemarke ans Ende - dort steht, was während des Ladens schon getippt wurde (#2650).
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const input = inputRef.current;
      if (!input) return;
      input.focus();
      input.setSelectionRange?.(input.value.length, input.value.length);
    }, 50);
    return () => window.clearTimeout(timer);
  }, [inputRef]);

  // Nur die Antwort auf den aktuellen Begriff zählt (#985): ein neuer Begriff, Leeren oder Schließen lässt eine laufende
  // Suche verfallen (und bricht sie ab); Laden und Fehler gehören nur zur aktiven Suche.
  const search = useLoad(trimmed.length >= 2 ? ["search", trimmed] : null, ({ signal }) => (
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

  const remember = () => {
    if (trimmed.length >= 2) setRecent(rememberSearch(trimmed));
  };
  const choose = (item) => {
    remember();
    onClose();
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

  const starts = groupStarts(grouped.map(([, rows]) => rows.length));
  return (
    <SearchFrame
      panelRef={panelRef}
      onClose={onClose}
      shortcut={shortcut}
      input={(
        <input
          ref={inputRef}
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          onKeyDown={onInputKeyDown}
          placeholder={SEARCH_PLACEHOLDER}
          aria-label="Suchbegriff"
          role="combobox"
          aria-expanded={showResults}
          aria-controls={showResults ? LIST_ID : undefined}
          aria-autocomplete="list"
          aria-activedescendant={showResults ? optionId(active) : undefined}
          enterKeyHint="search"
          autoComplete="off"
          spellCheck={false}
          className={SEARCH_INPUT_CLASS}
          data-testid="global-search-input"
        />
      )}
    >
      {trimmed.length < 2 ? (
        <SearchIdle {...idle} />
      ) : loading ? (
        <div className="py-12 text-center tls-type-label text-quiet" role="status">Suche läuft...</div>
      ) : error ? (
        <div className="py-12 text-center tls-type-small" role="alert">
          <p className="text-warn">{error}</p>
          <button type="button" onClick={search.reload} className="tls-hit mt-3 inline-flex items-center gap-1.5 tls-type-label text-brand hover:underline">
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" /> Nochmal versuchen
          </button>
        </div>
      ) : grouped.length ? (
        <div id={LIST_ID} role="listbox" aria-label="Treffer" className="space-y-4">
          {grouped.map(([kind, rows], group) => (
            <div key={kind} role="group" aria-labelledby={`global-search-group-${kind}`} data-testid={`global-search-group-${kind}`}>
              <div id={`global-search-group-${kind}`} className="mb-2 tls-type-label text-quiet">{KIND_META[kind]?.group || KIND_META[kind]?.label || "Treffer"}</div>
              <div className="space-y-1.5">
                {rows.map((item, row) => {
                  const position = starts[group] + row;
                  return (
                    <SearchResult
                      key={`${item.kind}:${item.url}`}
                      id={optionId(position)}
                      item={item}
                      query={trimmed}
                      selected={position === active}
                      onHover={() => setActive(position)}
                      onClose={() => { remember(); onClose(); }}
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
    </SearchFrame>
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
      className={`flex items-center gap-3 rounded-sm border p-3 transition-colors hover:border-brand/45 hover:bg-[#0F1D23] ${selected ? "border-brand/45 bg-[#0F1D23]" : "border-white/10 bg-[#121212]"}`}
    >
      <div className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-sm border border-white/10 bg-black/30 text-brand">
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
      <span className="hidden tls-type-label text-brand sm:inline">{meta.label}</span>
    </Link>
  );
}
