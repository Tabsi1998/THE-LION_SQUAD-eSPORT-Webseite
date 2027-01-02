import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Banknote, CreditCard, Search, UserX, Undo2, Users } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { CountUp, Glow } from "@/components/tls/motion";
import { formatClock } from "@/lib/datetime";
import { checkinStatusText, placementMessage } from "@/lib/tournamentFillIn";
import {
  checkinCounterText, checkinCounts, checkinFilter, checkinMatches, checkinSummary, feeAmount, memberGroups, shownStatus,
} from "@/lib/tournamentCheckin";
import { onsiteChip } from "@/lib/onsiteFees";
import { CashDesk } from "@/components/tls/tournament/CashDesk";
import { useLatestRef } from "@/hooks/useLatestRef";

// Reiter „Check-in“ der Turnierleitung (#1161): vor Ort checkt nur die Turnierleitung ein - am Handy mit einem Tipp.
// Oben „13 von 16 da“, darunter die Suche; je Zeile „Da“, „Rückgängig“ und „Nicht erschienen“. Teams stehen als eine
// Zeile da, mit Aufstellung oder Mitgliedern. Ein offenes Startgeld trägt ein Etikett.
// Der Zähler stimmt sofort: der Tipp setzt den Stand gleich (optimistisch), der Server bestätigt - geht es schief, springt
// die Zeile zurück und eine Meldung sagt warum. Gespeichert wird über denselben Weg wie in der App.
// Startgeld vor Ort (#2869): wer vor Ort zahlt, hat in der Zeile „Bar“ und „Karte“; darunter steht die Kasse (`CashDesk`).
// Voll (#2938): belegt eine Bestätigung einen Platz über der Höchstzahl (`tournament_full`), fragt die Zeile „Turnier ist
// voll“ - erst „Trotzdem eintragen“ schickt `allow_overbooking`, wie in der Turnierverwaltung (#2904).

const FILTERS = [
  ["missing", "Fehlen noch"],
  ["present", "Da"],
  ["all", "Alle"],
];

