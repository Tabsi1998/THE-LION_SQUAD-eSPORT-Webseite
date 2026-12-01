// Dienstplan (#2635, Stufe 2): der Reiter „Wünsche“ - Änderungswünsche der Eingeteilten. Oben, was bei der Leitung liegt (älteste
// zuerst), darunter Tausch-Anfragen, bei denen die andere Person noch zusagen muss, ganz unten das Erledigte. Entschieden wird im Blatt
// mit Antwort: „Bestätigen und eintragen“ trägt andere Zeit, anderen Bereich oder Tausch gleich ein (gesammelt bis „Änderungen
// veröffentlichen“), „Bestätigen, selbst ändern“ öffnet erst den Block vorbefüllt (nie beim Tausch - der geht nur in einem Schritt),
// „Ablehnen“ verlangt eine Antwort.
import { useState } from "react";
import { ArrowLeftRight, Check, MessageSquareText, PenLine, X } from "lucide-react";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { INPUT_CLASS } from "@/components/tls/FormFields";
import { StatusChip } from "@/components/tls/StatusChip";
import { formatWhen } from "@/lib/datetime";
import { REASON_MAX, REQUEST_CHIP } from "@/lib/dutyRoster";

export const DECISIONS = {
  apply: { title: "Bestätigen und eintragen", submit: "Bestätigen und eintragen", note: "Die Änderung steht gleich im Plan und geht mit „Änderungen veröffentlichen“ an alle Betroffenen." },
  self: { title: "Bestätigen, selbst ändern", submit: "Weiter zum Dienst",
    note: "Danach öffnet sich der Dienst. Bestätigt und benachrichtigt wird erst, wenn du speicherst – schließt du ohne Speichern, bleibt der Wunsch offen." },
  reject: { title: "Ablehnen", submit: "Ablehnen", note: "Die Person bekommt deine Antwort in Glocke und Push." },
};

