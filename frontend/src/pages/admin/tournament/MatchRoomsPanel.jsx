// Matchräume im Discord (#1672): je Liga- oder Online-Spiel ein privater Text- und Sprachkanal für beide Teams und die Leitung. Ein
// Kasten mit eigenem Speichern - für eine Liga im Reiter „Termine“ der Season (`#matchraeume`, gilt für alle Staffeln), für ein
// Online-Turnier ohne Liga auf der Turnierseite. Ohne Einstellung ist alles aus. Ändern darf „Season konfigurieren“ bzw. der Bereich
// Turniere (der Server prüft). Darunter, wie viele Räume offen, archiviert oder gescheitert sind - und warum zuletzt einer scheiterte.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { CheckField, TextField } from "@/components/tls/FormFields";
import { api, formatApiError } from "@/lib/api";

/** Die Eingabe als Werte für den Server: Schalter an/aus, IDs ohne Leerzeichen, Zahlen ganz; ein leeres Zahlenfeld nimmt die Vorgabe. */
export function matchRoomsPayload(form) {
  const number = (value) => (value === "" || value == null ? null : Number.parseInt(String(value), 10));
  return {
    enabled: Boolean(form.enabled), category_id: String(form.category_id || "").trim(), lead_role_id: String(form.lead_role_id || "").trim(),
    lead_hours: number(form.lead_hours), keep_hours: number(form.keep_hours),
  };
}

export function matchRoomsEndpoint({ seasonId, tournamentId }) {
  return seasonId ? `/admin/leagues/seasons/${seasonId}/discord/match-rooms` : `/admin/tournaments/${tournamentId}/discord/match-rooms`;
}

export function MatchRoomsPanel({ seasonId, tournamentId, canEdit = true }) {
  const endpoint = matchRoomsEndpoint({ seasonId, tournamentId });
  const [state, setState] = useState(null);
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let alive = true;
    api.get(endpoint).then(({ data }) => {
      if (!alive || !data?.settings) return;
      setState(data);
      setForm({ ...data.settings });
    }).catch((failure) => alive && setError(formatApiError(failure.response?.data?.detail) || "Matchräume konnten nicht geladen werden."));
    return () => { alive = false; };
  }, [endpoint]);

  if (!form) return error ? <p className="tls-type-small text-warn" role="alert" data-testid="match-rooms-error">{error}</p> : null;
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const { data } = await api.put(endpoint, matchRoomsPayload(form));
      setState(data);
      setForm({ ...data.settings });
      toast.success(data.settings.enabled ? "Matchräume eingeschaltet." : "Matchräume aus.");
    } catch (failure) {
      setError(formatApiError(failure.response?.data?.detail) || "Matchräume konnten nicht gespeichert werden.");
    } finally {
      setSaving(false);
    }
  };
  const counts = state?.counts || {};
  const scope = seasonId ? "jedes Spiel aller Staffeln dieser Season" : "jedes Spiel dieses Online-Turniers";

  return (
    <FormSection title="Matchräume im Discord" testId="match-rooms"
      hint={`Für ${scope} ein privater Text- und Sprachkanal für beide Teams und die Leitung, mit Link zu Matchseite, Map-Veto und Ergebnis. Nur wenn in beiden Teams mindestens ein Spieler sein Discord-Konto verknüpft hat. Nach dem Ergebnis wird der Raum archiviert. Ohne Einstellung ist alles aus.`}>
      {!canEdit ? (
        <p className="rounded-sm border border-white/15 bg-white/[0.03] px-3 py-2 tls-type-small text-white/75" data-testid="match-rooms-readonly">
          Nur lesen: Ändern darf, wer {seasonId ? "für diese Liga „Season konfigurieren“" : "den Bereich Turniere"} hat.
        </p>
      ) : null}
      <CheckField label="Matchräume anlegen" checked={form.enabled} onChange={(value) => set("enabled", value)} disabled={!canEdit}
        testId="match-rooms-enabled" className="min-h-[44px]" />
      <FormGrid cols={2}>
        <TextField label="Kategorie (Discord-ID)" value={form.category_id || ""} onChange={(value) => set("category_id", value)} disabled={!canEdit}
          hint="Dort entstehen die Räume. In Discord: Rechtsklick auf die Kategorie → ID kopieren. Der Bot braucht dort „Kanäle verwalten“ und „Berechtigungen verwalten“."
          testId="match-rooms-category" />
        <TextField label="Rolle der Leitung (Discord-ID)" value={form.lead_role_id || ""} onChange={(value) => set("lead_role_id", value)} disabled={!canEdit}
          hint="Leer: die Rolle „Turnierleitung“ des Bots. Gibt es keine von beiden, entsteht kein Raum." testId="match-rooms-role" />
        <TextField label="Vorlauf (Stunden vor dem Termin)" type="number" min={1} max={336} value={form.lead_hours ?? ""} disabled={!canEdit}
          onChange={(value) => set("lead_hours", value)} hint={`Vorgabe ${state?.defaults?.lead_hours ?? 72} · ohne Termin kein Raum`} testId="match-rooms-lead" />
        <TextField label="Archiv aufbewahren (Stunden)" type="number" min={0} max={336} value={form.keep_hours ?? ""} disabled={!canEdit}
          onChange={(value) => set("keep_hours", value)} hint={`Vorgabe ${state?.defaults?.keep_hours ?? 24} · danach wird der Textkanal gelöscht`} testId="match-rooms-keep" />
      </FormGrid>
      <p className="tls-type-small text-white/70" data-testid="match-rooms-counts">
        Offen {counts.open || 0} · archiviert {counts.archived || 0} · gelöscht {counts.deleted || 0} · gescheitert {(counts.failed || 0) + (counts.given_up || 0)}
      </p>
      {state?.problem ? (
        <p className="rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-body text-white" role="note" data-testid="match-rooms-problem">
          Zuletzt gescheitert: {state.problem} Hast du das behoben, speichere einmal – dann versucht es der Bot neu.
        </p>
      ) : null}
      {form.enabled && !String(form.category_id || "").trim() ? (
        <p className="tls-type-small text-warn" data-testid="match-rooms-category-missing">Bitte eine Kategorie eintragen – ohne Kategorie entsteht kein Raum.</p>
      ) : null}
      {error ? <p className="tls-type-small text-warn" role="alert" data-testid="match-rooms-error">{error}</p> : null}
      {canEdit ? (
        <button type="button" onClick={save} disabled={saving} data-testid="match-rooms-save"
          className="tls-btn tls-btn--primary min-h-11 rounded-sm px-4 py-2 tls-type-label disabled:opacity-50">
          {saving ? "Speichere …" : "Matchräume speichern"}
        </button>
      ) : null}
    </FormSection>
  );
}
