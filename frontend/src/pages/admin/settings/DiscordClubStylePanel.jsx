import { useCallback, useEffect, useState } from "react";
import { RotateCcw, Save, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { toastLoadFailed } from "@/lib/loadProblem";
import { DiscordMessagePreview } from "@/components/tls/DiscordMessagePreview";

// Vereinsstil aller Bot-Nachrichten an einer Stelle (#2785): Akzentfarbe, Fußzeile (mit dem Vereinsnamen) und das Bild
// rechts. Der Bot gibt ihn jeder Nachricht beim Senden dazu; Statusfarben (live, Sieg, Fehler) bleiben. Geprüft und
// gerendert wird auf dem Server - die Vorschau zeigt eine Beispiel-News so, wie sie im Discord ankommt.

const INPUT = "w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm tls-type-small";
const LABEL = "tls-type-label text-white/45 mb-1";
const HEX = /^#[0-9a-fA-F]{6}$/;

const pick = (style) => ({ accent: style?.accent || "", footer: style?.footer || "", image: style?.image || "" });

export function DiscordClubStylePanel({ onSaved }) {
  const [data, setData] = useState(null);
  const [draft, setDraft] = useState(null);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState("");

  const load = useCallback(async () => {
    try {
      const { data: next } = await api.get("/settings/discord/style");
      setData(next);
      setDraft(pick(next));
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    if (!draft) return undefined;
    const id = window.setTimeout(() => {
      api.post("/settings/discord/style/preview", draft)
        .then(({ data: next }) => setPreview(next))
        .catch(toastLoadFailed("Die Vorschau konnte nicht erstellt werden."));
    }, 350);
    return () => window.clearTimeout(id);
  }, [draft]);

  const run = async (key, action, success) => {
    if (busy) return;
    setBusy(key);
    try {
      const { data: next } = await action();
      setData(next);
      setDraft(pick(next));
      toast.success(success);
      onSaved?.();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    } finally {
      setBusy("");
    }
  };

  if (!data || !draft) return null;
  const dirty = JSON.stringify(draft) !== JSON.stringify(pick(data));
  const errors = preview?.errors || [];
  const change = (key, value) => setDraft((current) => ({ ...current, [key]: value }));
  const save = () => run("save", () => api.put("/settings/discord/style", draft), "Vereinsstil gespeichert – er gilt ab der nächsten Nachricht.");
  const reset = () => {
    if (!window.confirm("Vereinsstil auf den Standard der Markenlinie zurücksetzen?")) return;
    run("reset", () => api.delete("/settings/discord/style"), "Standard der Markenlinie wiederhergestellt.");
  };

  return (
    <section className="border border-white/10 bg-[#121212] rounded-sm p-5 space-y-4" data-testid="discord-club-style">
      <div>
        <h3 className="tls-type-card inline-flex items-center gap-2"><Sparkles className="w-5 h-5 text-[#b8c0ff]" /> Vereinsstil aller Nachrichten</h3>
        <p className="mt-1 tls-type-body text-white/60 max-w-3xl">
          Gilt für jede Nachricht des Bots: Meldungen, Turniere, Brackets, Liga, Direktnachrichten und Antworten auf Befehle.
          Die Akzentfarbe ersetzt den Standard-Akzent; Statusfarben wie Live, Sieg oder Fehler bleiben.
        </p>
      </div>
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="space-y-3 min-w-0">
          <div className="grid sm:grid-cols-[8rem_minmax(0,1fr)] gap-3 items-end">
            <label className="block">
              <div className={LABEL}>Akzentfarbe</div>
              <input type="color" value={HEX.test(draft.accent) ? draft.accent.toLowerCase() : "#23aae1"} onChange={(event) => change("accent", event.target.value.toUpperCase())}
                className="h-9 w-full bg-transparent border border-white/10 rounded-sm" aria-label="Akzentfarbe wählen" data-testid="discord-club-style-color" />
            </label>
            <label className="block">
              <div className={LABEL}>Akzentfarbe als Code</div>
              <input value={draft.accent} onChange={(event) => change("accent", event.target.value)} placeholder={data.default?.accent} className={INPUT}
                aria-label="Akzentfarbe als Code" data-testid="discord-club-style-accent" />
            </label>
          </div>
          <label className="block">
            <div className={LABEL}>Fußzeile – mit dem Vereinsnamen</div>
            <input value={draft.footer} onChange={(event) => change("footer", event.target.value)} maxLength={data.footer_max || 200} placeholder={data.default?.footer}
              className={INPUT} aria-label="Fußzeile" data-testid="discord-club-style-footer" />
          </label>
          <label className="block">
            <div className={LABEL}>Bild rechts und in der Fußzeile (optional)</div>
            <input type="url" value={draft.image} onChange={(event) => change("image", event.target.value)} maxLength={500} placeholder="leer: der Löwe"
              className={INPUT} aria-label="Bild" data-testid="discord-club-style-image" />
            <div className="mt-1 tls-type-small text-quiet">https-Adresse oder Pfad der Website (/api/static/…).</div>
          </label>
          <div className="flex flex-wrap gap-2">
            <button type="button" disabled={!!busy || !dirty || errors.length > 0} onClick={save} data-testid="discord-club-style-save"
              className="inline-flex items-center gap-2 px-4 py-2 bg-[#5865F2] text-white tls-type-label rounded-sm disabled:opacity-40">
              <Save className="w-3.5 h-3.5" /> Speichern
            </button>
            <button type="button" disabled={!!busy || !data.customized} onClick={reset} data-testid="discord-club-style-reset"
              className="inline-flex items-center gap-2 px-4 py-2 border border-white/15 text-white/60 tls-type-label rounded-sm disabled:opacity-40">
              <RotateCcw className="w-3.5 h-3.5" /> Standard wiederherstellen
            </button>
            {dirty && <span className="self-center tls-type-small text-warn">nicht gespeichert</span>}
          </div>
          {errors.length > 0 && (
            <ul className="border border-warn/40 bg-warn/10 rounded-sm p-3 tls-type-small text-white/80 list-disc pl-5 space-y-1" data-testid="discord-club-style-errors">
              {errors.map((error) => <li key={error}>{error}</li>)}
            </ul>
          )}
        </div>
        <div className="space-y-2 min-w-0" data-testid="discord-club-style-preview">
          <div className={LABEL}>Beispiel im Discord</div>
          {preview?.embed && (
            <DiscordMessagePreview embed={preview.embed} content={preview.content || ""} botName="THE LION SQUAD - eSPORTS" testId="discord-club-style-message" />
          )}
        </div>
      </div>
    </section>
  );
}
