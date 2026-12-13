import { useEffect, useMemo, useState } from "react";
import { toast } from "sonner";
import { AlertTriangle, LayoutTemplate, Plus, RotateCcw, Ruler, ShoppingBag, Trash2 } from "lucide-react";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { api, formatRequestError } from "@/lib/api";
import { formatWhen } from "@/lib/datetime";
import { formatCm } from "@/lib/shopPlacement";
import { wordFor } from "@/lib/adminWords";
import {
  differsFromDefault, dpiAt, draftToPreset, draftToRules, FAMILY_ORDER, MAX_PRESETS, newPresetDraft, presetToDraft, rulesToDraft, sampleBox,
  SAMPLE_AREA_CM, samePresets, sameRules, setsUsing,
} from "@/lib/shopPresets";
import ShopTabs from "./ShopTabs";

// Positions-Vorgaben bearbeiten (#1708, Rest von #2069) - Verwaltung → Finanzen → Shop → Vorgaben. Bisher nur über
// `PUT /api/admin/shop/print-presets`. Eine Vorgabe ist eine Empfehlung relativ zur Fläche (waagrechte Mitte, Anker,
// Abstand, Standardbreite); in Schritt 3 folgt die Feinjustierung als Versatz. Dazu die Regeln: Sicherheitsrand je Art
// der Fläche, Auflösung eines Rastermotivs und kleinste Breite. Prüfen und speichern tut der Server (mit Protokoll).

const PATH = "/admin/shop/print-presets";
const INPUT = "mt-1 w-full min-h-10 bg-black/40 border border-white/15 rounded-sm px-3 tls-type-small placeholder:text-white/35 focus:border-brand outline-none disabled:opacity-50";
const SMALL_BTN = "tls-btn tls-btn--secondary min-h-9 px-3 tls-type-label rounded-sm inline-flex items-center gap-1.5 disabled:opacity-40";
const QUIET_BTN = "tls-btn tls-btn--quiet min-h-9 px-2 tls-type-small rounded-sm inline-flex items-center gap-1.5 disabled:opacity-40";
const KIND_TITLES = { motif: "Vorgaben für Motive", text: "Vorgaben für Gamertag, Vereinsnummer und festen Text" };

function inch(cmText) {
  const value = Number(String(cmText ?? "").replace(",", "."));
  return Number.isFinite(value) && String(cmText ?? "").trim() ? `${formatCm(value / 2.54)} Zoll` : "";
}

function Section({ title, icon: Icon, children, testId, aside }) {
  return (
    <section className="border border-white/10 bg-surface-1 rounded-sm p-4 space-y-3" data-testid={testId}>
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="tls-type-label text-white/70 inline-flex items-center gap-2">
          {Icon && <Icon className="w-3.5 h-3.5 text-white/50" aria-hidden="true" />} {title}
        </h2>
        {aside}
      </div>
      {children}
    </section>
  );
}

function Field({ label, error, hint, children, className = "" }) {
  return (
    <label className={`block tls-type-small min-w-0 ${className}`}>
      <span className="text-white/70">{label}</span>
      {children}
      {error ? <span className="block tls-type-small text-warn mt-1" role="alert">{error}</span> : hint && <span className="block tls-type-small text-white/45 mt-1">{hint}</span>}
    </label>
  );
}

function NumberInput({ value, onChange, disabled, testId, label }) {
  return (
    <input type="text" inputMode="decimal" value={value} disabled={disabled} aria-label={label} autoComplete="off"
      onChange={(event) => onChange(event.target.value)} className={`${INPUT} tabular-nums`} data-testid={testId} />
  );
}

// Wo die Vorgabe auf einer Shirt-Vorderseite (12 × 16 Zoll) landet - nur zur Orientierung.
function Sketch({ preset, testId }) {
  const box = sampleBox(preset);
  const pct = (value, whole) => `${(value / whole) * 100}%`;
  return (
    <div className="relative w-20 shrink-0 border border-dashed border-white/30 bg-black/30 rounded-[2px]" style={{ aspectRatio: `${SAMPLE_AREA_CM.width} / ${SAMPLE_AREA_CM.height}` }}
      aria-hidden="true" data-testid={testId}>
      {box ? (
        <span className={`absolute border ${preset.kind === "motif" ? "border-brand bg-brand/20" : "border-dashed border-brand bg-brand/10"}`}
          style={{ left: pct(box.left, SAMPLE_AREA_CM.width), top: pct(box.top, SAMPLE_AREA_CM.height), width: pct(box.width, SAMPLE_AREA_CM.width), height: pct(box.height, SAMPLE_AREA_CM.height) }} />
      ) : <span className="absolute inset-0 flex items-center justify-center text-center tls-type-small text-white/40 px-1">folgt dem Motiv</span>}
    </div>
  );
}