export function DutyRequests({ view, busy, onDecide }) {
  const rows = view.requests || [];
  const open = rows.filter((row) => row.status === "open");
  const waiting = rows.filter((row) => row.status === "partner");
  const done = rows.filter((row) => row.status !== "open" && row.status !== "partner");
  if (!rows.length) {
    return (
      <div className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center" data-testid="duty-requests-empty">
        <p className="font-semibold text-white">Keine Wünsche</p>
        <p className="mt-1 tls-type-small text-white/60">Nach dem Veröffentlichen können Eingeteilte unter „Mein Dienst“ eine Änderung wünschen – sie landen hier.</p>
      </div>
    );
  }
  return (
    <div className="space-y-8" data-testid="duty-requests">
      <section aria-labelledby="duty-requests-open" className="space-y-3">
        <h2 id="duty-requests-open" className="tls-type-label text-white/70">Bei dir ({open.length})</h2>
        {open.length ? (
          <ul className="space-y-3">
            {open.map((row) => <RequestCard key={row.id} row={row} busy={busy} onDecide={onDecide} />)}
          </ul>
        ) : <p className="tls-type-small text-white/55">Gerade wartet nichts auf eine Entscheidung.</p>}
      </section>
      {waiting.length ? (
        <section aria-labelledby="duty-requests-waiting" className="space-y-3">
          <h2 id="duty-requests-waiting" className="tls-type-label text-white/70">Tausch wartet auf Zusage ({waiting.length})</h2>
          <ul className="space-y-3">{waiting.map((row) => <RequestCard key={row.id} row={row} />)}</ul>
        </section>
      ) : null}
      {done.length ? (
        <section aria-labelledby="duty-requests-done" className="space-y-3">
          <h2 id="duty-requests-done" className="tls-type-label text-white/70">Erledigt ({done.length})</h2>
          <ul className="divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212]" data-testid="duty-requests-done">
            {done.map((row) => (
              <li key={row.id} className="px-4 py-3" data-testid={`duty-request-${row.id}`} data-status={row.status}>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <span className="font-semibold text-white tls-wrap">{row.name}</span>
                  <span className="tls-type-small text-white/55">{row.kind_label}</span>
                  <StatusChip kind={REQUEST_CHIP[row.status] || "done"} label={row.status_label} />
                  {row.decided_at ? <span className="tls-type-small text-white/45">{formatWhen(row.decided_at)}{row.decided_by_name ? ` · ${row.decided_by_name}` : ""}</span> : null}
                </div>
                <p className="mt-1 tls-type-small tabular-nums text-white/65 tls-wrap">{row.block_line}</p>
                {row.answer ? <p className="mt-1 tls-type-small text-white/75 tls-wrap">Antwort: {row.answer}</p> : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}

function RequestCard({ row, busy = false, onDecide }) {
  const decidable = row.status === "open" && Boolean(onDecide);
  // Ein Tausch geht nur in einem Schritt („Bestätigen und eintragen“) - nie „selbst ändern“ (entschieden, Review #2635).
  const selfChange = row.can_self_change ?? row.kind !== "swap";
  return (
    <li className="rounded-sm border border-white/10 bg-[#121212] p-4" data-testid={`duty-request-${row.id}`} data-status={row.status}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <p className="flex min-w-0 items-start gap-2 font-semibold text-white">
          {row.kind === "swap" ? <ArrowLeftRight className="mt-1 h-4 w-4 shrink-0 text-[#29B6E8]" aria-hidden="true" /> : <MessageSquareText className="mt-1 h-4 w-4 shrink-0 text-[#29B6E8]" aria-hidden="true" />}
          <span className="tls-wrap">{row.name} · {row.kind_label}</span>
        </p>
        <span className="tls-type-small text-white/45">{formatWhen(row.created_at)}</span>
      </div>
      <p className="mt-2 tls-type-small tabular-nums text-white/65 tls-wrap">Dienst: {row.block_line}</p>
      {row.wish_text ? <p className="mt-1 tabular-nums text-white/90 tls-wrap" data-testid={`duty-request-wish-${row.id}`}>{row.wish_text}</p> : null}
      {row.reason ? (
        <blockquote className="mt-2 whitespace-pre-line border-l border-white/20 pl-3 tls-type-small text-white/80 tls-wrap">{row.reason}</blockquote>
      ) : null}
      {row.status === "partner" ? (
        <p className="mt-2 tls-type-small text-white/55">{row.partner_name || "Die andere Person"} hat noch nicht zugesagt – erst dann kannst du entscheiden.</p>
      ) : null}
      {decidable ? (
        <div className="mt-4 flex flex-wrap gap-2">
          {row.can_apply ? (
            <button type="button" onClick={() => onDecide(row, "apply")} disabled={busy} data-testid={`duty-request-apply-${row.id}`}
              className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
              <Check className="h-4 w-4" aria-hidden="true" /> Bestätigen und eintragen
            </button>
          ) : null}
          {selfChange ? (
            <button type="button" onClick={() => onDecide(row, "self")} disabled={busy} data-testid={`duty-request-self-${row.id}`}
              className={`tls-btn ${row.can_apply ? "tls-btn--secondary" : "tls-btn--primary"} inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label`}>
              <PenLine className="h-4 w-4" aria-hidden="true" /> Bestätigen, selbst ändern
            </button>
          ) : null}
          <button type="button" onClick={() => onDecide(row, "reject")} disabled={busy} data-testid={`duty-request-reject-${row.id}`}
            className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
            <X className="h-4 w-4" aria-hidden="true" /> Ablehnen
          </button>
        </div>
      ) : null}
    </li>
  );
}

/** Das Blatt zur Entscheidung: Wunsch noch einmal, Antwort an die Person (beim Ablehnen Pflicht), dann die gewählte Entscheidung. */
export function DutyDecisionSheet({ row, action, saving = false, onClose, onSubmit }) {
  const decision = DECISIONS[action] || DECISIONS.self;
  const [answer, setAnswer] = useState("");
  const [problem, setProblem] = useState("");
  const submit = async (event) => {
    event.preventDefault();
    if (action === "reject" && !answer.trim()) return setProblem("Bitte schreib kurz dazu, warum es nicht geht – die Person bekommt die Antwort.");
    const error = await onSubmit(answer.trim());
    if (error) setProblem(error);
  };
  return (
    <AdminSheet title={decision.title} onClose={onClose} onSubmit={submit} saving={saving} submitLabel={decision.submit} savingLabel="Speichere …"
      submitTestId="duty-decision-submit" testId="duty-decision-sheet" noValidate>
      <div className="space-y-1">
        <p className="font-semibold text-white tls-wrap">{row.name} · {row.kind_label}</p>
        <p className="tls-type-small tabular-nums text-white/65 tls-wrap">Dienst: {row.block_line}</p>
        {row.wish_text ? <p className="tabular-nums text-white/90 tls-wrap">{row.wish_text}</p> : null}
        {row.reason ? <blockquote className="mt-2 whitespace-pre-line border-l border-white/20 pl-3 tls-type-small text-white/80 tls-wrap">{row.reason}</blockquote> : null}
      </div>
      <label className="block min-w-0">
        <span className="tls-type-label mb-1.5 block text-white/60">{action === "reject" ? "Antwort an die Person" : "Antwort an die Person (freiwillig)"}</span>
        <textarea rows={4} maxLength={REASON_MAX} value={answer} onChange={(event) => { setAnswer(event.target.value); setProblem(""); }}
          data-testid="duty-decision-answer" className={`${INPUT_CLASS} text-sm`} />
        <span className="mt-1 block tls-type-small tabular-nums text-white/45">Noch {REASON_MAX - answer.length} von {REASON_MAX} Zeichen.</span>
      </label>
      <p className="tls-type-small text-white/60">{decision.note}</p>
      {problem ? <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white" role="alert" data-testid="duty-decision-problem">{problem}</p> : null}
    </AdminSheet>
  );
}
