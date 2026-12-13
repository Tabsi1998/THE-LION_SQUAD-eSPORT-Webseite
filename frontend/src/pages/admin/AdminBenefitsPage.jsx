import { useCallback, useEffect, useState } from "react";
import { api, formatApiError } from "@/lib/api";
import { toastLoadFailed } from "@/lib/loadProblem";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid } from "@/components/tls/AdminForm";
import { CheckField, FieldLabel, TextAreaField, TextField } from "@/components/tls/FormFields";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { viennaDay } from "@/lib/vienna";
import { toast } from "sonner";
import { Plus, Trash2, Gift } from "lucide-react";
import { ShortCaps } from "@/components/tls/ShortCaps";

import { ROLE_COLORS } from "@/lib/categoryColors";
import { wordFor } from "@/lib/adminWords";
const TYPE_LABELS = {
  ordinary: "Ordentlich",
  supporting: "Unterstützend",
  honorary: "Ehrenmitglied",
  youth: "Jugend",
  guest: "Gast",
  former: "Ehemalig",
};

/** „Gültig von/bis“ wirkt bei den Mitgliedern (#2125) - die Liste sagt, warum ein Vorteil dort gerade fehlt. */
export function benefitTimeLabel(benefit, today = viennaDay(new Date())) {
  const start = String(benefit?.valid_from || "").slice(0, 10);
  const end = String(benefit?.valid_until || "").slice(0, 10);
  if (end && end < today) return "abgelaufen";
  if (start && start > today) return "noch nicht gültig";
  return "";
}

