import { useCallback, useEffect, useState } from "react";
import { Undo2 } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { UNDO_SECONDS } from "@/lib/resultEntry";
import { useLatestRef } from "@/hooks/useLatestRef";

// „Rückgängig“ nach dem Speichern (#1156): 10 Sekunden lang unten eine Leiste mit dem Satz und dem Knopf. Der Server
// hält das Ergebnis so lange zurück; danach rückt der Baum weiter und die Seite lädt neu.

export function useResultUndo({ onDone } = {}) {
  const [pending, setPending] = useState(null);
  const [now, setNow] = useState(() => Date.now());
  const doneRef = useLatestRef(onDone);

  useEffect(() => {
    if (!pending) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(timer);
  }, [pending]);

  useEffect(() => {
    if (!pending || now < pending.until) return undefined;
    setPending(null);
    // Der Server veröffentlicht kurz nach Ablauf - dann neu laden, damit Baum und Liste stimmen.
    const reload = setTimeout(() => doneRef.current?.(), 2500);
    return () => clearTimeout(reload);
  }, [doneRef, now, pending]);

  const start = useCallback(({ matchId, hold, sentence, conflictReason = null }) => {
    setNow(Date.now());
    setPending({ matchId, holdId: hold?.id || null, sentence, conflictReason, until: Date.now() + UNDO_SECONDS * 1000 });
    doneRef.current?.();
  }, [doneRef]);

  const undo = useCallback(async () => {
    if (!pending) return;
    const current = pending;
    setPending(null);
    try {
      await api.post(`/matches/${current.matchId}/result/undo`, { hold_id: current.holdId, ...(current.conflictReason ? { conflict_reason: current.conflictReason } : {}) });
      toast.success("Rückgängig gemacht – es ist nichts passiert.");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Rückgängig ging nicht.");
    }
    doneRef.current?.();
  }, [doneRef, pending]);

  const secondsLeft = pending ? Math.max(0, Math.ceil((pending.until - now) / 1000)) : 0;
  return { pending, secondsLeft, start, undo };
}

export function ResultUndoBar({ undo }) {
  if (!undo?.pending) return null;
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 px-4 pb-4 pointer-events-none" data-modal-exempt="" data-testid="result-undo-bar">
      <div className="pointer-events-auto mx-auto flex max-w-xl items-center gap-3 rounded-lg border border-brand/40 bg-[#0F1D23] px-4 py-3 shadow-2xl shadow-black/60" role="status" aria-live="polite">
        <div className="min-w-0 flex-1">
          <div className="tls-type-label text-brand">Gespeichert</div>
          <div className="tls-type-small text-white/80 tls-wrap" data-testid="result-undo-sentence">{undo.pending.sentence}</div>
        </div>
        <button type="button" onClick={undo.undo} className="tls-btn tls-btn--secondary shrink-0 inline-flex items-center gap-2 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="result-undo">
          <Undo2 className="w-4 h-4" /> Rückgängig ({undo.secondsLeft})
        </button>
      </div>
    </div>
  );
}
