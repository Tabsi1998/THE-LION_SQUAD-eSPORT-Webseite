import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { DisplayStatusBanner } from "@/components/tls/DisplayStatusBanner";
import { TvScreen } from "@/components/tv/TvScreen";
import { TvFooter, TvHeader, TvKeyRefused, TvPill } from "@/components/tv/TvParts";
import { DUTY_FITS, DUTY_PAGE_MS, dutyCardTight, dutyColumns, dutyFit, dutyPages, dutyReloadDelay, shownPeople } from "@/lib/tvDuty";
import { formatClock } from "@/lib/datetime";

// TV „Wer ist gerade wo“ (#2635, Stufe 4, Teil 5): je Bereich, wer gerade Dienst hat, wer Pause macht und wer als Nächstes
// kommt - aus dem veröffentlichten Dienstplan. Nur mit dem Anzeige-Schlüssel des Events im Link und dem Schalter am Dienstplan;
// ohne gültigen Schlüssel „Dieser TV-Link gilt nicht mehr“, mit ausgeschaltetem Schalter ein Satz dazu. Nie Telefon oder Aufgaben.
// Die Tafel lädt zur nächsten Änderung (Beginn oder Ende eines Blocks) nach, sonst alle 30 s. Mehr als sechs Bereiche blättern
// ruhig („Seite 1/2“); lange Namen brechen um. Passt eine Karte nicht, misst die Seite nach und zeigt weniger Namen je Liste bzw.
// weniger Bereiche je Bild (lib/tvDuty.js, DUTY_FITS) - bis zur nächsten neuen Antwort.

export default function EventDutyTVPage() {
  return (
    <TvScreen>
      <EventDutyTv />
    </TvScreen>
  );
}

function useDutyBoard(id, key) {
  const [board, setBoard] = useState(null);
  const [state, setState] = useState(key ? "loading" : "refused");
  const [offText, setOffText] = useState("");
  const [loadError, setLoadError] = useState(null);
  const [lastUpdated, setLastUpdated] = useState(null);
  const [attempt, setAttempt] = useState(0);

  const load = useCallback(async () => {
    if (!key) return;
    try {
      const { data } = await api.get(`/events/${encodeURIComponent(id)}/display/dienst`, { params: { key } });
      setBoard(data);
      setState("ok");
      setLoadError(null);
      setLastUpdated(Date.now());
    } catch (error) {
      const status = error?.response?.status;
      if (status === 401 || status === 403) {
        setBoard(null);
        setState("refused");
      } else if (status === 404) {
        setBoard(null);
        setState("off");
        setOffText(String(error.response?.data?.detail || "Die TV-Ansicht des Dienstplans ist ausgeschaltet."));
      } else {
        setLoadError(error);
      }
    } finally {
      setAttempt((count) => count + 1);
    }
  }, [id, key]);

  useEffect(() => {
    load();
  }, [load]);
  // Nach jedem Versuch der nächste: zur nächsten Änderung, spätestens nach 30 s - auch nach einem Fehler oder ausgeschaltet.
  useEffect(() => {
    if (!attempt || state === "refused") return undefined;
    const timer = window.setTimeout(load, dutyReloadDelay(board?.next_change_at));
    return () => window.clearTimeout(timer);
  }, [attempt, state, board, load]);

  return { board, state, offText, loadError, lastUpdated, load };
}

function usePage(count) {
  const [page, setPage] = useState(0);
  useEffect(() => {
    if (count <= 1) {
      setPage(0);
      return undefined;
    }
    const timer = window.setInterval(() => setPage((current) => (current + 1) % count), DUTY_PAGE_MS);
    return () => window.clearInterval(timer);
  }, [count]);
  return Math.min(page, Math.max(0, count - 1));
}

function People({ label, people, word, field, tone, testId, limit }) {
  const { shown, more } = shownPeople(people, limit);
  if (!shown.length) return null;
  return (
    <div className="tv-duty__group" data-tone={tone} data-testid={testId}>
      <div className="tv-duty__label tv-t-meta">{label}</div>
      <ul className="tv-duty__people">
        {shown.map((person, index) => (
          // Namen können doppelt vorkommen - die Reihenfolge ist fest.
          <li key={`${person.name}-${index}`} className="tv-duty__person">
            <span className="tv-duty__name tv-t-info">{person.name}</span>
            <span className="tv-duty__time tv-t-meta">{word} {person[field]}</span>
          </li>
        ))}
      </ul>
      {more ? <div className="tv-duty__more tv-t-meta">+ {more} weitere</div> : null}
    </div>
  );
}

function AreaCard({ area, limit }) {
  const where = [area.location, area.place].filter(Boolean).join(" · ");
  const empty = !area.now?.length && !area.breaks?.length && !area.next?.length;
  return (
    <section className="tv-card tv-duty__area" style={area.color ? { "--tv-duty-color": area.color } : undefined} data-testid={`tv-duty-area-${area.id}`}>
      <div className="tv-duty__head">
        <h2 className="tv-duty__title tv-t-head font-heading font-black uppercase">{area.name}</h2>
        {where ? <div className="tv-duty__where tv-t-meta tv-muted">{where}</div> : null}
      </div>
      <div className="tv-duty__body">
        <People label="Jetzt im Dienst" people={area.now} word="bis" field="end" tone="now" testId={`tv-duty-now-${area.id}`} limit={limit} />
        <People label="Pause" people={area.breaks} word="bis" field="end" tone="break" testId={`tv-duty-break-${area.id}`} limit={limit} />
        <People label="Als Nächstes" people={area.next} word="ab" field="start" tone="next" testId={`tv-duty-next-${area.id}`} limit={limit} />
        {empty ? <div className="tv-duty__empty tv-t-info tv-muted">Gerade niemand eingeteilt</div> : null}
      </div>
      {area.contact_name ? <div className="tv-duty__contact tv-t-meta">Ansprechperson: {area.contact_name}</div> : null}
    </section>
  );
}

