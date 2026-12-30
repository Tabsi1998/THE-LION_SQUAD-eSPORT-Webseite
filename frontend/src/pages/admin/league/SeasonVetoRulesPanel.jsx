// Veto je Season (#1618, docs/LIGA.md D.3): an/aus, Team A (Heim oder Los), Zeit je Schritt und die Schrittfolge (Sperren, Wählen,
// Decider je Modus mit Position in der Serie) - mit Prüfung live, Vorschlag aus Modusfolge und Pools und eigenem Speichern. Die Werte
// gelten sofort für alle nicht gesperrten Staffeln der Season; ein laufendes Veto behält seinen Schnappschuss.
import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowDown, ArrowUp, Plus, Trash2, Wand2 } from "lucide-react";
import { toast } from "sonner";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { api, formatApiError } from "@/lib/api";
import { KIND_OPTIONS, SECONDS, STEPS_MAX, TEAM_A_OPTIONS, TEAM_OPTIONS, emptyStep, isSystemKind, moveStep, presetModes, stepSentence, templateProblems, vetoRulesPayload } from "@/lib/leagueVeto";
import { SeasonVetoPresets } from "./SeasonVetoPresets";

const ICON = "inline-flex h-9 w-9 items-center justify-center rounded-sm text-white/55 hover:text-white disabled:opacity-30 focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand";

function toForm(rules, defaults) {
  const source = rules || defaults || { enabled: false, team_a: "home", step_seconds: 60, steps: [] };
  return {
    enabled: Boolean(source.enabled),
    team_a: source.team_a || "home",
    step_seconds: String(source.step_seconds ?? 60),
    steps: (source.steps || []).map((step) => ({ kind: step.kind, mode: step.mode || "", team: step.team || (isSystemKind(step.kind) ? null : "A"), position: step.position == null ? "" : String(step.position) })),
  };
}

function Toggle({ label, hint, checked, onChange, testId }) {
  return (
    <label className="flex min-h-[44px] items-start gap-2 tls-type-small text-white/80">
      <input type="checkbox" checked={Boolean(checked)} onChange={(event) => onChange(event.target.checked)} className="mt-1 accent-brand" data-testid={testId} />
      <span className="min-w-0">
        <span className="block">{label}</span>
        {hint ? <span className="block tls-type-small text-white/50">{hint}</span> : null}
      </span>
    </label>
  );
}

// Eine Zeile je Schritt (Fabian: übersichtlich): Nr. · Art · Modus · Wer · Position · Pfeile/Löschen; bei 390 px bricht sie in zwei
// saubere Zeilen (Nr., Art, Modus / Wer, Position, Knöpfe). Die Felder tragen ihre Beschriftung für Vorleser, der Satz steht nur dort.
// Ohne w-full: die Breite je Feld steht unten (sonst gewinnt w-full, und jedes Feld nimmt eine eigene Zeile).
const FIELD = "min-h-9 rounded-sm border border-white/10 bg-[#121212] px-2 py-1 tls-type-small text-white focus:border-brand focus:outline-none disabled:opacity-50";

