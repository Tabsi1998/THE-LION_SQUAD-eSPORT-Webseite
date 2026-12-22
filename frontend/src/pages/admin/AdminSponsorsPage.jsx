import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, formatApiError, resolveMediaUrl } from "@/lib/api";
import { toastLoadFailed } from "@/lib/loadProblem";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { CheckField, SelectField, TextAreaField, TextField } from "@/components/tls/FormFields";
import { GermanDateField } from "@/components/tls/GermanDateField";
import { DOLIBARR_DELETE_HINT, DolibarrSourceBlock, dolibarrKeepsEntry, dolibarrLocked, useDolibarrSource } from "@/components/tls/DolibarrSourceBlock";
import { bannerReplacesLogo, imageSourceText, shownLogo } from "@/lib/sponsorImages";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { SponsoringOfferPanel } from "@/pages/admin/sponsors/SponsoringOfferPanel";
import { SponsorReportSheet } from "@/pages/admin/sponsors/SponsorReportSheet";
import { reachSummary } from "@/lib/sponsorReport";
import { sponsorQrLink } from "@/lib/sponsorLink";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { toast } from "sonner";
import { Archive, ArchiveRestore, FileText, Plus, Trash2, Pencil } from "lucide-react";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { formatWhen } from "@/lib/datetime";
import { useOptionalAuth } from "@/context/AuthContext";
import { canUseArea } from "@/lib/permissions";

import { ROLE_COLORS } from "@/lib/categoryColors";
import { wordFor } from "@/lib/adminWords";
const TIERS = ["main", "platinum", "gold", "silver", "bronze"];
const TIER_LABELS = { main: "Hauptsponsor", platinum: "Platin", gold: "Gold", silver: "Silber", bronze: "Bronze" };
const TIER_COLORS = { main: "text-brand", platinum: "text-[#E5E4E2]", gold: "text-honor", silver: "text-white/80", bronze: "text-[#CD7F32]" };
const STATUS_LABELS = { active: "Aktiv", planned: "Geplant", expired: "Abgelaufen", inactive: "Archiviert" };
const STATUS_CLASSES = {
  active: "bg-ok/10 text-ok",
  planned: "bg-brand/10 text-brand",
  expired: "bg-white/10 text-white/60",
  inactive: "bg-white/5 text-quiet",
};
const TIER_DEFAULTS = {
  main: { show_on_home: true, show_on_footer: true, show_on_events: false, show_on_tv: true, show_on_pdf: true, show_in_emails: true },
  platinum: { show_on_home: false, show_on_footer: true, show_on_events: false, show_on_tv: true, show_on_pdf: false, show_in_emails: false },
  gold: { show_on_home: false, show_on_footer: true, show_on_events: false, show_on_tv: false, show_on_pdf: false, show_in_emails: false },
  silver: { show_on_home: false, show_on_footer: true, show_on_events: false, show_on_tv: false, show_on_pdf: false, show_in_emails: false },
  bronze: { show_on_home: false, show_on_footer: false, show_on_events: false, show_on_tv: false, show_on_pdf: false, show_in_emails: false },
};

const PLACEMENT_LABELS = [
  ["show_on_home", "Startseite"],
  ["show_on_footer", "Fußzeile"],
  ["show_on_events", "Events"],
  ["show_on_tv", "TV"],
  ["show_on_pdf", "PDF"],
  ["show_in_emails", "E-Mail"],
  ["show_on_stream", "Stream"],
];

// Dieselbe Rechnung wie auf dem Server (#2130): der Schalter „Öffentlich zeigen“, dazu die Laufzeit.
function formSponsorStatus(sponsor) {
  if (sponsor?.is_active === false) return "inactive";
  const today = new Date().toISOString().slice(0, 10);
  if (sponsor?.contract_start && sponsor.contract_start > today) return "planned";
  if (sponsor?.contract_end && sponsor.contract_end < today) return "expired";
  return "active";
}

function effectiveSponsorStatus(sponsor) {
  return sponsor?.effective_status || formSponsorStatus(sponsor);
}

function formatDate(value) {
  return value ? formatWhen(String(value).slice(0, 10), { time: false }) : "";
}

