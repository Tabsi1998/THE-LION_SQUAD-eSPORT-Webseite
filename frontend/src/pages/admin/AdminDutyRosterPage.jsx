// Dienstplan für Helfer (#2635, Stufe 1): /admin/events/:id/dienstplan - eigener Bereich am Event, nicht unten angehängt.
// Reiter: Plan (Raster Bereiche × Uhrzeit je Event-Tag ab Tablet, Tagesliste am Handy), Bereiche, Hinweise, Vorgaben. Jede Änderung
// nennt den gelesenen Stand; hat inzwischen jemand anderes gespeichert, sagt der Server 409 und die Seite lädt neu. Veröffentlichen
// zeigt vorher die Hinweise und wer was bekommt; danach sammeln sich Änderungen, bis „Änderungen veröffentlichen“.
// Stufe 2: Reiter „Wünsche“ (Änderungswünsche bestätigen oder ablehnen), Pausen-Vorschläge unter „Hinweise“, Vorlagen beim Anlegen
// eines Bereichs und „Drucken“ (Druckansicht je Bereich bzw. Tag).
// Schichten (#2718): Reiter „Schichten“ (Früh, Spät, Nacht … und die Schicht-Wünsche der Helfer); im Plan ein Umschalter zwischen
// Schicht-Raster (Bereich × Schicht, mehrere Personen in einem Schritt) und Uhrzeit-Raster (`?ansicht=`).
// Stufe 4, Teil 1: Reiter „Geleistet“ - nach dem Beginn geleistet bzw. nicht erschienen und die Minuten festhalten.
import { useCallback, useEffect, useId, useMemo, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { ArrowLeft, CalendarClock, Clock, LayoutGrid, Plus, Printer, Send } from "lucide-react";
import { toast } from "sonner";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminTabBar } from "@/components/tls/AdminTabBar";
import { StatusChip } from "@/components/tls/StatusChip";
import { SkeletonDetailHeader, SkeletonLines } from "@/components/tls/Skeleton";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useAuth } from "@/context/AuthContext";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, formatRequestError } from "@/lib/api";
import { formatClock, formatRange } from "@/lib/datetime";
import { dayLabel, dayWindowText, isExtraDay, rosterState } from "@/lib/dutyRoster";
import { CoverageLegend, DutyGrid } from "@/pages/admin/duty/roster/DutyGrid";
import { DutyDayList } from "@/pages/admin/duty/roster/DutyDayList";
import { DutyShiftSheet } from "@/pages/admin/duty/roster/DutyShiftSheet";
import { DutyAreaSheet, DutyAreas } from "@/pages/admin/duty/roster/DutyAreas";
import { BreakSuggestions, DutyPublishSheet, DutyRules, DutyTvSwitch, HintList } from "@/pages/admin/duty/roster/DutyPanels";
import { DutyDecisionSheet, DutyRequests } from "@/pages/admin/duty/roster/DutyRequests";
import { DutyShiftGrid } from "@/pages/admin/duty/roster/DutyShiftGrid";
import { DutyShiftCellSheet } from "@/pages/admin/duty/roster/DutyShiftCellSheet";
import { DutyShiftDefsSheet, DutyShiftsPanel, DutyWishAskSheet } from "@/pages/admin/duty/roster/DutyShiftsPanel";
import { DutyDoneMinutesSheet, DutyDonePanel } from "@/pages/admin/duty/roster/DutyDonePanel";
import { PLAN_MODES, planMode } from "@/lib/dutyShifts";

const TABS = ["plan", "wuensche", "geleistet", "bereiche", "schichten", "hinweise", "vorgaben"];

const STATE_CHIP = { draft: "waiting", published: "free", pending: "problem" };

/**
 * Was „Geprüft“ bestätigt (Review #2635): verschoben, Dienste auf einem anderen Tag (mit Zahl) und „Absage zurückgenommen“ - der
 * Knopf steht da, sobald eines davon offen ist. `null`, wenn nichts zu prüfen ist.
 */
function checkNoticeFor(view) {
  const hints = view?.hints || [];
  const moved = Boolean(view?.roster?.schedule_changed_at);
  const otherDay = hints.filter((hint) => hint.code === "day_changed").length;
  const reinstated = hints.find((hint) => hint.code === "reinstated");
  if (!moved && !otherDay && !reinstated) return null;
  const parts = [];
  if (moved) parts.push("Die Dienste bleiben, wo sie sind. Was jetzt außerhalb liegt, steht unter Hinweise.");
  if (otherDay) parts.push(`${otherDay === 1 ? "1 Dienst liegt" : `${otherDay} Dienste liegen`} jetzt auf einem anderen Tag.`);
  if (reinstated) {
    const count = Number(reinstated.recipients) || 0;
    parts.push(`${count === 1 ? "1 Eingeteilte Person hat" : `${count} Eingeteilte haben`} „Event findet doch statt – dein Dienst gilt wieder“ bekommen.`);
  }
  const title = moved || otherDay ? "Das Event wurde verschoben – Dienstplan prüfen." : "Absage zurückgenommen – Dienstplan prüfen.";
  return { title, text: parts.join(" ") };
}

