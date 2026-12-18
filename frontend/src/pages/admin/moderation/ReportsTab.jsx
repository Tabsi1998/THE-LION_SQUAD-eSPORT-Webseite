import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { ArrowLeft, ArrowRight, Hash, MessageSquare, RefreshCw, Swords, Trophy, UserRound } from "lucide-react";
import { api, formatRequestError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { StatusChip } from "@/components/tls/StatusChip";
import { countWord } from "@/lib/adminWords";
import { formatAgo, formatWhen } from "@/lib/datetime";
import { statusWord } from "@/lib/statusKinds";

// Meldungen mit Zusammenhang (#1403, aus #2122 und #417): Liste links, die Meldung rechts (am Handy klappt sie unter der
// Zeile auf). Jede Meldung nennt, wer gemeldet hat, wen es betrifft (mit Weg zur Akte unter „Personen“), wo es war, die
// gemeldete Nachricht mit zwei Nachrichten davor und danach und die bisherige Geschichte der Person. Darunter drei Knöpfe:
// Verwerfen, Verwarnen, Chat-Sperre - jeder öffnet erst die Rückfrage mit Grund. Den Zusammenhang lädt erst das Öffnen
// einer Meldung; der Server schreibt jeden Abruf ins Protokoll.

export const REPORT_STATUSES = ["open", "reviewing", "resolved", "justified", "dismissed"];
export const CATEGORY_LABEL = { harassment: "Belästigung", spam: "Spam", hate: "Hass oder Hetze", impersonation: "Falsche Identität", privacy: "Privatsphäre", cheating: "Cheating", other: "Sonstiges" };
export const categoryLabel = (key) => CATEGORY_LABEL[key] || CATEGORY_LABEL.other;
// Ein Stand, den es nicht mehr gibt (alte Meldungen), gilt als offen - sonst stünde die Meldung ohne Knöpfe da.
export const reportStatusOf = (status) => (REPORT_STATUSES.includes(status) ? status : "open");
export const reportStatusWord = (status) => statusWord(`report_${reportStatusOf(status)}`);
export const GONE_ACCOUNT = "Gelöschtes Konto";
export const personName = (person) => (person && !person.deleted && (person.name || person.display_name || person.username)) || GONE_ACCOUNT;

const PLACE_ICONS = { direct: MessageSquare, team: Hash, tournament: Trophy, match: Swords, profile: UserRound, chat: MessageSquare };
export function placeText(place) {
  if (!place) return "Profil";
  return place.name ? `${place.label} · ${place.name}` : place.label;
}

// Dauer der Chat-Sperre: die üblichen Stufen, höchstens 30 Tage (Server: 720 Stunden).
export const CHAT_DURATIONS = [[24, "1 Tag"], [72, "3 Tage"], [168, "7 Tage"], [720, "30 Tage"]];
const durationText = (hours) => CHAT_DURATIONS.find(([value]) => value === hours)?.[1] || countWord(hours, "Stunde", "Stunden");

// Die Entscheidungen: welcher Stand am Server daraus wird und wie der Knopf in der Rückfrage heißt.
const DECISIONS = {
  dismiss: { status: "dismissed", label: "Verwerfen", confirm: "Verwerfen" },
  warn: { status: "justified", label: "Verwarnen", confirm: "Verwarnen" },
  chat: { status: "justified", label: "Chat-Sperre", confirm: "Chat sperren" },
  review: { status: "reviewing", label: "In Prüfung nehmen", confirm: "In Prüfung nehmen" },
  reopen: { status: "reviewing", label: "Wieder prüfen", confirm: "Wieder prüfen" },
};

/** Was der Knopf tut - in einem Satz, bevor gespeichert wird. */
export function decisionHint(report, decision, hours = 24) {
  const target = personName(report.target_user);
  if (decision === "reopen" && report.status === "justified") return "Der Treffer aus dieser Meldung wird zurückgenommen. Eine schon laufende Maßnahme hebst du danach unter „Personen“ auf.";
  if (decision === "reopen") return "Die Meldung wird wieder geprüft, an der Person ändert sich nichts.";
  if (decision === "warn") return `Zählt als Treffer gegen ${target}. Die Stufen bestimmen die Folge – beim ersten Treffer ein Hinweis, später eine Chat-Sperre. ${target} bekommt eine Nachricht.`;
  if (decision === "chat") return `Zählt als Treffer gegen ${target}, und ${target} kann ${durationText(hours)} lang in keinem Chat schreiben. ${target} bekommt eine Nachricht mit dem Grund. Läuft schon eine längere Chat-Sperre oder eine Sperre bis zur Entscheidung, bleibt sie.`;
  if (decision === "dismiss") return `Die Meldung wird ohne Folgen für ${target} geschlossen.`;
  return "Die Meldung bleibt offen, an der Person ändert sich nichts.";
}

/** Wie beim Server: ein Treffer und ein Verwerfen brauchen einen Grund, das Zurückstellen eines Treffers auch. */
export function decisionNeedsReason(report, decision) {
  if (decision === "reopen") return report.status === "justified";
  return ["dismiss", "warn", "chat"].includes(decision) && !report.resolution_note;
}

function decisionsFor(report) {
  if (["open", "reviewing"].includes(reportStatusOf(report.status))) return { main: ["dismiss", "warn", "chat"], extra: reportStatusOf(report.status) === "open" ? ["review"] : [] };
  return { main: [], extra: ["reopen"] };
}

const decisionLabel = (report, decision) => (decision === "reopen" && report.status === "justified" ? "Zurückstellen" : DECISIONS[decision].label);

function savedText(decision, data) {
  if (data?.strikes_revoked) return data.sanction_active ? "Treffer zurückgenommen. Es läuft noch eine Maßnahme – die hebst du unter „Personen“ auf." : "Treffer zurückgenommen.";
  if (decision === "chat") {
    if (data?.chat_hours) return `Chat gesperrt für ${durationText(data.chat_hours)}.`;
    if (data?.sanction?.action === "suspension") return "Die Stufen verlangen jetzt eine Sperre bis zur Entscheidung – die gilt.";
    // Nie abgeschwächt (Review #1403): eine längere Chat-Sperre oder die Sperre bis zur Entscheidung bleibt.
    if (data?.kept?.chat_blocked_until) return `Als Treffer gezählt. Die längere Chat-Sperre bis ${formatWhen(data.kept.chat_blocked_until)} bleibt.`;
    return "Als Treffer gezählt. Es läuft schon eine Sperre bis zur Entscheidung – sie bleibt.";
  }
  if (data?.strike) return data.sanction ? `Als Treffer gezählt: ${data.sanction.label || "eine neue Stufe gilt"}.` : "Als Treffer gezählt.";
  if (decision === "dismiss") return "Meldung verworfen.";
  return "Meldung gespeichert.";
}

export default function ReportsTab({ onOpenPerson }) {
  const { isSuperAdmin } = useAuth();
  const [reports, setReports] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [filter, setFilter] = useState("open");
  const [selected, setSelected] = useState(null);
  const detailRef = useRef(null);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/moderation/reports${filter ? `?status=${filter}` : ""}`);
      setReports(Array.isArray(data) ? data : []);
    } catch (error) {
      toast.error(formatRequestError(error, "Meldungen konnten nicht geladen werden."));
    } finally {
      setLoaded(true);
    }
  }, [filter]);
  useEffect(() => { load(); }, [load]);

  const current = reports.find((report) => report.id === selected) || null;
  // Am Handy und Tablet hochkant ersetzt die Meldung die Liste („Alle Meldungen“ führt zurück), ab 1024 px steht sie rechts.
  // Die Meldung steht dabei immer an derselben Stelle im Baum - ein Drehen des Tablets verliert keinen begonnenen Grund.
  const select = (id) => {
    setSelected(id);
    if (typeof window !== "undefined" && window.matchMedia?.("(max-width: 1023px)").matches) {
      requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: "start" }));
    }
  };

  return (
    <>
      <div className={`flex flex-wrap gap-2 mb-5 ${current ? "max-lg:hidden" : ""}`} role="group" aria-label="Meldungen nach Stand">
        <FilterButton active={!filter} onClick={() => setFilter("")} testId="reports-filter-all">Alle</FilterButton>
        {REPORT_STATUSES.map((status) => (
          <FilterButton key={status} active={filter === status} onClick={() => setFilter(status)} testId={`reports-filter-${status}`}>{reportStatusWord(status)}</FilterButton>
        ))}
      </div>
      {reports.length === 0 ? (
        <div className="border border-dashed border-white/10 rounded-sm p-10 text-center text-quiet" data-testid="reports-empty">{loaded ? "Keine Meldungen in diesem Stand." : "Lade Meldungen …"}</div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(17rem,22rem)_minmax(0,1fr)] lg:items-start">
          <ul className={`space-y-2 min-w-0 ${current ? "max-lg:hidden" : ""}`} aria-label="Meldungen" data-testid="reports-list">
            {reports.map((report) => (
              <li key={report.id} className="min-w-0">
                <ReportRow report={report} selected={selected === report.id} onSelect={() => select(report.id)} />
              </li>
            ))}
          </ul>
          <div ref={detailRef} className="min-w-0 scroll-mt-24">
            {current ? (
              <>
                <button type="button" onClick={() => setSelected(null)} data-testid="reports-back" className="lg:hidden mb-3 inline-flex min-h-10 items-center gap-1.5 tls-type-label text-brand hover:text-white">
                  <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> Alle Meldungen
                </button>
                <ReportDetail key={current.id} report={current} onSaved={load} onOpenPerson={onOpenPerson} isSuperAdmin={isSuperAdmin} />
              </>
            ) : (
              <div className="max-lg:hidden border border-dashed border-white/10 rounded-sm p-10 text-center tls-type-small text-white/45" data-testid="reports-pick">
                Meldung links wählen – dann stehen hier die Nachrichten rundherum und die Geschichte der Person.
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}
function FilterButton({ active, onClick, testId, children }) {
  return (
    <button type="button" onClick={onClick} aria-pressed={active} data-testid={testId}
      className={`min-h-10 px-3 py-2 border rounded-sm tls-type-label transition-colors ${active ? "border-brand text-brand" : "border-white/10 text-white/55 hover:text-white"}`}>
      {children}
    </button>
  );
}

function ReportRow({ report, selected, onSelect }) {
  const Icon = PLACE_ICONS[report.place?.kind] || UserRound;
  return (
    <button type="button" onClick={onSelect} data-testid={`report-${report.id}`}
      aria-current={selected ? "true" : undefined}
      className={`tls-report-row w-full text-left border rounded-sm p-3 ${selected ? "border-brand/60 bg-brand/6" : "border-white/10 bg-[#121212]"}`}>
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <StatusChip status={`report_${reportStatusOf(report.status)}`} testId={`report-status-${report.id}`} />
        <span className="tls-type-label text-white/75">{categoryLabel(report.category)}</span>
        {report.created_at && <span className="ml-auto tls-type-small text-quiet whitespace-nowrap">{formatAgo(report.created_at)}</span>}
      </span>
      <span className="mt-2 block font-bold tls-type-small text-white tls-wrap">Gegen {personName(report.target_user)}</span>
      <span className="mt-0.5 flex items-center gap-1.5 tls-type-small text-white/55 min-w-0">
        <Icon className="w-3.5 h-3.5 shrink-0" aria-hidden="true" /><span className="tls-wrap">{placeText(report.place)}</span>
      </span>
      {report.message_excerpt && (
        <span className="mt-1.5 block tls-type-small text-white/65 wrap-break-word" data-testid={`report-message-${report.id}`}>„{report.message_excerpt}“</span>
      )}
      {!report.message_excerpt && report.quoted_text && (
        <span className="mt-1.5 block tls-type-small text-white/55 wrap-break-word" data-testid={`report-quote-row-${report.id}`}>„{report.quoted_text}“ <span className="italic text-quiet">· {QUOTE_NOTE}</span></span>
      )}
      {!report.message_excerpt && !report.quoted_text && report.message_deleted && <span className="mt-1.5 block tls-type-small italic text-quiet">Nachricht gelöscht</span>}
    </button>
  );
}

function useReportContext(reportId) {
  const [state, setState] = useState({ loading: true, data: null, failed: false });
  const load = useCallback(async () => {
    setState({ loading: true, data: null, failed: false });
    try {
      const { data } = await api.get(`/moderation/reports/${reportId}/context`);
      setState({ loading: false, data, failed: false });
    } catch {
      setState({ loading: false, data: null, failed: true });
    }
  }, [reportId]);
  useEffect(() => { load(); }, [load]);
  return { ...state, reload: load };
}

function ReportDetail({ report, onSaved, onOpenPerson, isSuperAdmin }) {
  const context = useReportContext(report.id);
  const [decision, setDecision] = useState("");
  const [reason, setReason] = useState("");
  const [hours, setHours] = useState(24);
  const [busy, setBusy] = useState(false);
  const target = personName(report.target_user);
  const reporter = personName(report.reporter);
  const targetGone = !report.target_user || Boolean(report.target_user.deleted) || !report.target_user.id;
  // Konten mit Adminbereich (#1350): verwarnen und sperren nur der Superadmin; ein gelöschtes Konto gar nicht mehr.
  const locked = Boolean(report.target_protected) && !isSuperAdmin;
  const { main, extra } = decisionsFor(report);
  const shownMain = main.filter((key) => key === "dismiss" || (!locked && !targetGone));
  const needsReason = decision ? decisionNeedsReason(report, decision) : false;
  const open = (next) => { setDecision(next); setReason(""); setHours(24); };

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    try {
      const body = { status: DECISIONS[decision].status, resolution_note: reason.trim() || null, ...(decision === "chat" ? { chat_hours: hours } : {}) };
      const { data } = await api.patch(`/moderation/reports/${report.id}`, body);
      toast.success(savedText(decision, data));
      setDecision("");
      await onSaved();
    } catch (error) {
      toast.error(formatRequestError(error, "Die Meldung konnte nicht gespeichert werden."));
    } finally {
      setBusy(false);
    }
  };

  return (
    <article className="tls-report-detail border border-white/10 bg-[#121212] rounded-sm min-w-0" data-testid={`report-detail-${report.id}`} aria-label={`Meldung gegen ${target}`}>
      <header className="p-4 border-b border-white/10">
        <div className="flex flex-wrap items-center gap-2">
          <StatusChip status={`report_${reportStatusOf(report.status)}`} />
          <h2 className="tls-type-card text-white">{categoryLabel(report.category)}</h2>
        </div>
        <dl className="mt-3 grid gap-x-6 gap-y-2 sm:grid-cols-2 tls-type-small">
          <Fact label="Gemeldet">
            {targetGone ? <span className="text-white/70" data-testid={`report-target-${report.id}`}>{GONE_ACCOUNT}</span> : (
              <a href={`/admin/moderation?tab=people&person=${encodeURIComponent(report.target_user.id)}`} data-testid={`report-target-${report.id}`}
                onClick={(event) => { if (onOpenPerson && !event.metaKey && !event.ctrlKey && !event.shiftKey) { event.preventDefault(); onOpenPerson(report.target_user.id); } }}
                className="tls-report-link font-bold text-brand hover:text-white tls-wrap">
                {target}<ArrowRight className="tls-report-link__arrow w-3.5 h-3.5" aria-hidden="true" /><span className="sr-only"> – Akte unter „Personen“ öffnen</span>
              </a>
            )}
          </Fact>
          <Fact label="Gemeldet von"><span className="text-white/85 tls-wrap" data-testid={`report-reporter-${report.id}`}>{reporter}</span></Fact>
          <Fact label="Wo"><span className="text-white/85 tls-wrap" data-testid={`report-place-${report.id}`}>{placeText(context.data?.place || report.place)}</span></Fact>
          <Fact label="Wann"><span className="text-white/85">{formatWhen(report.created_at) || "–"}</span></Fact>
        </dl>
      </header>

      {report.details && (
        <section className="px-4 pt-4">
          <h3 className="tls-type-label text-white/55">Was {reporter} schreibt</h3>
          <p className="mt-1 tls-type-body text-white/85 whitespace-pre-wrap wrap-break-word" data-testid={`report-details-${report.id}`}>{report.details}</p>
        </section>
      )}

      <ChatContext report={report} context={context} />
      <PersonHistory report={report} context={context} target={target} onOpenPerson={targetGone ? null : onOpenPerson} />

      {report.resolution_note && (
        <p className="mx-4 mb-4 tls-type-small text-white/75" data-testid={`report-note-${report.id}`}><span className="text-white/45">Grund:</span> {report.resolution_note}</p>
      )}

      <footer className="p-4 border-t border-white/10 space-y-3">
        {locked && main.length > 0 && <p className="tls-type-small text-white/60" data-testid={`report-locked-${report.id}`}>Konto mit Adminbereich – verwarnen und den Chat sperren kann nur der Superadmin.</p>}
        {targetGone && main.length > 0 && <p className="tls-type-small text-white/60">Das Konto ist gelöscht – die Meldung lässt sich nur noch verwerfen.</p>}
        <div className="flex flex-wrap gap-2">
          {[...shownMain, ...extra].map((key) => (
            <button key={key} type="button" disabled={busy} aria-pressed={decision === key} onClick={() => open(key)} data-testid={`report-step-${key}-${report.id}`}
              className={`tls-report-press min-h-11 px-4 py-2 border rounded-sm tls-type-label disabled:opacity-40 ${decision === key ? "border-brand text-brand bg-brand/10" : key === "chat" || key === "warn" ? "border-warn/50 text-warn" : extra.includes(key) && main.length ? "border-transparent text-white/60 hover:text-white" : "border-white/15 text-white/80 hover:text-white"}`}>
              {decisionLabel(report, key)}
            </button>
          ))}
        </div>
        {decision && (
          <form onSubmit={save} className="tls-report-ask border border-white/10 bg-black/25 rounded-sm p-3 space-y-3" data-testid={`report-decision-${report.id}`}>
            <p className="tls-type-small text-white/70" data-testid={`report-hint-${report.id}`}>{decisionHint(report, decision, hours)}</p>
            {decision === "chat" && (
              <fieldset>
                <legend className="tls-type-label text-white/60">Wie lange</legend>
                <div className="mt-1 flex flex-wrap gap-2">
                  {CHAT_DURATIONS.map(([value, label]) => (
                    <button key={value} type="button" aria-pressed={hours === value} onClick={() => setHours(value)} data-testid={`report-hours-${value}-${report.id}`}
                      className={`min-h-10 px-3 py-1.5 border rounded-sm tls-type-small font-semibold ${hours === value ? "border-warn text-warn bg-warn/10" : "border-white/15 text-white/70 hover:text-white"}`}>
                      {label}
                    </button>
                  ))}
                </div>
              </fieldset>
            )}
            <label className="block tls-type-label text-white/60">
              {needsReason ? "Grund" : "Grund (optional)"}
              {["warn", "chat"].includes(decision) && <span className="normal-case tracking-normal font-normal text-white/45"> – steht in der Nachricht an {target}</span>}
              <textarea value={reason} onChange={(event) => setReason(event.target.value)} rows={2} maxLength={2000} required={needsReason} data-testid={`report-reason-${report.id}`}
                className="mt-1 w-full bg-black/40 border border-white/10 focus:border-brand focus:outline-hidden px-3 py-2 rounded-sm text-sm font-normal normal-case tracking-normal text-white" />
            </label>
            {report.resolution_note && !needsReason && <p className="tls-type-small text-white/45">Ohne neuen Text bleibt der bisherige Grund stehen.</p>}
            <div className="flex flex-wrap gap-2">
              <button type="submit" disabled={busy || (needsReason && !reason.trim())} data-testid={`report-save-${report.id}`}
                className={`tls-report-press min-h-11 px-4 py-2 rounded-sm tls-type-label disabled:opacity-50 ${decision === "chat" || decision === "warn" ? "bg-warn text-black" : "bg-brand text-black"}`}>
                {busy ? "Speichere …" : decision === "reopen" && report.status === "justified" ? "Zurückstellen" : DECISIONS[decision].confirm}
              </button>
              <button type="button" disabled={busy} onClick={() => setDecision("")} data-testid={`report-cancel-${report.id}`} className="min-h-11 px-4 py-2 border border-white/15 text-white/70 hover:text-white rounded-sm tls-type-label">Abbrechen</button>
            </div>
          </form>
        )}
      </footer>
    </article>
  );
}

function Fact({ label, children }) {
  return (
    <div className="min-w-0">
      <dt className="tls-type-label text-white/45">{label}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}

/** Der Wortlaut aus der Meldung, wenn die Nachricht nicht (mehr) im Chat zu finden oder nicht bestätigt ist (#1403):
 *  ein Zitat der meldenden Person - nie eine Zeile der gemeldeten. */
export const QUOTE_NOTE = "laut Meldung, nicht mehr im Chat";

function ChatContext({ report, context }) {
  const kind = report.place?.kind;
  if (kind === "profile" || !kind) {
    return <p className="mx-4 mt-4 tls-type-small text-quiet" data-testid={`report-context-${report.id}`}>Ohne Nachricht – gemeldet über das Profil.</p>;
  }
  return (
    <section className="px-4 pt-4" data-testid={`report-context-${report.id}`}>
      <h3 className="tls-type-label text-white/55">Im Chat</h3>
      {context.loading && <div className="mt-2 space-y-2" aria-busy="true" aria-label="Lade den Zusammenhang">{[0, 1, 2].map((key) => <div key={key} className="h-10 rounded-sm bg-white/4" />)}</div>}
      {context.failed && (
        <p className="mt-2 tls-type-small text-warn">
          Der Zusammenhang ließ sich nicht laden.{" "}
          <button type="button" onClick={context.reload} className="inline-flex items-center gap-1 text-brand hover:text-white"><RefreshCw className="w-3 h-3" aria-hidden="true" /> Erneut laden</button>
        </p>
      )}
      {context.data && (
        <ol className="tls-report-lines mt-2 space-y-1.5">
          {context.data.lines.map((line, index) => (
            <li key={index} style={{ "--tls-i": index, "--tls-glow-delay": `calc(${index} * var(--tls-stagger-step) + var(--tls-motion-mid))`, "--tls-glow-radius": "3px" }}
              data-reported={line.reported ? "true" : undefined} data-testid={`report-line-${report.id}-${index}`}
              {...(line.reported ? { "data-glow": "on", "data-tone": "warn" } : {})}
              className={`tls-report-line rounded-sm px-3 py-2 ${line.reported ? "tls-glow border border-warn/40 bg-warn/[0.07]" : "border border-transparent"}`}>
              <span className="flex flex-wrap items-baseline gap-x-2">
                <span className={`font-bold tls-type-small ${line.is_target && !line.author_deleted ? "text-warn" : "text-white/80"}`}>{line.author}</span>
                {line.reported && <span className="tls-type-label text-warn">Gemeldet</span>}
                {line.created_at && <span className="ml-auto tls-type-small text-quiet whitespace-nowrap">{formatWhen(line.created_at)}</span>}
              </span>
              {line.deleted || !line.text
                ? <span className="block tls-type-small italic text-quiet">Nachricht gelöscht</span>
                : <span className="block tls-type-body text-white/85 whitespace-pre-wrap wrap-break-word">{line.text}</span>}
            </li>
          ))}
        </ol>
      )}
      {context.data && context.data.lines.length === 0 && (context.data.quoted_text ? (
        <figure className="mt-2 rounded-sm border border-dashed border-white/15 px-3 py-2" data-testid={`report-quote-${report.id}`}>
          <blockquote className="tls-type-body text-white/75 whitespace-pre-wrap wrap-break-word">„{context.data.quoted_text}“</blockquote>
          <figcaption className="mt-1 tls-type-small italic text-quiet">{QUOTE_NOTE[0].toUpperCase() + QUOTE_NOTE.slice(1)} – nicht als Nachricht von {personName(report.target_user)} bestätigt.</figcaption>
        </figure>
      ) : (
        <p className="mt-2 tls-type-small italic text-quiet" data-testid={`report-missing-${report.id}`}>Die gemeldete Nachricht ist nicht mehr im Chat.</p>
      ))}
    </section>
  );
}

function sinceText(months) {
  return Number(months) === 1 ? "im letzten Monat" : `in den letzten ${months} Monaten`;
}

const SANCTION_STATUS = { active: "läuft", lifted: "aufgehoben", expired: "abgelaufen", superseded: "durch höhere Stufe ersetzt" };

function PersonHistory({ report, context, target, onOpenPerson }) {
  const history = context.data?.history;
  if (!context.data) return null;
  if (!history) {
    return <p className="mx-4 mt-4 tls-type-small text-quiet">Das Konto ist gelöscht – eine Geschichte gibt es nicht mehr.</p>;
  }
  const events = [
    ...history.sanctions.map((row) => ({ key: `s-${row.id}`, at: row.created_at, text: `${row.label}${SANCTION_STATUS[row.status] ? ` · ${SANCTION_STATUS[row.status]}` : ""}${row.reason ? ` · ${row.reason}` : ""}` })),
    ...history.reports.map((row) => ({ key: `r-${row.id}`, at: row.created_at, text: `Meldung: ${categoryLabel(row.category)} · ${reportStatusWord(row.status)}` })),
  ].sort((a, b) => String(b.at || "").localeCompare(String(a.at || ""))).slice(0, 4);
  const until = history.active?.chat_blocked_until ? `, Chat gesperrt bis ${formatWhen(history.active.chat_blocked_until)}` : history.active?.open_until_decision ? ", bis zur Entscheidung" : "";
  return (
    <section className="px-4 py-4" data-testid={`report-history-${report.id}`}>
      <h3 className="tls-type-label text-white/55">Bisher bei {target}</h3>
      <p className="mt-1 tls-type-small text-white/80">
        {countWord(history.active_strike_count, "Treffer", "Treffer")} {sinceText(history.strike_ttl_months)} · {countWord(history.sanction_count, "Maßnahme", "Maßnahmen")} · {countWord(history.report_count, "frühere Meldung", "frühere Meldungen")}
      </p>
      {history.active && <p className="mt-1 tls-type-small text-warn font-semibold">Läuft: {history.active.label}{until}</p>}
      {events.length > 0 && (
        <ul className="mt-2 space-y-1 tls-type-small text-white/65">
          {events.map((event) => <li key={event.key} className="wrap-break-word"><span className="text-white/45">{formatWhen(event.at, { relative: false, time: false })}</span> · {event.text}</li>)}
        </ul>
      )}
      {onOpenPerson && report.target_user?.id && (
        <button type="button" onClick={() => onOpenPerson(report.target_user.id)} data-testid={`report-open-person-${report.id}`} className="tls-report-link mt-2 inline-flex items-center gap-1 tls-type-label text-brand hover:text-white">
          Ganze Akte öffnen <ArrowRight className="tls-report-link__arrow w-3.5 h-3.5" aria-hidden="true" />
        </button>
      )}
    </section>
  );
}
