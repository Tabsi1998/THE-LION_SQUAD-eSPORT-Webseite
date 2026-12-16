import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { CalendarDays, Clock, Newspaper, Search, Trophy, UserRound, Users, X } from "lucide-react";
import { toast } from "sonner";
import { clearRecentSearches, forgetSearch, loadRecentSearches } from "@/lib/recentSearches";
import { importWithReload } from "@/lib/chunkReload";
import { useModalBehavior } from "@/hooks/useModalBehavior";

// Die Suche (#1145, #1237) in zwei Teilen (#2650): Hier stehen Lupe, Tastenkürzel und der Rahmen des Fensters samt
// Ruhe-Ansicht (letzte Suchen, Schnellzugriffe, Tasten). Die eigentliche Suche - Treffer, Antworten der FAQ, Pfeiltasten,
// Fokusfalle - steht in GlobalSearchDialog und lädt erst beim ersten Öffnen nach, beim Zeigen auf die Lupe schon vorab.
// Bis sie da ist, steht derselbe Rahmen mit derselben Ruhe-Ansicht als Platzhalter - beim Laden springt nichts.

export const QUICK_LINKS = [
  { label: "Turniere", to: "/tournaments", icon: Trophy },
  { label: "Events", to: "/events", icon: CalendarDays },
  { label: "News", to: "/news", icon: Newspaper },
  { label: "Spieler", to: "/players", icon: UserRound },
  { label: "Teams", to: "/teams", icon: Users },
];

// Taste wie in der Bilder-Übernahme (ResultImageImport).
const KBD = "px-1 py-px rounded-[3px] border border-white/15 bg-white/5 font-sans tls-type-small text-white/60";
export const SEARCH_INPUT_CLASS = "min-w-0 flex-1 bg-transparent text-base text-white outline-none placeholder:text-white/35";
export const SEARCH_PLACEHOLDER = "Seiten, Turniere, News, Spieler suchen";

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

/** Öffnet die Suche von außen, etwa über den Knopf auf der 404-Seite (#3018): `window.dispatchEvent(new Event(...))`. */
export const OPEN_SEARCH_EVENT = "tls:open-search";

function isMac() {
  return typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent || "");
}

// Der Suchdialog (#2650): einmal geladen, bleibt er im Speicher - das zweite Öffnen zeigt ihn sofort. Jeder Fehler gibt
// den nächsten Versuch frei. Nur das echte Öffnen lädt nach einem Deploy mit veraltetem Dateinamen die Seite einmal neu
// (chunkReload) - das Vorladen beim Zeigen auf die Lupe nie: Wer gerade ein Formular ausfüllt, verlöre sonst die Eingabe.
let dialogModule = null;
let dialogPromise = null;
const importDialog = () => import("@/components/tls/GlobalSearchDialog");

function track(promise) {
  const tracked = promise.then((module) => {
    dialogModule = module;
    return module;
  }, (error) => {
    if (dialogPromise === tracked) dialogPromise = null;
    throw error;
  });
  dialogPromise = tracked;
  return tracked;
}

/** Lädt den Suchdialog zum Öffnen - mehrfach aufrufbar, lädt nur einmal. Scheitert ein laufendes Vorladen, folgt ein
 *  neuer Versuch, diesmal mit dem einmaligen Neuladen nach einem Deploy. */
export function loadSearchDialog() {
  if (dialogPromise) return dialogPromise.catch(() => track(importWithReload(importDialog)));
  return track(importWithReload(importDialog));
}

/** Vorladen (Zeigen auf die Lupe, Antippen, Fokus): schlichter Import ohne Neuladen, Fehler bleiben folgenlos. */
export function preloadSearchDialog() {
  if (!dialogPromise) track(importDialog());
  // Bewusst still: nur Vorladen - beim Öffnen lädt der Dialog erneut und meldet sich, wenn er fehlt.
  return dialogPromise.catch(() => null);
}

function preload() {
  void preloadSearchDialog();
}

