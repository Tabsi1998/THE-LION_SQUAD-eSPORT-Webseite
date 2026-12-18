import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { CheckField, SelectField, TextAreaField, TextField } from "@/components/tls/FormFields";
import { EVENT_PRINTS, PrintPdfPanel } from "@/components/tls/PrintPdfPanel";

// Druck-Einstellungen je Event (#2781, Teil 2): Bild, Texte und Sponsoren nur für Flyer und Plakat. Leere Felder heißen
// „wie in den Event-Angaben“ – die Platzhalter zeigen, was dann auf dem Blatt steht. Wirkt erst nach „Speichern“ hier,
// unabhängig vom Speichern des Events.

const EMPTY = {
  photo_url: "", focus_x: "", focus_y: "", title: "", kicker: "", message: "", cta: "", sponsor_mode: "event", sponsor_ids: [],
};

const SPONSOR_MODES = [
  ["event", "Wie beim Event"],
  ["custom", "Eigene Auswahl nur für den Druck"],
  ["none", "Keine Sponsoren auf dem Druck"],
];

export function formFromSettings(settings) {
  const form = { ...EMPTY };
  for (const key of Object.keys(EMPTY)) {
    const value = settings?.[key];
    if (value !== null && value !== undefined) form[key] = key === "sponsor_ids" ? [...value] : value;
  }
  return form;
}

export function settingsFromForm(form) {
  const number = (value) => (value === "" || value === null || value === undefined ? null : Number(value));
  const text = (value) => String(value || "").trim() || null;
  return {
    photo_url: text(form.photo_url),
    focus_x: number(form.focus_x),
    focus_y: number(form.focus_y),
    title: text(form.title),
    kicker: text(form.kicker),
    message: text(form.message),
    cta: text(form.cta),
    sponsor_mode: form.sponsor_mode,
    sponsor_ids: form.sponsor_mode === "custom" ? form.sponsor_ids : [],
  };
}

