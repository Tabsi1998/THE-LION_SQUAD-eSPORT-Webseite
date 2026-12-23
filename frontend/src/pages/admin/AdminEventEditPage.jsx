import { useEffect, useState } from "react";
import { FeedbackReport } from "@/pages/admin/feedback/FeedbackReport";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { toastLoadFailed } from "@/lib/loadProblem";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminFormPage, FormActions, FormGrid, FormSection } from "@/components/tls/AdminForm";
import { PartnerPicker } from "@/components/tls/PartnerPicker";
import { CheckField, FieldLabel, SelectField, TextField } from "@/components/tls/FormFields";
import { DiscordPreview } from "@/components/tls/DiscordPreview";
import { DistributeBox } from "@/components/tls/DistributeBox";
import { SharePreviewToggle } from "@/components/tls/SharePreviewToggle";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { MarkdownEditor } from "@/components/tls/MarkdownEditor";
import { AccessLinksPanel } from "@/components/tls/AccessLinksPanel";
import { EventBillingSection } from "@/components/tls/EventBillingSection";
import { EventLocationsSection, emptyLocation, formToLocations, locationsFormError, locationsToForm, planFromLocation } from "@/components/tls/EventLocationsSection";
import { derivedTimesNote, emptySitePlan } from "@/lib/eventSites";
import { EventSiteActionSheet } from "@/pages/admin/event/EventSiteActionSheet";
import { EventDaysSection, daysFormError, daysToForm, formToDays } from "@/components/tls/EventDaysSection";
import { EventBannerFields, EventFactsSection, bringToText, formToHighlights, highlightsToForm, textToBring } from "@/components/tls/EventFactsSection";
import { descriptionEchoesTitle } from "@/lib/eventPage";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { useAuth } from "@/context/AuthContext";
import { billingFormError, formToBilling, positionsToForm } from "@/lib/pricing";
import { appendEmbedToken } from "@/components/tls/RichContent";
import { normalizeDateTimeFields, toDateTimeLocalInput } from "@/lib/datetime";
import { buildDirtyPayload, hasPayloadChanges } from "@/lib/dirtyPayload";
import { EventProgramPanel, useEventProgram } from "@/pages/admin/event/EventProgramPanel";
import { EventPlacePlansSection, activePlanEdited, formToPlans, plansFormError, plansToForm } from "@/pages/admin/event/EventPlacePlansSection";
import { EventPollsPanel } from "@/pages/admin/event/EventPollsPanel";
import { EventTallyPanel } from "@/pages/admin/event/EventTallyPanel";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { affectedRegistrations, eventStatusOptions, outsideText, savedEventMessage, touchesScheduleOrPlace } from "@/lib/eventAdmin";
import { formToMinimum, minimumFormError, minimumToForm } from "@/lib/eventMinimum";
import { EventCancelSheet } from "@/pages/admin/event/EventCancelSheet";
import { EventMinimumSection } from "@/pages/admin/event/EventMinimumSection";
import { EventParentSection } from "@/pages/admin/event/EventParentSection";
import { EventDutySection } from "@/pages/admin/event/EventDutySection";
import { EventDayBeforeSection, dayBeforeAvailable, dayBeforeToForm, formToDayBefore } from "@/pages/admin/event/EventDayBeforeSection";
import { EventPrintTools } from "@/components/tls/PrintSettingsPanel";
import { toast } from "sonner";

import { ROLE_COLORS } from "@/lib/categoryColors";
const ACCENT = "#9F7AEA";
const CREATE_STATUS_OPTIONS = [
  ["draft", "Entwurf"],
  ["scheduled", "Angekündigt"],
];
const ENTRY_MODE_OPTIONS = [["unknown", "noch nicht bekannt"], ["free", "Eintritt frei"], ["paid", "kostenpflichtig"]];
const EVENT_MODE_OPTIONS = [["local", "Vor Ort"], ["online", "Online"], ["hybrid", "Hybrid (vor Ort und online)"]];
const STREAM_PLATFORM_OPTIONS = [["", "Plattform —"], ["twitch", "Twitch"], ["youtube", "YouTube"], ["kick", "Kick"], ["custom", "Eigenes Format"]];

// Event anlegen und bearbeiten als eigene Seite (#434) - vorher ein Fenster über der Liste, das
// am PC 768 px breit war und am Handy kaum bedienbar. Links das Event, Ort, Anmeldung, Programm,
// Stream und Darstellung; rechts Veröffentlichung, Zeiten, Discord- und Teilen-Vorschau.
export default function AdminEventEditPage() {
  const { id } = useParams();
  const isNew = !id;
  const navigate = useNavigate();
  const [event, setEvent] = useState(isNew ? {} : null);
  const [missing, setMissing] = useState(false);
  const [meta, setMeta] = useState({ types: [], statuses: [], visibilities: [] });
  const [partners, setPartners] = useState([]);

  useEffect(() => {
    api.get("/events/meta").then(({ data }) => setMeta(data)).catch(toastLoadFailed("Die Auswahllisten konnten nicht geladen werden."));
    // Turniere, Fast Laps und Sponsoren kommen seit #1371 aus dem Programm des Events (useEventProgram).
    api.get("/partners").then(({ data }) => setPartners(Array.isArray(data) ? data : [])).catch(toastLoadFailed("Die Partner für die Auswahl konnten nicht geladen werden."));
  }, []);

  useEffect(() => {
    if (isNew) {
      setEvent({});
      setMissing(false);
      return undefined;
    }
    let cancelled = false;
    setEvent(null);
    setMissing(false);
    // Einzeln (#2127, EV19): auch ein Event, das nicht unter den ersten der Liste steht, lässt sich öffnen.
    api.get(`/admin/events/${encodeURIComponent(id)}`).then(({ data }) => {
      if (cancelled) return;
      if (data?.id) setEvent(data);
      else setMissing(true);
    }).catch(() => { if (!cancelled) setMissing(true); });
    return () => { cancelled = true; };
  }, [id, isNew]);

  if (missing) {
    return (
      <AdminLayout>
        <div className="border border-dashed border-white/15 rounded-sm p-12 text-center text-white/50" data-testid="event-missing">
          <div className="font-bold text-white">Event nicht gefunden</div>
          <p className="mt-2 tls-type-small">Vielleicht wurde es gelöscht. <Link to="/admin/events" className="text-[#9F7AEA] hover:underline">Zurück zur Liste</Link></p>
        </div>
      </AdminLayout>
    );
  }
  if (!event) {
    return (
      <AdminLayout>
        <div className="max-w-3xl"><SkeletonDetailHeader label="Lade Event" /><SkeletonLines lines={8} className="mt-8" label="Lade Event" /></div>
      </AdminLayout>
    );
  }
  // Standorte (#2636): Absagen und Festlegen wirken sofort - danach lädt die Seite das Event neu und zeigt den neuen Stand
  // (der Schlüssel mit `site_round` baut die Maske frisch auf; ungespeicherte Änderungen gibt es dann nicht, die Knöpfe
  // sind sonst gesperrt).
  const reload = async () => {
    try {
      const { data } = await api.get(`/admin/events/${encodeURIComponent(id)}`);
      if (data?.id) setEvent(data);
    } catch (err) {
      toastLoadFailed("Das Event konnte nicht neu geladen werden – bitte die Seite neu laden.")(err);
    }
  };
  return (
    <AdminLayout>
      <EventForm key={`${event.id || "new"}-${event.site_round || 0}`} event={event} meta={meta} partners={partners} onDone={() => navigate("/admin/events")} onReload={reload} />
    </AdminLayout>
  );
}