/** Fenster der Suche: Hintergrund, Fläche, Zeile mit Suchfeld und Schließen, Inhalt, Tasten-Zeile am PC. */
export function SearchFrame({ panelRef, onClose, input, shortcut, busy = false, children }) {
  return (
    <div className="fixed inset-0 z-[120] bg-black/75 backdrop-blur-sm px-3 py-4 sm:py-10" role="dialog" aria-modal="true" aria-label="Website durchsuchen" aria-busy={busy || undefined}>
      {/* Klick daneben schließt - nur für die Maus; Tastatur und Vorleseprogramm nehmen Escape oder „Schließen“. */}
      <div className="absolute inset-0 cursor-default" aria-hidden="true" onClick={onClose} data-testid="global-search-backdrop" />
      <div ref={panelRef} className="relative mx-auto flex max-h-[calc(100dvh-2rem)] w-full max-w-2xl flex-col overflow-hidden rounded-sm border border-white/10 bg-[#0A0A0A] shadow-2xl shadow-black/80">
        <div className="flex items-center gap-3 border-b border-white/10 px-4 py-3">
          <Search className="h-4 w-4 text-brand" aria-hidden="true" />
          {input}
          <button type="button" onClick={onClose} className="p-2 text-white/50 transition hover:text-white" aria-label="Schließen" data-testid="global-search-close">
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="overflow-y-auto overscroll-contain p-3">{children}</div>
        {/* Am PC: die Tasten der Suche. Am Handy gibt es keine Tastatur-Kürzel - die Zeile fehlt dort. */}
        <div className="hidden items-center gap-4 border-t border-white/10 px-4 py-2 tls-type-small text-white/40 md:flex" aria-hidden="true" data-testid="global-search-keys">
          <span><kbd className={KBD}>↑</kbd> <kbd className={KBD}>↓</kbd> wählen</span>
          <span><kbd className={KBD}>Enter</kbd> öffnen</span>
          <span><kbd className={KBD}>Esc</kbd> schließen</span>
          <span className="ml-auto"><kbd className={KBD}>{shortcut}</kbd> oder <kbd className={KBD}>/</kbd> öffnet die Suche</span>
        </div>
      </div>
    </div>
  );
}