export function CheckinBoard({ slug, tournamentId, eventId }) {
  const [board, setBoard] = useState(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("all");
  // Was gerade gespeichert wird: Kennung → neuer Stand. Gilt vor dem Stand vom Server, bis der Server antwortet.
  const [pending, setPending] = useState({});
  // Frisch abgehakt (diese Sitzung): nur dort zeichnet sich das Häkchen nach - nicht bei allem, was schon da war.
  const [fresh, setFresh] = useState({});
  // Rückfrage vor „Nicht erschienen“ (Review M2): rückt dann jemand von der Warteliste nach, erst bestätigen lassen.
  const [asking, setAsking] = useState("");
  // Rückfrage „Turnier ist voll“ (#2938): Zeile, gewünschter Stand und die Meldung des Servers.
  const [full, setFull] = useState(null);
  // Vor Ort (#2869): Beleg per Mail an die Person (Vorgabe an), Kassieren läuft, Kasse neu laden.
  const [sendReceipt, setSendReceipt] = useState(true);
  const [paying, setPaying] = useState("");
  const [cashReload, setCashReload] = useState(0);

  // Veraltete Antworten verwerfen (Review N4): eine Liste, die vor dem eigenen Tipp angefragt wurde, kennt ihn nicht und
  // setzte die Zeile zurück. Gilt nur die jüngste Abfrage, und nur, wenn seit ihrem Start nichts gespeichert wurde - die
  // nächste Abfrage (Live-Ereignis des eigenen Tipps) bringt den neuen Stand.
  const requests = useRef(0);
  const changes = useRef(0);
  const load = useCallback(async () => {
    const mine = ++requests.current;
    const changesAtStart = changes.current;
    try {
      const { data } = await api.get(`/tournaments/${encodeURIComponent(slug)}/lead/checkin`);
      if (mine !== requests.current || changesAtStart !== changes.current) return;
      setBoard(data);
      setError("");
    } catch (err) {
      if (mine !== requests.current) return;
      setError(formatApiError(err.response?.data?.detail) || "Die Liste lässt sich gerade nicht laden.");
    }
  }, [slug]);

  useEffect(() => { load(); }, [load]);
  // Zwei Helfer am Einlass: was der andere abhakt, kommt hier an.
  useLiveRefresh(load, ["tournaments"], { fallbackMs: 15000, tournamentId, eventId });

  const rows = useMemo(() => board?.rows || [], [board]);
  // Freigeben steht in der Turnierverwaltung, Reiter Teilnehmer.
  const adminUrl = `/admin/tournaments/${encodeURIComponent(board?.tournament?.id || tournamentId || slug)}?tab=participants`;
  const counts = checkinCounts(rows, pending);
  const hasOnsite = rows.some((row) => row.fee === "onsite" || row.fee_method);
  const shown = useMemo(
    () => rows.filter((row) => checkinMatches(row, query) && checkinFilter(row, filter, pending)),
    [rows, query, filter, pending],
  );

  const ask = (row, status) => {
    setFull(null);
    if (status === "no_show" && board?.waitlist_moves_up) {
      setAsking(row.id);
      return;
    }
    setStatus(row, status);
  };

  const setStatus = async (row, status, extra = {}) => {
    setAsking("");
    setFull(null);
    if (pending[row.id]) return;
    changes.current += 1;
    setPending((now) => ({ ...now, [row.id]: status }));
    if (status === "checked_in") setFresh((now) => ({ ...now, [row.id]: true }));
    try {
      const { data } = await api.post(`/tournaments/${encodeURIComponent(tournamentId || slug)}/registrations/${row.id}/checkin`, { status, ...extra });
      // Wer nachgerückt ist, nennt der Server mit Namen (#1941) - die Meldung sagt es.
      const movedUp = (data?.waitlist_moved_up || []).map((id, index) => ({ id, display_name: data?.waitlist_moved_up_names?.[index] }));
      if (status === "no_show") toast.success(checkinStatusText(status, data, movedUp));
      const placed = placementMessage(data?.placement);
      if (placed) toast[placed.tone](placed.text);
      // Der Stand des Servers übernimmt; erst dann fällt die vorläufige Anzeige weg (kein Zurückspringen dazwischen).
      setBoard((now) => (now ? { ...now, rows: now.rows.map((item) => (item.id === row.id ? { ...item, status: data?.status || status, checked_in: (data?.status || status) === "checked_in", checked_in_at: data?.checked_in_at || null } : item)) } : now));
    } catch (err) {
      setFresh((now) => ({ ...now, [row.id]: false }));
      const detail = err.response?.data?.detail;
      if (err.response?.status === 409 && detail?.code === "tournament_full" && !extra.allow_overbooking) {
        setFull({ id: row.id, status, message: detail.message || "Das Turnier ist voll." });
        return;
      }
      toast.error(`${row.name}: ${formatApiError(err.response?.data?.detail) || "Das hat nicht geklappt – bitte noch einmal."}`);
    } finally {
      changes.current += 1;
      setPending((now) => {
        const next = { ...now };
        delete next[row.id];
        return next;
      });
    }
  };

  const pay = async (row, method) => {
    if (paying) return;
    setPaying(row.id);
    try {
      await api.post(`/tournaments/${encodeURIComponent(tournamentId || slug)}/lead/cash/${row.id}`, {
        method, amount_cents: row.fee_cents, send_receipt: sendReceipt,
      });
      toast.success(`${row.name}: ${method === "cash" ? "bar" : "mit Karte"} bezahlt.`);
      setBoard((now) => (now ? { ...now, rows: now.rows.map((item) => (item.id === row.id ? { ...item, fee: "paid", fee_method: method } : item)) } : now));
      setCashReload((n) => n + 1);
    } catch (err) {
      toast.error(`${row.name}: ${formatApiError(err.response?.data?.detail) || "Das hat nicht geklappt – bitte noch einmal."}`);
      load();
    } finally {
      setPaying("");
    }
  };

  if (error && !board) {
    return <div className="mt-5 rounded-sm border border-white/10 bg-surface-1 p-6 text-center text-white/60" data-testid="lead-checkin-error">{error}</div>;
  }
  if (!board) return <div className="py-10 text-center text-quiet">Wird geladen …</div>;

  return (
    <div className="mt-5" data-testid="lead-checkin">
      <CheckinCounter counts={counts} />

      <label className="relative mt-4 block">
        <span className="sr-only">Suchen</span>
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-quiet" aria-hidden="true" />
        {/* 16 px Schrift: sonst zoomt das iPhone beim Antippen in die Seite. */}
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          enterKeyHint="search"
          autoComplete="off"
          placeholder={board.team_mode ? "Team, Kürzel oder Mitglied suchen" : "Name oder Spielname suchen"}
          className="min-h-[48px] w-full rounded-sm border border-white/10 bg-surface-0 py-3 pl-10 pr-3 text-base text-white placeholder:text-quiet focus:border-brand/60 focus:outline-none"
          data-testid="lead-checkin-search"
        />
      </label>

      <div className="mt-3 grid grid-cols-3 gap-1 rounded-sm border border-white/10 bg-white/5 p-1" role="group" aria-label="Filter" data-testid="lead-checkin-filters">
        {FILTERS.map(([key, label]) => {
          const number = key === "missing" ? counts.missing : key === "present" ? counts.present : counts.total;
          return (
            <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)} className={`tls-lead-tap min-h-[44px] rounded-sm tls-type-label ${filter === key ? "bg-brand text-black" : "text-white/60"}`} data-testid={`lead-checkin-filter-${key}`}>
              {label} ({number})
            </button>
          );
        })}
      </div>

      {hasOnsite ? (
        <label className="mt-3 flex min-h-[44px] items-center gap-2 tls-type-small text-white/75" data-testid="lead-checkin-send-receipt">
          <input type="checkbox" checked={sendReceipt} onChange={(event) => setSendReceipt(event.target.checked)} className="h-5 w-5 accent-brand" />
          Beleg nach dem Kassieren per Mail an die Person schicken
        </label>
      ) : null}

      <ul className="mt-3 space-y-2" data-testid="lead-checkin-list">
        {shown.map((row) => (
          <CheckinRow key={row.id} row={row} status={shownStatus(row, pending)} saving={Boolean(pending[row.id])} fresh={Boolean(fresh[row.id])} asking={asking === row.id} full={full?.id === row.id ? full : null} adminUrl={adminUrl} onStatus={(status) => ask(row, status)} onConfirm={() => setStatus(row, "no_show")} onCancel={() => setAsking("")} onOverbook={() => setStatus(row, full.status, { allow_overbooking: true })} onFullCancel={() => setFull(null)} paying={paying === row.id} onPay={(method) => pay(row, method)} />
        ))}
      </ul>
      {rows.length === 0 ? (
        <div className="mt-3 rounded-sm border border-white/10 bg-surface-1 p-6 text-center text-white/50" data-testid="lead-checkin-empty">Noch keine Anmeldungen.</div>
      ) : shown.length === 0 ? (
        <div className="mt-3 rounded-sm border border-white/10 bg-surface-1 p-6 text-center text-white/50" data-testid="lead-checkin-none">
          {query ? `Niemand passt zu „${query}“.` : filter === "missing" ? "Alle da – niemand fehlt mehr." : "Hier ist gerade niemand."}
        </div>
      ) : null}

      {hasOnsite ? <CashDesk tournamentId={board.tournament?.id || tournamentId || slug} title={board.tournament?.title} reloadKey={cashReload} onChanged={load} /> : null}

      <p className="mt-4 tls-type-small text-quiet">
        {board.tournament?.self_checkin
          ? "Spieler können auch selbst einchecken – was hier steht, gilt für beide Wege. "
          : "Vor Ort checkt nur die Turnierleitung ein. "}
        Jeder Tipp steht im Protokoll (wer, wann, was). Freigeben, Ablehnen und das PDF stehen in der Turnierverwaltung.
      </p>
    </div>
  );
}

