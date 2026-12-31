import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, Beer, Coins, Search, Undo2 } from "lucide-react";
import { api } from "@/lib/api";
import { DrinkImage } from "@/components/tls/DrinkImage";
import { StatusChip } from "@/components/tls/StatusChip";
import { formatClock } from "@/lib/datetime";
import {
  TERMINAL_CONFIRM_MS, TERMINAL_REFRESH_MS, TERMINAL_SEARCH_FROM, balanceLine, euro, filterGuests, forgetTaps, listChip, refusedByServer, stockHint, tallyError, tapFor,
} from "@/lib/eventTally";
import { CashTiles } from "@/components/tls/TallyCash";
import { SoldOutStamp, StockLeft } from "@/components/tls/TallyStock";
import { useVisibleRefresh } from "@/hooks/useVisibleRefresh";
import "@/components/tls/tally.css";

// Terminal der Getränke-Strichliste (#2616): ein Tablet im Vereinsheim, Ansicht wie TV/Kiosk. Name antippen, Getränk
// wählen, fertig - keine PIN, kein QR. Der Zugang im Link (`key`) gilt nur für diese Strichliste dieses Events und nur im
// Zeitfenster (zwei Stunden vor Beginn bis zwölf Stunden nach dem Ende): Namen und Getränke lesen, Striche setzen,
// eigene Striche zwei Minuten lang zurücknehmen. Summen anderer stehen nie da - nur gleich nach dem Setzen kurz die
// Summe der Person, für die getippt wurde. Die Namen tragen eine Kennung je Anmeldung, nie das Konto.
// Getränke zeigen ihr Bild (#2634) als große Kachel - das Bild liegt auf der Website, nie in Dolibarr.
// Mit Bestand aus dem Dolibarr-Lager (#2655): ab 5 Stück „Nur noch X“, bei 0 ein schräger Stempel „Ausverkauft“ quer über
// der Kachel, die dann nicht tippbar ist. Lädt das Terminal nach einem abgelehnten Tipp neu, steht der Stempel sofort da.
// Selbst zahlen auf Vertrauen: „Geld einwerfen“ beim Namen (oder gleich nach dem Getränk), Betrag antippen, fertig - passend
// oder mehr als Guthaben. Was offen ist, holt das Terminal erst nach diesem Tipp; davor steht bei keinem Namen eine Summe.

/** So groß steht das Bild eines Getränks in der Kachel (Pixel) - am Tablet aus einem Meter gut zu erkennen. */
const TERMINAL_DRINK_IMAGE = 120;
/** So lange bleibt „Geld einwerfen“ mit dem offenen Betrag höchstens stehen. */
const CASH_IDLE_MS = 60000;

function CheckMark() {
  return (
    <span className="tally-check w-24 h-24 rounded-full border-2 border-ok/50 bg-ok/10 text-ok" aria-hidden="true">
      <span className="tally-check__ring" />
      <svg viewBox="0 0 32 32" className="w-12 h-12" fill="none" stroke="currentColor" strokeWidth="3.5" strokeLinecap="round" strokeLinejoin="round">
        <path className="tally-check__path" d="M7 16.5l6 6L25 10" />
      </svg>
    </span>
  );
}

function Screen({ children, title, status, onBack }) {
  return (
    <div className="tally-terminal min-h-screen bg-surface-0 text-white flex flex-col" data-testid="tally-terminal">
      <header className="flex flex-wrap items-center justify-between gap-3 px-5 py-4 border-b border-white/10">
        <div className="flex items-center gap-3 min-w-0">
          {onBack ? (
            <button type="button" onClick={onBack} className="tally-press tls-btn tls-btn--quiet min-h-14 min-w-14 inline-flex items-center justify-center rounded-sm" aria-label="Zurück zu den Namen" data-testid="tally-terminal-back">
              <ArrowLeft className="w-6 h-6" aria-hidden="true" />
            </button>
          ) : <Beer className="w-7 h-7 text-event shrink-0" aria-hidden="true" />}
          <div className="min-w-0">
            <div className="tls-type-label text-white/45">Getränke-Strichliste</div>
            <h1 className="tls-type-section break-words">{title}</h1>
          </div>
        </div>
        {status ? <StatusChip kind={listChip(status).kind} label={listChip(status).label} size="lg" testId="tally-terminal-status" /> : null}
      </header>
      <main className="flex-1 px-5 py-6">{children}</main>
    </div>
  );
}