export default function AdminBenefitsPage() {
  const [list, setList] = useState([]);
  const [editing, setEditing] = useState(null); // null | {} | object
  const [meta, setMeta] = useState({ types: [] });
  const confirm = useConfirm();

  const load = useCallback(async () => {
    const { data } = await api.get("/membership/benefits/all");
    setList(data);
  }, []);
  useEffect(() => { load(); api.get("/membership/meta").then(({ data }) => setMeta(data)).catch(toastLoadFailed("Die Auswahllisten konnten nicht geladen werden.")); }, [load]);
  useApiInvalidation(load, ["membership"]);

  const remove = async (id) => {
    if (!await confirm({
      title: "Mitgliedervorteil löschen?",
      description: "Dieser Vorteil wird aus dem Mitgliederbereich entfernt.",
      confirmLabel: "Löschen",
    })) return;
    try { await api.delete(`/membership/benefits/${id}`); toast.success("Gelöscht."); load(); }
    catch (err) { toast.error(formatApiError(err.response?.data?.detail)); }
  };

  return (
    <AdminLayout>
      <div className="flex items-center justify-between mb-6 flex-wrap gap-3">
        <div>
          <span className="tls-type-label text-honor">VEREIN</span>
          <h1 className="tls-type-title mt-1"><ShortCaps>Mitglieder&shy;vorteile</ShortCaps></h1>
        </div>
        <button onClick={() => setEditing({})} data-testid="benefits-new" className="inline-flex items-center gap-2 px-4 py-2 bg-honor text-black tls-type-label rounded-sm hover:bg-[#e8c200] transition">
          <Plus className="w-3.5 h-3.5" /> Neuer Vorteil
        </button>
      </div>

      {list.length === 0 ? (
        <div className="border border-dashed border-white/15 rounded-sm p-12 text-center text-white/50">
          <Gift className="w-10 h-10 mx-auto opacity-40 mb-4" />
          <div className="tls-type-card">Noch keine Mitgliedervorteile</div>
          <div className="tls-type-small mt-2">Lege den ersten Vorteil an.</div>
        </div>
      ) : (
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-5">
          {list.map((b) => (
            <div key={b.id} className={`border rounded-sm bg-[#121212] p-5 ${b.is_active ? "border-white/10" : "border-white/5 opacity-60"}`}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  {b.category && <div className="tls-type-label text-honor/70">{b.category}</div>}
                  <h3 className="tls-type-card">{b.title}</h3>
                </div>
                {!b.is_active && <span className="tls-type-label text-quiet">inaktiv</span>}
                {b.is_active && benefitTimeLabel(b) && <span className="tls-type-label text-warn" data-testid={`benefit-time-${b.id}`}>{benefitTimeLabel(b)}</span>}
              </div>
              {b.description && <p className="mt-2 tls-type-body text-white/65 line-clamp-3">{b.description}</p>}
              <div className="mt-4 flex gap-2">
                <button onClick={() => setEditing(b)} data-testid={`benefit-edit-${b.id}`} className="tls-type-label px-3 py-1 border border-honor/40 text-honor rounded-sm hover:bg-honor/10">Bearbeiten</button>
                <button onClick={() => remove(b.id)} data-testid={`benefit-delete-${b.id}`} className="tls-type-label px-3 py-1 border border-live/40 text-live rounded-sm hover:bg-live/10 inline-flex items-center gap-1">
                  <Trash2 className="w-3 h-3" /> Löschen
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {editing && (
        <BenefitModal benefit={editing} meta={meta} onClose={() => setEditing(null)} onSaved={load} />
      )}
    </AdminLayout>
  );
}

function BenefitModal({ benefit, meta, onClose, onSaved }) {
  const isNew = !benefit?.id;
  const [form, setForm] = useState({
    title: benefit.title || "",
    description: benefit.description || "",
    category: benefit.category || "",
    image_url: benefit.image_url || "",
    link_url: benefit.link_url || "",
    valid_from: benefit.valid_from || "",
    valid_until: benefit.valid_until || "",
    visible_for_membership_types: benefit.visible_for_membership_types || [],
    is_active: benefit.is_active ?? true,
    order_index: benefit.order_index ?? 0,
  });
  const [saving, setSaving] = useState(false);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const submit = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      if (isNew) await api.post("/membership/benefits", form);
      else await api.patch(`/membership/benefits/${benefit.id}`, form);
      toast.success("Gespeichert.");
      onSaved();
      onClose();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
    setSaving(false);
  };

  const toggleType = (t) => {
    set("visible_for_membership_types", form.visible_for_membership_types.includes(t)
      ? form.visible_for_membership_types.filter((x) => x !== t)
      : [...form.visible_for_membership_types, t]);
  };

  // Seitenblatt statt Fenster (#435).
  return (
    <AdminSheet title={isNew ? "Neuer Vorteil" : "Vorteil bearbeiten"} eyebrow="Mitglieder" accent={ROLE_COLORS.honor} onClose={onClose} onSubmit={submit} saving={saving} submitTestId="benefit-save" testId="benefit-sheet">
      <TextField label="Titel" value={form.title} onChange={(v) => set("title", v)} required testId="benefit-title" />
      <TextAreaField label="Beschreibung" value={form.description} onChange={(v) => set("description", v)} rows={3} testId="benefit-desc" />
      <FormGrid>
        <TextField label="Kategorie" value={form.category} onChange={(v) => set("category", v)} placeholder="Rabatt, Partner, Event…" testId="benefit-cat" />
        <TextField label="Sortierung" type="number" value={form.order_index} onChange={(v) => set("order_index", parseInt(v) || 0)} testId="benefit-order" />
      </FormGrid>
      <ImageUpload value={form.image_url} onChange={(v) => set("image_url", v)} label="Bild" testId="benefit-image" variant="wide" allowLibrary />
      <TextField label="Link URL" value={form.link_url} onChange={(v) => set("link_url", v)} placeholder="https://…" testId="benefit-link" />
      <FormGrid>
        <GermanDateField id="benefit-valid-from" label="Gültig von" value={form.valid_from?.slice(0, 10) || ""} onChange={(v) => set("valid_from", v)} testId="benefit-valid-from" allowFuture />
        <GermanDateField id="benefit-valid-until" label="Gültig bis" value={form.valid_until?.slice(0, 10) || ""} onChange={(v) => set("valid_until", v)} testId="benefit-valid-until" allowFuture />
      </FormGrid>
      <FieldLabel label="Sichtbar für Mitgliedsarten (leer = alle)">
        <div className="flex flex-wrap gap-2">
          {meta.types.map((t) => (
            <button key={t} type="button" onClick={() => toggleType(t)} className={`tls-type-small px-3 py-1.5 rounded-sm border ${form.visible_for_membership_types.includes(t) ? "border-honor bg-honor/15 text-honor" : "border-white/15 text-white/50"}`}>
              {wordFor(TYPE_LABELS, t)}
            </button>
          ))}
        </div>
      </FieldLabel>
      <CheckField label="Aktiv (für Mitglieder sichtbar)" checked={form.is_active} onChange={(v) => set("is_active", v)} accent={ROLE_COLORS.honor} testId="benefit-active" />
    </AdminSheet>
  );
}