/** „13 von 16 da“ mit Balken - die Zahl zählt beim Abhaken vom alten Stand hoch, der Balken wächst mit. */
function CheckinCounter({ counts }) {
  // Der Stand vor dem letzten Abhaken (zu Beginn 0): ab ihm zählt die Zahl hoch.
  const [count, setCount] = useState({ present: counts.present, from: 0 });
  let from = count.from;
  if (count.present !== counts.present) {
    from = count.present;
    setCount({ present: counts.present, from });
  }
  const share = counts.total ? counts.present / counts.total : 0;
  const summary = checkinSummary(counts);
  return (
    <div className="rounded-sm border border-white/10 bg-surface-1 p-4" data-testid="lead-checkin-counter">
      <div className="flex items-baseline gap-2" aria-live="polite" aria-atomic="true">
        <span className="sr-only">{checkinCounterText(counts)}</span>
        <span aria-hidden="true" className="tls-type-title tls-type-num leading-none text-white">
          <CountUp value={counts.present} from={from} playKey={String(counts.present)} duration={360} whenVisible={false} flash={false} data-testid="lead-checkin-present" />
        </span>
        <span aria-hidden="true" className="tls-type-label text-white/55">von <span className="tabular-nums" data-testid="lead-checkin-total">{counts.total}</span> da</span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-white/10" aria-hidden="true">
        <div className="tls-lead-checkin-bar h-full w-full origin-left rounded-full bg-ok" style={{ transform: `scaleX(${share})` }} />
      </div>
      {summary ? <div className="mt-2 tls-type-small text-white/55" data-testid="lead-checkin-summary">{summary}</div> : null}
    </div>
  );
}