export default function EventTallyTerminalPage() {
  const { id } = useParams();
  const [params] = useSearchParams();
  // String(): ein fester Text statt eines Werts aus dem Suchparameter-Objekt - so kann `load` darauf gemerkt bleiben (#3188).
  const key = String(params.get("key") || "");
  const [view, setView] = useState(null);
  const [refused, setRefused] = useState("");
  const [loadError, setLoadError] = useState("");
  const [guest, setGuest] = useState(null);
  const [lastMark, setLastMark] = useState(null);
  const [confirmed, setConfirmed] = useState(null);
  // „Geld einwerfen“: der Stand der gewählten Person (offen, Guthaben, letzte Einzahlung) - `null`, solange niemand zahlt.
  const [cash, setCash] = useState(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [query, setQuery] = useState("");
  const pending = useRef({});
  const backTimer = useRef(null);
  const auth = { params: { key } };
  // Das Bild gehört zum Getränk, nicht zum Strich (#2634): für Bestätigung und „Letzten Strich“ aus der Getränkeliste.
  const drinkOf = (mark) => (view?.drinks || []).find((drink) => drink.id === mark?.drink_id) || null;

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/events/${encodeURIComponent(id)}/tally/terminal`, { params: { key } });
      setView(data);
      setRefused("");
      setLoadError("");
    } catch (err) {
      if (err?.response?.status === 403) {
        setRefused(tallyError(err, "Dieser Terminal-Zugang gilt nicht (mehr)."));
        setView(null);
      } else {
        setLoadError(tallyError(err, "Die Strichliste ist gerade nicht erreichbar."));
      }
    }
  }, [id, key]);

  useEffect(() => { load(); }, [load]);
  // Namen, Getränke und Bestand (#2655) im Takt - nur, solange das Terminal sichtbar ist.
  useVisibleRefresh(load, TERMINAL_REFRESH_MS);
  useEffect(() => () => window.clearTimeout(backTimer.current), []);

  const toNames = useCallback(() => {
    window.clearTimeout(backTimer.current);
    // Zurück bei den Namen ist jeder Tipp entschieden (Review #2616-2): der nächste bekommt eine neue Kennung.
    forgetTaps(pending.current);
    setGuest(null);
    setLastMark(null);
    setConfirmed(null);
    setCash(null);
    setMessage("");
    setQuery("");
  }, []);

  const pickGuest = async (entry) => {
    setGuest(entry);
    setLastMark(null);
    setMessage("");
    try {
      const { data } = await api.get(`/events/${encodeURIComponent(id)}/tally/terminal/guests/${encodeURIComponent(entry.key)}`, auth);
      setLastMark(data?.last_mark || null);
    } catch (err) {
      setMessage(tallyError(err, "Diese Person ist gerade nicht auf der Liste."));
    }
  };

  const pickDrink = async (drink) => {
    if (busy || !guest || stockHint(drink).soldOut) return;
    const slot = `${guest.key}|${drink.id}`;
    const tapId = tapFor(pending.current, slot);
    setBusy(true);
    setMessage("");
    try {
      const { data } = await api.post(`/events/${encodeURIComponent(id)}/tally/terminal/marks`, { guest_key: guest.key, drink_id: drink.id, tap_id: tapId }, auth);
      forgetTaps(pending.current, slot);
      setConfirmed({ mark: data.mark, name: data.guest?.name || guest.name, total: data.total_cents, balance: data, undone: false, duplicate: Boolean(data.duplicate) });
      window.clearTimeout(backTimer.current);
      backTimer.current = window.setTimeout(toNames, TERMINAL_CONFIRM_MS);
    } catch (err) {
      if (err?.response) forgetTaps(pending.current, slot);
      setMessage(tallyError(err, "Der Strich ist nicht angekommen – bitte noch einmal tippen."));
      if (err?.response?.status === 409) load();
    } finally {
      setBusy(false);
    }
  };

  const openCash = async () => {
    if (busy || !guest) return;
    window.clearTimeout(backTimer.current);
    setBusy(true);
    setMessage("");
    try {
      const { data } = await api.get(`/events/${encodeURIComponent(id)}/tally/terminal/guests/${encodeURIComponent(guest.key)}/cash`, auth);
      setCash(data);
      setConfirmed(null);
      // Geht jemand weg, ohne zu zahlen, bleibt die Summe nicht stehen.
      backTimer.current = window.setTimeout(toNames, CASH_IDLE_MS);
    } catch (err) {
      setMessage(tallyError(err, "Das hat nicht geklappt – bitte noch einmal tippen."));
      if (confirmed) backTimer.current = window.setTimeout(toNames, TERMINAL_CONFIRM_MS);
    } finally {
      setBusy(false);
    }
  };

  const pay = async (cents) => {
    if (busy || !guest) return false;
    const slot = `cash|${guest.key}|${cents}`;
    // Während der Anfrage läuft keine Rückkehr zu den Namen - sonst fehlte „Rückgängig“ danach die Person.
    window.clearTimeout(backTimer.current);
    setBusy(true);
    setMessage("");
    try {
      const { data } = await api.post(`/events/${encodeURIComponent(id)}/tally/terminal/payments`, { guest_key: guest.key, cents, tap_id: tapFor(pending.current, slot) }, auth);
      forgetTaps(pending.current, slot);
      setConfirmed({ payment: data.payment, name: data.guest?.name || guest.name, balance: data, undone: false, duplicate: Boolean(data.duplicate) });
      setCash(null);
      window.clearTimeout(backTimer.current);
      backTimer.current = window.setTimeout(toNames, TERMINAL_CONFIRM_MS);
      return true;
    } catch (err) {
      if (refusedByServer(err)) forgetTaps(pending.current, slot);
      setMessage(tallyError(err, "Der Betrag ist vielleicht nicht angekommen – bitte denselben Betrag noch einmal tippen."));
      if (err?.response?.status === 409) load();
      backTimer.current = window.setTimeout(toNames, CASH_IDLE_MS);
      return false;
    } finally {
      setBusy(false);
    }
  };

  const undoPayment = async (payment) => {
    if (busy || !payment || !guest) return;
    window.clearTimeout(backTimer.current);
    setBusy(true);
    setMessage("");
    try {
      await api.post(`/events/${encodeURIComponent(id)}/tally/terminal/payments/${encodeURIComponent(payment.id)}/revoke`, { guest_key: guest.key }, auth);
      setConfirmed({ payment, name: guest.name, undone: true });
      setCash(null);
      window.clearTimeout(backTimer.current);
      backTimer.current = window.setTimeout(toNames, TERMINAL_CONFIRM_MS);
    } catch (err) {
      setMessage(tallyError(err, "Zurücknehmen hat nicht geklappt."));
      backTimer.current = window.setTimeout(toNames, CASH_IDLE_MS);
    } finally {
      setBusy(false);
    }
  };

  const undo = async (mark) => {
    if (busy || !mark) return;
    setBusy(true);
    setMessage("");
    try {
      await api.post(`/events/${encodeURIComponent(id)}/tally/terminal/marks/${encodeURIComponent(mark.id)}/revoke`, {}, auth);
      // Nach dem Zurücknehmen keine Summe (Review #2616-4): sonst ließe sich jede Summe auslesen.
      setConfirmed({ mark, name: guest?.name || confirmed?.name || "", total: null, undone: true });
      setLastMark(null);
      window.clearTimeout(backTimer.current);
      backTimer.current = window.setTimeout(toNames, TERMINAL_CONFIRM_MS);
    } catch (err) {
      setMessage(tallyError(err, "Zurücknehmen hat nicht geklappt."));
    } finally {
      setBusy(false);
    }
  };

  if (refused) {
    return (
      <Screen title="Kein Zugang">
        <p className="tls-type-card text-white/80 max-w-2xl" data-testid="tally-terminal-refused">{refused}</p>
      </Screen>
    );
  }
  if (!view) {
    return (
      <Screen title="Strichliste">
        <p className={`tls-type-card ${loadError ? "text-warn" : "text-white/60"}`} role="status">{loadError || "Lade die Strichliste …"}</p>
      </Screen>
    );
  }

  const closed = view.status === "closed";
  if (closed) {
    return (
      <Screen title={view.event?.name} status={view.status}>
        <p className="tls-type-card text-white/80 max-w-2xl" data-testid="tally-terminal-closed">Die Strichliste ist abgeschlossen. Danke fürs Mitmachen – wer noch etwas offen hat, zahlt bei der Verwaltung.</p>
      </Screen>
    );
  }

  // Außerhalb des Zeitfensters: ein freundlicher Satz statt der Namen.
  if (view.window && view.window !== "open") {
    return (
      <Screen title={view.event?.name}>
        <p className="tls-type-card text-white/80 max-w-2xl" data-testid="tally-terminal-window">{view.window_text}</p>
      </Screen>
    );
  }

  if (confirmed) {
    const { mark, payment, name, total, balance, undone, duplicate } = confirmed;
    const line = undone ? "" : balanceLine(balance);
    const amount = euro(payment ? payment.cents : mark.price_cents);
    return (
      <Screen title={view.event?.name} status={view.status}>
        <div className="tally-confirm mx-auto max-w-2xl flex flex-col items-center text-center gap-6 pt-6" data-testid="tally-terminal-confirm" role="status">
          {undone ? <Undo2 className="w-16 h-16 text-white/70" aria-hidden="true" /> : <CheckMark />}
          <div className="tally-stagger flex flex-col items-center gap-2">
            {mark ? <DrinkImage src={drinkOf(mark)?.image_url} size={88} testId="tally-terminal-confirm-image" /> : null}
            <p className="tls-type-title break-words" data-testid="tally-terminal-confirm-text">
              {payment ? (undone ? `${amount} zurückgenommen` : `${amount} von ${name}`) : undone ? `${mark.drink_name} zurückgenommen` : `${mark.drink_name} für ${name}`}
            </p>
            <p className="tls-type-card text-white/70" data-testid="tally-terminal-confirm-detail">
              {payment ? (undone ? "Der Betrag zählt nicht mehr – nimm das Geld wieder heraus." : duplicate ? "War schon eingetragen – zählt nur einmal." : "Eingetragen, danke!")
                : undone ? "Der Strich ist weg." : duplicate ? "War schon eingetragen – kein zweiter Strich." : `${amount} eingetragen`}
            </p>
            {total !== null && total !== undefined ? (
              <p className="tls-type-card text-white/85" data-testid="tally-terminal-own-total">Deine Summe: <span className="tls-type-num">{euro(total)}</span></p>
            ) : null}
            {line ? <p className="tls-type-card tls-type-num text-white/85" data-testid="tally-terminal-balance">{line}</p> : null}
          </div>
          <div className="w-full max-w-md h-1.5 rounded-full bg-white/10 overflow-hidden" aria-hidden="true">
            <div className="tally-countdown h-full w-full bg-ok/60" />
          </div>
          <div className="flex flex-wrap justify-center gap-3">
            {mark && !undone && balance?.balance_cents > 0 ? (
              <button type="button" onClick={openCash} disabled={busy} className="tally-press tls-btn tls-btn--quiet min-h-16 px-6 inline-flex items-center gap-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-terminal-pay-now">
                <Coins className="w-5 h-5" aria-hidden="true" /> Gleich zahlen
              </button>
            ) : null}
            {!undone ? (
              <button type="button" onClick={() => (payment ? undoPayment(payment) : undo(mark))} disabled={busy} className="tally-press tls-btn tls-btn--quiet min-h-16 px-6 inline-flex items-center gap-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-terminal-undo">
                <Undo2 className="w-5 h-5" aria-hidden="true" /> Rückgängig
              </button>
            ) : null}
            <button type="button" onClick={toNames} className="tally-press tls-btn tls-btn--primary min-h-16 px-8 rounded-sm tls-type-label" data-testid="tally-terminal-done">Fertig</button>
          </div>
          {message ? <p className="tls-type-card text-warn" data-testid="tally-terminal-message">{message}</p> : null}
        </div>
      </Screen>
    );
  }

  if (guest && cash) {
    return (
      <Screen title={`${guest.name}${guest.tag ? ` (${guest.tag})` : ""} zahlt`} status={view.status} onBack={toNames}>
        <div className="max-w-3xl space-y-6" data-testid="tally-terminal-cash">
          <div>
            <p className="tls-type-title tls-type-num" data-testid="tally-terminal-cash-state">{balanceLine(cash)}</p>
            <p className="mt-1 tls-type-card text-white/70">Wirf dein Geld in die Kassa und tipp an, wie viel es war. Mehr als offen bleibt dein Guthaben.</p>
          </div>
          <CashTiles balanceCents={cash.balance_cents} busy={busy} onPay={pay} large testId="tally-terminal-pay" />
          <div className="flex flex-wrap gap-3">
            <button type="button" onClick={() => { window.clearTimeout(backTimer.current); setCash(null); setMessage(""); }} disabled={busy} className="tally-press tls-btn tls-btn--quiet min-h-14 px-5 inline-flex items-center gap-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-terminal-to-drinks">
              <Beer className="w-5 h-5" aria-hidden="true" /> Zu den Getränken
            </button>
            {cash.last_payment ? (
              <button type="button" onClick={() => undoPayment(cash.last_payment)} disabled={busy} className="tally-press tls-btn tls-btn--quiet min-h-14 px-5 inline-flex items-center gap-2 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-terminal-undo-last-payment">
                <Undo2 className="w-5 h-5" aria-hidden="true" /> Zurücknehmen: {euro(cash.last_payment.cents)} · {formatClock(cash.last_payment.paid_at)}
              </button>
            ) : null}
          </div>
          {message ? <p className="tls-type-card text-warn" role="status" data-testid="tally-terminal-message">{message}</p> : null}
        </div>
      </Screen>
    );
  }

  if (guest) {
    return (
      <Screen title={`Für ${guest.name}${guest.tag ? ` (${guest.tag})` : ""}`} status={view.status} onBack={toNames}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <p className="tls-type-card text-white/70">Was darf es sein?</p>
          <button type="button" onClick={openCash} disabled={busy} className="tally-press tls-btn tls-btn--quiet min-h-16 px-6 inline-flex items-center gap-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-terminal-cash-open">
            <Coins className="w-6 h-6" aria-hidden="true" /> Geld einwerfen
          </button>
        </div>
        {view.drinks?.length ? (
          <ul className="grid gap-4 grid-cols-2 md:grid-cols-3 xl:grid-cols-4" aria-label="Getränke">
            {view.drinks.map((drink) => {
              // Bestand (#2655): ab 5 „Nur noch X“, bei 0 der Stempel - dann ist die Kachel nicht tippbar.
              const stock = stockHint(drink);
              return (
                <li key={drink.id}>
                  {/* Große Kachel mit dem Bild des Getränks (#2634) - ohne Bild das Glas-Symbol in derselben Mulde. */}
                  <button type="button" onClick={() => pickDrink(drink)} disabled={busy || stock.soldOut}
                    className={`tally-press tally-tile relative overflow-hidden w-full h-full min-h-32 rounded-sm p-4 flex flex-col items-center justify-between gap-3 text-center${stock.soldOut ? " tally-tile--sold-out" : " disabled:opacity-40"}`}
                    aria-label={stock.soldOut ? `${drink.name}, ${euro(drink.price_cents)} – ausverkauft` : undefined}
                    data-sold-out={stock.soldOut ? "true" : undefined} data-testid={`tally-terminal-drink-${drink.id}`}>
                    <DrinkImage src={drink.image_url} size={TERMINAL_DRINK_IMAGE} priority testId={`tally-terminal-drink-image-${drink.id}`} />
                    <span className="flex flex-col items-center gap-1 min-w-0 w-full">
                      <span className="tls-type-card text-white break-words">{drink.name}</span>
                      <span className="tls-type-card tls-type-num text-white/70">{euro(drink.price_cents)}</span>
                      <StockLeft hint={stock} className="tls-type-label" testId={`tally-terminal-drink-left-${drink.id}`} />
                    </span>
                    {stock.soldOut ? <SoldOutStamp size="lg" testId={`tally-terminal-drink-stamp-${drink.id}`} /> : null}
                  </button>
                </li>
              );
            })}
          </ul>
        ) : <p className="tls-type-card text-white/60">Noch keine Getränke auf der Liste.</p>}
        {lastMark ? (
          <button type="button" onClick={() => undo(lastMark)} disabled={busy}
            className="tally-press mt-8 tls-btn tls-btn--quiet min-h-14 px-5 inline-flex items-center gap-3 rounded-sm tls-type-label disabled:opacity-40" data-testid="tally-terminal-undo-last">
            <Undo2 className="w-5 h-5" aria-hidden="true" />
            <DrinkImage src={drinkOf(lastMark)?.image_url} size={32} />
            Letzten Strich zurücknehmen: {lastMark.drink_name} · {formatClock(lastMark.created_at)}
          </button>
        ) : null}
        {message ? <p className="mt-6 tls-type-card text-warn" role="status" data-testid="tally-terminal-message">{message}</p> : null}
      </Screen>
    );
  }

  const shown = filterGuests(view.guests, query);
  return (
    <Screen title={view.event?.name} status={view.status}>
      <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
        <p className="tls-type-card text-white/70">Tipp auf deinen Namen.</p>
        {(view.guests?.length || 0) >= TERMINAL_SEARCH_FROM ? (
          <label className="relative w-full sm:w-80">
            <span className="sr-only">Name suchen</span>
            <Search className="w-5 h-5 absolute left-3 top-1/2 -translate-y-1/2 text-white/45" aria-hidden="true" />
            <input value={query} onChange={(ev) => setQuery(ev.target.value)} placeholder="Name suchen"
              className="w-full min-h-14 bg-surface-1 border border-white/10 focus:border-event rounded-sm pl-11 pr-3 tls-type-card" data-testid="tally-terminal-search" />
          </label>
        ) : null}
      </div>
      {shown.length ? (
        <ul className="grid gap-3 grid-cols-2 md:grid-cols-4 xl:grid-cols-5" aria-label="Namen">
          {shown.map((entry) => (
            <li key={entry.key}>
              <button type="button" onClick={() => pickGuest(entry)}
                className="tally-press tally-tile w-full min-h-24 rounded-sm px-4 py-5 tls-type-card break-words text-center"
                data-testid={`tally-terminal-guest-${entry.key}`}>
                <span className="block">{entry.name}</span>
                {/* Gleiche Namen (Fabian, 29.11.): Nachname-Anfang, Benutzername oder „an der Tür“ - nie eine Mail. */}
                {entry.tag ? <span className="block tls-type-small text-white/60" data-testid={`tally-terminal-tag-${entry.key}`}>{entry.tag}</span> : null}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="tls-type-card text-white/60">{query ? "Kein Name passt – Suche ändern." : "Noch niemand angemeldet."}</p>
      )}
      {loadError ? <p className="mt-6 tls-type-small text-warn" role="status">{loadError}</p> : null}
    </Screen>
  );
}
