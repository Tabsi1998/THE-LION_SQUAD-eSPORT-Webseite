import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { toast } from "sonner";
import { Download, Eye, Pencil, Plus, RefreshCw, Trash2 } from "lucide-react";
import { api, formatApiError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { AdminTabBar } from "@/components/tls/AdminTabBar";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { CheckField, SelectField, TextAreaField, TextField } from "@/components/tls/FormFields";
import { GermanDateField, formatGermanDate } from "@/components/tls/GermanDateField";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { formatWhen } from "@/lib/datetime";
import { downloadBlob } from "@/lib/qrExport";
import {
  ITEM_TEXT_MAX, NUMBERS_MAX, TEXT_MAX, TIER_BARS, TIER_LABELS, TIER_ORDER, amountError, amountProblems, clickSourcesText, dirtyTabs, draftToForm,
  durationText, euroText, formToDraft,
  filterEventChoices, inPeriod, includesText, reportFilename, toggleKey, upgradeTier,
} from "@/lib/sponsorReport";

// Sponsoring-Bericht und Verlängerungsangebot je Sponsor (#2723): ein Blatt mit vier Reitern in der Reihenfolge des PDFs -
// Eckdaten, Leistungen, Zahlen, Angebot. Was hier angehakt ist, steht im PDF; der Server rechnet das PDF selbst
// (`/api/sponsoring/reports/{id}`). Kein Mailversand: der Vorstand lädt das PDF herunter und schickt es selbst.

const TABS = [
  { key: "eckdaten", label: "Eckdaten" },
  { key: "leistungen", label: "Leistungen" },
  { key: "zahlen", label: "Zahlen" },
  { key: "angebot", label: "Angebot" },
];
const EMPTY_ITEM = { id: null, day: "", event_id: "", text: "" };
const day = (value) => (value ? formatWhen(String(value).slice(0, 10), { time: false, relative: false }) : "");

// Eine Laufzeit immer mit Jahr und in derselben Form wie die Datumsfelder darunter („1. Jänner 2026“, Review #2723).
function termText(start, end) {
  if (start && end) return `${formatGermanDate(start)} – ${formatGermanDate(end)}`;
  if (start) return `ab ${formatGermanDate(start)}`;
  if (end) return `bis ${formatGermanDate(end)}`;
  return "nicht eingetragen";
}

function Facts({ rows }) {
  return (
    <dl className="grid grid-cols-[minmax(0,8.5rem)_minmax(0,1fr)] gap-x-4 gap-y-2 tls-type-small">
      {rows.filter(([, value]) => value).map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-white/50">{label}</dt>
          <dd className="text-white tls-wrap">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

function Empty({ children }) {
  return <p className="tls-type-small text-white/50">{children}</p>;
}

// Ein Betrag, der keiner ist, meldet sich am Feld (Review #2723) - sonst der übliche Hinweis.
function amountHint(value, fallback, testId) {
  const problem = amountError(value);
  return problem ? <span role="alert" className="text-warn" data-testid={testId}>{problem}</span> : fallback;
}

// Welcher Reiter das erste falsche Betragsfeld hat - dorthin springt das Blatt beim Speichern.
const AMOUNT_TABS = { current_amount: "eckdaten", offer_amount: "angebot", upgrade_amount: "angebot" };

/** Die Leistungen einer Stufe, so wie das PDF sie zeigt: farbiger Balken, „beinhaltet …“, Bereiche mit Leistungen. */
export function PackagePreview({ tier, row, amount, testId }) {
  const [from, to] = TIER_BARS[tier] || TIER_BARS.main;
  const groups = row?.benefits?.groups || [];
  const includes = includesText(row?.benefits?.includes);
  return (
    <div data-testid={testId}>
      <div className="px-3 py-2 text-center tls-type-label rounded-t-sm text-[#14181D]" style={{ background: `linear-gradient(90deg, ${from}, ${to})` }}>
        {TIER_LABELS[tier]}
      </div>
      <div className="border-2 border-t-0 rounded-b-sm px-4 py-3 space-y-2" style={{ borderColor: to }}>
        {includes || groups.length ? (
          <>
            {includes && <p className="tls-type-small italic text-white/60">({includes})</p>}
            {groups.map((group) => (
              <div key={group.group || "ohne"} className="tls-type-small">
                {group.group && <div className="font-bold text-white">{group.group}</div>}
                <ul className={`space-y-0.5 text-white/75 ${group.group ? "pl-3" : ""}`}>
                  {group.items.map((item) => <li key={item} className="tls-wrap">– {item}</li>)}
                </ul>
              </div>
            ))}
          </>
        ) : (
          <p className="tls-type-small text-white/60">Für {TIER_LABELS[tier]} sind unter „Sponsor werden“ (unten auf dieser Seite) noch keine Leistungen gepflegt.</p>
        )}
        <div className="flex justify-end">
          <span className="tls-type-num text-white" data-testid={testId ? `${testId}-price` : undefined}>{amount ? euroText(amount) : "Preis nach Vereinbarung"}</span>
        </div>
      </div>
    </div>
  );
}

export function SponsorReportSheet({ sponsor, onClose }) {
  const confirm = useConfirm();
  const [data, setData] = useState(null);
  const [form, setForm] = useState(null);
  const [tab, setTab] = useState("eckdaten");
  const [busy, setBusy] = useState("");
  const [failed, setFailed] = useState(false);
  const [item, setItem] = useState(EMPTY_ITEM);
  const previewKey = useRef("");

  const apply = useCallback((payload, { keepForm = false } = {}) => {
    setData(payload);
    if (!keepForm) setForm(draftToForm(payload.draft));
    previewKey.current = `${payload.proof?.start}|${payload.proof?.end}`;
  }, []);

  const load = useCallback(async (refreshPrices = false) => {
    try {
      const { data: payload } = await api.get(`/sponsoring/reports/${sponsor.id}`, refreshPrices ? { params: { refresh_prices: true } } : undefined);
      apply(payload, { keepForm: refreshPrices });
      setFailed(false);
    } catch (err) {
      setFailed(true);
      toast.error(formatApiError(err.response?.data?.detail) || "Der Bericht konnte nicht geladen werden.");
    }
  }, [apply, sponsor.id]);
  useEffect(() => { load(); }, [load]);

  // Anderer Zeitraum: Leistungsnachweis neu rechnen (ohne zu speichern), sobald beide Tage stimmen.
  useEffect(() => {
    if (!form || !data) return undefined;
    const { period_start: start, period_end: end } = form;
    if (!start || !end || start > end || `${start}|${end}` === previewKey.current) return undefined;
    const timer = setTimeout(async () => {
      // Vorher merken: scheitert die Anfrage, fragt nicht jede weitere Eingabe denselben Zeitraum noch einmal an.
      previewKey.current = `${start}|${end}`;
      try {
        const { data: payload } = await api.post(`/sponsoring/reports/${sponsor.id}/preview`, formToDraft(form));
        setData((current) => ({ ...current, proof: payload.proof, items: payload.items, document: payload.document }));
      } catch (err) {
        toast.error(formatApiError(err.response?.data?.detail) || "Der Zeitraum ließ sich nicht neu zählen.");
      }
    }, 250);
    return () => clearTimeout(timer);
  }, [data, form, sponsor.id]);

  const dirty = useMemo(() => dirtyTabs(form, data?.draft), [form, data]);
  const anyDirty = Object.values(dirty).some(Boolean);
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const excluded = new Set(form?.excluded || []);
  const keep = (key, on) => set("excluded", toggleKey(form.excluded, key, on));
  const periodWrong = form?.period_start && form?.period_end && form.period_start > form.period_end;
  const offerWrong = form?.offer_start && form?.offer_end && form.offer_start > form.offer_end;

  const close = async () => {
    if (anyDirty && !await confirm({ title: "Änderungen verwerfen?", description: "Der Entwurf ist nicht gespeichert.", confirmLabel: "Verwerfen" })) return;
    onClose();
  };

  // Vor Speichern und PDF: Zeiträume in der richtigen Reihenfolge, jeder Betrag ein Betrag - nichts wird still verworfen.
  const blocked = () => {
    if (periodWrong || offerWrong) {
      toast.error("Bitte die Zeiträume prüfen: das Ende liegt vor dem Beginn.");
      return true;
    }
    const wrong = amountProblems(form);
    if (wrong.length) {
      setTab(AMOUNT_TABS[wrong[0]]);
      toast.error("Bitte die Beträge prüfen: so schreiben wie 1.000 oder 1.000,50.");
      return true;
    }
    return false;
  };

  const save = async (event) => {
    event?.preventDefault();
    if (blocked()) return;
    setBusy("save");
    try {
      const { data: payload } = await api.put(`/sponsoring/reports/${sponsor.id}`, formToDraft(form));
      apply(payload);
      toast.success("Entwurf gespeichert.");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Speichern hat nicht geklappt.");
    }
    setBusy("");
  };

  // Das PDF speichert den Entwurf mit - so entsteht derselbe Bericht später wieder.
  const pdf = async (mode) => {
    if (blocked()) return;
    const preview = mode === "view" && typeof window !== "undefined" ? window.open("", "_blank") : null;
    setBusy(mode);
    try {
      const response = await api.post(`/sponsoring/reports/${sponsor.id}/pdf`, formToDraft(form), { responseType: "blob" });
      const name = reportFilename(response.headers, `Sponsoring-${sponsor.name}.pdf`);
      if (preview) {
        preview.location.href = URL.createObjectURL(response.data);
      } else {
        downloadBlob(response.data, name);
        toast.success(`${name} heruntergeladen. Der Entwurf ist gespeichert.`);
      }
      const stamp = new Date().toISOString();
      setData((current) => ({ ...current, draft: formToDraft(form), saved: true, updated_at: stamp, last_pdf_at: stamp }));
    } catch (err) {
      preview?.close();
      let detail = err.response?.data?.detail;
      if (err.response?.data instanceof Blob) {
        try { detail = JSON.parse(await err.response.data.text()).detail; } catch { detail = ""; }
      }
      toast.error(formatApiError(detail) || "Das PDF ließ sich nicht erstellen.");
    }
    setBusy("");
  };

  const saveItem = async () => {
    if (!item.day || !item.text.trim()) {
      toast.error("Bitte Datum und Text angeben.");
      return;
    }
    setBusy("item");
    const body = { day: item.day, event_id: item.event_id || null, text: item.text.trim() };
    try {
      const { data: payload } = item.id
        ? await api.patch(`/sponsoring/reports/${sponsor.id}/items/${item.id}`, body)
        : await api.post(`/sponsoring/reports/${sponsor.id}/items`, body);
      setData((current) => ({ ...current, items: payload.items }));
      setItem(EMPTY_ITEM);
      toast.success(item.id ? "Ergänzung geändert." : "Ergänzung hinzugefügt.");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Ergänzung ließ sich nicht speichern.");
    }
    setBusy("");
  };

  const removeItem = async (row) => {
    if (!await confirm({ title: "Ergänzung löschen?", description: `„${row.text}“ verschwindet auch aus späteren Berichten.`, confirmLabel: "Löschen" })) return;
    try {
      const { data: payload } = await api.delete(`/sponsoring/reports/${sponsor.id}/items/${row.id}`);
      setData((current) => ({ ...current, items: payload.items }));
      if (item.id === row.id) setItem(EMPTY_ITEM);
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Löschen hat nicht geklappt.");
    }
  };

  // Am Handy eine Zeile: „PDF ansehen“ fällt weg (ein PDF im neuen Tab lädt das Handy ohnehin herunter), die Knöpfe heißen kürzer.
  const footer = (
    <>
      <button type="button" onClick={() => pdf("view")} disabled={!form || Boolean(busy)} data-testid="sponsor-report-view" className="hidden sm:inline-flex items-center gap-2 px-4 py-2.5 border border-white/15 text-white/80 hover:text-white hover:border-white/30 tls-type-label rounded-sm transition disabled:opacity-50">
        <Eye className="w-3.5 h-3.5" aria-hidden="true" /> {busy === "view" ? "Erstelle …" : "PDF ansehen"}
      </button>
      <button type="button" onClick={() => pdf("download")} disabled={!form || Boolean(busy)} data-testid="sponsor-report-download" aria-label="PDF herunterladen" className="inline-flex items-center gap-2 px-3 sm:px-4 py-2.5 border border-brand/50 text-brand hover:bg-brand/10 tls-type-label rounded-sm transition disabled:opacity-50">
        <Download className="w-3.5 h-3.5" aria-hidden="true" />
        {busy === "download" ? "Erstelle …" : <><span className="sm:hidden">PDF</span><span className="hidden sm:inline">PDF herunterladen</span></>}
      </button>
    </>
  );

  return (
    <AdminSheet title={`Bericht & Verlängerung: ${sponsor.name}`} size="xl" onClose={close} onSubmit={save} saving={busy === "save"}
      submitLabel={<><span className="sm:hidden">Speichern</span><span className="hidden sm:inline">Entwurf speichern</span></>}
      submitTestId="sponsor-report-save" cancelLabel="Schließen" footer={footer} testId="sponsor-report-sheet">
      {!data || !form ? (
        failed ? (
          <div className="space-y-3" data-testid="sponsor-report-failed">
            <Empty>Der Bericht konnte nicht geladen werden.</Empty>
            <button type="button" onClick={() => load()} className="inline-flex items-center gap-2 px-3 py-2 border border-white/15 tls-type-label rounded-sm text-white/80 hover:text-white">
              <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Erneut laden
            </button>
          </div>
        ) : <Empty>Lade den Bericht …</Empty>
      ) : (
        <ReportBody {...{ data, form, set, tab, setTab, dirty, excluded, keep, item, setItem, saveItem, removeItem, busy, load, periodWrong, offerWrong }} />
      )}
    </AdminSheet>
  );
}

function ReportBody({ data, form, set, tab, setTab, dirty, excluded, keep, item, setItem, saveItem, removeItem, busy, load, periodWrong, offerWrong }) {
  const sponsor = data.sponsor;
  const tier = sponsor.tier;
  const tierRow = (key) => (data.tiers || []).find((row) => row.key === key);
  const prices = data.prices || {};
  const dolibarrAmount = (key) => tierRow(key)?.amount || null;
  const proof = data.proof || {};
  const status = data.saved
    ? `Entwurf gespeichert ${formatWhen(data.updated_at, { relative: false })}${data.last_pdf_at ? ` · letztes PDF ${formatWhen(data.last_pdf_at, { relative: false })}` : ""}`
    : "Noch nicht gespeichert: Vorgabe aus Laufzeit und „Sponsor werden“.";
  const panel = (key) => ({ role: "tabpanel", id: `sponsor-report-panel-${key}`, "aria-labelledby": `sponsor-report-tab-${key}`, hidden: tab !== key });

  return (
    <>
      <p className="tls-type-small text-white/55" data-testid="sponsor-report-status">{status}</p>
      <AdminTabBar tabs={TABS} active={tab} dirty={dirty} onSelect={setTab} idBase="sponsor-report" label="Teile des Berichts" testPrefix="sponsor-report" />

      <div {...panel("eckdaten")} className="space-y-5">
        <FormSection title="Sponsor" hint={sponsor.source === "dolibarr" ? "Stufe, Laufzeit und Kontakt kommen aus Dolibarr." : "Ändern unter „Sponsor bearbeiten“."}>
          <Facts rows={[
            ["Stufe", TIER_LABELS[tier]],
            ["Laufzeit", termText(sponsor.contract_start, sponsor.contract_end)],
            ["Ansprechperson", [sponsor.contact_name, sponsor.contact_email, sponsor.contact_phone].filter(Boolean).join(" · ") || "nicht eingetragen"],
          ]} />
        </FormSection>
        <FormSection title="Zeitraum des Berichts" hint="Vorgabe ist die Laufzeit, ohne Laufzeit ab dem Tag, an dem der Sponsor angelegt wurde. Gezählt wird nur, was bis heute war.">
          <FormGrid>
            <GermanDateField id="sponsor-report-period-start" label="Von" value={form.period_start} onChange={(v) => set("period_start", v)} testId="sponsor-report-period-start" allowFuture minYear={2015} />
            <GermanDateField id="sponsor-report-period-end" label="Bis" value={form.period_end} onChange={(v) => set("period_end", v)} testId="sponsor-report-period-end" allowFuture minYear={2015}
              error={periodWrong ? "Das Ende liegt vor dem Beginn." : undefined} />
          </FormGrid>
          {proof.since && form.period_start && form.period_start < proof.since && (
            <p className="tls-type-small text-white/60" data-testid="sponsor-report-since">Gezählt wird ab {formatGermanDate(proof.since)} – davor gab es den Sponsor noch nicht.</p>
          )}
        </FormSection>
        <FormSection title="Art des Berichts" hint="Nur Auskunft: das PDF zeigt Leistungsnachweis, Reichweite und Zahlen – ohne Betrag, Paket, Preis und Angebot. Etwa als Zwischenbericht mitten in der Laufzeit.">
          <CheckField label="Nur Auskunft (ohne Beträge und Angebot)" checked={form.info_only === true} onChange={(on) => set("info_only", on)} testId="sponsor-report-info-only" />
        </FormSection>
        {!form.info_only && <FormSection title="Betrag" hint={dolibarrAmount(tier) ? `Leer lassen für den Preis der Dolibarr-Leistung ${tierRow(tier)?.ref}: ${euroText(dolibarrAmount(tier))}.` : "Dolibarr liefert für diese Stufe keinen Preis. Ohne eigenen Betrag fehlt er im PDF."}>
          <TextField label="Eigener Betrag in Euro" value={form.current_amount} onChange={(v) => set("current_amount", v)} placeholder={dolibarrAmount(tier) ? "" : "z. B. 1.000"} testId="sponsor-report-current-amount"
            hint={amountHint(form.current_amount, undefined, "sponsor-report-current-amount-error")} />
        </FormSection>}
        <FormSection title="Verein" hint={data.club?.source === "dolibarr" ? "Aus den Vereinsdaten in Dolibarr." : "Aus den Vereinsdaten der Website (Verein → Vereinsdaten)."}>
          <Facts rows={[
            ["Name", data.club?.name || "nicht eingetragen"],
            ["Anschrift", (data.club?.address || []).join(", ") || "nicht eingetragen"],
            ["ZVR", data.club?.zvr],
            ["Kontakt", [data.club?.email, data.club?.phone, data.club?.web].filter(Boolean).join(" · ")],
          ]} />
        </FormSection>
      </div>

      <div {...panel("leistungen")} className="space-y-5">
        <p className="tls-type-small text-white/60">
          Gezählt im Zeitraum bis {day(proof.until)}, nach den heutigen Haken des Sponsors. Was keinen Haken hat, fehlt im PDF.
        </p>
        <ReachSection reach={proof.reach} notes={data.document?.proof?.reach?.notes} excluded={excluded} keep={keep} />
        <FormSection title="Website, App und E-Mails">
          {(proof.placements || []).filter((row) => row.group === "web").map((row) => (
            <CheckField key={row.key} label={row.text} checked={!excluded.has(row.key)} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
          ))}
          {sponsor.is_active === false && <Empty>Archiviert: auf der Website steht der Sponsor nicht.</Empty>}
        </FormSection>
        <FormSection title={`Event-Seiten mit Logo (${(proof.events || []).length})`} hint={sponsor.show_on_events
          ? "Gezählt wird die Seite des Events auf der Website (wie dort: eigene Auswahl am Event, sonst „bei allen“ bzw. „bei ausgewählten Events“ am Sponsor). Was vor Ort hing, trägst du unten als Ergänzung ein."
          : "Der Haken „Events“ ist beim Sponsor aus."}>
          {(proof.events || []).length ? proof.events.map((row) => (
            <CheckField key={row.key} label={row.name} hint={day(row.day)} checked={!excluded.has(row.key)} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
          )) : <Empty>Keine Event-Seiten mit Logo im Zeitraum.</Empty>}
        </FormSection>
        <FormSection title="Turniere und Turnier-PDFs" hint="Ob ein PDF gedruckt wurde, weiß die Website nicht – gezählt werden die Turniere, deren PDFs das Logo tragen.">
          {(proof.placements || []).filter((row) => row.group === "pdf").map((row) => (
            <CheckField key={row.key} label={row.text} checked={!excluded.has(row.key)} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
          ))}
          {(proof.tournaments || []).map((row) => (
            <CheckField key={row.key} label={row.name} hint={day(row.day)} checked={!excluded.has(row.key) && !excluded.has("pdf")} disabled={excluded.has("pdf")}
              onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} className="pl-6" />
          ))}
          {!(proof.placements || []).some((row) => row.group === "pdf") && <Empty>Das Logo steht auf keinem Turnier-PDF (Haken „PDFs“ aus oder schon sechs Sponsoren davor).</Empty>}
        </FormSection>
        <FormSection title="TV und Beamer" hint="„Präsentiert von“ je Runde ist am Turnier festgehalten. Ob die TV-Ansicht lief, weiß die Website nicht.">
          {(proof.rounds || []).map((row) => (
            <CheckField key={row.key} label={row.text} hint={day(row.day)} checked={!excluded.has(row.key)} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
          ))}
          {(proof.placements || []).filter((row) => row.group === "tv").map((row) => (
            <CheckField key={row.key} label={row.text} checked={!excluded.has(row.key)} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
          ))}
          {!(proof.rounds || []).length && !(proof.placements || []).some((row) => row.group === "tv") && <Empty>Nichts auf TV und Beamer erfasst.</Empty>}
        </FormSection>
        <ItemsSection {...{ data, form, excluded, keep, item, setItem, saveItem, removeItem, busy }} />
      </div>

      <div {...panel("zahlen")} className="space-y-5">
        <ClubReachSection rows={data.club_reach} excluded={excluded} keep={keep} />
        <FormSection title="Von der Website gezählt" hint="Dieselben Zahlen wie unter „Sponsor werden“, Stand jetzt. Null erscheint nicht.">
          {Object.entries(data.numbers?.labels || {}).map(([key, label]) => {
            const value = data.numbers?.counted?.[key] || 0;
            return (
              <CheckField key={key} label={`${label}: ${value.toLocaleString("de-AT")}`} checked={form.auto_numbers.includes(key)} disabled={!value}
                onChange={(on) => set("auto_numbers", on ? [...form.auto_numbers.filter((entry) => entry !== key), key] : form.auto_numbers.filter((entry) => entry !== key))}
                testId={`sponsor-report-number-${key}`} />
            );
          })}
        </FormSection>
        <FormSection title="Eigene Zahlen" hint="Vorgabe aus „Sponsor werden“. Zum Beispiel „1.200“ und „Besucher auf der Frühjahrsmesse“.">
          {form.numbers.map((row, index) => (
            <div key={index} className="grid grid-cols-[6.5rem_minmax(0,1fr)_auto] gap-2 items-end" data-testid={`sponsor-report-own-number-${index}`}>
              <TextField label="Zahl" value={row.value} maxLength={12} onChange={(v) => set("numbers", form.numbers.map((entry, i) => (i === index ? { ...entry, value: v } : entry)))} />
              <TextField label="Bezeichnung" value={row.label} maxLength={40} onChange={(v) => set("numbers", form.numbers.map((entry, i) => (i === index ? { ...entry, label: v } : entry)))} />
              <button type="button" onClick={() => set("numbers", form.numbers.filter((_, i) => i !== index))} aria-label={`Zahl ${row.label || index + 1} entfernen`} className="mb-0.5 p-2.5 border border-white/10 rounded-sm text-white/60 hover:text-live">
                <Trash2 className="w-4 h-4" aria-hidden="true" />
              </button>
            </div>
          ))}
          {form.numbers.length < NUMBERS_MAX && (
            <button type="button" onClick={() => set("numbers", [...form.numbers, { value: "", label: "" }])} data-testid="sponsor-report-number-add" className="inline-flex items-center gap-1.5 tls-type-label text-brand hover:text-white">
              <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Zahl
            </button>
          )}
        </FormSection>
      </div>

      <div {...panel("angebot")} className="space-y-5">
        {form.info_only
          ? <Empty>Nur Auskunft: Im PDF steht kein Angebot. Umstellen unter „Eckdaten“ → „Art des Berichts“.</Empty>
          : <OfferSection {...{ data, form, set, tierRow, prices, load, offerWrong }} />}
      </div>
    </>
  );
}

// Reichweite in Zahlen (#1955): Klicks über das Logo und Bildzeit am TV, je Turnier bzw. Event - mit Haken, was ins PDF kommt.
// Null steht nie im PDF; was noch nicht gemessen ist, sagt der Satz des Servers (`notes`).
function ReachSection({ reach, notes = [], excluded, keep }) {
  if (!reach) return null;
  const clicks = reach.clicks || {};
  const views = reach.views || {};
  const airtime = reach.airtime || {};
  const previous = reach.previous || {};
  const rows = (airtime.rows || []).filter((row) => row.seconds >= 60);
  const airtimeOff = excluded.has("reach:airtime");
  const shownSeconds = rows.filter((row) => !excluded.has(row.key)).reduce((sum, row) => sum + row.seconds, 0);
  const previousParts = [
    previous.clicks ? `${previous.clicks} ${previous.clicks === 1 ? "Klick" : "Klicks"}` : "",
    previous.views ? `${previous.views}-mal im Bild` : "",
    previous.seconds ? `${durationText(previous.seconds)} Bildzeit` : "",
  ].filter(Boolean);
  const nothing = !(clicks.total > 0) && !(views.total > 0) && !rows.length && !(notes || []).length;
  return (
    <FormSection title="Reichweite in Zahlen" hint="Nur Summen, ohne Personenbezug. „Im Bild“ heißt: mindestens halb sichtbar, einmal je Seitenaufruf; das Laufband zählt nicht. Bildzeit zählt alle Bildschirme zusammen.">
      <div data-testid="sponsor-report-reach" className="space-y-2">
        {clicks.total > 0 && (
          <CheckField label={`${clicks.total} ${clicks.total === 1 ? "Klick" : "Klicks"} auf die Website über das Logo`} hint={clickSourcesText(clicks.by_source)}
            checked={!excluded.has("reach:clicks")} onChange={(on) => keep("reach:clicks", on)} testId="sponsor-report-keep-reach:clicks" />
        )}
        {views.total > 0 && (
          <CheckField label={`Logo ${views.total}-mal im Bild (Sponsorenseite, Event-Seiten)`} hint={clickSourcesText(views.by_source)}
            checked={!excluded.has("reach:views")} onChange={(on) => keep("reach:views", on)} testId="sponsor-report-keep-reach:views" />
        )}
        {rows.length > 0 && (
          <>
            <CheckField label={`Bildzeit am TV: ${durationText(airtimeOff ? airtime.seconds : shownSeconds)}`}
              hint={`${rows.length} ${rows.length === 1 ? "Turnier bzw. Event" : "Turniere bzw. Events"}, Sponsor-Moment und „präsentiert von“`}
              checked={!airtimeOff} onChange={(on) => keep("reach:airtime", on)} testId="sponsor-report-keep-reach:airtime" />
            <div className="space-y-1 pl-6">
              {rows.map((row) => (
                <CheckField key={row.key} label={`${row.name}${row.event ? ` · ${row.event}` : ""}: ${durationText(row.seconds)}`} hint={day(row.day)}
                  checked={!airtimeOff && !excluded.has(row.key)} disabled={airtimeOff} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
              ))}
            </div>
          </>
        )}
        {previousParts.length > 0 && (
          <CheckField label={`Vorjahresvergleich: ${previousParts.join(" · ")}`} hint="Im gleichen Zeitraum ein Jahr früher."
            checked={!excluded.has("reach:previous")} onChange={(on) => keep("reach:previous", on)} testId="sponsor-report-keep-reach:previous" />
        )}
        {(notes || []).map((note) => <Empty key={note}>{note}</Empty>)}
        {nothing && <Empty>Im Zeitraum gibt es noch keine Klicks, keine Sichtbarkeit und keine Bildzeit.</Empty>}
      </div>
    </FormSection>
  );
}

// Reichweite des ganzen Vereins im Zeitraum (#3122): Suche, Turniere, App - Sätze vom Server, mit Haken, was ins PDF kommt. Eine
// Quelle ohne Zahl fehlt, statt als 0 dazustehen.
function ClubReachSection({ rows = [], excluded, keep }) {
  return (
    <FormSection title="Reichweite des Vereins" hint="Aus der Statistik der Verwaltung, im Zeitraum des Berichts. Nur Summen; was keine Zahl hat, fehlt.">
      <div data-testid="sponsor-report-club-reach" className="space-y-2">
        {(rows || []).length ? rows.map((row) => (
          <CheckField key={row.key} label={row.text} checked={!excluded.has(row.key)} onChange={(on) => keep(row.key, on)} testId={`sponsor-report-keep-${row.key}`} />
        )) : <Empty>Für diesen Zeitraum gibt es noch keine Zahlen zur Reichweite des Vereins.</Empty>}
      </div>
    </FormSection>
  );
}

function ItemsSection({ data, form, excluded, keep, item, setItem, saveItem, removeItem, busy }) {
  // Event-Bezug (Review #2723): alle Events vom Server, gefiltert nach Name und - vorgegeben - nach dem Zeitraum des Berichts.
  const [query, setQuery] = useState("");
  const [onlyPeriod, setOnlyPeriod] = useState(true);
  const choices = useMemo(() => filterEventChoices(data.event_choices, { query, start: form.period_start, end: form.period_end, onlyPeriod, keepId: item.event_id }),
    [data.event_choices, query, form.period_start, form.period_end, onlyPeriod, item.event_id]);
  const matching = choices.length;
  const items = data.items || [];
  return (
    <FormSection title="Eigene Ergänzungen" hint="Was die Website nicht weiß, etwa „Rollup bei der Frühjahrsmesse“ oder „Story am 12.05.“. Sie bleiben beim Sponsor für spätere Berichte.">
      <div className="border border-white/10 rounded-sm bg-[#0A0A0A] p-3 space-y-3" data-testid="sponsor-report-item-form">
        <FormGrid>
          <GermanDateField id="sponsor-report-item-day" label="Datum" value={item.day} onChange={(v) => setItem((current) => ({ ...current, day: v }))} testId="sponsor-report-item-day" allowFuture minYear={2015} />
          <TextField label="Event suchen" value={query} onChange={setQuery} placeholder="Name des Events" testId="sponsor-report-item-event-search" />
        </FormGrid>
        <div className="space-y-2">
          <SelectField label="Event (optional)" value={item.event_id} onChange={(v) => setItem((current) => ({ ...current, event_id: v }))} testId="sponsor-report-item-event"
            options={[["", "Ohne Event"], ...choices.map((event) => [event.id, event.day ? `${event.name} · ${day(event.day)}` : event.name])]}
            hint={matching === 1 ? "1 Event passt." : `${matching} Events passen.`} />
          <CheckField label="Nur Events im Zeitraum des Berichts" checked={onlyPeriod} onChange={setOnlyPeriod} testId="sponsor-report-item-event-period" />
        </div>
        <TextField label="Was war?" value={item.text} maxLength={ITEM_TEXT_MAX} onChange={(v) => setItem((current) => ({ ...current, text: v }))} placeholder="Rollup am Eingang" testId="sponsor-report-item-text" />
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" onClick={saveItem} disabled={busy === "item"} data-testid="sponsor-report-item-save" className="inline-flex items-center gap-1.5 px-4 py-2 bg-brand text-black tls-type-label rounded-sm hover:opacity-90 disabled:opacity-50">
            <Plus className="w-3.5 h-3.5" aria-hidden="true" /> {item.id ? "Ergänzung ändern" : "Ergänzung hinzufügen"}
          </button>
          {item.id && <button type="button" onClick={() => setItem(EMPTY_ITEM)} className="tls-type-label text-white/60 hover:text-white">Abbrechen</button>}
        </div>
      </div>
      {items.length ? (
        <ul className="divide-y divide-white/5 border border-white/10 rounded-sm" data-testid="sponsor-report-items">
          {items.map((row) => {
            const inside = inPeriod(row.day, form.period_start, form.period_end);
            const key = `item:${row.id}`;
            return (
              <li key={row.id} className="flex items-start gap-3 px-3 py-2.5" data-testid={`sponsor-report-item-${row.id}`}>
                <input type="checkbox" checked={inside && !excluded.has(key)} disabled={!inside} onChange={(e) => keep(key, e.target.checked)} aria-label={`„${row.text}“ im PDF`} className="mt-1 shrink-0 accent-brand" data-testid={`sponsor-report-keep-${key}`} />
                <div className={`min-w-0 flex-1 tls-type-small ${inside ? "text-white/85" : "text-white/45"}`}>
                  <div className="tls-wrap">{row.event_name ? <span className="font-bold">{row.event_name} · </span> : null}{row.text}</div>
                  <div className="text-white/50">{day(row.day)}{inside ? "" : " · außerhalb des Zeitraums"}</div>
                </div>
                <button type="button" onClick={() => setItem({ id: row.id, day: row.day, event_id: row.event_id || "", text: row.text })} aria-label={`„${row.text}“ bearbeiten`} className="p-1.5 text-white/50 hover:text-brand">
                  <Pencil className="w-4 h-4" aria-hidden="true" />
                </button>
                <button type="button" onClick={() => removeItem(row)} aria-label={`„${row.text}“ löschen`} className="p-1.5 text-white/50 hover:text-live" data-testid={`sponsor-report-item-delete-${row.id}`}>
                  <Trash2 className="w-4 h-4" aria-hidden="true" />
                </button>
              </li>
            );
          })}
        </ul>
      ) : <Empty>Noch keine eigenen Ergänzungen.</Empty>}
    </FormSection>
  );
}

function OfferSection({ data, form, set, tierRow, prices, load, offerWrong }) {
  const offerTier = form.offer_tier || data.sponsor.tier;
  const next = upgradeTier(offerTier, data.tiers);
  const amountOf = (key, own) => (own ? null : tierRow(key)?.amount) || null;
  const [refreshing, setRefreshing] = useState(false);
  const refresh = async () => {
    setRefreshing(true);
    await load(true);
    setRefreshing(false);
  };
  const priceState = !prices.connected
    ? (prices.fetched_at ? `Dolibarr ist nicht verbunden – Preise vom ${formatWhen(prices.fetched_at, { relative: false })}.` : "Dolibarr ist nicht verbunden: Preise bitte selbst eintragen.")
    : prices.error
      ? `Dolibarr antwortet gerade nicht – ${prices.fetched_at ? `Preise vom ${formatWhen(prices.fetched_at, { relative: false })}` : "noch keine Preise"}.`
      : `Preise aus den Dolibarr-Leistungen SPO-…, Stand ${formatWhen(prices.fetched_at, { relative: false })}.`;
  const ownOffer = form.offer_amount;
  const ownUpgrade = form.upgrade_amount;
  const shownOffer = (ownOffer && formToDraft(form).offer_amount) || amountOf(offerTier, false);
  const shownUpgrade = next ? ((ownUpgrade && formToDraft(form).upgrade_amount) || amountOf(next, false)) : null;
  return (
    <>
      <div className="flex flex-wrap items-center justify-between gap-3 tls-type-small text-white/60" data-testid="sponsor-report-prices">
        <span>{priceState}</span>
        {prices.connected && (
          <button type="button" onClick={refresh} disabled={refreshing} data-testid="sponsor-report-prices-refresh" className="inline-flex items-center gap-1.5 tls-type-label text-brand hover:text-white disabled:opacity-50">
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Preise neu lesen
          </button>
        )}
      </div>
      <FormSection title="Nächste Laufzeit" hint="Vorgabe: der Tag nach dem Ende bis ein Jahr später. Leer = „nach Vereinbarung“.">
        <FormGrid>
          <GermanDateField id="sponsor-report-offer-start" label="Von" value={form.offer_start} onChange={(v) => set("offer_start", v)} testId="sponsor-report-offer-start" allowFuture minYear={2015} />
          <GermanDateField id="sponsor-report-offer-end" label="Bis" value={form.offer_end} onChange={(v) => set("offer_end", v)} testId="sponsor-report-offer-end" allowFuture minYear={2015}
            error={offerWrong ? "Das Ende liegt vor dem Beginn." : undefined} />
        </FormGrid>
      </FormSection>
      <FormSection title="Paket">
        <FormGrid>
          <SelectField label="Stufe" value={offerTier} onChange={(v) => set("offer_tier", v)} testId="sponsor-report-offer-tier"
            options={TIER_ORDER.map((key) => [key, tierRow(key)?.amount ? `${TIER_LABELS[key]} · ${euroText(tierRow(key).amount)}` : TIER_LABELS[key]])} />
          <TextField label="Eigener Preis in Euro" value={form.offer_amount} onChange={(v) => set("offer_amount", v)} testId="sponsor-report-offer-amount"
            placeholder={tierRow(offerTier)?.amount ? "" : "z. B. 1.000"}
            hint={amountHint(form.offer_amount, tierRow(offerTier)?.amount ? `Leer = ${euroText(tierRow(offerTier).amount)} aus ${tierRow(offerTier).ref}.` : "Kein Preis aus Dolibarr – leer = „Preis nach Vereinbarung“.", "sponsor-report-offer-amount-error")} />
        </FormGrid>
        <PackagePreview tier={offerTier} row={tierRow(offerTier)} amount={shownOffer} testId="sponsor-report-package" />
      </FormSection>
      <FormSection title="Upgrade-Vorschlag" hint={next ? `Die nächsthöhere Stufe mit Leistungen oder Preis: ${TIER_LABELS[next]}.` : "Über dieser Stufe gibt es keine mit Leistungen oder Preis."}>
        <CheckField label={next ? `${TIER_LABELS[next]} als Upgrade vorschlagen` : "Upgrade vorschlagen"} checked={Boolean(next) && form.upgrade} disabled={!next} onChange={(v) => set("upgrade", v)} testId="sponsor-report-upgrade" />
        {next && form.upgrade && (
          <>
            <TextField label={`Eigener Preis für ${TIER_LABELS[next]} in Euro`} value={form.upgrade_amount} onChange={(v) => set("upgrade_amount", v)} testId="sponsor-report-upgrade-amount"
              placeholder={tierRow(next)?.amount ? "" : "z. B. 1.500"}
              hint={amountHint(form.upgrade_amount, tierRow(next)?.amount ? `Leer = ${euroText(tierRow(next).amount)} aus ${tierRow(next).ref}.` : "Kein Preis aus Dolibarr – leer = „Preis nach Vereinbarung“.", "sponsor-report-upgrade-amount-error")} />
            <PackagePreview tier={next} row={tierRow(next)} amount={shownUpgrade} testId="sponsor-report-upgrade-package" />
          </>
        )}
      </FormSection>
      <FormSection title="Persönlicher Text" hint="Steht vor dem Angebot. Eine Leerzeile beginnt einen neuen Absatz.">
        <TextAreaField label="Text" value={form.personal_text} onChange={(v) => set("personal_text", v.slice(0, TEXT_MAX))} rows={6} testId="sponsor-report-text"
          placeholder="Liebe …, danke für ein starkes Jahr mit euch!" hint={`${form.personal_text.length} von ${TEXT_MAX} Zeichen`} />
      </FormSection>
    </>
  );
}