function CheckMark({ draw }) {
  return (
    <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" aria-hidden="true">
      <path d="M5 12.5l4.5 4.5L19 7.5" pathLength="1" stroke="currentColor" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" className={draw ? "tls-lead-check-draw" : undefined} />
    </svg>
  );
}

function StatusChips({ row, status }) {
  const amount = feeAmount(row);
  const onsite = onsiteChip(row);
  return (
    <div className="mt-1 flex flex-wrap gap-1.5">
      {onsite ? (
        <span className={`rounded-sm border px-1.5 py-0.5 tls-type-label ${row.fee_method ? "border-ok/50 bg-ok/10 text-ok" : "border-warn/50 bg-warn/10 text-warn"}`} data-testid={`lead-checkin-onsite-${row.id}`}>
          {onsite}
        </span>
      ) : null}
      {row.fee === "open" ? (
        <span className="rounded-sm border border-warn/50 bg-warn/10 px-1.5 py-0.5 tls-type-label text-warn" data-testid={`lead-checkin-fee-${row.id}`}>
          Startgeld offen{amount ? ` · ${amount}` : ""}
        </span>
      ) : null}
      {status === "pending" ? <span className="rounded-sm border border-white/20 px-1.5 py-0.5 tls-type-label text-white/60">Freigabe offen</span> : null}
      {row.onsite ? <span className="rounded-sm border border-brand/40 px-1.5 py-0.5 tls-type-label text-brand">Vor Ort angemeldet</span> : null}
      {status === "no_show" ? <span className="rounded-sm border border-warn/50 px-1.5 py-0.5 tls-type-label text-warn">Nicht erschienen</span> : null}
    </div>
  );
}

function TeamMembers({ row }) {
  const groups = memberGroups(row);
  if (!(row.members || []).length) return null;
  return (
    <div className="mt-2 border-t border-white/10 pt-2" data-testid={`lead-checkin-members-${row.id}`}>
      <div className="flex items-center gap-1.5 tls-type-small text-white/50">
        <Users className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
        <span>{row.lineup_set ? "Aufstellung" : "Keine Aufstellung – ganzes Team"} · {row.members_present} von {row.members.length} sagen „Ich bin da“</span>
      </div>
      {groups.map((group) => (
        <div key={group.key} className="mt-1.5 flex flex-wrap items-center gap-1">
          {group.label ? <span className="mr-0.5 tls-type-label text-quiet">{group.label}</span> : null}
          {group.members.map((member) => (
            <span key={member.id} className={`max-w-full rounded-sm border px-1.5 py-0.5 tls-type-small [overflow-wrap:anywhere] ${member.present ? "border-ok/40 text-white/85" : "border-white/10 text-white/50"}`}>
              {member.present ? <span className="sr-only">da: </span> : null}{member.name}{member.leader ? " (Leitung)" : ""}
            </span>
          ))}
        </div>
      ))}
    </div>
  );
}