function StepRow({ step, index, count, modes, labelOf, onChange, onMove, onRemove }) {
  const set = (patch) => onChange({ ...step, ...patch });
  const number = index + 1;
  return (
    <li className="rounded-sm border border-white/10 bg-[#0A0A0A] px-2 py-1.5" data-testid={`veto-step-${index}`}>
      <div className="flex flex-wrap items-center gap-1.5">
        <span className="w-5 shrink-0 tls-type-small tls-type-num text-brand sm:w-7">{number}.</span>
        <select aria-label={`Schritt ${number}: Art`} className={`${FIELD} w-[6.5rem] shrink-0 sm:w-[7.5rem]`} value={step.kind} data-testid={`veto-step-${index}-kind`}
          onChange={(event) => set({ kind: event.target.value, team: isSystemKind(event.target.value) ? null : step.team || "A", position: event.target.value === "ban" ? "" : step.position })}>
          {KIND_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
        <select aria-label={`Schritt ${number}: Modus`} className={`${FIELD} min-w-[8rem] flex-1`} value={step.mode} onChange={(event) => set({ mode: event.target.value })} data-testid={`veto-step-${index}-mode`}>
          <option value="">Modus wählen</option>
          {modes.map((row) => <option key={row.mode} value={row.mode}>{row.label}</option>)}
        </select>
        {!isSystemKind(step.kind) ? (
          <select aria-label={`Schritt ${number}: Wer`} className={`${FIELD} w-[6.5rem] shrink-0`} value={step.team || ""} onChange={(event) => set({ team: event.target.value })} data-testid={`veto-step-${index}-team`}>
            {TEAM_OPTIONS.map(([value, label]) => <option key={value} value={value}>{label}</option>)}
          </select>
        ) : <span className="inline-flex min-h-9 w-[6.5rem] shrink-0 items-center px-2 tls-type-small text-white/50">{step.kind === "preset" ? "Liga-Leitung" : "System"}</span>}
        {step.kind !== "ban" ? (
          <input aria-label={`Schritt ${number}: Position (Map Nr.)`} type="number" min={1} max={9} inputMode="numeric" className={`${FIELD} w-[5rem] shrink-0 tabular-nums`}
            value={step.position} onChange={(event) => set({ position: event.target.value })} placeholder="Map" data-testid={`veto-step-${index}-position`} />
        ) : <span className="inline-flex min-h-9 w-[5rem] shrink-0 items-center px-2 tls-type-small text-quiet">keine Map</span>}
        <span className="ml-auto flex shrink-0 items-center gap-0.5">
          <button type="button" className={ICON} onClick={() => onMove(-1)} disabled={index === 0} aria-label={`Schritt ${number} nach oben`} data-testid={`veto-step-${index}-up`}><ArrowUp className="h-4 w-4" aria-hidden="true" /></button>
          <button type="button" className={ICON} onClick={() => onMove(1)} disabled={index === count - 1} aria-label={`Schritt ${number} nach unten`} data-testid={`veto-step-${index}-down`}><ArrowDown className="h-4 w-4" aria-hidden="true" /></button>
          <button type="button" className={`${ICON} hover:text-live`} onClick={onRemove} aria-label={`Schritt ${number} entfernen`} data-testid={`veto-step-${index}-remove`}><Trash2 className="h-4 w-4" aria-hidden="true" /></button>
        </span>
      </div>
      <p className="sr-only" data-testid={`veto-step-${index}-sentence`}>{stepSentence(step, labelOf)}</p>
    </li>
  );
}

/** `version`: ändert sich, wenn die Seite Pool oder Serie der Season neu geladen hat - dann liest der Kasten seinen Stand neu (#2520). */
export function SeasonVetoRulesPanel({ seasonId, version = "" }) {
  const [state, setState] = useState(null);
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState(false);
  const [proposing, setProposing] = useState(false);
  const [error, setError] = useState("");
  // Der zuletzt vom Server gelesene Stand als Formular - weicht das Formular davon ab, hat die Leitung noch Ungespeichertes.
  // Der Ref dient dem Laden (vergleicht mit dem Stand davor), der State der Anzeige - beim Rendern liest niemand den Ref (#3188).
  const loaded = useRef(null);
  const [loadedForm, setLoadedForm] = useState(null);

  useEffect(() => {
    let alive = true;
    api.get(`/admin/leagues/seasons/${seasonId}/veto-rules`).then(({ data }) => {
      if (!alive || !data?.defaults) return;
      const fresh = toForm(data.veto_rules, data.defaults);
      const before = loaded.current;
      loaded.current = fresh;
      setLoadedForm(fresh);
      setState(data);
      // Modi, Pool, Best of und Modusfolge kommen immer neu; eigene, noch nicht gespeicherte Schritte bleiben stehen.
      setForm((current) => (!current || !before || JSON.stringify(current) === JSON.stringify(before) ? fresh : current));
    }).catch((failure) => alive && setError(formatApiError(failure.response?.data?.detail) || "Veto konnte nicht geladen werden."));
    return () => { alive = false; };
  }, [seasonId, version]);

  const modes = useMemo(() => state?.modes || [], [state]);
  const labelOf = (mode) => modes.find((row) => row.mode === mode)?.label || mode;
  const problems = useMemo(() => (form && form.enabled
    ? templateProblems(form, { modes, bestOf: state?.best_of, order: state?.game_mode_order, repeat: state?.map_repeat })
    : []), [form, modes, state]);

  if (!form) {
    return error ? <p className="tls-type-small text-warn" role="alert" data-testid="veto-rules-error">{error}</p> : null;
  }
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const setSteps = (steps) => set("steps", steps);
  const save = async () => {
    setSaving(true);
    setError("");
    try {
      const { data } = await api.put(`/admin/leagues/seasons/${seasonId}/veto-rules`, vetoRulesPayload(form));
      const fresh = toForm(data.veto_rules, data.defaults);
      loaded.current = fresh;
      setLoadedForm(fresh);
      setState(data);
      setForm(fresh);
      toast.success(data.staffeln_updated ? `Veto gespeichert – gilt jetzt in ${data.staffeln_updated} Staffel${data.staffeln_updated === 1 ? "" : "n"}.` : "Veto gespeichert.");
      // Nr. 200 (#2528): Staffeln, zu denen die Vorlage (noch) nicht passt, behalten ihre bisherige - der Server sagt welche.
      (data.warnings || []).forEach((text) => toast.warning(text));
    } catch (failure) {
      setError(formatApiError(failure.response?.data?.detail) || "Veto konnte nicht gespeichert werden.");
    } finally {
      setSaving(false);
    }
  };
  const propose = async () => {
    setProposing(true);
    setError("");
    try {
      const { data } = await api.get(`/admin/leagues/seasons/${seasonId}/veto-rules/proposal`);
      setForm((current) => ({ ...current, enabled: true, steps: toForm({ steps: data.steps }).steps }));
      toast.success("Vorschlag übernommen – zum Anpassen, noch nicht gespeichert.");
    } catch (failure) {
      setError(formatApiError(failure.response?.data?.detail) || "Ein Vorschlag war nicht möglich.");
    } finally {
      setProposing(false);
    }
  };
  // Die Sätze des Servers gelten dem gespeicherten Stand. Weicht das Formular davon ab (etwa nach „Vorschlag“), gehören sie nicht mehr
  // zu dem, was hier steht - dann stehen sie gekennzeichnet als „Gespeicherter Stand“ darunter, bis gespeichert ist (#2528).
  const serverProblems = (state?.problems || []).filter((text) => !problems.includes(text));
  const edited = Boolean(loadedForm) && JSON.stringify(form) !== JSON.stringify(loadedForm);
  const formProblems = edited ? problems : [...problems, ...serverProblems];
  const savedProblems = edited && state?.veto_rules?.enabled ? serverProblems : [];
  const bestOf = state?.best_of || 1;
  // Die Modi mit „Vorgabe der Woche“ im gespeicherten Stand - nur für sie lässt sich je Spielwoche eine Map wählen.
  const savedPresets = presetModes(state?.veto_rules?.steps);

  return (
    <FormSection title="Veto" testId="season-veto-rules"
      hint={`Regelwerk § 6: Vor Map 1 sperren und wählen die Teams die Maps nach dieser Vorlage (Best of ${bestOf}). Gilt sofort für alle Staffeln dieser Season; ein laufendes Veto behält seinen Stand.`}>
      {state && !state.veto_rules ? (
        <p className="rounded-sm border border-warn/30 bg-warn/5 px-3 py-2 tls-type-body text-white/75" data-testid="veto-rules-inactive">
          Diese Season ist älter als das Veto: Dort werden die Maps beim Ergebnis eingetragen, bis ihr einmal speichert.
        </p>
      ) : null}
      {state && state.has_checkin === false ? (
        <p className="rounded-sm border border-warn/30 bg-warn/5 px-3 py-2 tls-type-body text-white/75" data-testid="veto-rules-no-checkin">
          Das Veto braucht den Check-in (Reiter Termine) – es beginnt, sobald beide Seiten eingecheckt sind.
        </p>
      ) : null}
      {state?.auto ? (
        <p className="rounded-sm border border-white/10 bg-white/[0.03] px-3 py-2 tls-type-body text-white/70" data-testid="veto-rules-auto">
          Diese Vorlage folgt automatisch dem Map-Pool, „Modus je Map“ und dem Best of der Season (Vorschlag), bis ihr hier das erste Mal speichert – danach bleibt sie, wie ihr sie gespeichert habt.
        </p>
      ) : null}
      <Toggle label="Veto in dieser Season" checked={form.enabled} onChange={(value) => set("enabled", value)}
        hint="Aus: die Teams tragen die Maps wie bisher beim Ergebnis ein. An: nach dem Check-in läuft das Veto, Map 1 folgt direkt danach." testId="veto-rules-enabled" />
      <FormGrid cols={2}>
        <SelectField label="Team A" value={form.team_a} onChange={(value) => set("team_a", value)} options={TEAM_A_OPTIONS}
          hint="Nr. 22: Team A beginnt laut Vorlage; Team B ist die andere Seite. Ein Los wird je Spiel einmal gezogen." testId="veto-rules-team-a" />
        <TextField label="Zeit je Schritt (Sekunden)" type="number" min={SECONDS[0]} max={SECONDS[1]} value={form.step_seconds}
          onChange={(value) => set("step_seconds", value)} hint="Nr. 23: Vorgabe 60 – danach wählt das System zufällig aus den zulässigen Maps" testId="veto-rules-seconds" />
      </FormGrid>
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="tls-type-label text-white/60">Schrittfolge</div>
          <div className="flex flex-wrap gap-2">
            <button type="button" onClick={propose} disabled={proposing || !modes.length} data-testid="veto-rules-propose"
              className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center gap-1.5 rounded-sm px-3 py-2 tls-type-label disabled:opacity-50">
              <Wand2 className="h-3.5 w-3.5" aria-hidden="true" /> {proposing ? "Erzeuge …" : "Vorschlag aus Modusfolge und Pools"}
            </button>
            <button type="button" onClick={() => setSteps([...form.steps, emptyStep(modes[0]?.mode || "")])} disabled={form.steps.length >= STEPS_MAX} data-testid="veto-rules-add"
              className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-1.5 rounded-sm px-3 py-2 tls-type-label disabled:opacity-50">
              <Plus className="h-3.5 w-3.5" aria-hidden="true" /> Schritt hinzufügen
            </button>
          </div>
        </div>
        <p className="tls-type-small text-white/50">Sperren und Wählen gehören einem Team und einem Modus; eine Wahl, der Decider (die übrige Map, vom System gesetzt) und die Vorgabe (die Map legt ihr je Spielwoche fest – niemand sperrt oder wählt sie) bekommen ihre Position in der Serie (Map 1 bis {bestOf}). Die Reihenfolge hier ist die des Vetos, nicht die Spielreihenfolge.</p>
        {form.steps.length ? (
          <div className="hidden tls-type-label text-white/45 sm:flex sm:items-center sm:gap-1.5 sm:px-2" aria-hidden="true">
            <span className="w-7">Nr.</span><span className="w-[7.5rem]">Art</span><span className="min-w-[8rem] flex-1">Modus</span>
            <span className="w-[6.5rem]">Wer</span><span className="w-[5rem]">Position</span><span className="ml-auto w-[7rem]" />
          </div>
        ) : null}
        {form.steps.length ? (
          <ol className="space-y-1" data-testid="veto-rules-steps">
            {form.steps.map((step, index) => (
              <StepRow key={index} step={step} index={index} count={form.steps.length} modes={modes} labelOf={labelOf}
                onChange={(next) => setSteps(form.steps.map((row, at) => (at === index ? next : row)))}
                onMove={(delta) => setSteps(moveStep(form.steps, index, delta))}
                onRemove={() => setSteps(form.steps.filter((_, at) => at !== index))} />
            ))}
          </ol>
        ) : <p className="tls-type-body text-white/55" data-testid="veto-rules-empty">Noch keine Schritte – „Vorschlag aus Modusfolge und Pools“ baut eine passende Folge.</p>}
      </div>
      {form.enabled && formProblems.length ? (
        <ul className="space-y-1 rounded-sm border border-warn/40 bg-warn/10 px-3 py-2 tls-type-small text-white/85" data-testid="veto-rules-problems" aria-live="polite">
          {formProblems.map((text) => <li key={text}>{text}</li>)}
        </ul>
      ) : form.enabled && form.steps.length ? (
        <p className="tls-type-small text-ok" data-testid="veto-rules-ok">Die Vorlage geht mit dem Pool auf.</p>
      ) : null}
      {savedProblems.length ? (
        <div className="rounded-sm border border-white/10 bg-white/[0.03] px-3 py-2 tls-type-small text-white/60" data-testid="veto-rules-saved-problems">
          <p className="font-bold text-white/70">Gespeicherter Stand – gilt, bis ihr „Veto speichern“ drückt:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4">
            {savedProblems.map((text) => <li key={text}>{text}</li>)}
          </ul>
        </div>
      ) : null}
      {error ? <p className="tls-type-small text-warn" role="alert" data-testid="veto-rules-error">{error}</p> : null}
      <button type="button" onClick={save} disabled={saving || (form.enabled && problems.length > 0)} data-testid="veto-rules-save"
        className="tls-btn tls-btn--primary min-h-11 rounded-sm px-4 py-2 tls-type-label disabled:opacity-50">
        {saving ? "Speichere …" : "Veto speichern"}
      </button>
      {/* Vorgabe der Woche (#2326): gehört zur Vorlage und steht darum im selben Kasten - mit eigenem Speichern, weil sie sich Woche für
          Woche ändert, die Vorlage aber nicht. Der Schlüssel lädt den Block neu, sobald „Veto speichern“ die Modi mit Vorgabe ändert. */}
      {savedPresets.length || presetModes(form.steps).length ? (
        <SeasonVetoPresets key={`${savedPresets.join("|")}:${state?.veto_rules?.enabled ? "an" : "aus"}`} seasonId={seasonId}
          unsaved={savedPresets.join("|") !== presetModes(form.steps).join("|") || Boolean(state?.veto_rules?.enabled) !== form.enabled} />
      ) : null}
    </FormSection>
  );
}