export default function AdminSponsorsPage() {
  const [list, setList] = useState([]);
  // QR-Link je Sponsor (#1955) - einmal je Liste gerechnet; archivierte bekommen keinen.
  const qrLinks = useMemo(() => Object.fromEntries(list.map((s) => [s.id, sponsorQrLink(s)])), [list]);
  const [events, setEvents] = useState([]);
  const [editing, setEditing] = useState(null);
  const [creating, setCreating] = useState(false);
  // Bericht & Verlängerung (#2723): je Sponsor ein eigenes Blatt.
  const [reporting, setReporting] = useState(null);
  const confirm = useConfirm();
  // Finanzen sieht die Sponsoren nur lesend und macht den Bericht (#2723, Entscheidung vom 01.12.2026); pflegen bleibt bei Inhalte.
  const auth = useOptionalAuth();
  const canEdit = !auth?.user || canUseArea(auth.user, "content");
  // Sponsoren aus Dolibarr (#405): Schalter, Stand und welche Felder Dolibarr führt.
  const [dolibarrSource, setDolibarrSource] = useDolibarrSource();

  const load = useCallback(async () => {
    const { data } = await api.get("/sponsors/admin");
    setList(data);
    if (canEdit) api.get("/events?include_drafts=true").then(({ data }) => setEvents(data || [])).catch(toastLoadFailed("Die Events für die Auswahl konnten nicht geladen werden."));
  }, [canEdit]);
  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["sponsors", "uploads"]);

  // Archivieren (#2130): von der Website weg, alles bleibt; Löschen nur, wenn der Sponsor nirgends verwendet wird.
  const del = async (id) => {
    if (!await confirm({ title: "Sponsor löschen?", description: "Das lässt sich nicht rückgängig machen und geht nur, wenn der Sponsor nirgends verwendet wird. Sonst archivieren.", confirmLabel: "Löschen" })) return;
    try {
      await api.delete(`/sponsors/${id}`);
      toast.success("Sponsor gelöscht.");
      load();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };

  const setArchived = async (sponsor, archived) => {
    if (archived && !await confirm({ title: "Sponsor archivieren?", description: "Er verschwindet überall von der Website und bleibt hier zum Zurückholen stehen.", confirmLabel: "Archivieren", tone: "info" })) return;
    try {
      await api.patch(`/sponsors/${sponsor.id}`, { is_active: !archived });
      toast.success(archived ? "Sponsor archiviert." : "Sponsor zurückgeholt.");
      load();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
  };

  return (
    <AdminLayout>
      <div className="flex items-start justify-between gap-4 mb-6 flex-wrap">
        <div>
          <span className="tls-type-label text-brand">Verein</span>
          <h1 className="tls-type-title mt-1"><ShortCaps>Sponsoren</ShortCaps></h1>
          <p className="mt-2 text-white/60 tls-type-body max-w-xl">
            Die Stufe bestimmt Größe und Reihenfolge. Die Laufzeit und „Öffentlich zeigen“ entscheiden, ob ein Sponsor zu sehen ist, die Haken, wo.
          </p>
          <p className="mt-2 text-white/60 tls-type-body max-w-xl" data-testid="sponsor-vs-partner">
            Sponsoren unterstützen den Verein mit Geld oder Sachleistungen. Befreundete Vereine und Veranstalter stehen unter <Link to="/admin/partners" className="text-brand underline-offset-2 hover:underline">Partner</Link>.
          </p>
        </div>
        {canEdit && (
          <div className="flex gap-2">
            <button onClick={() => setCreating(true)} data-testid="sponsor-new-btn" className="px-5 py-2.5 bg-brand text-black font-bold uppercase tracking-wider rounded-sm inline-flex items-center gap-2"><Plus className="w-4 h-4" /> Neuer Sponsor</button>
          </div>
        )}
      </div>

      {canEdit ? (
        <>
          <DolibarrSourceBlock source={dolibarrSource} onChange={setDolibarrSource} onSynced={load} kind="sponsors" />
          {/* Sponsor werden (#1254): was Interessierte auf der Sponsoren-Seite über die Stufen lesen. */}
          <SponsoringOfferPanel />
        </>
      ) : (
        <p className="mb-6 tls-type-small text-white/60 border border-white/10 rounded-sm px-3 py-2" data-testid="sponsor-read-only">
          Du siehst die Sponsoren mit dem Bereich Finanzen: Bericht und Verlängerungsangebot kannst du hier machen, die Sponsoren selbst pflegt die Redaktion.
        </p>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {list.map((s) => (
          <div key={s.id} className={`flex flex-col border border-white/10 rounded-sm bg-[#121212] p-5 ${s.is_active === false ? "opacity-70" : ""}`} data-testid={`sponsor-card-${s.id}`}>
            <div className="flex items-start justify-between gap-2">
              <div className="flex items-center gap-3 min-w-0">
                {shownLogo(s) ? (
                  <img src={resolveMediaUrl(shownLogo(s))} alt={s.name} className="w-14 h-14 object-contain rounded-sm bg-black/20 p-1" />
                ) : (
                  <div className="w-14 h-14 rounded-sm bg-brand/10 border border-brand/30 flex items-center justify-center tls-type-num text-brand">
                    {s.name.slice(0, 2).toUpperCase()}
                  </div>
                )}
                <div className="min-w-0">
                  <div className={`tls-type-label ${TIER_COLORS[s.tier] || "text-white/60"}`}>{s.tier ? wordFor(TIER_LABELS, s.tier) : "—"}</div>
                  <div className="tls-type-card tls-wrap">{s.name}</div>
                  <div className="flex gap-1 mt-1 flex-wrap">
                    <span className={`tls-type-label px-1.5 py-0.5 rounded-sm ${STATUS_CLASSES[effectiveSponsorStatus(s)] || STATUS_CLASSES.inactive}`}>
                      {STATUS_LABELS[effectiveSponsorStatus(s)] || effectiveSponsorStatus(s)}
                    </span>
                    {s.show_on_home && <span className="tls-type-label px-1.5 py-0.5 bg-brand/15 text-brand rounded-sm">Startseite</span>}
                    {s.show_on_footer && <span className="tls-type-label px-1.5 py-0.5 bg-white/10 text-white/70 rounded-sm">Fußzeile</span>}
                    {s.show_on_events && <span className="tls-type-label px-1.5 py-0.5 border border-event/40 text-event rounded-sm">Events</span>}
                    {s.show_on_tv && <span className="tls-type-label px-1.5 py-0.5 bg-[#9F7AEA]/15 text-[#BFA6FF] rounded-sm">TV</span>}
                    {s.show_on_pdf && <span className="tls-type-label px-1.5 py-0.5 bg-brand/15 text-[#84DEFC] rounded-sm">PDF</span>}
                    {s.show_in_emails && <span className="tls-type-label px-1.5 py-0.5 bg-[#18C29C]/15 text-[#18C29C] rounded-sm">E-Mail</span>}
                    {s.show_on_stream && <span className="tls-type-label px-1.5 py-0.5 border border-[#9F7AEA]/40 text-[#BFA6FF] rounded-sm" data-testid={`sponsor-stream-${s.id}`}>Stream</span>}
                    {s.source === "dolibarr" && <span className="tls-type-label px-1.5 py-0.5 bg-brand/15 text-brand rounded-sm" data-testid={`sponsor-dolibarr-${s.id}`}>Dolibarr</span>}
                    {imageSourceText(s.dolibarr_image_summary) && <span className="tls-type-label px-1.5 py-0.5 bg-brand/10 text-[#84DEFC] rounded-sm" title={imageSourceText(s.dolibarr_image_summary)} data-testid={`sponsor-images-${s.id}`}>Bilder: Dolibarr</span>}
                    {bannerReplacesLogo(s) && <span className="tls-type-label px-1.5 py-0.5 border border-white/20 text-white/70 rounded-sm" title="Banner und Logo sind beide gesetzt - die Karte zeigt nur das Banner." data-testid={`sponsor-banner-only-${s.id}`}>Banner statt Logo</span>}
                  </div>
                </div>
              </div>
              {canEdit && (
                <div className="flex gap-1 shrink-0">
                  <button onClick={() => setEditing(s)} className="p-1.5 text-quiet hover:text-brand"><Pencil className="w-4 h-4" /></button>
                  {s.is_active === false ? (
                    <button onClick={() => setArchived(s, false)} title="Zurückholen" aria-label="Sponsor zurückholen" data-testid={`sponsor-restore-${s.id}`} className="p-1.5 text-quiet hover:text-brand"><ArchiveRestore className="w-4 h-4" /></button>
                  ) : (
                    <button onClick={() => setArchived(s, true)} title="Archivieren" aria-label="Sponsor archivieren" data-testid={`sponsor-archive-${s.id}`} className="p-1.5 text-quiet hover:text-brand"><Archive className="w-4 h-4" /></button>
                  )}
                  <button onClick={() => del(s.id)} disabled={dolibarrKeepsEntry(dolibarrSource, s)} title={dolibarrKeepsEntry(dolibarrSource, s) ? DOLIBARR_DELETE_HINT : "Sponsor löschen"} aria-label="Sponsor löschen" data-testid={`sponsor-delete-${s.id}`} className="p-1.5 text-quiet hover:text-live disabled:opacity-30 disabled:hover:text-quiet disabled:cursor-not-allowed"><Trash2 className="w-4 h-4" /></button>
                </div>
              )}
            </div>
            {(s.contract_start || s.contract_end || s.contact_name) && (
              <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 gap-2 tls-type-small text-white/45">
                {(s.contract_start || s.contract_end) && (
                  <div>Vertrag: {formatDate(s.contract_start) || "offen"} bis {formatDate(s.contract_end) || "offen"}</div>
                )}
                {s.contact_name && <div>Ansprechpartner: {s.contact_name}</div>}
              </div>
            )}
            {s.description && <p className="mt-3 tls-type-body text-white/60 line-clamp-2">{s.description}</p>}
            {s.reach_30d && (
              <p className="mt-3 tls-type-small text-white/55" data-testid={`sponsor-reach-${s.id}`}>
                Letzte 30 Tage: {reachSummary(s.reach_30d)}
              </p>
            )}
            {s.link && <a href={s.link} target="_blank" rel="noreferrer" className="mt-3 block tls-type-small text-brand hover:underline truncate" title={s.link}>{s.link}</a>}
            {qrLinks[s.id] && (
              <p className="mt-2 tls-type-small text-white/45 break-all" data-testid={`sponsor-qr-link-${s.id}`}>
                Link für QR-Codes (Flyer, Banner, TV – zählt als Scan): <span className="select-all text-white/70">{qrLinks[s.id]}</span>
              </p>
            )}
            <div className="mt-auto pt-4">
              <button type="button" onClick={() => setReporting(s)} data-testid={`sponsor-report-${s.id}`} className="inline-flex items-center gap-2 px-3 py-2 border border-white/15 text-white/80 hover:text-white hover:border-brand/60 tls-type-label rounded-sm transition">
                <FileText className="w-3.5 h-3.5" aria-hidden="true" /> Bericht & Verlängerung
              </button>
            </div>
          </div>
        ))}
        {list.length === 0 && <div className="col-span-full text-center py-16 text-quiet font-display tracking-widest">NOCH KEINE SPONSOREN</div>}
      </div>

      {(editing || creating) && (
        <SponsorForm
          sponsor={editing || null}
          events={events}
          locked={dolibarrLocked(dolibarrSource, editing, dolibarrSource?.locked?.sponsors || [])}
          onClose={() => { setEditing(null); setCreating(false); }}
          onSaved={() => { setEditing(null); setCreating(false); load(); }}
        />
      )}
      {reporting && <SponsorReportSheet sponsor={reporting} onClose={() => setReporting(null)} />}
    </AdminLayout>
  );
}

function SponsorForm({ sponsor, events = [], locked = new Set(), onClose, onSaved }) {
  const initialTier = sponsor?.tier && ["main","platinum","gold","silver","bronze"].includes(sponsor.tier) ? sponsor.tier : "bronze";
  const initialDefaults = TIER_DEFAULTS[initialTier] || TIER_DEFAULTS.bronze;
  const [form, setForm] = useState({
    name: sponsor?.name || "", logo_url: sponsor?.logo_url || "",
    link: sponsor?.link || "", description: sponsor?.description || "",
    tier: initialTier,
    is_active: sponsor?.is_active !== false,
    contract_start: sponsor?.contract_start || "",
    contract_end: sponsor?.contract_end || "",
    contact_name: sponsor?.contact_name || "",
    contact_email: sponsor?.contact_email || "",
    contact_phone: sponsor?.contact_phone || "",
    internal_notes: sponsor?.internal_notes || "",
    show_on_home: sponsor ? sponsor?.show_on_home === true : initialDefaults.show_on_home,
    show_on_footer: sponsor ? sponsor?.show_on_footer === true : initialDefaults.show_on_footer,
    show_on_events: sponsor ? sponsor?.show_on_events === true : initialDefaults.show_on_events,
    show_on_tv: sponsor ? sponsor?.show_on_tv === true : initialDefaults.show_on_tv,
    show_on_pdf: sponsor ? sponsor?.show_on_pdf === true : initialDefaults.show_on_pdf,
    show_in_emails: sponsor ? sponsor?.show_in_emails === true : initialDefaults.show_in_emails,
    // Im Stream (#2783) gibt keine Stufe etwas vor: neue Sponsoren starten ohne, „Vorgabe der Stufe“ lässt den Haken stehen.
    show_on_stream: sponsor?.show_on_stream === true,
    event_ids: sponsor?.event_ids || [],
    order_index: sponsor?.order_index ?? 0,
  });
  const [saving, setSaving] = useState(false);
  // Event-Sponsoren (#1371): nur hier wird festgelegt, bei welchen Events der Sponsor erscheint - bei allen oder bei ausgewählten.
  const [eventScope, setEventScope] = useState((sponsor?.event_ids || []).length ? "selected" : "all");
  const [placementsTouched, setPlacementsTouched] = useState(false);
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const setPlacement = (k, v) => {
    setPlacementsTouched(true);
    set(k, v);
  };
  const applyTierDefaults = (tier = form.tier) => {
    const defaults = TIER_DEFAULTS[tier] || TIER_DEFAULTS.bronze;
    setForm((f) => ({ ...f, ...defaults }));
    setPlacementsTouched(false);
  };
  const setTier = (tier) => {
    const defaults = TIER_DEFAULTS[tier] || TIER_DEFAULTS.bronze;
    setForm((f) => ({ ...f, tier, ...(!placementsTouched ? defaults : {}) }));
  };

  const save = async (e) => {
    e.preventDefault();
    const selectedEvents = form.show_on_events && eventScope === "selected";
    if (selectedEvents && !(form.event_ids || []).length) {
      toast.error("Wähle mindestens ein Event – oder „bei allen Events“.");
      return;
    }
    setSaving(true);
    try {
      // „bei allen Events“ leert die Auswahl; ohne Haken „Events“ bleibt sie für später stehen.
      const payload = { ...form, event_ids: form.show_on_events && eventScope === "all" ? [] : form.event_ids };
      if (sponsor) await api.patch(`/sponsors/${sponsor.id}`, payload);
      else await api.post("/sponsors", payload);
      toast.success("Gespeichert.");
      onSaved();
    } catch (e) { toast.error(formatApiError(e.response?.data?.detail)); }
    setSaving(false);
  };

  // Aus Dolibarr geführte Felder (#405) sind gesperrt und sagen es; der Server ignoriert sie ohnehin.
  const lock = (field) => (locked.has(field) ? { disabled: true, hint: "aus Dolibarr" } : {});

  // Seitenblatt statt Fenster (#435): Sponsor, Vertrag und Kontakt, Sichtbarkeit, Texte als
  // Abschnitte; die Karten der Liste bleiben daneben sichtbar.
  return (
    <AdminSheet title={sponsor ? "Sponsor bearbeiten" : "Neuer Sponsor"} eyebrow="Verein" size="lg" onClose={onClose} onSubmit={save} saving={saving} submitTestId="sponsor-save" testId="sponsor-sheet">
      {locked.size > 0 && (
        <p className="tls-type-small text-brand border border-brand/30 bg-brand/5 rounded-sm px-3 py-2" data-testid="sponsor-locked-hint">
          Dieser Sponsor kommt aus Dolibarr: Name, Stufe, Laufzeit, E-Mail und Telefon werden dort gepflegt. Link, Platzierungen, Reihenfolge, Ansprechpartner und Texte bleiben hier. Logo und Banner kommen ab Vereinsmodul 1.9 aus Dolibarr; das Logo hier gilt nur, wo Dolibarr keines liefert.
        </p>
      )}
      <FormSection title="Sponsor">
        <FormGrid>
          <TextField label="Name" value={form.name} onChange={(v) => set("name", v)} required testId="sponsor-name" {...lock("name")} />
          <TextField label="Link (URL)" value={form.link} onChange={(v) => set("link", v)} testId="sponsor-link" placeholder="https://…" />
        </FormGrid>
        <ImageUpload value={form.logo_url} onChange={(v) => set("logo_url", v)} label="Logo" testId="sponsor-logo" variant="square" endpoint="/uploads/sponsor-logo" allowLibrary logo />
        {imageSourceText(sponsor?.dolibarr_image_summary) && (
          <p className="tls-type-small text-white/60 border border-white/10 rounded-sm px-3 py-2" data-testid="sponsor-images-hint">
            {imageSourceText(sponsor.dolibarr_image_summary)}. Die Website und die App zeigen die Fassung für dunklen Hintergrund, Mails und PDFs die helle;
            das Logo hier springt nur ein, wo Dolibarr keines liefert.
          </p>
        )}
        {bannerReplacesLogo(sponsor) && (
          <p className="tls-type-small text-white/70 border border-brand/30 bg-brand/5 rounded-sm px-3 py-2" data-testid="sponsor-banner-only-hint">
            Banner und Logo sind beide gesetzt. Die Sponsoren-Karte zeigt nur ein Bild: das Banner. Soll dort das Logo stehen, das Banner in
            Dolibarr entfernen.
          </p>
        )}
        <FormGrid>
          <SelectField label="Stufe" value={form.tier} onChange={setTier} options={TIERS.map((t) => [t, TIER_LABELS[t]])} testId="sponsor-tier" {...lock("tier")} />
          <TextField label="Reihenfolge" type="number" value={form.order_index ?? 0} onChange={(v) => set("order_index", parseInt(v, 10) || 0)} testId="sponsor-order" />
        </FormGrid>
      </FormSection>

      <FormSection title="Laufzeit und Kontakt" hint="Vor dem Start ist der Sponsor noch nicht zu sehen, nach dem Ende steht er bei den ehemaligen Unterstützern.">
        <FormGrid>
          <GermanDateField id="sponsor-contract-start" label="Start" value={(form.contract_start || "").slice(0, 10)} onChange={(v) => set("contract_start", v)} testId="sponsor-contract-start" allowFuture {...lock("contract_start")} />
          <GermanDateField id="sponsor-contract-end" label="Ende" value={(form.contract_end || "").slice(0, 10)} onChange={(v) => set("contract_end", v)} testId="sponsor-contract-end" allowFuture {...lock("contract_end")} />
        </FormGrid>
        <FormGrid cols={3}>
          <TextField label="Ansprechpartner" value={form.contact_name} onChange={(v) => set("contact_name", v)} testId="sponsor-contact-name" />
          <TextField label="Kontakt E-Mail" type="email" value={form.contact_email} onChange={(v) => set("contact_email", v)} testId="sponsor-contact-email" {...lock("contact_email")} />
          <TextField label="Telefon" value={form.contact_phone} onChange={(v) => set("contact_phone", v)} testId="sponsor-contact-phone" {...lock("contact_phone")} />
        </FormGrid>
      </FormSection>

      <FormSection title="Sichtbarkeit" hint="Die Haken gelten sofort. „Vorgabe der Stufe“ setzt sie auf einen Schlag.">
        <div className="flex justify-end">
          <button type="button" onClick={() => applyTierDefaults()} className="px-3 py-1.5 border border-brand/40 text-brand tls-type-label rounded-sm hover:bg-brand/10">
            Vorgabe der Stufe
          </button>
        </div>
        <FormGrid cols={3}>
          <CheckField label="Öffentlich zeigen" hint="Aus = archiviert: überall weg, hier noch da." checked={form.is_active !== false} onChange={(v) => set("is_active", v)} testId="sponsor-active" />
          <CheckField label="Auf der Startseite" checked={form.show_on_home === true} onChange={(v) => setPlacement("show_on_home", v)} testId="sponsor-show-home" />
          <CheckField label="In der Fußzeile" checked={form.show_on_footer === true} onChange={(v) => setPlacement("show_on_footer", v)} testId="sponsor-show-footer" />
          <CheckField label="Events" checked={form.show_on_events === true} onChange={(v) => setPlacement("show_on_events", v)} testId="sponsor-show-events" accent={ROLE_COLORS.brand} />
          <CheckField label="TV / Anzeige" checked={form.show_on_tv === true} onChange={(v) => setPlacement("show_on_tv", v)} testId="sponsor-show-tv" accent="#9F7AEA" />
          <CheckField label="PDFs" checked={form.show_on_pdf === true} onChange={(v) => setPlacement("show_on_pdf", v)} testId="sponsor-show-pdf" />
          <CheckField label="E-Mails" checked={form.show_in_emails === true} onChange={(v) => setPlacement("show_in_emails", v)} testId="sponsor-show-emails" accent="#18C29C" />
          <CheckField label="Im Stream zeigen" hint="Logo erscheint im Twitch-/YouTube-Stream des Vereins." checked={form.show_on_stream === true} onChange={(v) => set("show_on_stream", v)} testId="sponsor-show-stream" accent="#9F7AEA" />
        </FormGrid>
        {form.show_on_events && (
          <div className="border border-white/10 rounded-sm p-3 bg-[#0A0A0A] space-y-2" data-testid="sponsor-event-scope">
            <div className="tls-type-label text-white/60">Bei welchen Events</div>
            <div className="flex flex-wrap gap-x-5 gap-y-2 tls-type-small">
              {[["all", "Bei allen Events"], ["selected", "Bei ausgewählten Events"]].map(([value, label]) => (
                <label key={value} className="inline-flex items-center gap-2 cursor-pointer">
                  <input type="radio" name="sponsor-event-scope" value={value} checked={eventScope === value} onChange={() => setEventScope(value)} data-testid={`sponsor-event-scope-${value}`} className="accent-brand" />
                  {label}
                </label>
              ))}
            </div>
            <p className="tls-type-small text-quiet">Nur hier wird festgelegt, wo der Sponsor erscheint – das Event zeigt es nur an.</p>
          </div>
        )}
        {form.show_on_events && eventScope === "selected" && events.length > 0 && (
          <div className="border border-white/10 rounded-sm p-3 bg-[#0A0A0A]" data-testid="sponsor-event-list">
            <div className="tls-type-label text-white/60 mb-2">Ausgewählte Events</div>
            <div className="max-h-28 overflow-y-auto space-y-1">
              {events.map((ev) => (
                <CheckField
                  key={ev.id}
                  label={ev.name}
                  checked={(form.event_ids || []).includes(ev.id)}
                  onChange={(checked) => set("event_ids", checked ? [...(form.event_ids || []), ev.id] : (form.event_ids || []).filter((id) => id !== ev.id))}
                  accent={ROLE_COLORS.brand}
                />
              ))}
            </div>
          </div>
        )}
        <SponsorPlacementPreview sponsor={form} />
      </FormSection>

      <FormSection title="Texte">
        <TextAreaField label="Beschreibung" value={form.description} onChange={(v) => set("description", v)} rows={2} testId="sponsor-description" />
        <TextAreaField label="Interne Notizen" value={form.internal_notes} onChange={(v) => set("internal_notes", v)} rows={2} testId="sponsor-internal-notes" />
      </FormSection>
    </AdminSheet>
  );
}

function SponsorPlacementPreview({ sponsor }) {
  const status = formSponsorStatus(sponsor);
  const enabled = PLACEMENT_LABELS.filter(([key]) => sponsor[key] === true);
  const visible = status === "active";
  return (
    <div className="border border-white/10 rounded-sm bg-[#080808] p-3" data-testid="sponsor-placement-preview">
      <div className="flex items-center justify-between gap-3">
        <div>
          <div className="tls-type-label text-white/60">Vorschau Ausspielung</div>
          <p className="mt-1 tls-type-small text-quiet">
            Öffentlich sichtbar, wenn „Öffentlich zeigen“ an ist und die Laufzeit passt.
          </p>
        </div>
        <span className={`tls-type-label px-2 py-1 rounded-sm ${visible ? STATUS_CLASSES.active : STATUS_CLASSES[status] || STATUS_CLASSES.inactive}`}>
          {visible ? "Wird ausgespielt" : "Nicht öffentlich"}
        </span>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {enabled.length ? enabled.map(([key, label]) => (
          <span key={key} className="tls-type-label px-2 py-1 border border-white/10 text-white/70 rounded-sm">{label}</span>
        )) : (
          <span className="tls-type-small text-quiet">Keine Platzierung aktiv.</span>
        )}
      </div>
    </div>
  );
}