function EventDutyTv() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const { board, state, offText, loadError, lastUpdated, load } = useDutyBoard(id, params.get("key") || "");
  // Die Stufe gilt bis zur nächsten neuen Antwort: dann beginnt sie wieder voll und misst neu.
  const [fitIndex, setFitIndex] = useState(0);
  const [fitFor, setFitFor] = useState(board);
  if (fitFor !== board) {
    setFitFor(board);
    setFitIndex(0);
  }
  const gridRef = useRef(null);
  const fit = dutyFit(fitIndex);
  const pages = useMemo(() => dutyPages(board?.areas, fit.perPage), [board, fit.perPage]);
  const page = usePage(pages.length);
  // Erst wenn die Schriften da sind oder sich die Bühne ändert, stimmen die Maße - dann noch einmal messen.
  const [measureTick, setMeasureTick] = useState(0);
  useEffect(() => {
    let alive = true;
    document.fonts?.ready?.then(() => alive && setMeasureTick((tick) => tick + 1));
    const grid = gridRef.current;
    const observer = grid && typeof ResizeObserver !== "undefined" ? new ResizeObserver(() => setMeasureTick((tick) => tick + 1)) : null;
    observer?.observe(grid);
    return () => {
      alive = false;
      observer?.disconnect();
    };
  }, [board]);
  // Vor dem Zeichnen messen: ragt eine Karte über ihren Platz oder laufen die Namen in die Zeile „Ansprechperson“, die nächste
  // Stufe - nie zurück, solange die Antwort gleich bleibt. Die Karte allein reicht nicht: Der Überlauf steckt in der Namensliste
  // und bleibt unbemerkt, solange er kleiner als die Zeile darunter ist (TAB-353).
  useLayoutEffect(() => {
    const grid = gridRef.current;
    if (!grid) return;
    const tight = [...grid.children].some((card) => dutyCardTight(card));
    const last = fitIndex >= DUTY_FITS.length - 1;
    grid.dataset.settled = String(!tight || last);
    if (tight && !last) setFitIndex((current) => Math.min(current + 1, DUTY_FITS.length - 1));
  }, [fitIndex, page, pages, measureTick]);
  const onDuty = (board?.areas || []).reduce((sum, area) => sum + (area.now?.length || 0), 0);

  if (state === "refused") return <TvKeyRefused />;
  if (state === "off") {
    return (
      <div className="tv-page" data-testid="tv-duty-off">
        <div className="tv-main">
          <div className="tv-empty tv-t-info" data-testid="tv-duty-off-text">{offText}</div>
        </div>
      </div>
    );
  }
  if (!board) {
    return (
      <div className="tv-page">
        <DisplayStatusBanner error={loadError} label="Dienstplan" onRetry={load} />
        <div className="tv-main">
          <div className="tv-empty tv-t-head font-display">{loadError ? "Dienstplan konnte nicht geladen werden" : "Lade Dienstplan …"}</div>
        </div>
      </div>
    );
  }

  const shown = pages[page] || [];
  const nextStart = !onDuty && board.next_start_at ? formatClock(board.next_start_at) : "";
  const pill = board.cancelled ? <TvPill tone="red">Abgesagt</TvPill>
    : onDuty ? <TvPill tone="green">{onDuty} im Dienst</TvPill>
      : <TvPill tone="muted">{nextStart ? `Dienst ab ${nextStart}` : "Niemand im Dienst"}</TvPill>;
  return (
    <div className="tv-page" data-testid="event-duty-tv">
      <TvHeader kicker="THE LION SQUAD - eSPORTS · DIENSTPLAN" live={onDuty > 0} title="Wer ist gerade wo" subtitle={board.event?.name} aside={pill} />
      <DisplayStatusBanner error={loadError} lastUpdated={lastUpdated} label="Dienstplan" onRetry={load} />
      <main className="tv-main" data-testid="tv-main">
        {board.cancelled ? (
          <div className="tv-empty tv-t-head font-display" data-testid="tv-duty-cancelled">Das Event ist abgesagt</div>
        ) : shown.length ? (
          <div ref={gridRef} className="tv-duty__grid" style={{ "--tv-duty-cols": dutyColumns(shown.length) }} data-fit={fitIndex} data-testid="tv-duty-grid">
            {shown.map((area) => <AreaCard key={area.id} area={area} limit={fit.shown} />)}
          </div>
        ) : (
          <div className="tv-empty tv-t-head font-display">Noch keine Bereiche im Plan</div>
        )}
        {pages.length > 1 ? <div className="tv-duty__page tv-t-meta" data-testid="tv-duty-page">Seite {page + 1}/{pages.length}</div> : null}
      </main>
      <TvFooter qrValue={`${window.location.origin}/events/${board.event?.slug || board.event?.id}/dienst`} kicker="Dein Dienst" text="QR scannen und „Mein Dienst“ öffnen" sponsorMax={4} />
    </div>
  );
}