function PresetCard({ draft, labels, sets, defaults, onChange, onRemove, onReset, disabled, testId }) {
  const { preset, errors } = draftToPreset(draft);
  const used = setsUsing(sets, draft.key);
  const differs = differsFromDefault(preset, defaults);
  const set = (patch) => onChange({ ...draft, ...patch });
  const families = labels.families || {};
  const toggleFamily = (name) => set({ families: draft.families.includes(name) ? draft.families.filter((item) => item !== name) : [...draft.families, name] });
  const followed = draft.kind === "text" && !!draft.follow;
  return (
    <li className={`border rounded-sm p-3 bg-black/20 space-y-3 ${Object.keys(errors).length ? "border-warn/60" : "border-white/10"}`} data-testid={testId}>
      <div className="flex flex-wrap items-start gap-3">
        <Sketch preset={preset} testId={`${testId}-sketch`} />
        <div className="flex-1 min-w-0 space-y-2">
          <div className="grid gap-2 sm:grid-cols-2">
            <Field label="Bezeichnung" error={errors.label}>
              <input value={draft.label} disabled={disabled} maxLength={80} onChange={(event) => set({ label: event.target.value })} className={INPUT} data-testid={`${testId}-label`} />
            </Field>
            <Field label="Kennung" error={errors.key} hint={draft.isNew ? "Bleibt fest - Produkte merken sich die Kennung." : "Fest: Produkte und Vorlagen merken sich die Kennung."}>
              <input value={draft.key} disabled={disabled || !draft.isNew} maxLength={40} onChange={(event) => set({ key: event.target.value.trim() })}
                className={`${INPUT} font-mono`} data-testid={`${testId}-key`} />
            </Field>
          </div>
          <Field label="Hinweis (optional)" error={errors.hint}>
            <input value={draft.hint} disabled={disabled} maxLength={260} onChange={(event) => set({ hint: event.target.value })} className={INPUT} data-testid={`${testId}-hint`} />
          </Field>
        </div>
      </div>
      <fieldset className="space-y-1">
        <legend className="tls-type-small text-white/70">Gilt für</legend>
        <div className="flex flex-wrap gap-2">
          {FAMILY_ORDER.map((name) => (
            <label key={name} className={`min-h-9 px-3 tls-type-small border rounded-sm inline-flex items-center gap-2 cursor-pointer transition-colors ${draft.families.includes(name) ? "border-brand bg-brand/10" : "border-white/10 hover:border-white/30"}`}>
              <input type="checkbox" checked={draft.families.includes(name)} disabled={disabled} onChange={() => toggleFamily(name)} className="w-4 h-4 accent-brand" data-testid={`${testId}-family-${name}`} />
              {wordFor(families, name, "andere Fläche")}
            </label>
          ))}
        </div>
        {errors.families && <p className="tls-type-small text-warn" role="alert">{errors.families}</p>}
      </fieldset>
      {draft.kind === "text" && (
        <Field label="Bezug" hint={followed ? "Mitte und Anker gelten dann nicht - der Name richtet sich nach dem Motiv bzw. der Ebene davor." : null}>
          <select value={draft.follow} disabled={disabled} onChange={(event) => set({ follow: event.target.value })} className={INPUT} data-testid={`${testId}-follow`}>
            <option value="">kein Bezug (eigene Lage)</option>
            {Object.entries(labels.follows || {}).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </Field>
      )}
      <div className="grid gap-2 grid-cols-1 min-[440px]:grid-cols-2 lg:grid-cols-4">
        {!followed && (
          <>
            <Field label="Waagrechte Mitte (%)" error={errors.center} hint="0 = linker Rand, 50 = Mitte, 100 = rechter Rand (von vorne gesehen).">
              <NumberInput value={draft.center} disabled={disabled} onChange={(center) => set({ center })} testId={`${testId}-center`} label="Waagrechte Mitte in Prozent" />
            </Field>
            <Field label="Anker">
              <select value={draft.anchor} disabled={disabled} onChange={(event) => set({ anchor: event.target.value })} className={INPUT} data-testid={`${testId}-anchor`}>
                {Object.entries(labels.anchors || {}).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </Field>
            {draft.anchor !== "middle" && (
              <Field label={draft.anchor === "bottom" ? "Abstand unten (cm)" : "Abstand oben (cm)"} error={errors.top} hint={inch(draft.top)}>
                <NumberInput value={draft.top} disabled={disabled} onChange={(top) => set({ top })} testId={`${testId}-top`} label="Abstand in cm" />
              </Field>
            )}
          </>
        )}
        {draft.kind === "motif" && (
          <Field label="Standardbreite (cm)" error={errors.width} hint={inch(draft.width)}>
            <NumberInput value={draft.width} disabled={disabled} onChange={(width) => set({ width })} testId={`${testId}-width`} label="Standardbreite in cm" />
          </Field>
        )}
        {(draft.follow === "below" || draft.follow === "stack") && (
          <Field label="Abstand (cm)" error={errors.gap} hint={inch(draft.gap)}>
            <NumberInput value={draft.gap} disabled={disabled} onChange={(gap) => set({ gap })} testId={`${testId}-gap`} label="Abstand in cm" />
          </Field>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {used.length > 0 && <span className="tls-type-small text-white/55" data-testid={`${testId}-used`}>Benutzt von der Vorlage {used.map((item) => `„${item.label}“`).join(", ")}</span>}
        {differs && (
          <button type="button" disabled={disabled} onClick={onReset} className={QUIET_BTN} data-testid={`${testId}-reset`}>
            <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" /> Auf Standard
          </button>
        )}
        <button type="button" disabled={disabled} onClick={onRemove} className={`${QUIET_BTN} ml-auto`} data-testid={`${testId}-remove`}
          title={used.length ? "Die Vorlage, die sie benutzt, fällt dann weg." : undefined}>
          <Trash2 className="w-3.5 h-3.5" aria-hidden="true" /> Entfernen
        </button>
      </div>
    </li>
  );
}

function RulesFields({ draft, onChange, labels, errors, disabled }) {
  const families = labels.families || {};
  const set = (patch) => onChange({ ...draft, ...patch });
  return (
    <div className="space-y-3" data-testid="shop-presets-rules">
      <fieldset className="space-y-1">
        <legend className="tls-type-small text-white/70">Sicherheitsrand je Art der Fläche (cm) - so weit bleibt jede Ebene vom Rand</legend>
        <div className="grid gap-2 grid-cols-2 sm:grid-cols-5">
          {FAMILY_ORDER.map((name) => (
            <Field key={name} label={wordFor(families, name, "andere Fläche")} error={errors[`margin_${name}`]} hint={inch(draft.margins[name])}>
              <NumberInput value={draft.margins[name]} disabled={disabled} onChange={(value) => set({ margins: { ...draft.margins, [name]: value } })}
                testId={`shop-presets-rules-margin-${name}`} label={`Sicherheitsrand ${wordFor(families, name, "andere Fläche")} in cm`} />
            </Field>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-2 sm:grid-cols-3">
        <Field label="Mindest-Auflösung (% der Vorlage)" error={errors.min} hint={dpiAt(draft.min) ? `Bei 150 DPI: darunter ${dpiAt(draft.min)} DPI abgelehnt.` : null}>
          <NumberInput value={draft.min} disabled={disabled} onChange={(min) => set({ min })} testId="shop-presets-rules-min" label="Mindest-Auflösung in Prozent" />
        </Field>
        <Field label="Warnschwelle (% der Vorlage)" error={errors.warn} hint={dpiAt(draft.warn) ? `Bei 150 DPI: unter ${dpiAt(draft.warn)} DPI „knapp“.` : null}>
          <NumberInput value={draft.warn} disabled={disabled} onChange={(warn) => set({ warn })} testId="shop-presets-rules-warn" label="Warnschwelle in Prozent" />
        </Field>
        <Field label="Kleinste Breite eines Motivs (cm)" error={errors.minWidth} hint={inch(draft.minWidth)}>
          <NumberInput value={draft.minWidth} disabled={disabled} onChange={(minWidth) => set({ minWidth })} testId="shop-presets-rules-min-width" label="Kleinste Breite in cm" />
        </Field>
      </div>
    </div>
  );
}

function draftsOf(data) {
  return { presets: data.presets.map(presetToDraft), rules: rulesToDraft(data.rules) };
}

export default function AdminShopPresetsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [drafts, setDrafts] = useState(null);
  const [reason, setReason] = useState("");
  const [saving, setSaving] = useState(false);
  const [serverError, setServerError] = useState("");

  useEffect(() => {
    api.get(PATH).then(({ data: next }) => { setData(next); setDrafts(draftsOf(next)); setError(""); })
      .catch((failure) => setError(formatRequestError(failure, "Die Positions-Vorgaben lassen sich gerade nicht laden.")));
  }, []);

  const checked = useMemo(() => {
    if (!drafts || !data) return null;
    const presets = drafts.presets.map((draft) => draftToPreset(draft));
    const rules = draftToRules(drafts.rules, data.labels?.families);
    const keys = drafts.presets.map((draft) => draft.key);
    const duplicate = keys.find((key, index) => keys.indexOf(key) !== index);
    const problems = [];
    if (!drafts.presets.length) problems.push("Mindestens eine Vorgabe.");
    if (duplicate) problems.push(`Die Kennung „${duplicate}“ gibt es zweimal.`);
    const changedPresets = !samePresets(presets.map((item) => item.preset), data.presets);
    const changedRules = !sameRules(rules.rules, data.rules);
    const ok = presets.every((item) => item.ok) && rules.ok && !problems.length;
    const lost = data.sets.filter((set) => (set.layers || []).some((layer) => layer.preset && !keys.includes(layer.preset)));
    return { presets, rules, ok, problems, changed: changedPresets || changedRules, changedPresets, changedRules, lost };
  }, [drafts, data]);

  if (error) return <AdminLayout><div className="border border-warn/40 bg-warn/10 rounded-sm p-4 tls-type-small" data-testid="shop-presets-error">{error}</div></AdminLayout>;
  if (!data || !drafts) return <AdminLayout><div className="tls-type-small text-white/45" role="status">Lade Positions-Vorgaben …</div></AdminLayout>;

  const labels = data.labels || {};
  const setPreset = (index, next) => setDrafts((now) => ({ ...now, presets: now.presets.map((item, at) => (at === index ? next : item)) }));
  const add = (kind) => setDrafts((now) => ({ ...now, presets: [...now.presets, { ...newPresetDraft(now.presets, kind), isNew: true }] }));
  const remove = (index) => setDrafts((now) => ({ ...now, presets: now.presets.filter((_, at) => at !== index) }));
  const reset = (index) => setDrafts((now) => {
    const original = data.defaults.find((item) => item.key === now.presets[index].key);
    return original ? { ...now, presets: now.presets.map((item, at) => (at === index ? presetToDraft(original) : item)) } : now;
  });

  const save = async (event) => {
    event.preventDefault();
    if (!checked.ok || !checked.changed) return;
    setSaving(true);
    setServerError("");
    try {
      const body = { reason };
      if (checked.changedPresets) body.presets = checked.presets.map((item) => item.preset);
      if (checked.changedRules) body.rules = checked.rules.rules;
      const { data: next } = await api.put(PATH, body);
      setData(next);
      setDrafts(draftsOf(next));
      setReason("");
      toast.success("Positions-Vorgaben gespeichert.");
    } catch (failure) {
      const text = formatRequestError(failure, "Das hat nicht geklappt.");
      setServerError(text);
      toast.error(text);
    } finally {
      setSaving(false);
    }
  };

  const groups = ["motif", "text"].map((kind) => ({ kind, items: drafts.presets.map((draft, index) => ({ draft, index })).filter((entry) => entry.draft.kind === kind) }));
  return (
    <AdminLayout>
      <div>
        <h1 className="tls-type-title inline-flex items-center gap-3"><ShoppingBag className="w-7 h-7 text-brand" aria-hidden="true" /> <ShortCaps>Shop</ShortCaps></h1>
        <ShopTabs />
        <p className="mt-4 tls-type-body text-white/60 max-w-2xl">
          Positions-Vorgaben sind Empfehlungen für Schritt 3 der Produkte: wo ein Motiv oder Name auf einer Art Fläche sitzt, relativ zur Fläche.
          Die Feinjustierung je Produkt bleibt ein Versatz in cm - gespeicherte Produkte ändern ihre Druckdateien erst, wenn sie neu erzeugt werden.
          Printful rechnet in Zoll; 1 Zoll = 2,54 cm.
        </p>
        <p className="mt-1 tls-type-small text-white/45" data-testid="shop-presets-state">
          {data.is_default ? "Es gelten die Werksvorgaben." : `Zuletzt geändert ${formatWhen(data.updated_at)}.`}
        </p>
      </div>

      <form onSubmit={save} className="mt-6 space-y-4 max-w-5xl" data-testid="shop-presets-form">
        {groups.map((group) => (
          <Section key={group.kind} title={KIND_TITLES[group.kind]} icon={LayoutTemplate} testId={`shop-presets-${group.kind}`}
            aside={<button type="button" disabled={saving || drafts.presets.length >= MAX_PRESETS} onClick={() => add(group.kind)} className={SMALL_BTN} data-testid={`shop-presets-add-${group.kind}`}>
              <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Neue Vorgabe
            </button>}>
            <ul className="space-y-3">
              {group.items.map(({ draft, index }) => (
                <PresetCard key={`${index}-${draft.isNew ? "neu" : draft.key}`} draft={draft} labels={labels} sets={data.sets} defaults={data.defaults} disabled={saving}
                  onChange={(next) => setPreset(index, next)} onRemove={() => remove(index)} onReset={() => reset(index)} testId={`shop-preset-${draft.isNew ? `neu-${index}` : draft.key}`} />
              ))}
            </ul>
            {!group.items.length && <p className="tls-type-small text-white/55">Keine Vorgabe dieser Art.</p>}
          </Section>
        ))}

        <Section title="Regeln" icon={Ruler} testId="shop-presets-rules-section">
          <RulesFields draft={drafts.rules} labels={labels} errors={checked.rules.errors} disabled={saving} onChange={(rules) => setDrafts((now) => ({ ...now, rules }))} />
        </Section>

        {data.sets.length > 0 && (
          <Section title="Vorlagen mit mehreren Ebenen" icon={LayoutTemplate} testId="shop-presets-sets">
            <ul className="space-y-1 tls-type-small text-white/70">
              {data.sets.map((set) => (
                <li key={set.key} data-testid={`shop-presets-set-${set.key}`}>
                  <span className="font-bold">{set.label}</span>: {(set.layers || []).map((layer) => `${labels.set_kinds?.[layer.kind] || layer.kind} „${drafts.presets.find((item) => item.key === layer.preset)?.label || layer.preset}“`).join(", ")}
                </li>
              ))}
            </ul>
            <p className="tls-type-small text-white/45">Die Vorlagen nutzen die Vorgaben oben; ihre Ebenen und Größen ändern sich mit ihnen.</p>
          </Section>
        )}

        <div className="sticky bottom-0 z-10 border border-white/10 bg-[#121212]/95 backdrop-blur rounded-sm p-3 space-y-2" data-testid="shop-presets-save-bar">
          {checked.problems.map((text) => <p key={text} className="tls-type-small text-warn" role="alert">{text}</p>)}
          {checked.lost.length > 0 && (
            <p className="tls-type-small text-warn inline-flex items-start gap-1" role="status" data-testid="shop-presets-lost-sets">
              <AlertTriangle className="w-3.5 h-3.5 mt-0.5 shrink-0" aria-hidden="true" />
              Ohne die entfernten Vorgaben fällt beim Speichern die Vorlage {checked.lost.map((set) => `„${set.label}“`).join(", ")} weg.
            </p>
          )}
          {serverError && <p className="tls-type-small text-warn" role="alert" data-testid="shop-presets-server-error">{serverError}</p>}
          <div className="flex flex-wrap items-center gap-2">
            <label className="sr-only" htmlFor="shop-presets-reason">Grund (optional)</label>
            <input id="shop-presets-reason" value={reason} onChange={(event) => setReason(event.target.value)} maxLength={500} disabled={saving}
              placeholder="Grund (optional, kommt ins Protokoll)" className={`${INPUT} mt-0 flex-1 min-w-[12rem]`} data-testid="shop-presets-reason" />
            <button type="button" disabled={saving || !checked.changed} onClick={() => { setDrafts(draftsOf(data)); setServerError(""); }} className={QUIET_BTN} data-testid="shop-presets-discard">
              Verwerfen
            </button>
            <button type="submit" disabled={saving || !checked.ok || !checked.changed} className="tls-btn tls-btn--primary min-h-10 px-4 tls-type-label rounded-sm disabled:opacity-40" data-testid="shop-presets-submit">
              {saving ? "Speichert …" : "Vorgaben speichern"}
            </button>
          </div>
          {!checked.changed && <p className="tls-type-small text-white/45">Noch nichts geändert.</p>}
          {checked.changed && !checked.ok && <p className="tls-type-small text-warn" data-testid="shop-presets-blocked">Erst die markierten Felder korrigieren.</p>}
        </div>
      </form>
    </AdminLayout>
  );
}