export default function AdminDutyRosterPage() {
  const { id } = useParams();
  const [params, setParams] = useSearchParams();
  const [view, setView] = useState(null);
  const [failed, setFailed] = useState("");
  const [sheet, setSheet] = useState(null);
  const [busy, setBusy] = useState(false);
  const [flashId, setFlashId] = useState("");
  // Mehrere auf einmal Eingeteilte (#2718) leuchten gestaffelt auf.
  const [flashIds, setFlashIds] = useState([]);
  const [dayDate, setDayDate] = useState("");
  const { can } = useAuth();
  const confirm = useConfirm();
  const idBase = useId();
  const tab = TABS.includes(params.get("tab")) ? params.get("tab") : "plan";
  const [templates, setTemplates] = useState([]);
  const selectTab = (key) => setParams((current) => { const next = new URLSearchParams(current); next.set("tab", key); return next; }, { replace: true });
  const selectMode = (key) => setParams((current) => { const next = new URLSearchParams(current); next.set("ansicht", key); return next; }, { replace: true });

  const load = useCallback(async () => {
    try {
      const { data } = await api.get(`/admin/events/${encodeURIComponent(id)}/duty`);
      setView(data);
      setFailed("");
    } catch (err) {
      setFailed(err?.response?.status === 404 ? "Dieses Event gibt es nicht (mehr)." : formatRequestError(err, "Der Dienstplan konnte nicht geladen werden."));
    }
  }, [id]);
  useEffect(() => { load(); }, [load]);
  // Vorlagen für Bereiche (Stufe 2) - gelten für alle Events. Ohne Antwort gibt es eben keine Auswahl.
  useEffect(() => {
    api.get("/admin/duty-templates").then(({ data }) => setTemplates(data?.templates || []), () => setTemplates([]));
  }, []);
  useDocumentTitle(view ? `Dienstplan · ${view.event.name}` : "Dienstplan", "Dienstplan für Helfer am Event.", { robots: "noindex, nofollow" });

  const days = view?.event?.days || [];
  // Aufbau- und Abbau-Tage (#2635) gehören zum Plan, nicht zum Zeitraum des Events. Ohne Wahl öffnet der erste Event-Tag.
  const eventDays = days.filter((row) => !isExtraDay(row));
  const day = days.find((row) => row.date === dayDate) || eventDays[0] || days[0] || null;
  const shifts = view?.shifts || [];
  const state = rosterState(view);
  const checkNotice = checkNoticeFor(view);

  // Eine Änderung: senden, mit der Antwort weiterarbeiten. 409 heißt: jemand war schneller - neu laden, damit der nächste Versuch passt.
  const run = async (request, success, onData) => {
    setBusy(true);
    try {
      const { data } = await request(view.roster.version);
      const before = new Set(shifts.map((shift) => shift.id));
      const created = (data.shifts || []).find((shift) => !before.has(shift.id));
      setView(data);
      if (created) setFlashId(created.id);
      if (success) toast.success(success);
      onData?.(data);
      return null;
    } catch (err) {
      const message = formatRequestError(err, "Das hat nicht geklappt.");
      if (err?.response?.status === 409 && /jemand anderes/.test(message)) {
        toast.error(message);
        await load();
        return message;
      }
      return message;
    } finally {
      setBusy(false);
    }
  };
  const base = `/admin/events/${encodeURIComponent(id)}/duty`;

  // `pending`: der Block gehört zu „Bestätigen, selbst ändern“ - nach dem Speichern geht es zum nächsten Block bzw. zur Bestätigung.
  const saveShift = async (payload, shift, pending = null) => {
    if (shift) setFlashId(shift.id);
    const error = await run((version) => (shift ? api.patch(`${base}/shifts/${shift.id}`, { ...payload, version }) : api.post(`${base}/shifts`, { ...payload, version })),
      shift ? "Gespeichert." : payload.kind === "break" ? "Pause eingeteilt." : "Eingeteilt.");
    if (!error) {
      if (pending) await finishStep(pending);
      else setSheet(null);
    }
    return error;
  };
  const deleteShift = async (shift, pending = null) => {
    const published = shift.state !== "new";
    if (!await confirm({
      title: shift.kind === "break" ? "Pause entfernen?" : "Dienst entfernen?",
      // Erfasster Dienst eines gelöschten Kontos (QA #2843): niemand bekommt eine Nachricht, aber die Stunden fallen weg.
      description: shift.gone
        ? "Der Dienst gehört zu einem gelöschten Konto. Er verschwindet sofort, seine Stunden zählen dann nicht mehr."
        : published
        ? `${shift.name} bekommt mit „Änderungen veröffentlichen“ die Nachricht, dass der Block entfällt.`
        : "Der Block ist noch nicht veröffentlicht – er verschwindet einfach.",
      confirmLabel: "Entfernen", cancelLabel: "Zurück", tone: "danger",
    })) return;
    const error = await run((version) => api.delete(`${base}/shifts/${shift.id}`, { params: { version } }), "Entfernt.");
    if (error) toast.error(error);
    else if (pending) await finishStep(pending);
    else setSheet(null);
  };
  const saveArea = async (payload, area) => {
    const error = await run((version) => (area ? api.patch(`${base}/areas/${area.id}`, { ...payload, version }) : api.post(`${base}/areas`, { ...payload, version })),
      area ? "Bereich gespeichert." : "Bereich angelegt.", tellRetimed);
    if (!error) setSheet(null);
    return error;
  };
  // Schichten (#2718): neue Zeiten ziehen eingeteilte Dienste mit - das sagt die Seite, und welche Pausen nicht mehr passten.
  function tellRetimed(data) {
    const moved = data?.retimed?.moved || 0;
    const dropped = data?.retimed?.dropped || [];
    const staffing = data?.retimed?.staffing || 0;
    if (moved) toast.info(`${moved === 1 ? "1 Dienst ist" : `${moved} Dienste sind`} mit den neuen Schicht-Zeiten mitgezogen. Mit „Änderungen veröffentlichen“ erfahren es die Eingeteilten.`);
    // Besetzung je Schicht zieht mit (Review #2718, N1) - die Zahlen der Zellen bleiben.
    if (staffing) toast.info(`${staffing === 1 ? "1 Zeitraum der Besetzung ist" : `${staffing} Zeiträume der Besetzung sind`} mit den Schicht-Zeiten mitgezogen.`);
    if (dropped.length) toast.warning(`${dropped.length === 1 ? "Diese Pause passte" : "Diese Pausen passten"} nicht mehr in den Dienst und ${dropped.length === 1 ? "fällt" : "fallen"} weg: ${dropped.join("; ")}.`);
  }
  const saveDefs = async (shifts) => {
    const error = await run((version) => api.put(`${base}/shift-defs`, { version, shifts }), "Schichten gespeichert.", tellRetimed);
    if (!error) setSheet(null);
    return error;
  };
  const saveCell = async (blocks) => {
    const error = await run((version) => api.post(`${base}/shifts/bulk`, { version, blocks }),
      blocks.length === 1 ? "1 Person eingeteilt." : `${blocks.length} Personen eingeteilt.`, (data) => setFlashIds(data.created || []));
    if (!error) setSheet(null);
    return error;
  };
  const askWishes = async (payload) => {
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/shift-wishes`, payload);
      setView(data);
      setSheet(null);
      const invited = data.asked?.invited || 0;
      const longer = data.asked?.extended || 0;
      toast.success(`Abfrage gesendet – ${invited === 1 ? "1 Person ist" : `${invited} Personen sind`} gefragt.`
        + (longer ? ` ${longer === 1 ? "1 Person hat" : `${longer} Personen haben`} jetzt mehr Zeit.` : ""));
      return null;
    } catch (err) {
      return formatRequestError(err, "Die Abfrage konnte nicht gesendet werden.");
    } finally {
      setBusy(false);
    }
  };
  const closeWishes = async () => {
    if (!await confirm({ title: "Abfrage beenden?", description: "Danach lassen sich die Schicht-Wünsche nicht mehr ändern. Die abgegebenen bleiben sichtbar.",
      confirmLabel: "Beenden", cancelLabel: "Zurück" })) return;
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/shift-wishes/close`);
      setView(data);
      toast.success("Abfrage beendet.");
    } catch (err) {
      toast.error(formatRequestError(err, "Das hat nicht geklappt."));
    } finally {
      setBusy(false);
    }
  };
  // Geleistet (Stufe 4): kein Umplanen - ohne Stand, ohne Nachricht. Die Antwort ist der ganze neue Stand.
  const markDone = async (rows, success) => {
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/done`, { rows });
      setView(data);
      toast.success(success);
      return null;
    } catch (err) {
      const message = formatRequestError(err, "Das hat nicht geklappt.");
      if (err?.response?.status === 404) await load();
      return message;
    } finally {
      setBusy(false);
    }
  };
  const markRows = async (rows) => {
    const state = rows[0]?.state;
    const error = await markDone(rows, state === "done" ? "Als geleistet erfasst." : state === "no_show" ? "Als nicht erschienen erfasst." : "Zurückgesetzt.");
    if (error) toast.error(error);
  };
  const markAll = async (ids) => {
    if (!await confirm({ title: `${ids.length === 1 ? "1 Dienst" : `${ids.length} Dienste`} als geleistet erfassen?`,
      description: "Jeweils mit der geplanten Zeit ohne Pausen. Einzelne Zeiten kannst du danach noch ändern.",
      confirmLabel: "Erfassen", cancelLabel: "Zurück" })) return;
    const error = await markDone(ids.map((shiftId) => ({ shift_id: shiftId, state: "done" })),
      ids.length === 1 ? "1 Dienst als geleistet erfasst." : `${ids.length} Dienste als geleistet erfasst.`);
    if (error) toast.error(error);
  };
  const saveDoneMinutes = async (shift, minutes) => {
    const error = await markDone([{ shift_id: shift.id, state: "done", minutes }], "Zeit gespeichert.");
    if (!error) setSheet(null);
    return error;
  };
  const deleteArea = async (area) => {
    if (!await confirm({ title: `Bereich ${area.name} löschen?`, description: "Geht nur, wenn dort niemand mehr eingeteilt ist.", confirmLabel: "Löschen", cancelLabel: "Zurück", tone: "danger" })) return;
    const error = await run((version) => api.delete(`${base}/areas/${area.id}`, { params: { version } }), "Bereich gelöscht.");
    if (error) toast.error(error);
    else setSheet(null);
  };
  const moveArea = async (area, direction) => {
    const error = await run((version) => api.post(`${base}/areas/${area.id}/move`, { version, direction }));
    if (error) toast.error(error);
  };
  const saveRules = async (rules) => {
    const error = await run((version) => api.put(`${base}/rules`, { ...rules, version }), "Vorgaben gespeichert.");
    if (error) toast.error(error);
  };
  const toggleTv = async (enabled) => {
    const error = await run((version) => api.put(`${base}/tv`, { enabled, version }), enabled ? "TV-Ansicht eingeschaltet." : "TV-Ansicht ausgeschaltet.");
    if (error) toast.error(error);
  };
  const scheduleChecked = async () => {
    const error = await run((version) => api.post(`${base}/schedule-checked`, { version }), "Als geprüft vermerkt.");
    if (error) toast.error(error);
  };
  const publish = async () => {
    setBusy(true);
    try {
      const { data } = await api.post(`${base}/publish`, { version: view.roster.version });
      setView(data);
      setSheet(null);
      const told = data.sent?.recipients || 0;
      toast.success(`${data.sent?.first ? "Veröffentlicht" : "Änderungen veröffentlicht"}. ${told === 1 ? "1 Person" : `${told} Personen`} benachrichtigt.`);
    } catch (err) {
      toast.error(formatRequestError(err, "Veröffentlichen hat nicht geklappt."));
      if (err?.response?.status === 409) await load();
    } finally {
      setBusy(false);
    }
  };
  const openHint = (hint) => {
    const shift = shifts.find((row) => (hint.shift_ids || []).includes(row.id));
    if (!shift) return;
    setDayDate(shift.event_day);
    selectTab("plan");
    setSheet({ type: "shift", shift });
  };
  const addBreak = (shift) => {
    // Gibt es für diesen Dienst einen Pausen-Vorschlag (Stufe 2), steht er im Formular - er hält die Mindestbesetzung.
    const suggestion = (view.break_suggestions || []).find((row) => row.shift_id === shift.id);
    if (suggestion) return adjustBreak(suggestion);
    const pause = view.roster.rules?.break_minutes || 30;
    // Sonst: in der Mitte des Dienstes, auf die Viertelstunde - im Formular anpassbar.
    const startMs = Date.parse(shift.start_at) + Math.max(0, Math.floor(shift.minutes / 2 / 15) * 15) * 60000;
    setSheet({ type: "shift", preset: { kind: "break", user_id: shift.user_id, area_id: shift.area_id, event_day: shift.event_day,
      start: formatClock(startMs), end: formatClock(startMs + pause * 60000) } });
    return null;
  };
  const adjustBreak = (row) => {
    setDayDate(row.event_day);
    setSheet({ type: "shift", preset: { kind: "break", user_id: row.user_id, area_id: row.area_id, event_day: row.event_day, start: row.start, end: row.end } });
  };
  const applyBreaks = async (ids) => {
    const error = await run((version) => api.post(`${base}/break-suggestions`, { version, ids }),
      ids.length === 1 ? "Pause eingetragen." : `${ids.length} Pausen eingetragen.`);
    if (error) toast.error(error);
  };

  // Änderungswünsche (Stufe 2): erst das Blatt mit Antwort, dann bestätigen bzw. ablehnen. „Selbst ändern“ öffnet danach den Block
  // mit dem Wunsch vorbefüllt.
  const decide = async (row, action, answer) => {
    if (action === "self") return startSelfChange(row, answer);
    const path = `${base}/requests/${encodeURIComponent(row.id)}/${action === "reject" ? "reject" : "approve"}`;
    const body = action === "reject" ? { answer } : { answer: answer || null, apply: action === "apply" };
    const message = action === "reject" ? "Abgelehnt – die Person ist benachrichtigt."
      : action === "apply" ? "Bestätigt und eingetragen. Mit „Änderungen veröffentlichen“ geht es an alle Betroffenen."
        : "Bestätigt – jetzt den Block ändern.";
    // Passte bei „andere Zeit“ eine Pause nicht mehr in den Dienst, ist sie weggefallen - das muss die Leitung wissen (Review #2635).
    const warnDropped = (data) => {
      const dropped = data?.decided?.dropped || [];
      if (!dropped.length) return;
      toast.warning(`${dropped.length === 1 ? "Diese Pause passte" : "Diese Pausen passten"} nicht mehr in den Dienst und ${dropped.length === 1 ? "fällt" : "fallen"} weg: ${dropped.join("; ")}. Bei Bedarf neu einteilen.`);
    };
    const error = await run((version) => api.post(path, action === "apply" ? { ...body, version } : body), message, warnDropped);
    if (error) return error;
    setSheet(null);
    return null;
  };

  // „Bestätigen, selbst ändern“ (Review #2635, entschieden): Erst öffnet sich der Block, mit dem Wunsch vorbefüllt. Bestätigt und
  // benachrichtigt wird erst nach dem Speichern - schließt die Leitung das Blatt ohne Speichern, bleibt der Wunsch offen. Nie beim Tausch:
  // der geht nur mit „Bestätigen und eintragen“ in einem Schritt.
  const startSelfChange = (row, answer) => {
    if (row.kind === "swap") return "Einen Tausch bitte mit „Bestätigen und eintragen“ bestätigen – beide Dienste wechseln dann in einem Schritt.";
    const own = shifts.find((item) => item.id === row.shift_id);
    if (!own) return "Den Dienst gibt es nicht mehr – bitte ablehnen oder im Plan selbst einteilen.";
    setDayDate(own.event_day);
    setSheet({ type: "shift", shift: own, preset: row.preset || {}, pending: { row, answer } });
    return null;
  };
  const finishStep = async (pending) => {
    const error = await run(() => api.post(`${base}/requests/${encodeURIComponent(pending.row.id)}/approve`, { answer: pending.answer || null, apply: false }),
      "Bestätigt – die Person ist benachrichtigt. Mit „Änderungen veröffentlichen“ geht die Änderung an alle Betroffenen.");
    if (error) toast.error(error);
    setSheet(null);
  };
  const requestNote = (pending) => (pending
    ? `Wunsch von ${pending.row.name}: ${pending.row.wish_text || pending.row.kind_label}. Die Person wird nach dem Speichern benachrichtigt.`
    : "");

  const saveTemplate = async (payload) => {
    // Gleicher Name (ohne Groß- und Kleinschreibung) überschreibt die Vorlage - das fragt die Seite vorher (Review #2635).
    const key = (name) => String(name || "").trim().replace(/\s+/g, " ").toLocaleLowerCase("de");
    const existing = templates.find((row) => key(row.name) === key(payload.name));
    if (existing && !await confirm({ title: `Vorlage „${existing.name}“ ersetzen?`,
      description: "Die vorhandene Vorlage wird mit diesem Bereich überschrieben. Schon angelegte Bereiche bleiben, wie sie sind.",
      confirmLabel: "Ersetzen", cancelLabel: "Zurück" })) return null;
    try {
      const { data } = await api.post("/admin/duty-templates", payload);
      setTemplates(data.templates || []);
      toast.success(data.updated ? `Vorlage „${payload.name}“ aktualisiert.` : `Als Vorlage „${payload.name}“ gespeichert.`);
      return null;
    } catch (err) {
      return formatRequestError(err, "Die Vorlage konnte nicht gespeichert werden.");
    }
  };
  const deleteTemplate = async (template) => {
    if (!await confirm({ title: `Vorlage „${template.name}“ löschen?`, description: "Bereiche, die schon daraus angelegt sind, bleiben, wie sie sind.",
      confirmLabel: "Löschen", cancelLabel: "Zurück", tone: "danger" })) return false;
    try {
      const { data } = await api.delete(`/admin/duty-templates/${encodeURIComponent(template.id)}`);
      setTemplates(data.templates || []);
      toast.success("Vorlage gelöscht.");
      return true;
    } catch (err) {
      toast.error(formatRequestError(err, "Die Vorlage konnte nicht gelöscht werden."));
      return false;
    }
  };

  const tabs = useMemo(() => [
    { key: "plan", label: "Plan" },
    // Wünsche (Stufe 2): die Zahl nennt, was bei der Leitung liegt.
    { key: "wuensche", label: view?.requests_open ? `Wünsche (${view.requests_open})` : "Wünsche" },
    // Geleistet (Stufe 4): die Zahl nennt die begonnenen Dienste, die noch nicht erfasst sind.
    { key: "geleistet", label: view?.done?.open ? `Geleistet (${view.done.open})` : "Geleistet" },
    { key: "bereiche", label: `Bereiche (${view?.roster?.areas?.length || 0})` },
    { key: "schichten", label: view?.roster?.shift_defs?.length ? `Schichten (${view.roster.shift_defs.length})` : "Schichten" },
    { key: "hinweise", label: view?.hints?.length ? `Hinweise (${view.hints.length})` : "Hinweise" },
    { key: "vorgaben", label: "Vorgaben" },
  ], [view]);

  if (failed && !view) {
    return (
      <AdminLayout>
        <div className="rounded-sm border border-dashed border-white/15 p-10 text-center" data-testid="duty-roster-error">
          <p className="font-bold text-white">{failed}</p>
          <p className="mt-2 tls-type-small text-white/60"><Link to="/admin/dienstplaene" className="text-brand hover:underline">Zu den Dienstplänen</Link></p>
        </div>
      </AdminLayout>
    );
  }
  if (!view) {
    return (
      <AdminLayout>
        <div className="max-w-3xl"><SkeletonDetailHeader label="Lade Dienstplan" /><SkeletonLines lines={8} className="mt-8" label="Lade Dienstplan" /></div>
      </AdminLayout>
    );
  }

  const event = view.event;
  const publishLabel = view.pending.first_publish ? "Veröffentlichen" : view.pending.has_changes ? `Änderungen veröffentlichen${view.pending.count ? ` (${view.pending.count})` : ""}` : "Alles veröffentlicht";
  const canPublish = view.pending.first_publish ? shifts.length > 0 : view.pending.has_changes;
  const backTo = can("tournaments") ? `/admin/events/${encodeURIComponent(event.id)}` : "/admin/dienstplaene";

  return (
    <AdminLayout>
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4" data-testid="duty-roster-head">
        <div className="min-w-0">
          <Link to={backTo} className="tls-hit inline-flex items-center gap-1.5 tls-type-small text-white/60 hover:text-white" data-testid="duty-roster-back">
            <ArrowLeft className="h-4 w-4" aria-hidden="true" /> {can("tournaments") ? "Event bearbeiten" : "Dienstpläne"}
          </Link>
          <h1 className="tls-type-title mt-2 tls-wrap" data-testid="duty-roster-title">Dienstplan · {event.name}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-2">
            <StatusChip kind={STATE_CHIP[state.key]} label={state.label} testId="duty-roster-state" />
            <span className="tls-type-small text-white/60">
              {eventDays.length ? formatRange(eventDays[0].start_at, eventDays[eventDays.length - 1].end_at || eventDays[eventDays.length - 1].start_at, { fallback: "" }) : "Noch ohne Termin"}
              {event.parent_event ? ` · gehört zu ${event.parent_event.name}` : ""}
            </span>
          </div>
        </div>
        {/* Am Handy oben Veröffentlichen über die ganze Breite, darunter Drucken; ab Tablet nebeneinander. */}
        <div className="flex w-full flex-col-reverse gap-2 sm:w-auto sm:flex-row sm:items-center">
          {/* Druck (Stufe 2): je Bereich bzw. Tag - die Druckansicht prüft das Recht am Server selbst. */}
          <Link to={`/print/events/${encodeURIComponent(event.slug || event.id)}?teile=dienstplan${(view.roster.shift_defs || []).length ? "&dienst=schicht" : ""}`} data-testid="duty-print"
            className="tls-btn tls-btn--secondary inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-sm px-4 tls-type-label sm:w-auto">
            <Printer className="h-4 w-4" aria-hidden="true" /> Drucken
          </Link>
          <button type="button" onClick={() => setSheet({ type: "publish" })} disabled={busy || !canPublish} data-testid="duty-publish"
            className="tls-btn tls-btn--primary inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-sm px-5 tls-type-label sm:w-auto">
            <Send className="h-4 w-4" aria-hidden="true" /> {publishLabel}
          </button>
        </div>
      </header>

      {checkNotice ? (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-warn/40 bg-warn/10 px-4 py-3" role="status" data-testid="duty-schedule-changed">
          <p className="flex min-w-0 items-start gap-2 text-white">
            <CalendarClock className="mt-0.5 h-5 w-5 shrink-0 text-warn" aria-hidden="true" />
            <span><span className="font-semibold">{checkNotice.title}</span>{" "}
              <span className="text-white/75">{checkNotice.text}</span></span>
          </p>
          <button type="button" onClick={scheduleChecked} disabled={busy} data-testid="duty-schedule-checked"
            className="tls-btn tls-btn--secondary inline-flex min-h-11 items-center rounded-sm px-4 tls-type-label">Geprüft</button>
        </div>
      ) : null}
      {event.status === "cancelled" ? (
        <p className="mb-5 rounded-sm border border-white/15 bg-white/5 px-4 py-3 text-white/80" data-testid="duty-event-cancelled">
          {view.roster.published_version != null
            ? "Das Event ist abgesagt. Alle veröffentlicht Eingeteilten haben „Dienst entfällt – Event abgesagt“ bekommen; der Plan bleibt lesbar."
            : "Das Event ist abgesagt. Der Plan war noch nicht veröffentlicht – niemand wurde benachrichtigt."}
        </p>
      ) : null}

      <AdminTabBar tabs={tabs} active={tab} onSelect={selectTab} idBase={idBase} label="Bereiche des Dienstplans" testPrefix="duty" />
      <div role="tabpanel" id={`${idBase}-panel-${tab}`} aria-labelledby={`${idBase}-tab-${tab}`} data-testid={`duty-panel-${tab}`} className="min-w-0">
        {tab === "plan" && (
          <PlanPanel view={view} day={day} days={days} flashId={flashId} flashIds={flashIds} onDay={setDayDate}
            mode={planMode(params.get("ansicht"), view)} onMode={selectMode}
            onCreate={(preset) => setSheet({ type: "shift", preset })} onEdit={(shift) => setSheet({ type: "shift", shift })}
            onCell={(target) => setSheet({ type: "cell", ...target })}
            onAreas={() => { selectTab("bereiche"); setSheet({ type: "area" }); }} onShifts={() => selectTab("schichten")} />
        )}
        {tab === "schichten" && (
          <DutyShiftsPanel view={view} busy={busy} onEditDefs={() => setSheet({ type: "defs" })} onAskWishes={() => setSheet({ type: "ask" })}
            onCloseWishes={closeWishes} />
        )}
        {tab === "wuensche" && (
          <DutyRequests view={view} busy={busy} onDecide={(row, action) => setSheet({ type: "decide", row, action })} />
        )}
        {tab === "geleistet" && (
          <DutyDonePanel view={view} busy={busy} onMark={markRows} onMarkAll={markAll} onEditMinutes={(shift) => setSheet({ type: "done", shift })} />
        )}
        {tab === "bereiche" && (
          <DutyAreas view={view} busy={busy} onEdit={(area) => setSheet({ type: "area", area })} onCreate={() => setSheet({ type: "area" })} onMove={moveArea} />
        )}
        {tab === "hinweise" && (
          <div className="space-y-5">
            <BreakSuggestions rows={view.break_suggestions || []} busy={busy} onApply={applyBreaks} onAdjust={adjustBreak} />
            <div className="space-y-3">
              <p className="tls-type-small text-white/65">Hinweise sperren nichts. Gesperrt ist nur, wenn eine Person zur selben Zeit zwei Dienste hätte.</p>
              <HintList hints={view.hints} onOpen={openHint} />
            </div>
          </div>
        )}
        {tab === "vorgaben" && (
          <div className="space-y-8">
            <DutyRules key={view.roster.version} view={view} busy={busy} onSave={saveRules} />
            <DutyTvSwitch view={view} busy={busy} onToggle={toggleTv} />
          </div>
        )}
      </div>

      {sheet?.type === "shift" && (
        <DutyShiftSheet key={`${sheet.shift?.id || JSON.stringify(sheet.preset || {})}-${sheet.pending?.row?.id ?? ""}`} view={view} shift={sheet.shift}
          preset={sheet.preset} saving={busy} note={requestNote(sheet.pending)}
          onClose={() => setSheet(null)} onSave={(payload) => saveShift(payload, sheet.shift, sheet.pending)}
          onDelete={(shift) => deleteShift(shift, sheet.pending)} onAddBreak={addBreak} />
      )}
      {sheet?.type === "area" && (
        <DutyAreaSheet view={view} area={sheet.area} saving={busy} templates={templates} onClose={() => setSheet(null)}
          onSave={(payload) => saveArea(payload, sheet.area)} onDelete={deleteArea} onSaveTemplate={saveTemplate} onDeleteTemplate={deleteTemplate} />
      )}
      {sheet?.type === "decide" && (
        <DutyDecisionSheet key={`${sheet.row.id}-${sheet.action}`} row={sheet.row} action={sheet.action} saving={busy} onClose={() => setSheet(null)}
          onSubmit={(answer) => decide(sheet.row, sheet.action, answer)} />
      )}
      {sheet?.type === "publish" && <DutyPublishSheet view={view} saving={busy} onClose={() => setSheet(null)} onPublish={publish} />}
      {sheet?.type === "cell" && (
        <DutyShiftCellSheet key={`${sheet.area.id}-${sheet.shift.id}-${day?.date}`} view={view} day={day} area={sheet.area} shift={sheet.shift}
          cell={sheet.cell} saving={busy} onClose={() => setSheet(null)} onSave={saveCell} />
      )}
      {sheet?.type === "done" && (
        <DutyDoneMinutesSheet key={sheet.shift.id} shift={sheet.shift} saving={busy} onClose={() => setSheet(null)}
          onSave={(minutes) => saveDoneMinutes(sheet.shift, minutes)} />
      )}
      {sheet?.type === "defs" && <DutyShiftDefsSheet view={view} saving={busy} onClose={() => setSheet(null)} onSave={saveDefs} />}
      {sheet?.type === "ask" && <DutyWishAskSheet view={view} saving={busy} onClose={() => setSheet(null)} onSave={askWishes} />}
    </AdminLayout>
  );
}

/** Der Umschalter im Plan (#2718): Schicht-Raster oder Uhrzeit-Raster - eine Gruppe von zwei Knöpfen, der gewählte ist gedrückt. */
function ModeSwitch({ mode, onMode }) {
  const icons = { schichten: LayoutGrid, uhrzeit: Clock };
  return (
    <div className="inline-flex rounded-sm border border-white/10 p-0.5" role="group" aria-label="Ansicht des Plans" data-testid="duty-mode">
      {PLAN_MODES.map((option) => {
        const Icon = icons[option.key];
        const on = mode === option.key;
        return (
          <button key={option.key} type="button" aria-pressed={on} onClick={() => onMode(option.key)} data-testid={`duty-mode-${option.key}`}
            className={`inline-flex min-h-10 items-center gap-1.5 rounded-sm px-3 tls-type-label transition-colors duration-fast ease-tls ${on ? "bg-white/10 text-white" : "text-white/55 hover:text-white"}`}>
            <Icon className="h-4 w-4" aria-hidden="true" /> {option.label}
          </button>
        );
      })}
    </div>
  );
}

function PlanPanel({ view, day, days, flashId, flashIds = [], mode = "uhrzeit", onMode, onDay, onCreate, onEdit, onCell, onAreas, onShifts }) {
  const areas = view.roster.areas || [];
  if (!days.length) {
    return (
      <div className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center" data-testid="duty-no-days">
        <p className="font-semibold text-white">Das Event hat noch keinen Termin</p>
        <p className="mt-1 tls-type-small text-white/60">Erst Beginn und Ende (oder die Tage) am Event eintragen – dann lässt sich einteilen.</p>
      </div>
    );
  }
  if (!areas.length) {
    return (
      <div className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center" data-testid="duty-no-areas">
        <p className="font-semibold text-white">Noch kein Bereich</p>
        <p className="mt-1 tls-type-small text-white/60">Lege zuerst die Bereiche an – zum Beispiel Einlass, Kassa, Bar, Aufbau.</p>
        <button type="button" onClick={onAreas} data-testid="duty-first-area" className="tls-btn tls-btn--primary mt-4 inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
          <Plus className="h-4 w-4" aria-hidden="true" /> Bereich anlegen
        </button>
      </div>
    );
  }
  const dayShifts = view.shifts.filter((shift) => shift.event_day === day.date);
  const showPending = view.roster.published_version != null;
  const peopleToday = new Set(dayShifts.filter((shift) => shift.kind === "duty").map((shift) => shift.user_id)).size;
  const dayHints = (view.hints || []).filter((hint) => hint.event_day === day.date).length;
  return (
    <div className="space-y-4">
      {days.length > 1 && (
        <div className="tls-swipe flex gap-2" role="group" aria-label="Tag des Events" data-testid="duty-days">
          {days.map((row) => (
            <button key={row.date} type="button" onClick={() => onDay(row.date)} aria-pressed={row.date === day.date} data-testid={`duty-day-${row.date}`}
              className={`tls-btn ${row.date === day.date ? "tls-btn--secondary" : "tls-btn--quiet"} inline-flex min-h-11 shrink-0 flex-col items-start justify-center rounded-sm px-3 py-1.5`}>
              <span className="tls-type-label">{dayLabel(row.date)}</span>
              {row.title ? <span className="tls-type-small text-white/55">{row.title}</span> : null}
            </button>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="tls-type-small text-white/70" data-testid="duty-day-summary">
          {dayLabel(day.date)} · {dayWindowText(day)} · {peopleToday === 1 ? "1 Person" : `${peopleToday} Personen`} eingeteilt
          {/* Nur die Hinweise dieses Tages - der Reiter „Hinweise“ zählt alle (Review #2635). */}
          {dayHints ? ` · ${dayHints === 1 ? "1 Hinweis" : `${dayHints} Hinweise`}` : ""}
        </p>
        <div className="flex flex-wrap items-center gap-2">
          <ModeSwitch mode={mode} onMode={onMode} />
          {/* Freie Uhrzeit geht in beiden Ansichten - im Schicht-Raster ist „Einteilen“ an jeder Zelle. */}
          <button type="button" onClick={() => onCreate({ event_day: day.date })} data-testid="duty-add-shift"
            className={`tls-btn ${mode === "schichten" ? "tls-btn--secondary" : "tls-btn--primary"} inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label`}>
            <Plus className="h-4 w-4" aria-hidden="true" /> {mode === "schichten" ? "Freie Uhrzeit" : "Einteilen"}
          </button>
        </div>
      </div>
      {/* Vor dem ersten Veröffentlichen ist alles Entwurf - „noch nicht veröffentlicht“ zählt erst danach als Änderung. */}
      <CoverageLegend showPending={showPending} />
      {mode === "schichten" ? (
        <>
          <DutyShiftGrid view={view} day={{ ...day, label: dayLabel(day.date) }} flashIds={flashIds} showPending={showPending}
            onCell={onCell} onEdit={onEdit} onTimeView={() => onMode("uhrzeit")} />
          {!(view.roster.shift_defs || []).length ? (
            <button type="button" onClick={onShifts} data-testid="duty-to-shifts"
              className="tls-btn tls-btn--primary inline-flex min-h-11 items-center gap-2 rounded-sm px-4 tls-type-label">
              <Plus className="h-4 w-4" aria-hidden="true" /> Schichten anlegen
            </button>
          ) : null}
        </>
      ) : (
        <>
          <div className="hidden md:block">
            <DutyGrid day={{ ...day, label: dayLabel(day.date) }} areas={areas} shifts={view.shifts} coverage={view.coverage} showPending={showPending}
              gridMinutes={view.roster.rules?.grid_minutes || 15} flashId={flashId} onCreate={onCreate} onEdit={onEdit} />
          </div>
          <div className="md:hidden">
            <DutyDayList day={day} areas={areas} shifts={view.shifts} coverage={view.coverage} showPending={showPending} flashId={flashId} onCreate={onCreate} onEdit={onEdit} />
          </div>
        </>
      )}
      {view.removed?.length ? (
        <section className="rounded-sm border border-white/10 bg-[#121212] px-4 py-3" data-testid="duty-removed">
          <h2 className="tls-type-label text-white/70">Entfernt, noch nicht gemeldet</h2>
          <ul className="mt-1 space-y-0.5">
            {view.removed.map((row) => <li key={row.id} className="tls-type-small text-white/60 line-through decoration-white/40 tls-wrap">{row.name} · {row.text}</li>)}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
