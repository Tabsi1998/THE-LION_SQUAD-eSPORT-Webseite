import { createContext, useCallback, useContext, useMemo, useRef, useState } from "react";
import { AlertTriangle, X } from "lucide-react";
import { useModalBehavior } from "@/hooks/useModalBehavior";

const ConfirmContext = createContext(null);

export function ConfirmDialogProvider({ children }) {
  const [dialog, setDialog] = useState(null);
  const [draft, setDraft] = useState("");
  // Meldung unter dem Feld (#2059): `validate` sagt, warum die Eingabe noch nicht passt - der Dialog bleibt dann offen.
  const [problem, setProblem] = useState("");
  // `submit` (#2700): eine Antwort des Servers abwarten, solange der Dialog offen ist - sagt er nein, bleibt die Eingabe
  // stehen und seine Meldung steht unter dem Feld.
  const [pending, setPending] = useState(false);
  const resolverRef = useRef(null);

  const confirm = useCallback((options) => new Promise((resolve) => {
    resolverRef.current = resolve;
    setDraft("");
    setDialog({
      kind: "confirm",
      title: options?.title || "Aktion bestätigen",
      description: options?.description || "Diese Aktion kann nicht automatisch rückgängig gemacht werden.",
      confirmLabel: options?.confirmLabel || "Bestätigen",
      cancelLabel: options?.cancelLabel || "Abbrechen",
      tone: options?.tone || "danger",
    });
  }), []);

  const prompt = useCallback((options) => new Promise((resolve) => {
    resolverRef.current = resolve;
    setDraft(options?.defaultValue || "");
    setProblem("");
    setDialog({
      kind: "prompt",
      // Sichtbare Beschriftung am Feld und eine Prüfung, die eine Meldung liefert (leer = passt).
      label: options?.label || "",
      validate: typeof options?.validate === "function" ? options.validate : null,
      // Async nach der Prüfung: gibt eine Meldung zurück, wenn es nicht geklappt hat (leer = fertig, der Dialog schließt).
      submit: typeof options?.submit === "function" ? options.submit : null,
      title: options?.title || "Eingabe",
      description: options?.description || "",
      confirmLabel: options?.confirmLabel || "Übernehmen",
      cancelLabel: options?.cancelLabel || "Abbrechen",
      tone: options?.tone || "info",
      placeholder: options?.placeholder || "",
      required: !!options?.required,
      multiline: options?.multiline !== false,
    });
  }), []);

  const close = useCallback(async (result) => {
    if (pending) return;
    if (result && dialog?.kind === "prompt" && dialog.validate) {
      const message = dialog.validate(draft);
      if (message) {
        setProblem(message);
        return;
      }
    }
    if (result && dialog?.kind === "prompt" && dialog.submit) {
      setPending(true);
      let message = "";
      try {
        message = await dialog.submit(draft);
      } finally {
        setPending(false);
      }
      if (message) {
        setProblem(message);
        return;
      }
    }
    resolverRef.current?.(dialog?.kind === "prompt" && result ? draft : result);
    resolverRef.current = null;
    setDialog(null);
    setDraft("");
    setProblem("");
  }, [dialog, draft, pending]);

  const value = useMemo(() => ({ confirm, prompt }), [confirm, prompt]);
  const promptInvalid = dialog?.kind === "prompt" && dialog.required && !draft.trim();
  const dialogRef = useModalBehavior(!!dialog, () => close(false));

  return (
    <ConfirmContext.Provider value={value}>
      {children}
      {dialog && (
        // Am Handy kommt die Rückfrage als Blatt von unten (Daumen-Reichweite, #1223), ab 640 px mittig.
        <div className="fixed inset-0 z-100 bg-black/75 backdrop-blur-xs p-4 flex items-end sm:items-center justify-center" role="presentation" onClick={() => close(false)}>
          {/* eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-noninteractive-element-interactions -- fängt nur den Klick ab, damit er den Dialog nicht schließt; Escape und Abbrechen bleiben der Tastaturweg */}
          <div ref={dialogRef} tabIndex={-1} className="w-full max-w-md bg-[#121212] border border-white/10 rounded-sm shadow-2xl focus:outline-hidden" role="dialog" aria-modal="true" aria-labelledby="confirm-title" data-testid="confirm-dialog" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start gap-3 p-5 border-b border-white/10">
              <div className={`w-10 h-10 rounded-sm border flex items-center justify-center shrink-0 ${dialog.tone === "danger" ? "border-live/45 text-live bg-live/10" : "border-brand/45 text-brand bg-brand/10"}`}>
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="min-w-0 flex-1">
                <h2 id="confirm-title" className="tls-type-section">{dialog.title}</h2>
                <p id="confirm-description" className="mt-1 tls-type-body text-white/60 leading-relaxed">{dialog.description}</p>
                {dialog.kind === "prompt" && dialog.label ? (
                  <label htmlFor="confirm-dialog-input" className="mt-4 block tls-type-label text-white/75">{dialog.label}</label>
                ) : null}
                {dialog.kind === "prompt" && (
                  dialog.multiline ? (
                    <textarea
                      id="confirm-dialog-input"
                      value={draft}
                      onChange={(e) => { setDraft(e.target.value); setProblem(""); }}
                      placeholder={dialog.placeholder}
                      aria-describedby={problem ? "confirm-description confirm-dialog-problem" : "confirm-description"}
                      aria-invalid={problem ? "true" : undefined}
                      data-testid="confirm-dialog-input"
                      className={`${dialog.label ? "mt-2" : "mt-4"} input min-h-28 resize-y`}
                    />
                  ) : (
                    <input
                      id="confirm-dialog-input"
                      value={draft}
                      onChange={(e) => { setDraft(e.target.value); setProblem(""); }}
                      placeholder={dialog.placeholder}
                      aria-describedby={problem ? "confirm-description confirm-dialog-problem" : "confirm-description"}
                      aria-invalid={problem ? "true" : undefined}
                      data-testid="confirm-dialog-input"
                      className={`${dialog.label ? "mt-2" : "mt-4"} input`}
                    />
                  )
                )}
                {problem ? <p id="confirm-dialog-problem" role="alert" className="mt-2 tls-type-small text-warn" data-testid="confirm-dialog-problem">{problem}</p> : null}
              </div>
              <button type="button" onClick={() => close(false)} className="p-1 text-white/45 hover:text-white" aria-label="Schließen">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 flex flex-col-reverse sm:flex-row gap-2 sm:justify-end">
              <button type="button" onClick={() => close(false)} data-testid="confirm-dialog-cancel" className="tls-btn tls-btn--quiet px-4 py-2 rounded-sm tls-type-label">
                {dialog.cancelLabel}
              </button>
              <button type="button" onClick={() => close(true)} disabled={promptInvalid || pending} data-testid="confirm-dialog-confirm" className={`px-4 py-2 rounded-sm tls-type-label disabled:opacity-50 disabled:cursor-not-allowed ${dialog.tone === "danger" ? "tls-btn tls-btn--danger" : "tls-btn tls-btn--primary"}`}>
                {dialog.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </ConfirmContext.Provider>
  );
}

export function useConfirm() {
  const context = useContext(ConfirmContext);
  if (!context) throw new Error("useConfirm must be used within ConfirmDialogProvider");
  return context.confirm;
}

export function usePrompt() {
  const context = useContext(ConfirmContext);
  if (!context) throw new Error("usePrompt must be used within ConfirmDialogProvider");
  return context.prompt;
}

/** Rückfrage mit Eingabe, wenn es einen Rahmen dafür gibt - sonst null (Bausteine, die auch ohne ihn stehen, #2640). */
export function useOptionalPrompt() {
  return useContext(ConfirmContext)?.prompt || null;
}