/** Ruhe-Ansicht unter dem Suchfeld (weniger als zwei Buchstaben): letzte Suchen und Schnellzugriffe. */
export function SearchIdle({ recent, onPick, onForget, onClear, onNavigate }) {
  return (
    <>
      {recent.length ? (
        <section className="mb-3" data-testid="global-search-recent">
          <div className="mb-2 flex items-center justify-between">
            <span className="tls-type-label text-quiet">Letzte Suchen</span>
            <button type="button" onClick={onClear} className="tls-type-small font-bold text-brand hover:underline" data-testid="global-search-recent-clear">Alle löschen</button>
          </div>
          <div className="space-y-1">
            {recent.map((entry) => (
              <div key={entry} className="flex items-center gap-2 rounded-sm border border-white/10 bg-[#121212] px-3">
                <button type="button" onClick={() => onPick(entry)} className="flex min-h-11 flex-1 items-center gap-2 text-left tls-type-small text-white/80 hover:text-white" data-testid={`global-search-recent-${entry}`}>
                  <Clock className="h-3.5 w-3.5 text-white/40" /> {entry}
                </button>
                <button type="button" onClick={() => onForget(entry)} className="p-2 text-white/40 hover:text-white" aria-label={`„${entry}“ aus den letzten Suchen löschen`} data-testid={`global-search-recent-remove-${entry}`}>
                  <X className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>
      ) : null}
      <div className="grid gap-2 sm:grid-cols-5">
        {QUICK_LINKS.map(({ label, to, icon: Icon }) => (
          <Link
            key={to}
            to={to}
            onClick={onNavigate}
            className="flex min-h-20 flex-col items-center justify-center gap-2 rounded-sm border border-white/10 bg-white/[0.03] px-3 py-4 text-center tls-type-label text-white/70 transition hover:border-brand/45 hover:text-brand"
          >
            <Icon className="h-4 w-4" />
            {label}
          </Link>
        ))}
      </div>
    </>
  );
}

/**
 * Platzhalter beim ersten Öffnen (#2650): dasselbe Fenster, das Feld zeigt den Begriff (Getipptes sammelt GlobalSearch).
 * Es ist schon ein Fenster wie der Dialog: Fokus darin (im Suchfeld), Tab bleibt drin, der Hintergrund ist mit `inert`
 * gesperrt, Escape schließt - useModalBehavior wie im Dialog. Kommt der Dialog, übernimmt er; der Fokus kehrt am Ende zur
 * Lupe zurück.
 */
function SearchPlaceholder({ query, onClose, shortcut, idle }) {
  const panelRef = useModalBehavior(true, onClose);
  return (
    <SearchFrame
      panelRef={panelRef}
      onClose={onClose}
      shortcut={shortcut}
      busy
      input={<input value={query} readOnly aria-label="Suchbegriff" placeholder={SEARCH_PLACEHOLDER} className={SEARCH_INPUT_CLASS} data-testid="global-search-input-placeholder" />}
    >
      <SearchIdle {...idle} />
    </SearchFrame>
  );
}

// Die Suche (#1145): dieselbe wie in der App - ab zwei Buchstaben, Treffer nach Art gruppiert. Neu sind die letzten fünf
// Suchen (im Browser, beim Abmelden gelöscht). Am Handy öffnet die Lupe im Kopf dieselbe Suche.
// #1237: findet auch Seiten („Mitgliedsbeitrag“, „Statuten“, „Kontakt“) und Antworten der FAQ, die Treffer-Wörter stehen
// fett. Am PC öffnen Strg+K (Mac: Cmd+K) und `/` die Suche von überall - nicht beim Tippen in einem Feld. Pfeiltasten
// wählen einen Treffer, Enter öffnet ihn, Escape schließt (Muster combobox + listbox).
// Begriff und letzte Suchen stehen hier, damit sie Schließen und Öffnen überdauern wie bisher (#2650).
export function GlobalSearch() {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [recent, setRecent] = useState(() => loadRecentSearches());
  const [Dialog, setDialog] = useState(() => dialogModule?.GlobalSearchDialog || null);
  const inputRef = useRef(null);
  const location = useLocation();
  const shortcut = useMemo(() => (isMac() ? "⌘K" : "Strg+K"), []);
  const ready = Boolean(Dialog);

  useEffect(() => {
    setOpen(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    if (open) setRecent(loadRecentSearches());
  }, [open]);

  // Erstes Öffnen: den Dialog holen. Lädt er nicht, geht das Fenster wieder zu und ein Hinweis sagt es - der nächste
  // Klick versucht es neu. (Ein veralteter Dateiname nach einem Deploy lädt stattdessen die Seite einmal neu.)
  useEffect(() => {
    if (!open || ready) return undefined;
    let alive = true;
    loadSearchDialog().then((module) => {
      if (alive) setDialog(() => module.GlobalSearchDialog);
    }, () => {
      if (!alive) return;
      setOpen(false);
      toast.error("Suche konnte nicht geladen werden – bitte erneut versuchen");
    });
    return () => { alive = false; };
  }, [open, ready]);

  // Strg+K / Cmd+K und `/` öffnen die Suche von überall (#1237). Ist sie offen, holt Strg+K den Fokus ins Suchfeld zurück.
  // Solange der Platzhalter steht, geht kein Tastendruck verloren: Buchstaben (auch `/`) und die Rücktaste wirken auf den
  // Begriff, den der Dialog dann übernimmt; Escape schließt. Im geladenen Dialog übernimmt das Suchfeld bzw. useModalBehavior.
  useEffect(() => {
    const onKeyDown = (event) => {
      if (open && !ready) {
        if (event.key === "Escape") {
          setOpen(false);
          return;
        }
        if (!event.ctrlKey && !event.metaKey && !event.altKey && !event.isComposing) {
          if (event.key.length === 1) {
            event.preventDefault();
            setQuery((current) => current + event.key);
            return;
          }
          if (event.key === "Backspace") {
            event.preventDefault();
            setQuery((current) => current.slice(0, -1));
            return;
          }
        }
      }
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
  }, [open, ready]);

  useEffect(() => {
    const onOpen = () => setOpen(true);
    window.addEventListener(OPEN_SEARCH_EVENT, onOpen);
    return () => window.removeEventListener(OPEN_SEARCH_EVENT, onOpen);
  }, []);

  const close = () => setOpen(false);
  const idle = {
    recent,
    onPick: setQuery,
    onForget: (entry) => setRecent(forgetSearch(entry)),
    onClear: () => { clearRecentSearches(); setRecent([]); },
    onNavigate: close,
  };

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        onPointerEnter={preload}
        onPointerDown={preload}
        onFocus={preload}
        className="tls-hit inline-flex h-10 w-10 items-center justify-center rounded-sm border border-white/10 text-white/70 transition hover:border-brand/50 hover:text-brand hover:bg-brand/10"
        aria-label="Suche öffnen"
        aria-keyshortcuts="Control+K Meta+K /"
        title={`Suche (${shortcut} oder /)`}
        data-testid="global-search-open"
      >
        <Search className="h-4 w-4" />
      </button>

      {open && (Dialog ? (
        <Dialog query={query} setQuery={setQuery} inputRef={inputRef} onClose={close} shortcut={shortcut} idle={idle} setRecent={setRecent} />
      ) : (
        <SearchPlaceholder query={query} onClose={close} shortcut={shortcut} idle={idle} />
      ))}
    </>
  );
}