function EventForm({ event, meta, partners = [], onDone, onReload = () => {} }) {
  const isNew = !event?.id;
  // Programm (#1371): Turniere und Fast Laps des Events, Vorbelegung und die Sponsoren, die beim Event erscheinen.
  const { program, failed: programFailed, reload: reloadProgram } = useEventProgram(event?.id);
  // Eine alte eigene Sponsoren-Auswahl am Event gilt, bis sie hier aufgehoben wird (#1371).
  const [clearOwnSponsors, setClearOwnSponsors] = useState(false);
  // Kosten und Abrechnung (#315, #322): eigener Zustand, nur für den Bereich Finanzen sichtbar
  // und nur dann Teil des Speicherns - der Server lehnt es sonst mit 403 ab.
  const { can } = useAuth();
  const canFinance = can("finance");
  const confirm = useConfirm();
  // Absagen mit Grund (#2614): das Blatt hält, was mit der Absage gespeichert wird (aus „Speichern“ oder dem Knopf „Event absagen …“).
  const [cancelSheet, setCancelSheet] = useState(null);
  const [billingForm, setBillingForm] = useState(() => ({
    enabled: Boolean(event?.billing?.enabled),
    positions: positionsToForm(event?.billing),
    invoice_timing: event?.billing?.invoice_timing || "on_confirm",
  }));
  const billingDirty = JSON.stringify(billingForm) !== JSON.stringify({
    enabled: Boolean(event?.billing?.enabled), positions: positionsToForm(event?.billing), invoice_timing: event?.billing?.invoice_timing || "on_confirm",
  });
  // Standorte (#203): eigener Zustand; die Liste wird nur gesendet, wenn sie sich geändert hat.
  // Bei mehreren Standorten sind die Ortsfelder ausgeblendet - der Server spiegelt den ersten hinein.
  const [locationsForm, setLocationsForm] = useState(() => locationsToForm(event?.locations));
  const locationsDirty = JSON.stringify(locationsForm) !== JSON.stringify(locationsToForm(event?.locations));
  const usesLocationList = locationsForm.length > 0;
  // Standorte mit Plänen (#2636): der gespeicherte Stand vom Server (abgesagt, festgelegt, Teilnehmer je Standort) und das
  // Blatt für Absagen und Festlegen.
  const sites = event?.sites || [];
  const [siteAction, setSiteAction] = useState(null);
  const timesNote = isNew ? "" : derivedTimesNote(event);
  // Plan A/B/C beim Ort (#2613): Pläne gehen mit dem Speichern, umgeschaltet wird sofort per Knopf. Mit Plänen sind die
  // Ortsfelder ausgeblendet - der Server schreibt den aktiven Plan hinein. Standorte und Pläne schließen sich aus.
  const [plansForm, setPlansForm] = useState(() => plansToForm(event?.place_plans));
  const [placeState, setPlaceState] = useState(() => ({
    saved: plansToForm(event?.place_plans), active: event?.place_plan?.key || event?.active_place_plan || null, history: event?.place_plan_history || [],
  }));
  const [switching, setSwitching] = useState("");
  // Hat inzwischen jemand umgeschaltet, lehnt der Server das Speichern ab (409) - der Hinweis steht dann beim Ort.
  const [placeConflict, setPlaceConflict] = useState("");
  const plansDirty = JSON.stringify(plansForm) !== JSON.stringify(placeState.saved);
  const usesPlans = plansForm.length > 0;
  // Mehrtägig (#884): die Tage ersetzen Start, Ende und Einlass; die Liste geht nur mit, wenn sie sich geändert hat.
  const [daysForm, setDaysForm] = useState(() => daysToForm(event?.days));
  const daysDirty = JSON.stringify(daysForm) !== JSON.stringify(daysToForm(event?.days));
  const usesDays = daysForm.length > 0;
  // Highlights (#1346): eigene Liste; sie geht nur mit, wenn sie sich geändert hat.
  const [highlightsForm, setHighlightsForm] = useState(() => highlightsToForm(event?.highlights));
  const highlightsDirty = JSON.stringify(formToHighlights(highlightsForm)) !== JSON.stringify(formToHighlights(highlightsToForm(event?.highlights)));
  // Erinnerung am Tag vorher (#1676): eigener Zustand; geht nur mit, wenn sie sich geändert hat.
  const [dayBeforeForm, setDayBeforeForm] = useState(() => dayBeforeToForm(event?.day_before));
  const dayBeforeDirty = JSON.stringify(formToDayBefore(dayBeforeForm)) !== JSON.stringify(formToDayBefore(dayBeforeToForm(event?.day_before)));
  // Mindestanzahl bis zu einer Frist (#2614): eigener Zustand; geht nur mit, wenn sie sich geändert hat.
  const [minimumForm, setMinimumForm] = useState(() => minimumToForm(event?.min_registrations));
  const minimumKey = (value) => JSON.stringify(value.enabled ? value : { enabled: false });
  const slugFrom = (txt) => (txt || "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .replace(/ß/g, "ss")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-|-$/g, "")
    .slice(0, 80);
  const formFromEvent = (source, forNew) => ({
    name: source.name || "",
    slug: source.slug || "",
    description: source.description || "",
    event_type: source.event_type || "general",
    visibility: source.visibility || "public",
    discord_skip: source.discord_skip ?? false,
    share_preview: source.share_preview ?? false,
    // Ist die Zeit aus den Standorten abgeleitet (#2636), zeigt die Maske die geplante - sie gilt wieder, wenn alle stattfinden.
    start_date: toDateTimeLocalInput((source.planned_times || source).start_date),
    end_date: toDateTimeLocalInput((source.planned_times || source).end_date),
    door_time: toDateTimeLocalInput((source.planned_times || source).door_time),
    registration_opens_at: toDateTimeLocalInput(source.registration_opens_at),
    registration_closes_at: toDateTimeLocalInput(source.registration_closes_at),
    has_registration: source.has_registration ?? false,
    registration_url: source.registration_url || "",
    allow_companions: source.allow_companions ?? false,
    discord_registration: source.discord_registration !== false,
    max_companions_per_registration: source.max_companions_per_registration ?? 0,
    location: source.location || "",
    address: source.address || "",
    postal_code: source.postal_code || "",
    city: source.city || "",
    country: source.country || "Österreich",
    show_map: source.show_map ?? true,
    organizer_name: source.organizer_name || (forNew ? "THE LION SQUAD - eSPORTS" : ""),
    organizer_url: source.organizer_url || "",
    owned_by_club: source.owned_by_club ?? true,
    // Eintritt beim fremden Veranstalter (#1689): ohne Angabe „noch nicht bekannt“.
    entry_mode: source.external_entry?.mode || "unknown",
    entry_price: source.external_entry?.price || "",
    entry_ticket_url: source.external_entry?.ticket_url || "",
    entry_note: source.external_entry?.note || "",
    show_sponsors: source.show_sponsors ?? true,
    partner_ids: source.partner_ids || [],
    is_online: source.is_online ?? false,
    is_hybrid: source.is_hybrid ?? false,
    banner_url: source.banner_url || "",
    // Kopfbild (#1273) und „Mitbringen“ (#1346).
    banner_style: source.banner_style || "auto",
    banner_focus_x: source.banner_focus_x ?? 50,
    banner_focus_y: source.banner_focus_y ?? 50,
    bring_along_text: bringToText(source.bring_along),
    contact: source.contact || "",
    max_participants: source.max_participants || "",
    show_participants: source.show_participants ?? true,
    program: source.program || "",
    has_live_stream: source.has_live_stream ?? false,
    stream_platform: source.stream_platform || "",
    stream_url: source.stream_url || "",
    status: source.status || "draft",
    // Gehört zu Event (#2663): leer = eigenständig; leer geht als null mit und löst den Bezug.
    parent_event_id: source.parent_event_id || "",
  });
  const [form, setForm] = useState(() => formFromEvent(event, isNew));
  // Mindestanzahl nur mit Anmeldung hier (#2614): Ist der Abschnitt ausgeblendet (Anmeldung aus, externer Link), gilt sie als aus und geht
  // als null mit - sonst lehnte der Server das Speichern ab, und die Maske zeigte nicht, warum.
  const minimumShown = Boolean(form.has_registration && !form.registration_url);
  const minimumEffective = minimumShown ? minimumForm : { ...minimumForm, enabled: false };
  const minimumDirty = minimumKey(minimumEffective) !== minimumKey(minimumToForm(event?.min_registrations));
  const [saving, setSaving] = useState(false);
  const eventTypes = (meta.types || []).filter((t) => !meta.primary_types || meta.primary_types.includes(t.k) || t.k === form.event_type);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  // Austragung (#2111, W2): gespeichert weiter als die beiden Schalter - Hybrid gewinnt wie bisher (event_program.py).
  const eventMode = form.is_hybrid ? "hybrid" : form.is_online ? "online" : "local";
  const setEventMode = (mode) => setForm((f) => ({ ...f, is_online: mode === "online", is_hybrid: mode === "hybrid" }));
  // Zurück auf einen Tag: Start und Ende aus dem ersten und letzten Tag übernehmen, damit nichts leer steht.
  const changeDays = (next) => {
    if (!next.length && daysForm.length) {
      const first = daysForm[0];
      const last = daysForm[daysForm.length - 1];
      setForm((f) => ({
        ...f,
        start_date: first.date && first.start ? `${first.date}T${first.start}` : f.start_date,
        end_date: last.date && last.end ? `${last.date}T${last.end}` : f.end_date,
        door_time: first.date && first.door ? `${first.date}T${first.door}` : "",
      }));
    }
    setDaysForm(next);
  };
  const insertProgramEmbed = (kind, item) => {
    setForm((f) => ({ ...f, program: appendEmbedToken(f.program, kind, item) }));
  };

  // Umschalten (#2613): ein Klick, dazu die vorhandene Frage „Angemeldete informieren?“. Der Server schaltet nur, wenn noch
  // der Plan aktiv ist, den diese Seite zeigt (expected) - sonst sagt er, wer schneller war.
  const reloadPlace = async () => {
    try {
      const { data } = await api.get(`/admin/events/${encodeURIComponent(event.id)}`);
      setPlaceState({ saved: plansToForm(data?.place_plans), active: data?.place_plan?.key || data?.active_place_plan || null, history: data?.place_plan_history || [] });
    } catch {
      // still: die Seite zeigt weiter den letzten Stand
    }
  };
  // Ausweichorte entfernen (Review #2613-4): der Plan, der gerade gilt, bleibt als normaler Ort - wirksam mit „Speichern“.
  const removeAllPlans = async () => {
    const active = placeState.saved.find((plan) => plan.key === placeState.active) || plansForm[0];
    const ok = await confirm({
      title: "Ausweichorte entfernen?",
      description: `Danach gibt es nur noch einen Ort: ${active?.name || active?.address || "der Plan, der gerade gilt"}. Die anderen Pläne sind weg. Wirksam wird es mit „Speichern“.`,
      confirmLabel: "Entfernen",
      cancelLabel: "Zurück",
    });
    if (!ok) return;
    setPlansForm([]);
    if (active) {
      setForm((f) => ({ ...f, location: active.name || "", address: active.address || "", postal_code: active.postal_code || "",
        city: active.city || "", country: active.country || f.country }));
    }
  };
  const switchPlan = async (key, label) => {
    const affected = affectedRegistrations(event);
    let notify = false;
    if (affected && !["draft", "archived", "cancelled"].includes(event.status)) {
      notify = await confirm({
        title: "Angemeldete informieren?",
        description: `Der Ort wechselt auf ${label}. Sollen ${affected === 1 ? "die 1 angemeldete Person" : `die ${affected} Angemeldeten`} (samt Warteliste) eine Nachricht bekommen?`,
        confirmLabel: "Informieren",
        cancelLabel: "Ohne Nachricht umschalten",
        tone: "info",
      });
    }
    setSwitching(key);
    try {
      const { data } = await api.post(`/admin/events/${event.id}/place-plan`, { key, notify, expected: placeState.active });
      const told = data?.notice?.notified;
      toast.success(data?.changed === false ? `${label} gilt schon.` : told ? `${label} gilt jetzt. ${told === 1 ? "1 Person" : `${told} Personen`} informiert.` : `${label} gilt jetzt.`);
    } catch (err) {
      toast.error(formatRequestError(err, "Umschalten hat nicht geklappt."));
    }
    await reloadPlace();
    setSwitching("");
  };

  const normalizeEventPayload = (source) => {
    const payload = { ...source };
    Object.keys(payload).forEach((k) => { if (payload[k] === "") payload[k] = null; });
    normalizeDateTimeFields(payload, ["start_date", "end_date", "door_time", "registration_opens_at", "registration_closes_at"]);
    if (payload.max_participants) payload.max_participants = parseInt(payload.max_participants);
    if (payload.allow_companions) payload.max_companions_per_registration = parseInt(payload.max_companions_per_registration || 1);
    else payload.max_companions_per_registration = 0;
    payload.bring_along = textToBring(payload.bring_along_text);
    delete payload.bring_along_text;
    // Eintritt beim fremden Veranstalter (#1689): eine Angabe; „noch nicht bekannt“ ohne Text geht als null.
    const entry = { mode: payload.entry_mode || "unknown", price: payload.entry_price, ticket_url: payload.entry_ticket_url, note: payload.entry_note };
    payload.external_entry = entry.mode === "unknown" && !entry.price && !entry.ticket_url && !entry.note ? null : entry;
    ["entry_mode", "entry_price", "entry_ticket_url", "entry_note"].forEach((key) => delete payload[key]);
    payload.banner_style = payload.banner_style || "auto";
    return payload;
  };

  const originalEventPayload = () => normalizeEventPayload(formFromEvent(event, false));
  // Beginn des Events für die Prüfung der Frist: der erste Tag, sonst „Start“.
  const formStart = () => (usesDays && daysForm[0]?.date && daysForm[0]?.start ? `${daysForm[0].date}T${daysForm[0].start}` : form.start_date);

  // Absagen mit Grund (#2614): ein Schritt im Blatt - mit dem Grund geht, was beim Speichern sonst noch geändert war.
  const confirmCancel = async (reason) => {
    // Ohne Grund (nur ohne Mindestanzahl möglich) geht die Absage wie bisher hinaus.
    const { data } = await api.patch(`/events/${event.id}`, { ...(cancelSheet?.patch || {}), status: "cancelled", ...(reason ? { cancel_reason: reason } : {}) });
    toast.success(savedEventMessage(data));
    setCancelSheet(null);
    onDone();
  };
  const otherChanges = !isNew && (billingDirty || locationsDirty || plansDirty || daysDirty || highlightsDirty || minimumDirty || clearOwnSponsors
    || hasPayloadChanges(buildDirtyPayload(normalizeEventPayload(form), originalEventPayload())));

  const submit = async (ev) => {
    ev.preventDefault();
    const billingProblem = canFinance && billingDirty ? billingFormError(billingForm) : "";
    if (billingProblem) {
      toast.error(billingProblem);
      return;
    }
    const locationsProblem = locationsDirty ? locationsFormError(locationsForm) : "";
    if (locationsProblem) {
      toast.error(locationsProblem);
      return;
    }
    const daysProblem = daysDirty ? daysFormError(daysForm) : "";
    if (daysProblem) {
      toast.error(daysProblem);
      return;
    }
    const plansProblem = plansDirty ? plansFormError(plansForm) : "";
    if (plansProblem) {
      toast.error(plansProblem);
      return;
    }
    const minimumProblem = minimumDirty ? minimumFormError(minimumEffective, { startDate: formStart(), maxParticipants: form.max_participants }) : "";
    if (minimumProblem) {
      toast.error(minimumProblem);
      return;
    }
    // Beginnt die Beschreibung mit dem Titel (#1273), stünde er auf der Seite doppelt - die Verwaltung warnt, speichert aber.
    if (descriptionEchoesTitle(form.name, form.description)) {
      toast.warning("Die Beschreibung beginnt mit dem Titel – auf der Event-Seite steht er dann doppelt. Am besten die erste Zeile löschen.");
    }
    setSaving(true);
    try {
      const payload = normalizeEventPayload(form);
      payload.highlights = formToHighlights(highlightsForm);
      payload.day_before = formToDayBefore(dayBeforeForm);
      if (canFinance && billingDirty) payload.billing = formToBilling(billingForm);
      if (locationsDirty) payload.locations = formToLocations(locationsForm);
      if (daysDirty) payload.days = formToDays(daysForm);
      if (plansDirty) payload.place_plans = formToPlans(plansForm);
      if (isNew) {
        // Ausgeblendet oder aus: null - der Server legt dann keine Mindestanzahl an.
        payload.min_registrations = formToMinimum(minimumEffective);
        await api.post("/events", payload);
      } else {
        const { highlights, day_before: dayBefore, ...rest } = payload;
        const patch = buildDirtyPayload(rest, originalEventPayload());
        if (highlightsDirty) patch.highlights = highlights;
        if (dayBeforeDirty) patch.day_before = dayBefore;
        if (canFinance && billingDirty) patch.billing = formToBilling(billingForm);
        if (locationsDirty) patch.locations = formToLocations(locationsForm);
        if (daysDirty) patch.days = formToDays(daysForm);
        if (plansDirty) patch.place_plans = formToPlans(plansForm);
        if (clearOwnSponsors) patch.sponsor_ids = [];
        if (minimumDirty) patch.min_registrations = formToMinimum(minimumEffective);
        if (!hasPayloadChanges(patch)) {
          toast.info("Keine Änderungen zum Speichern.");
          setSaving(false);
          return;
        }
        // Absagen und Verschieben (#2118): Rückfrage mit der Zahl der Betroffenen, bevor der Server sie informiert.
        const affected = affectedRegistrations(event);
        const cancelling = patch.status === "cancelled" && event.status !== "cancelled";
        // Jede Absage läuft über das Blatt mit Grund (#2614, Fabian 28.11.): Pflicht nur mit Mindestanzahl, sonst freiwillig.
        if (cancelling) {
          const minimumAfter = minimumDirty ? formToMinimum(minimumEffective) : event.min_registrations;
          setCancelSheet({ patch, required: Boolean(minimumAfter?.count) });
          setSaving(false);
          return;
        }
        // Ändert sich der Ort-Plan, der gerade gilt (#2613), ist das wie ein neuer Ort.
        const placeEdited = plansDirty && activePlanEdited(placeState.saved, plansForm, placeState.active);
        if (!cancelling && affected && (touchesScheduleOrPlace(patch) || placeEdited) && !["draft", "archived", "cancelled"].includes(patch.status || event.status)) {
          patch.notify_registrants = await confirm({
            title: "Angemeldete informieren?",
            description: `Termin oder Ort ändern sich. Sollen ${affected === 1 ? "die 1 angemeldete Person" : `die ${affected} Angemeldeten`} (samt Warteliste) eine Nachricht bekommen?`,
            confirmLabel: "Informieren",
            cancelLabel: "Ohne Nachricht speichern",
            tone: "info",
          });
        }
        const { data } = await api.patch(`/events/${event.id}`, patch);
        toast.success(savedEventMessage(data));
        if (data?.program_outside) toast.warning(outsideText(data.program_outside));
        onDone();
        setSaving(false);
        return;
      }
      toast.success("Gespeichert.");
      onDone();
    } catch (err) {
      const message = formatRequestError(err, "Event konnte nicht gespeichert werden.", { slug: form.slug, name: form.name });
      const detail = err?.response?.data?.detail;
      if (err?.response?.status === 409 && typeof detail === "string" && /umgeschaltet/i.test(detail)) setPlaceConflict(detail);
      toast.error(message);
    }
    setSaving(false);
  };

  return (
    <>
    <AdminFormPage
      eyebrow="Events"
      accent={ACCENT}
      title={isNew ? "Neues Event" : "Event bearbeiten"}
      intro={isNew ? "Name und Slug genügen zum Anlegen — das Event startet als Entwurf und ist noch nicht öffentlich." : event.name}
      backTo="/admin/events"
      backLabel="Events"
      onSubmit={submit}
      testId="event-form"
      aside={(
        <>
          <FormSection title="Veröffentlichung" accent={ACCENT} hint="Für neue Events reichen Entwurf oder Angekündigt. Ob die Anmeldung offen ist, ob das Event läuft und wann es beendet ist, rechnet die Seite aus den Datumsfeldern. Früher schließen: „Anmeldung schließt“ setzen.">
            <SelectField label="Typ" value={form.event_type} onChange={(v) => set("event_type", v)} options={eventTypes} testId="event-type" />
            <SelectField label="Sichtbarkeit" value={form.visibility} onChange={(v) => set("visibility", v)} options={meta.visibilities || []} testId="event-visibility" />
            <SelectField label={isNew ? "Veröffentlichung" : "Status"} value={form.status} onChange={(v) => set("status", v)} options={isNew ? CREATE_STATUS_OPTIONS : eventStatusOptions(meta.statuses, event.status)} testId="event-status" />
          </FormSection>
          <FormSection title="Zeiten und Plätze" accent={ACCENT}>
            {/* Eine Auswahl statt zweier Haken (#2111, W2): „Nur Online“ und „Hybrid“ ließen sich gleichzeitig setzen. */}
            <SelectField label="Austragung" value={eventMode} onChange={setEventMode} options={EVENT_MODE_OPTIONS} testId="event-mode" />
            {!usesDays && (
              <>
                {/* Abgeleitete Zeit (#2636): die Felder sind die geplante Zeit - Speichern ändert sie, nicht die, die gerade gilt. */}
                {timesNote ? <p className="tls-type-small text-warn break-words" role="note" data-testid="event-times-derived">{timesNote}</p> : null}
                <TextField label={timesNote ? "Geplanter Start (gilt wieder, wenn alle Standorte stattfinden)" : "Start"} type="datetime-local" value={form.start_date} onChange={(v) => set("start_date", v)} testId="event-start" />
                <TextField label={timesNote ? "Geplantes Ende" : "Ende"} type="datetime-local" value={form.end_date} onChange={(v) => set("end_date", v)} testId="event-end" />
                {/* Online gibt es keinen Einlass (#2111, W3). */}
                {eventMode !== "online" && <TextField label={timesNote ? "Geplanter Einlass" : "Einlass / Türöffnung"} type="datetime-local" value={form.door_time} onChange={(v) => set("door_time", v)} testId="event-door-time" />}
              </>
            )}
            <EventDaysSection value={daysForm} onChange={changeDays} locations={locationsForm} startDate={form.start_date} endDate={form.end_date} accent={ACCENT} />
            {/* Mit externem Anmeldelink zählen wir keine Plätze (#2127, EV11). */}
            {form.has_registration && form.registration_url
              ? <p className="tls-type-small text-white/45" data-testid="event-external-no-seats">Externer Anmeldelink: Plätze und Warteliste führt die andere Seite.</p>
              : <TextField label="Max. Teilnehmer" type="number" min={1} value={form.max_participants} onChange={(v) => set("max_participants", v)} hint="Leer = unbegrenzt." testId="event-max-participants" />}
          </FormSection>
          {/* Dienstplan (#2635): eigener Bereich am Event mit eigener Seite - hier nur Stand und Weg dorthin. */}
          {!isNew && event?.id ? (
            <FormSection title="Dienstplan" accent={ACCENT} testId="event-section-duty">
              <EventDutySection eventId={event.id} />
            </FormSection>
          ) : null}
          <DistributeBox kind="event" itemId={event?.id} title={event?.name}>
            <DiscordPreview kind="event" item={usesDays ? { ...form, days: formToDays(daysForm) } : form} skip={form.discord_skip} onSkipChange={(value) => set("discord_skip", value)} />
          </DistributeBox>
          <SharePreviewToggle visibility={form.visibility} checked={form.share_preview} onChange={(value) => set("share_preview", value)} />
          {!isNew && (
            <AccessLinksPanel targetType="event" targetId={event.id} allowRegister={form.has_registration} />
          )}
        </>
      )}
      actions={<FormActions accent={ACCENT} saving={saving} submitTestId="event-save" cancelTo="/admin/events" />}
    >
      <FormSection title="Das Event" accent={ACCENT}>
        <FormGrid>
          <TextField label="Name" value={form.name} onChange={(v) => { set("name", v); if (isNew && !form.slug) set("slug", slugFrom(v)); }} testId="event-name" required />
          <TextField label="Slug" value={form.slug} onChange={(v) => set("slug", slugFrom(v))} testId="event-slug" required />
        </FormGrid>
        <FieldLabel label="Beschreibung">
          <MarkdownEditor value={form.description} onChange={(v) => set("description", v)} rows={5} testId="event-description" />
        </FieldLabel>
        {descriptionEchoesTitle(form.name, form.description) ? (
          <p className="tls-type-small text-[#FF9F43]" data-testid="event-description-echo">
            Die Beschreibung beginnt mit dem Titel. Auf der Event-Seite steht der Titel schon groß im Kopf – die erste Zeile kann weg.
          </p>
        ) : null}
        <FieldLabel label="Kopfbild (Banner)">
          <ImageUpload value={form.banner_url} onChange={(v) => set("banner_url", v)} testId="event-banner" variant="wide" allowLibrary />
        </FieldLabel>
        <EventBannerFields url={form.banner_url} style={form.banner_style} focusX={form.banner_focus_x} focusY={form.banner_focus_y}
          onChange={(patch) => setForm((current) => ({ ...current, ...patch }))} />
      </FormSection>

      <FormSection title="Gehört zu Event" accent={ACCENT} testId="event-section-parent"
        hint="Zum Beispiel die vereinsinterne LAN nach der öffentlichen Messe: Das Unter-Event bleibt ein eigenes Event mit eigener Sichtbarkeit und Anmeldung. Auf der Seite des Haupt-Events steht es unter „Dazu gehört“ – nur für alle, die es sehen dürfen. Wer kein Mitglied ist, bekommt einen Speziallink des Unter-Events.">
        <EventParentSection value={form.parent_event_id} onChange={(v) => set("parent_event_id", v)} currentId={event?.id || ""}
          savedParent={event?.parent_event || null} subEvents={event?.sub_events || []}
          hiddenSubEvents={event?.hidden_sub_events || 0} parentHidden={Boolean(event?.parent_hidden)} />
      </FormSection>

      <FormSection title="Fakten-Kasten und Highlights" accent={ACCENT} hint="Steht oben auf der Event-Seite: Wann, Wo und Eintritt kommen aus den Feldern hier; „Mitbringen“ und die Highlights pflegst du hier.">
        <EventFactsSection bringText={form.bring_along_text} onBringText={(v) => set("bring_along_text", v)} highlights={highlightsForm} onHighlights={setHighlightsForm} />
      </FormSection>

      <FormSection title="Erinnerung am Tag vorher" accent={ACCENT} testId="event-section-day-before"
        hint="Am Vortag um 17 Uhr bekommen alle Angemeldeten Beginn, Ort, „Mitbringen“ und die Packliste ihrer Spiele – als Glocke, Push oder Mail, wie sie es unter „Turnier-Updates“ eingestellt haben. Je Anmeldung genau einmal.">
        <EventDayBeforeSection value={dayBeforeForm} onChange={setDayBeforeForm} available={dayBeforeAvailable(form)} />
      </FormSection>

      <FormSection title={eventMode === "online" ? "Veranstalter" : "Ort und Veranstalter"} accent={ACCENT}>
        {/* Online braucht es weder Ort noch Adresse noch Karte (#2111, W3). */}
        {eventMode === "online" && <p className="tls-type-small text-white/45" data-testid="event-online-no-place">Online-Event – Ort, Adresse und Karte entfallen.</p>}
        {eventMode !== "online" && !usesPlans && (
          <EventLocationsSection value={locationsForm} onChange={setLocationsForm} sites={sites}
            onAction={isNew ? null : (action, site, plan = null) => setSiteAction({ action, site, plan })}
            actionsBlocked={otherChanges ? "Erst speichern, dann absagen oder festlegen." : ""}
            confirmDropPlans={(place, index) => confirm({
              title: "Pläne verwerfen?",
              description: `${place.name?.trim() || `Standort ${index + 1}`} wird fix – die eingetragenen Pläne A, B, C sind dann weg. Wirksam wird es mit „Speichern“.`,
              confirmLabel: "Pläne verwerfen",
              cancelLabel: "Pläne behalten",
              tone: "danger",
            })} />
        )}
        {/* Plan A/B/C (#2613): beim Ort, nicht unten angehängt. Mit Plänen ersetzen sie die Ortsfelder. */}
        {eventMode !== "online" && usesPlans && (
          <EventPlacePlansSection value={plansForm} onChange={setPlansForm} saved={placeState.saved} activeKey={placeState.active}
            onSwitch={switchPlan} switching={switching} dirty={plansDirty} history={placeState.history} canSwitch={!isNew}
            onRemoveAll={removeAllPlans} conflict={placeConflict} />
        )}
        {eventMode !== "online" && !usesPlans && !usesLocationList && (
          <div className="flex flex-wrap items-center gap-3">
            {/* Seit #2636 hängen Pläne an einem Standort: Der Ort unten wird Standort 1 mit Plan A, Plan B kommt dazu. */}
            <button type="button" onClick={() => setLocationsForm([{ ...emptyLocation(), start_date: form.start_date, end_date: form.end_date, door_time: form.door_time,
              plans: [planFromLocation({ name: form.location, address: form.address, postal_code: form.postal_code, city: form.city, country: form.country }), emptySitePlan()] }])}
              className="tls-btn tls-btn--quiet inline-flex min-h-11 items-center gap-2 px-3 py-2 rounded-sm tls-type-label" data-testid="event-place-plans-start">
              Ausweichort hinterlegen (Plan B)
            </button>
            <span className="tls-type-small text-quiet">Für Wetter und Schnee: Plan A ist der Ort unten, Plan B, C kommen dazu.</span>
          </div>
        )}
        {/* „Ort“ hieß bisher zweideutig; es ist der Name des Veranstaltungsorts. Die Karte sucht die Adresse (#204). */}
        {eventMode !== "online" && !usesLocationList && !usesPlans && (
          <FormGrid>
            <TextField label="Veranstaltungsort (Name, optional)" value={form.location} onChange={(v) => set("location", v)} placeholder="Vereinsheim, Gemeindesaal Telfs" testId="event-location-name" />
            <TextField label="Adresse" value={form.address} onChange={(v) => set("address", v)} placeholder="Maria-Theresien-Str. 1" />
          </FormGrid>
        )}
        {eventMode !== "online" && !usesLocationList && !usesPlans && (
          <FormGrid cols={3}>
            <TextField label="PLZ" value={form.postal_code} onChange={(v) => set("postal_code", v)} placeholder="6020" />
            <TextField label="Stadt" value={form.city} onChange={(v) => set("city", v)} placeholder="Innsbruck" />
            <TextField label="Land" value={form.country} onChange={(v) => set("country", v)} placeholder="Österreich" />
          </FormGrid>
        )}
        <FormGrid cols={3}>
          <TextField label="Veranstalter" value={form.organizer_name} onChange={(v) => set("organizer_name", v)} placeholder="THE LION SQUAD - eSPORTS oder extern" />
          <TextField label="Veranstalter-Link" value={form.organizer_url} onChange={(v) => set("organizer_url", v)} placeholder="https://…" />
          <TextField label="Kontakt" value={form.contact} onChange={(v) => set("contact", v)} placeholder="Name oder E-Mail" />
        </FormGrid>
        {/* Eintritt beim fremden Veranstalter (#1689): Tickets und Preise macht er - die Seite zeigt das ehrlich und verlinkt
            seinen Shop. Eigene Events nehmen den Preis aus der Abrechnung. */}
        {!form.owned_by_club ? (
          <div className="space-y-3" data-testid="event-external-entry">
            <FormGrid cols={3}>
              <SelectField label="Eintritt beim Veranstalter" value={form.entry_mode} onChange={(v) => set("entry_mode", v)} options={ENTRY_MODE_OPTIONS} testId="event-entry-mode" />
              {form.entry_mode === "paid" ? (
                <TextField label="Preisangabe" value={form.entry_price} onChange={(v) => set("entry_price", v)} placeholder="ab 12 € oder Tageskarte 15 €, Wochenende 25 €" maxLength={80} testId="event-entry-price" />
              ) : null}
              {form.entry_mode !== "unknown" ? (
                <TextField label="Ticket-Link (optional)" value={form.entry_ticket_url} onChange={(v) => set("entry_ticket_url", v)} placeholder="https://…" testId="event-entry-ticket-url" />
              ) : null}
            </FormGrid>
            {form.entry_mode !== "unknown" ? (
              <TextField label="Hinweis zum Eintritt (optional)" value={form.entry_note} onChange={(v) => set("entry_note", v)} placeholder="Kinder bis 6 frei" maxLength={120} testId="event-entry-note" />
            ) : null}
            <p className="tls-type-small text-quiet">Preise in Euro. Der Ticket-Link öffnet den Shop des Veranstalters in einem neuen Tab – nur https.</p>
          </div>
        ) : null}
        {eventMode !== "online" && <CheckField label="Karte anzeigen" checked={form.show_map} onChange={(v) => set("show_map", v)} accent={ACCENT} />}
      </FormSection>

      <FormSection title="Anmeldung" accent={ACCENT}>
        <CheckField label="Registrierung/Anmeldung für dieses Event anzeigen" checked={form.has_registration} onChange={(v) => set("has_registration", v)} accent={ACCENT} testId="event-has-registration" />
        {form.has_registration && (
          <FormGrid>
            <TextField label="Anmeldung öffnet" type="datetime-local" value={form.registration_opens_at} onChange={(v) => set("registration_opens_at", v)} />
            <TextField label="Anmeldung schließt" type="datetime-local" value={form.registration_closes_at} onChange={(v) => set("registration_closes_at", v)} />
            <TextField label="Externer Anmeldelink" value={form.registration_url} onChange={(v) => set("registration_url", v)} placeholder="https://…" />
            {!form.registration_url && (
              <div className="space-y-3 self-end">
                <CheckField label="Begleitpersonen erlauben" checked={form.allow_companions} onChange={(v) => set("allow_companions", v)} accent={ACCENT} />
                {form.allow_companions && (
                  <TextField label="Max. Begleitpersonen pro Anmeldung" type="number" min="0" max="20" value={form.max_companions_per_registration} onChange={(v) => set("max_companions_per_registration", v)} />
                )}
              </div>
            )}
          </FormGrid>
        )}
        {/* Anmeldung im Discord (#885): Vorgabe an; mit externem Link oder Begleitpersonen geht sie nur auf der Website. */}
        {form.has_registration && (
          <CheckField
            label="Anmeldung über Discord erlauben"
            hint={form.registration_url || form.allow_companions
              ? "Gerade ohne Wirkung: mit externem Anmeldelink oder Begleitpersonen geht die Anmeldung nur auf der Website."
              : "Mit verknüpftem Konto über /anmelden oder den Knopf „Anmelden“ unter der Ankündigung – privat, mit denselben Regeln."}
            checked={form.discord_registration}
            onChange={(v) => set("discord_registration", v)}
            accent="#5865F2"
            testId="event-discord-registration"
          />
        )}
        {/* Mindestanzahl bis zu einer Frist (#2614): nur mit der Anmeldung hier - einen externen Link zählt die Website nicht. */}
        {minimumShown && (
          <EventMinimumSection
            value={minimumForm}
            onChange={setMinimumForm}
            minimum={isNew ? null : event.minimum}
            notice={event?.min_registrations_notice?.deadline === event?.min_registrations?.deadline ? event.min_registrations_notice : null}
            allowCompanions={form.allow_companions}
            canCancel={!isNew && event.status !== "cancelled"}
            cancelBlocked={saving || otherChanges}
            onCancel={() => setCancelSheet({ patch: {}, required: Boolean(event?.min_registrations?.count) })}
            accent={ACCENT}
          />
        )}
        {form.has_registration && !form.registration_url && (
          <EventBillingSection value={billingForm} onChange={setBillingForm} canEdit={canFinance} dolibarrConnected={Boolean(meta?.dolibarr_connected)} />
        )}
      </FormSection>

      {/* Abstimmungen (#2612): eigener Abschnitt; was hier passiert, wirkt sofort - nicht erst mit „Speichern“. */}
      {!isNew && event?.id ? (
        <FormSection title="Abstimmungen" accent={ACCENT} testId="event-section-polls"
          hint="Zum Beispiel Rodelbahn A, B oder C. Frist, eine oder mehrere Antworten und wann das Ergebnis zu sehen ist, stellst du je Abstimmung ein.">
          <EventPollsPanel eventId={event.id} sites={sites} plans={(event.place_plans || []).filter((plan) => placeState.saved.some((saved) => saved.key === plan.key))}
            activePlan={placeState.active} onTakeOver={(key, label) => switchPlan(key, label || "den Plan")}
            canNotify={!["draft", "archived", "cancelled"].includes(event.status)} />
        </FormSection>
      ) : null}

      {/* Getränke-Strichliste (#2616): eigener Abschnitt neben den Abstimmungen; wirkt sofort wie diese. */}
      {!isNew && event?.id ? (
        <FormSection title="Getränke-Strichliste" accent={ACCENT} testId="event-section-tally"
          hint="Getränke aus Dolibarr, Striche am Handy oder am Terminal im Vereinsheim, bezahlt wird vor Ort. Hier siehst du die Summen und hakst ab.">
          <EventTallyPanel eventId={event.id} />
        </FormSection>
      ) : null}

      {/* Druck-PDFs (#2781): Flyer und Plakat druckfertig; Bild, Texte und Sponsoren je Event nur für den Druck einstellbar. */}
      {!isNew && event?.id ? (
        <FormSection title="Druck-PDFs" accent={ACCENT} testId="event-section-print" collapsible
          hint="Flyer A6/A5 und Plakat A3/A2 für die Druckerei – mit Bild, Programm, QR-Code zur Anmeldung und Sponsoren, dazu Vorschau und Bildschirm-PDF.">
          <EventPrintTools eventId={event.id} testId="event-print" />
        </FormSection>
      ) : null}

      <FormSection title="Programm" accent={ACCENT}>
        <FieldLabel label="Programm / Tagesablauf">
          <MarkdownEditor
            value={form.program}
            onChange={(v) => set("program", v)}
            rows={8}
            testId="event-program"
            placeholder={"17:00 Einlass\n18:00 LAN-Setup\n19:30 Eröffnungsturnier"}
            helperText="Markdown plus Turnier-/Fast-Lap-Karten. HTML wird nicht roh gerendert."
          />
        </FieldLabel>
        {/* Event als Klammer (#1371): Turniere und Fast Laps werden hier angelegt oder hinzugefügt - nur hier. */}
        <div className="space-y-2">
          <div className="tls-type-label text-white/60">Turniere und Fast Laps</div>
          <EventProgramPanel eventId={event?.id} program={program} failed={programFailed} reload={reloadProgram} onEmbed={insertProgramEmbed} />
        </div>
      </FormSection>

      <FormSection title="Live-Stream (optional)" accent={ROLE_COLORS.live}>
        <CheckField label="Live Stream hinterlegt" checked={form.has_live_stream} onChange={(v) => set("has_live_stream", v)} accent={ROLE_COLORS.live} />
        {form.has_live_stream && (
          <FormGrid>
            <SelectField label="Plattform" value={form.stream_platform || ""} onChange={(v) => set("stream_platform", v)} options={STREAM_PLATFORM_OPTIONS} />
            <TextField label="Stream URL / Channel" value={form.stream_url} onChange={(v) => set("stream_url", v)} placeholder="https://…" />
          </FormGrid>
        )}
      </FormSection>

      <FormSection title="Darstellung und Sponsoren" accent={ACCENT}>
        <FormGrid cols={3}>
          <CheckField label="Teilnehmer öffentlich anzeigen" checked={form.show_participants} onChange={(v) => set("show_participants", v)} accent={ACCENT} />
          <CheckField label="Event von uns" checked={form.owned_by_club} onChange={(v) => set("owned_by_club", v)} accent={ACCENT} />
          <CheckField label="Sponsoren beim Event anzeigen" checked={form.show_sponsors} onChange={(v) => set("show_sponsors", v)} disabled={!form.owned_by_club} accent={ACCENT} />
        </FormGrid>
        {/* Event-Sponsoren (#1371): festgelegt beim Sponsor (Redaktion: bei allen oder bei ausgewählten Events) - hier nur angezeigt. */}
        {form.owned_by_club && form.show_sponsors && (
          <EventSponsorsInfo isNew={isNew} sponsors={program?.sponsors} clearOwn={clearOwnSponsors} onClearOwn={setClearOwnSponsors} />
        )}
        <PartnerPicker partners={partners} value={form.partner_ids} onChange={(v) => set("partner_ids", v)} testPrefix="event-partner" hint="Das Event erscheint auf der Partnerseite unter „Gemeinsam“, und die Eventseite nennt den Partner." />
      </FormSection>

      {/* Rückmeldungen (#1196): was die Eingecheckten nach dem Event sagen - ohne Namen. */}
      {!isNew && event?.id ? (
        <FormSection title="Rückmeldungen" accent={ACCENT}>
          <FeedbackReport kind="event" targetId={event.id} />
        </FormSection>
      ) : null}
    </AdminFormPage>
    {/* Außerhalb des Formulars: das Blatt ist selbst ein Formular. */}
    {siteAction && (
      <EventSiteActionSheet eventId={event.id} action={siteAction.action} site={siteAction.site} plan={siteAction.plan}
        onClose={() => setSiteAction(null)}
        onDone={(data) => {
          const told = data?.notice?.notified;
          const revote = data?.revote?.notified;
          toast.success([data?.dropped ? `${siteAction.site.label} fällt aus.` : "Gespeichert.", told ? `${told === 1 ? "1 Person" : `${told} Personen`} informiert.` : "",
            revote ? `${revote === 1 ? "1 Person stimmt" : `${revote} Personen stimmen`} neu ab.` : ""].filter(Boolean).join(" "));
          setSiteAction(null);
          onReload();
        }} />
    )}
    {cancelSheet && (
      <EventCancelSheet event={event} affected={affectedRegistrations(event)} required={cancelSheet.required} onClose={() => setCancelSheet(null)} onConfirm={confirmCancel}
        defaultReason={event?.minimum?.state === "short" ? event.minimum.proposal || "" : ""} />
    )}
    </>
  );
}

function EventSponsorsInfo({ isNew, sponsors, clearOwn, onClearOwn }) {
  const names = (sponsors?.items || []).map((item) => item.name).filter(Boolean);
  return (
    <div className="border border-white/10 p-3 rounded-sm bg-[#0A0A0A] space-y-2" data-testid="event-sponsors">
      <div className="tls-type-label text-white/60">Event-Sponsoren</div>
      {!isNew && sponsors && (
        <p className="tls-type-small text-white/75" data-testid="event-sponsors-list">
          {names.length ? `Erscheinen beim Event: ${names.join(", ")}.` : "Beim Event erscheinen gerade keine Sponsoren."}
        </p>
      )}
      {sponsors?.own_choice && (
        <CheckField
          label="Alte eigene Auswahl dieses Events aufheben – dann gilt, was beim Sponsor steht"
          checked={clearOwn}
          onChange={onClearOwn}
          accent={ACCENT}
          testId="event-sponsors-clear-own"
        />
      )}
      <p className="tls-type-small text-white/45">
        Welche Sponsoren bei welchem Event erscheinen, legt die Redaktion beim Sponsor fest: bei allen Events oder bei ausgewählten.
      </p>
    </div>
  );
}