/** Die Rückfrage in der Zeile - kein Browser-Dialog. Fokus auf „Abbrechen“, Escape bricht ab. Fokus und Escape hängen
 *  im Layout-Effekt, also im selben Commit wie die Frage: ein normaler Effekt liefe erst danach, und ein schnelles
 *  Escape (oder ein Test unter Last) träfe eine Frage ohne Zuhörer. */
function RowQuestion({ row, kind, title, text, confirmLabel, confirmTone, onConfirm, onCancel }) {
  const cancel = useRef(null);
  const close = useLatestRef(onCancel);
  useLayoutEffect(() => {
    cancel.current?.focus();
    const onKey = (event) => { if (event.key === "Escape") close.current(); };
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [close]);
  return (
    <div
      role="alertdialog"
      aria-labelledby={`lead-checkin-${kind}-text-${row.id}`}
      className="tls-lead-ask mt-3 rounded-sm border border-warn/40 bg-warn/[0.07] p-3"
      data-testid={`lead-checkin-${kind}-${row.id}`}
    >
      <p id={`lead-checkin-${kind}-text-${row.id}`} className="tls-type-body text-white/85 [overflow-wrap:anywhere]">
        <span className="font-bold text-white">{title}</span> {text}
      </p>
      <div className="mt-3 flex flex-wrap justify-end gap-2">
        <button ref={cancel} type="button" onClick={onCancel} className="tls-btn tls-btn--quiet tls-lead-tap min-h-[44px] rounded-sm px-4 tls-type-label" data-testid={`lead-checkin-${kind}-cancel-${row.id}`}>Abbrechen</button>
        <button type="button" onClick={onConfirm} className={`tls-btn ${confirmTone} tls-lead-tap min-h-[44px] rounded-sm px-4 tls-type-label`} data-testid={`lead-checkin-${kind}-confirm-${row.id}`}>{confirmLabel}</button>
      </div>
    </div>
  );
}

export function CheckinRow({ row, status, saving, fresh, asking = false, full = null, adminUrl = "", onStatus, onConfirm, onCancel, onOverbook, onFullCancel, paying = false, onPay }) {
  const here = status === "checked_in";
  const gone = status === "no_show";
  const at = here && row.checked_in_at ? formatClock(row.checked_in_at) : "";
  return (
    <li
      className={`tls-lead-checkin-row rounded-sm border p-3 ${here ? "border-ok/45 bg-ok/[0.06]" : gone ? "border-warn/30 bg-surface-1" : "border-white/10 bg-surface-1"}`}
      data-testid={`lead-checkin-row-${row.id}`}
      data-status={status}
    >
      <div className="flex items-center gap-3">
        {/* Frisch abgehakt: der Kreis leuchtet einmal grün auf, während sich das Häkchen nachzeichnet. */}
        <Glow key={here ? "here" : "open"} as="div" active={here && fresh} tone="ok" style={{ "--tls-glow-radius": "9999px" }} className={`flex h-11 w-11 shrink-0 items-center justify-center rounded-full border-2 ${here ? "border-ok bg-ok/15 text-ok" : "border-white/15 text-transparent"}`} data-testid={`lead-checkin-mark-${row.id}`}>
          {here ? <CheckMark draw={fresh} /> : null}
        </Glow>
        <div className="min-w-0 flex-1">
          <div className="font-bold text-white [overflow-wrap:anywhere]">
            {row.team_tag ? <span className="mr-1 text-brand">[{row.team_tag}]</span> : null}{row.name}
          </div>
          {row.ingame_name ? <div className="tls-type-small text-white/50 [overflow-wrap:anywhere]">{row.ingame_name}</div> : null}
          {here ? <div className="tls-type-label text-ok">Da{at ? ` · ${at}` : ""}</div> : null}
          <StatusChips row={row} status={status} />
        </div>
        {here || gone ? (
          <button type="button" disabled={saving} onClick={() => onStatus("approved")} className="tls-btn tls-btn--quiet tls-lead-tap inline-flex min-h-[48px] shrink-0 items-center gap-1.5 rounded-sm px-3 tls-type-label" data-testid={`lead-checkin-undo-${row.id}`}>
            <Undo2 className="h-4 w-4" aria-hidden="true" /> Rückgängig
          </button>
        ) : status === "pending" ? (
          // Freigabe offen (Review M3): erst freigeben - die Freigabe prüft Platz und Startgeld. Abhaken geht danach.
          <a href={adminUrl} className="tls-btn tls-btn--secondary tls-lead-tap inline-flex min-h-[48px] max-w-[9rem] shrink-0 items-center rounded-sm px-3 text-center tls-type-label leading-tight" data-testid={`lead-checkin-approve-${row.id}`}>
            Erst freigeben
          </a>
        ) : (
          <button type="button" disabled={saving} onClick={() => onStatus("checked_in")} className="tls-btn tls-btn--primary tls-lead-tap min-h-[48px] min-w-[5.5rem] shrink-0 rounded-sm px-4 tls-type-small font-black uppercase tracking-wider" data-testid={`lead-checkin-here-${row.id}`} aria-label={`${row.name} ist da`}>
            Da
          </button>
        )}
      </div>
      {asking ? (
        <RowQuestion row={row} kind="ask" title={`${row.name} nicht erschienen?`} text="Dann rückt jemand von der Warteliste nach – das lässt sich nicht einfach rückgängig machen." confirmLabel="Ja, nicht erschienen" confirmTone="tls-btn--danger" onConfirm={onConfirm} onCancel={onCancel} />
      ) : null}
      {full ? (
        <RowQuestion row={row} kind="full" title="Turnier ist voll." text={full.message} confirmLabel="Trotzdem eintragen" confirmTone="tls-btn--primary" onConfirm={onOverbook} onCancel={onFullCancel} />
      ) : null}
      {!here && !gone && !asking && !full ? (
        <div className="mt-2 flex justify-end">
          <button type="button" disabled={saving} onClick={() => onStatus("no_show")} className="tls-lead-tap inline-flex min-h-[44px] items-center gap-1.5 rounded-sm px-2 tls-type-label text-white/50 hover:text-warn" data-testid={`lead-checkin-noshow-${row.id}`} aria-label={`${row.name} nicht erschienen`}>
            <UserX className="h-4 w-4" aria-hidden="true" /> Nicht erschienen
          </button>
        </div>
      ) : null}
      {row.fee === "onsite" && status !== "pending" && status !== "no_show" && onPay ? (
        // Vor Ort kassieren (#2869): ein Tipp je Zahlart - daraus wird der bezahlte Beleg.
        <div className="mt-2 grid grid-cols-2 gap-2" data-testid={`lead-checkin-pay-${row.id}`}>
          <button type="button" disabled={paying} onClick={() => onPay("cash")} className="tls-btn tls-btn--secondary tls-lead-tap inline-flex min-h-[48px] items-center justify-center gap-1.5 rounded-sm px-3 tls-type-label" data-testid={`lead-checkin-pay-cash-${row.id}`} aria-label={`${row.name} hat bar bezahlt`}>
            <Banknote className="h-4 w-4" aria-hidden="true" /> Bar bezahlt
          </button>
          <button type="button" disabled={paying} onClick={() => onPay("card")} className="tls-btn tls-btn--secondary tls-lead-tap inline-flex min-h-[48px] items-center justify-center gap-1.5 rounded-sm px-3 tls-type-label" data-testid={`lead-checkin-pay-card-${row.id}`} aria-label={`${row.name} hat mit Karte bezahlt`}>
            <CreditCard className="h-4 w-4" aria-hidden="true" /> Karte bezahlt
          </button>
        </div>
      ) : null}
      {row.kind === "team" ? <TeamMembers row={row} /> : null}
    </li>
  );
}

export default CheckinBoard;