export function PrintSettingsPanel({ eventId, onSaved, testId = "print-settings" }) {
  const base = `/exports/events/${encodeURIComponent(eventId)}/print/settings`;
  const [view, setView] = useState(null);
  const [form, setForm] = useState(EMPTY);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    api.get(base)
      .then(({ data }) => { if (live) { setView(data); setForm(formFromSettings(data.settings)); } })
      .catch((err) => { if (live) setError(formatRequestError(err, "Die Druck-Einstellungen konnten nicht geladen werden.")); });
    return () => { live = false; };
  }, [base]);

  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const toggleSponsor = (id, on) => set("sponsor_ids", on ? [...form.sponsor_ids, id] : form.sponsor_ids.filter((sid) => sid !== id));

  async function save() {
    setSaving(true);
    setError("");
    try {
      const { data } = await api.put(base, settingsFromForm(form));
      setView(data);
      setForm(formFromSettings(data.settings));
      toast.success("Druck-Einstellungen gespeichert.");
      onSaved?.();
    } catch (err) {
      setError(formatRequestError(err, "Die Druck-Einstellungen konnten nicht gespeichert werden."));
    } finally {
      setSaving(false);
    }
  }

  if (!view) {
    return error
      ? <p role="alert" className="tls-type-small text-live" data-testid={`${testId}-error`}>{error}</p>
      : <p className="tls-type-small text-white/45" data-testid={`${testId}-loading`}>Lade Druck-Einstellungen …</p>;
  }
  const defaults = view.defaults || {};
  const sponsors = view.sponsors || [];
  return (
    <div className="space-y-4 border border-white/10 rounded-sm p-3 bg-[#0A0A0A]" data-testid={testId}>
      <div>
        <h3 className="tls-type-label text-white">Druck-Einstellungen</h3>
        <p className="tls-type-small text-white/60">
          Nur für Flyer und Plakat. Leere Felder übernehmen die Angaben des Events (grau im Feld).
        </p>
      </div>
      <div className="space-y-2">
        <ImageUpload value={form.photo_url} onChange={(value) => set("photo_url", value || "")} testId={`${testId}-photo`}
          variant="wide" allowLibrary label="Bild für den Druck (leer: Kopfbild des Events)" />
        {form.photo_url && (
          <div className="grid grid-cols-2 gap-3">
            <TextField label="Bildausschnitt waagrecht (%)" type="number" min={0} max={100} value={form.focus_x}
              onChange={(value) => set("focus_x", value)} placeholder="50" testId={`${testId}-focus-x`} />
            <TextField label="Bildausschnitt senkrecht (%)" type="number" min={0} max={100} value={form.focus_y}
              onChange={(value) => set("focus_y", value)} placeholder="50" testId={`${testId}-focus-y`} />
          </div>
        )}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField label="Titel" value={form.title} onChange={(value) => set("title", value)} maxLength={120}
          placeholder={defaults.title} testId={`${testId}-title`} />
        <TextField label="Spiel / Zeile über dem Titel" value={form.kicker} onChange={(value) => set("kicker", value)} maxLength={60}
          placeholder={defaults.kicker} testId={`${testId}-kicker`} />
        <TextAreaField label="Kernbotschaft" value={form.message} onChange={(value) => set("message", value.slice(0, 220))} rows={3}
          placeholder={defaults.message} hint="Höchstens 220 Zeichen." testId={`${testId}-message`} className="sm:col-span-2" />
        <TextField label="Aufruf beim QR-Code" value={form.cta} onChange={(value) => set("cta", value)} maxLength={40}
          placeholder={defaults.cta} testId={`${testId}-cta`} />
        <SelectField label="Sponsoren auf dem Druck" value={form.sponsor_mode} onChange={(value) => set("sponsor_mode", value)}
          options={SPONSOR_MODES} testId={`${testId}-sponsor-mode`} />
      </div>
      {form.sponsor_mode === "event" && (
        <p className="tls-type-small text-white/60 wrap-break-word" data-testid={`${testId}-event-sponsors`}>
          {defaults.sponsors?.length ? `Vom Event: ${defaults.sponsors.join(", ")}` : "Das Event zeigt keine freigegebenen Sponsoren."}
        </p>
      )}
      {form.sponsor_mode === "custom" && (
        sponsors.length ? (
          <fieldset className="grid gap-1 sm:grid-cols-2" data-testid={`${testId}-sponsors`}>
            <legend className="tls-type-small text-white/60 mb-1">Nur freigegebene Sponsoren (aktiv, Vertrag läuft, „auf PDFs“).</legend>
            {sponsors.map((sponsor) => (
              <CheckField key={sponsor.id} label={sponsor.name} checked={form.sponsor_ids.includes(sponsor.id)}
                onChange={(on) => toggleSponsor(sponsor.id, on)} testId={`${testId}-sponsor-${sponsor.id}`} />
            ))}
          </fieldset>
        ) : <p className="tls-type-small text-white/60">Keine freigegebenen Sponsoren vorhanden.</p>
      )}
      {error && <p role="alert" className="tls-type-small text-live" data-testid={`${testId}-error`}>{error}</p>}
      <button type="button" onClick={save} disabled={saving} data-testid={`${testId}-save`}
        className="tls-btn tls-btn--primary inline-flex items-center gap-1.5 rounded-sm px-3 py-2 tls-type-label disabled:opacity-50">
        <Save className="w-3.5 h-3.5" aria-hidden="true" /> {saving ? "Speichere …" : "Druck-Einstellungen speichern"}
      </button>
    </div>
  );
}

// Druck am Event: erst die Einstellungen, darunter Downloads, Vorschau und Prüfung. Nach dem Speichern lädt die
// Vorschau neu (``version``).
export function EventPrintTools({ eventId, testId = "event-print" }) {
  const [version, setVersion] = useState(0);
  return (
    <div className="space-y-4">
      <PrintSettingsPanel eventId={eventId} onSaved={() => setVersion((value) => value + 1)} testId={`${testId}-settings`} />
      <PrintPdfPanel kind="event" id={eventId} items={EVENT_PRINTS} testId={testId} version={version} settingsHint />
    </div>
  );
}
