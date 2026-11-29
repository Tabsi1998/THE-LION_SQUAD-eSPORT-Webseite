import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { Check, Download, Megaphone, Minus, Plus, Search, Undo2, UserPlus, Users, X } from "lucide-react";
import { PrintLink } from "@/components/tls/print/PrintLink";
import { toast } from "sonner";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { api, formatApiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import {
  LEAD_FILTERS, MESSAGE_MAX, MESSAGE_TEMPLATES, STATUS_LABELS,
  changeText, companionsText, counterText, filterRows, leadCounts, messagePreview, normalizeName, seatsText, statusQuestion, waitlistHint,
} from "@/lib/eventLead";
import { ShortCaps } from "@/components/tls/ShortCaps";
import { When } from "@/components/tls/When";

// Anmeldungen & Einlass (#1372): /events/<slug>/leitung - nur für die Turnierleitung. An der Tür (Handy): Suchfeld und
// Zähler fest oben, große „Da“-Knöpfe, danach 10 Sekunden „Rückgängig“. Tablet quer und PC: Liste links, Details der
// Person rechts. Nachrücken von der Warteliste prüft der Server (Plätze). „Nachricht an alle“ geht an die Angemeldeten,
// erst nach Bestätigung der Empfängerzahl. „Drucken“ gibt eine schlichte Liste mit Kästchen aus.

const UNDO_SECONDS = 10;
const STATUS_ORDER = ["registered", "checked_in", "waitlist", "no_show", "cancelled"];
const INTERNAL_NOTE_MAX = 1000;

export default function EventLeadPage() {
  const { slug } = useParams();
  const { user } = useAuth();
  const [data, setData] = useState(null);
  const [rows, setRows] = useState([]);
  const [error, setError] = useState(null);
  const [filter, setFilter] = useState("open");
  const [query, setQuery] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [busyId, setBusyId] = useState("");
  const [undo, setUndo] = useState(null);
  const [messageOpen, setMessageOpen] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [walkInOpen, setWalkInOpen] = useState(false);
  const searchRef = useRef(null);
  const confirm = useConfirm();

  const load = useCallback(async () => {
    try {
      const { data: view } = await api.get(`/events/${encodeURIComponent(slug)}/lead`, { params: { filter: "all" } });
      setData(view);
      setRows(view.registrations || []);
      setError(null);
    } catch (err) {
      setError({ status: err.response?.status || 0, detail: formatApiError(err.response?.data?.detail) });
    }
  }, [slug]);

  useEffect(() => { load(); }, [load]);
  useLiveRefresh(load, ["events"], { fallbackMs: 15000 });
  useDocumentTitle(data?.event?.name ? `Anmeldungen & Einlass · ${data.event.name}` : "Anmeldungen & Einlass", "Anmeldungen und Einlass für die Turnierleitung.", { robots: "noindex, nofollow" });

  useEffect(() => {
    if (!undo) return undefined;
    const timer = setTimeout(() => setUndo(null), UNDO_SECONDS * 1000);
    return () => clearTimeout(timer);
  }, [undo]);

  const counts = useMemo(() => leadCounts(rows), [rows]);
  const shown = useMemo(() => filterRows(rows, filter, query), [rows, filter, query]);
  const selected = rows.find((row) => row.id === selectedId) || null;
  const event = data?.event || {};
  const freeHint = useMemo(() => waitlistHint(rows, data?.event?.max_participants), [rows, data?.event?.max_participants]);

  // Jede Änderung über den vorhandenen Weg der Anmeldungen: der Server prüft Plätze, Preis und Belohnung.
  const change = async (row, payload, { offerUndo = false } = {}) => {
    const before = rows;
    setBusyId(row.id);
    setRows((list) => list.map((item) => (item.id === row.id ? { ...item, ...payload } : item)));
    try {
      await api.patch(`/events/${event.id}/registrations/${row.id}`, payload);
      if (payload.status) {
        const sentence = changeText(row, payload.status);
        if (offerUndo) setUndo({ row: { ...row, ...payload }, previous: row.status, sentence });
        else toast.success(sentence);
      }
      if ("internal_note" in payload) toast.success(payload.internal_note ? "Notiz gespeichert." : "Notiz gelöscht.");
      await load();
      return true;
    } catch (err) {
      setRows(before);
      toast.error(formatApiError(err.response?.data?.detail) || "Das hat nicht geklappt.");
      return false;
    } finally {
      setBusyId("");
    }
  };

  // „Storniert“ und „Nicht erschienen“ wirken nach außen (#2127, EV13): erst nach der Rückfrage. Die Auswahl bleibt sonst stehen.
  const changeStatus = async (row, status) => {
    const question = statusQuestion(row, status);
    if (question && !await confirm(question)) return;
    await change(row, { status });
  };

  // Einträge an der Tür (#2127): ohne Konto lassen sie sich nur hier berichtigen oder löschen.
  const renameWalkIn = async (row, name) => {
    setBusyId(row.id);
    try {
      await api.patch(`/events/${event.id}/lead/walk-in/${row.id}`, { display_name: name });
      toast.success("Name geändert.");
      await load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Der Name ließ sich nicht ändern.");
    } finally {
      setBusyId("");
    }
  };
  const deleteWalkIn = async (row) => {
    if (!await confirm({
      title: "Eintrag löschen?",
      description: `„${row.display_name}“ wird samt Notiz gelöscht, der Platz wird frei. Das lässt sich nicht zurückholen.`,
      confirmLabel: "Löschen",
      cancelLabel: "Zurück",
      tone: "danger",
    })) return;
    setBusyId(row.id);
    try {
      await api.delete(`/events/${event.id}/lead/walk-in/${row.id}`);
      toast.success("Eintrag gelöscht.");
      setSelectedId("");
      await load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Der Eintrag ließ sich nicht löschen.");
    } finally {
      setBusyId("");
    }
  };

  // Begleitpersonen mit Namen (#2615): einzeln entfernen - Link und Stimme enden, der Platz wird frei.
  const removeCompanion = async (row, companion) => {
    if (!await confirm({
      title: "Begleitung entfernen?",
      description: `„${companion.name}“ wird aus der Anmeldung von ${row.display_name} entfernt. Ihr persönlicher Link gilt danach nicht mehr.`,
      confirmLabel: "Entfernen",
      cancelLabel: "Zurück",
      tone: "danger",
    })) return;
    setBusyId(row.id);
    try {
      await api.delete(`/events/${event.id}/registrations/${row.id}/companions/${companion.id}`);
      toast.success("Begleitung entfernt.");
      await load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Begleitung ließ sich nicht entfernen.");
    } finally {
      setBusyId("");
    }
  };

  // An der Tür (#2615, Review 11): eine Begleitung nachtragen - Name Pflicht, Plätze und Preis wie bei der Person selbst.
  const addCompanion = async (row, name) => {
    setBusyId(row.id);
    try {
      await api.post(`/events/${event.id}/registrations/${row.id}/companions`, { name });
      toast.success("Begleitung eingetragen.");
      await load();
      return true;
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Begleitung ließ sich nicht eintragen.");
      return false;
    } finally {
      setBusyId("");
    }
  };
  // Verknüpfung mit einem Konto lösen (Review 3): das Konto sieht das Event danach nicht mehr.
  const unlinkCompanion = async (row, companion) => {
    if (!await confirm({
      title: "Verknüpfung lösen?",
      description: `Das Konto, das den Link von „${companion.name}“ verknüpft hat, sieht das Event danach nicht mehr. Die Begleitung braucht einen neuen Link.`,
      confirmLabel: "Lösen",
      cancelLabel: "Zurück",
      tone: "danger",
    })) return;
    setBusyId(row.id);
    try {
      await api.delete(`/events/${event.id}/registrations/${row.id}/companions/${companion.id}/account`);
      toast.success("Verknüpfung gelöst.");
      await load();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Verknüpfung ließ sich nicht lösen.");
    } finally {
      setBusyId("");
    }
  };

  const exportCsv = async () => {
    setExporting(true);
    try {
      const { data: file } = await api.get(`/events/${encodeURIComponent(event.slug || slug)}/lead/export.csv`, { params: { filter }, responseType: "blob" });
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = `anmeldungen-${event.slug || slug}.csv`;
      link.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error("Die Liste ließ sich nicht herunterladen.");
    } finally {
      setExporting(false);
    }
  };

  const checkIn = async (row) => {
    await change(row, { status: "checked_in" }, { offerUndo: true });
    // An der Tür geht es mit dem nächsten Namen weiter.
    setQuery("");
    searchRef.current?.focus?.();
  };
  const undoLast = async () => {
    if (!undo) return;
    const { row, previous } = undo;
    setUndo(null);
    await change(row, { status: previous });
  };

  if (error) {
    const eventUrl = `/events/${slug}`;
    return (
      <PublicLayout>
        <section className="max-w-3xl mx-auto px-4 py-16 text-center" data-testid="event-lead-denied">
          <h1 className="tls-type-title"><ShortCaps>Anmeldungen & Einlass</ShortCaps></h1>
          <p className="mt-3 text-white/60">{error.status === 401 || !user ? "Bitte melde dich an – diese Ansicht ist für die Turnierleitung." : error.detail || "Diese Ansicht ist nur für die Turnierleitung."}</p>
          {!user ? <Link to={`/login?next=/events/${slug}/leitung`} className="tls-btn tls-btn--primary mt-6 inline-flex px-4 py-2 rounded-sm tls-type-label">Anmelden</Link> : <Link to={eventUrl} className="tls-btn tls-btn--secondary mt-6 inline-flex px-4 py-2 rounded-sm tls-type-label">Zum Event</Link>}
        </section>
      </PublicLayout>
    );
  }

  return (
    <PublicLayout>
      <section className="max-w-6xl mx-auto px-4 sm:px-6 py-6 pb-28 print:hidden" data-testid="event-lead-page">
        <Breadcrumbs items={[{ label: "Events", to: "/events" }, { label: event.name || "Event", to: `/events/${event.slug || slug}` }, { label: "Anmeldungen & Einlass" }]} className="mb-4" />
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="min-w-0">
            <div className="tls-type-label text-[#29B6E8]">Anmeldungen & Einlass</div>
            <h1 className="mt-1 tls-type-title [overflow-wrap:anywhere]">{event.name || "…"}</h1>
            {event.start_date ? <div className="mt-1 tls-type-small text-white/50"><When value={event.start_date} /></div> : null}
          </div>
          <div className="flex flex-wrap gap-2">
            {data?.can_add_walk_in ? (
              <button type="button" onClick={() => setWalkInOpen(true)} className="tls-btn tls-btn--primary inline-flex min-h-[44px] items-center gap-2 px-4 py-2 rounded-sm tls-type-label" data-testid="event-lead-walkin-open">
                <UserPlus className="w-4 h-4" /> Person an der Tür
              </button>
            ) : null}
            {data?.can_message ? (
              <button type="button" onClick={() => setMessageOpen(true)} className="tls-btn tls-btn--secondary inline-flex min-h-[44px] items-center gap-2 px-4 py-2 rounded-sm tls-type-label" data-testid="event-lead-message-open">
                <Megaphone className="w-4 h-4" /> Nachricht an alle
              </button>
            ) : null}
            {/* Druckansicht (#1283): Liste mit Kästchen, Begleitpersonen, Warteliste, Druckzeit und QR-Code. */}
            <PrintLink scope="event" slug={event.slug || slug} parts="liste" testId="event-lead-print" className="!text-xs !py-2" />
            {/* CSV (#2127, EV16): die Liste des gewählten Filters - nur Name, Status und Plätze. */}
            <button type="button" disabled={exporting} onClick={exportCsv} className="tls-btn tls-btn--secondary inline-flex min-h-[44px] items-center gap-2 px-4 py-2 rounded-sm tls-type-label" data-testid="event-lead-csv">
              <Download className="w-4 h-4" /> CSV
            </button>
          </div>
        </div>

        {/* Fest oben (Handy an der Tür): Zähler, Suche, Filter. */}
        <div className="sticky top-16 md:top-20 z-30 -mx-4 sm:-mx-6 mt-4 border-b border-white/10 bg-[#0A0A0A]/95 px-4 sm:px-6 py-3 backdrop-blur-sm" data-testid="event-lead-bar">
          <div className="flex items-baseline justify-between gap-3">
            <div className="tls-type-section" data-testid="event-lead-counter" aria-live="polite">{counterText(counts)}</div>
            <div className="text-right tls-type-small text-white/50">
              {seatsText(counts) ? <div data-testid="event-lead-seats">{seatsText(counts)}</div> : null}
              {event.max_participants ? <div>{counts.expected_seats} von {event.max_participants} Plätzen vergeben</div> : null}
            </div>
          </div>
          <label className="mt-3 flex items-center gap-2 rounded-sm border border-white/15 bg-[#121212] px-3 focus-within:border-[#29B6E8]">
            <Search className="w-4 h-4 shrink-0 text-white/40" aria-hidden="true" />
            <span className="sr-only">Name suchen</span>
            <input ref={searchRef} type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Name suchen …" autoComplete="off" className="min-h-[48px] w-full bg-transparent text-base text-white outline-none placeholder:text-white/35" data-testid="event-lead-search" />
          </label>
          <div className="mt-3 grid grid-cols-4 gap-1 rounded-sm border border-white/10 bg-white/5 p-1" role="group" aria-label="Filter" data-testid="event-lead-filters">
            {LEAD_FILTERS.map(([key, label]) => (
              <button key={key} type="button" aria-pressed={filter === key} onClick={() => setFilter(key)} className={`min-h-[40px] rounded-sm px-1 tls-type-label ${filter === key ? "bg-[#29B6E8] text-black" : "text-white/60"}`} data-testid={`event-lead-filter-${key}`}>
                {label} ({counts[key] ?? 0})
              </button>
            ))}
          </div>
        </div>

        <div className="mt-4 lg:grid lg:grid-cols-[minmax(0,1fr)_340px] lg:gap-6">
          <div>
            {/* Niemand rückt von selbst nach (#2127, EV6): die Leitung sieht den freien Platz und entscheidet. */}
            {freeHint ? (
              <div className="mb-3 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-ok/35 bg-ok/5 px-4 py-3" role="status" data-testid="event-lead-free-hint">
                <div className="min-w-0">
                  <div className="tls-type-small font-bold text-ok">{freeHint.text}</div>
                  <div className="tls-type-small text-white/60 [overflow-wrap:anywhere]">{freeHint.next}</div>
                </div>
                {filter !== "waitlist" ? (
                  <button type="button" onClick={() => setFilter("waitlist")} className="tls-btn tls-btn--secondary min-h-[44px] shrink-0 px-3 py-2 rounded-sm tls-type-label" data-testid="event-lead-free-open">Zur Warteliste</button>
                ) : null}
              </div>
            ) : null}
            <div className="space-y-2" data-testid="event-lead-list">
              {!data ? <div className="py-10 text-center text-white/40">Wird geladen …</div> : null}
              {data && shown.length === 0 ? (
                <div className="rounded-sm border border-white/10 bg-[#121212] p-6 text-center text-white/50" data-testid="event-lead-empty">
                  {query ? `Niemand mit „${query}“ in dieser Liste.` : filter === "open" && counts.expected ? "Alle sind da." : "Hier steht gerade niemand."}
                </div>
              ) : null}
              {shown.map((row) => (
                <div key={row.id}>
                  <RegistrationRow row={row} busy={busyId === row.id} selected={selectedId === row.id} showStatus={filter === "all"}
                    undoable={undo?.row?.id === row.id}
                    onSelect={() => setSelectedId(selectedId === row.id ? "" : row.id)} onCheckIn={() => checkIn(row)}
                    onUndo={undoLast} onMoveUp={() => change(row, { status: "registered" })} />
                  {selectedId === row.id ? (
                    <div className="lg:hidden mt-1"><Details row={row} event={event} busy={busyId === row.id} onChange={(payload) => change(row, payload)} onStatus={(status) => changeStatus(row, status)} onRename={(name) => renameWalkIn(row, name)} onDelete={() => deleteWalkIn(row)} onRemoveCompanion={(companion) => removeCompanion(row, companion)} onAddCompanion={(name) => addCompanion(row, name)} onUnlinkCompanion={(companion) => unlinkCompanion(row, companion)} /></div>
                  ) : null}
                </div>
              ))}
            </div>
            <MessageLog messages={data?.messages || []} />
          </div>
          <aside className="hidden lg:block" data-testid="event-lead-aside">
            <div className="sticky top-[19rem]">
              {selected ? <Details row={selected} event={event} busy={busyId === selected.id} onChange={(payload) => change(selected, payload)} onStatus={(status) => changeStatus(selected, status)} onRename={(name) => renameWalkIn(selected, name)} onDelete={() => deleteWalkIn(selected)} onRemoveCompanion={(companion) => removeCompanion(selected, companion)} onAddCompanion={(name) => addCompanion(selected, name)} onUnlinkCompanion={(companion) => unlinkCompanion(selected, companion)} onClose={() => setSelectedId("")} /> : (
                <div className="rounded-sm border border-dashed border-white/10 p-6 tls-type-small text-white/45">Tippe auf einen Namen für Details: Begleitpersonen, Notiz und Status.</div>
              )}
            </div>
          </aside>
        </div>
        <p className="mt-6 tls-type-small text-quiet">Jede Änderung steht im Protokoll (wer, wann, was). Mail-Adressen stehen hier nur gekürzt.</p>
      </section>

      {undo ? <UndoBar undo={undo} onUndo={undoLast} /> : null}
      {messageOpen ? <MessageDialog event={event} recipients={data?.message_recipients || 0} onClose={() => setMessageOpen(false)} onSent={load} /> : null}
      {walkInOpen ? <WalkInDialog event={event} rows={rows} onClose={() => setWalkInOpen(false)} onAdded={load} /> : null}
    </PublicLayout>
  );
}

// „Rückgängig“ gibt es nur im 10-Sekunden-Fenster nach dem Einchecken (Codex-Prüfung #1517); danach ändert man den Status
// in den Details der Person.
function RegistrationRow({ row, busy, selected, showStatus, undoable, onSelect, onCheckIn, onUndo, onMoveUp }) {
  const here = row.status === "checked_in";
  const sub = [row.walk_in ? "An der Tür" : "", companionsText(row), row.has_note ? "Notiz" : "", showStatus ? STATUS_LABELS[row.status] || row.status : ""].filter(Boolean).join(" · ");
  return (
    <div className={`flex items-center gap-3 rounded-sm border p-3 ${selected ? "border-[#29B6E8]/60 bg-[#29B6E8]/5" : "border-white/10 bg-[#121212]"}`} data-testid={`event-lead-row-${row.id}`} data-status={row.status}>
      <button type="button" onClick={onSelect} aria-expanded={selected} className="min-w-0 flex-1 text-left" data-testid={`event-lead-name-${row.id}`}>
        <span className="flex items-center gap-2">
          {here ? <Check className="w-4 h-4 shrink-0 text-[color:var(--tls-success)]" aria-label="da" /> : null}
          <span className="tls-wrap block tls-type-body font-bold text-white">{row.display_name}</span>
        </span>
        {sub ? <span className="tls-wrap mt-0.5 block tls-type-small text-white/55">{sub}</span> : null}
      </button>
      {row.status === "registered" ? (
        <button type="button" disabled={busy} onClick={onCheckIn} className="tls-btn tls-btn--primary shrink-0 min-h-[48px] min-w-[84px] px-5 py-2 rounded-sm tls-type-small uppercase tracking-wider font-black" data-testid={`event-lead-checkin-${row.id}`}>Da</button>
      ) : here && undoable ? (
        <button type="button" disabled={busy} onClick={onUndo} className="tls-btn tls-btn--quiet shrink-0 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid={`event-lead-undo-${row.id}`}>Rückgängig</button>
      ) : row.status === "waitlist" ? (
        <button type="button" disabled={busy} onClick={onMoveUp} className="tls-btn tls-btn--secondary shrink-0 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid={`event-lead-moveup-${row.id}`}>Nachrücken</button>
      ) : (
        <span className="shrink-0 tls-type-label text-quiet">{STATUS_LABELS[row.status] || row.status}</span>
      )}
    </div>
  );
}

function WalkInEdit({ row, busy, onRename, onDelete }) {
  const [name, setName] = useState(row.display_name || "");
  useEffect(() => { setName(row.display_name || ""); }, [row.id, row.display_name]);
  const trimmed = name.trim();
  return (
    <div className="mt-4" data-testid="event-lead-walkin-edit">
      <label className="block tls-type-label text-white/50">
        Name
        <input value={name} disabled={busy} onChange={(e) => setName(e.target.value)} maxLength={80} autoComplete="off" className="mt-1 block w-full min-h-[44px] rounded-sm border border-white/10 bg-[#0A0A0A] px-3 text-sm normal-case tracking-normal text-white" data-testid="event-lead-walkin-edit-name" />
      </label>
      <div className="mt-2 flex flex-wrap gap-2">
        {trimmed && trimmed !== row.display_name ? (
          <button type="button" disabled={busy} onClick={() => onRename(trimmed)} className="tls-btn tls-btn--secondary min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="event-lead-walkin-edit-save">Name speichern</button>
        ) : null}
        <button type="button" disabled={busy} onClick={onDelete} className="tls-btn tls-btn--quiet min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="event-lead-walkin-delete">Eintrag löschen</button>
      </div>
    </div>
  );
}

function Details({ row, event, busy, onChange, onStatus, onRename, onDelete, onRemoveCompanion, onAddCompanion, onUnlinkCompanion, onClose }) {
  // Mit Namen (#2615) ändert die Leitung nicht die Zahl, sondern trägt einzelne Begleitungen ein oder entfernt sie.
  const named = Array.isArray(row.companions);
  const maxCompanions = event.allow_companions && !named ? event.max_companions_per_registration || 0 : 0;
  const limit = event.allow_companions ? event.max_companions_per_registration || 0 : 0;
  const canAdd = Boolean(onAddCompanion) && !row.walk_in && limit > (row.companion_count || 0) && (named || !row.companion_count);
  const [newName, setNewName] = useState("");
  useEffect(() => { setNewName(""); }, [row.id]);
  const addName = async () => {
    const name = newName.trim();
    if (name && await onAddCompanion(name)) setNewName("");
  };
  // Notizen stehen nicht in der Liste (Codex-Prüfung #1517) - die Detailansicht holt sie je Person.
  const [notes, setNotes] = useState(null);
  // Interne Notiz (#2127, EV15): leer gespeichert löscht sie.
  const [noteDraft, setNoteDraft] = useState("");
  useEffect(() => {
    let alive = true;
    setNotes(null);
    setNoteDraft("");
    if (!row.has_note || !event.id) return undefined;
    api.get(`/events/${event.id}/lead/registrations/${row.id}`)
      .then(({ data }) => {
        if (!alive) return;
        setNotes({ note: data.note, internal_note: data.internal_note });
        setNoteDraft(data.internal_note || "");
      })
      .catch(() => { if (alive) setNotes({ error: true }); });
    return () => { alive = false; };
  }, [event.id, row.id, row.has_note]);
  const savedNote = notes?.internal_note || "";
  const noteChanged = noteDraft.trim() !== savedNote.trim();
  const saveNote = async () => {
    const value = noteDraft.trim();
    if (await onChange({ internal_note: value || null })) setNotes((current) => ({ ...current, internal_note: value }));
  };
  return (
    <div className="rounded-sm border border-white/10 bg-[#121212] p-4" data-testid="event-lead-details">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="tls-type-card text-white [overflow-wrap:anywhere]">{row.display_name}</div>
          {row.email_masked ? <div className="tls-type-small text-white/45" data-testid="event-lead-mail">{row.email_masked}</div> : null}
          {row.walk_in ? <div className="tls-type-small text-white/45" data-testid="event-lead-walkin-note">An der Tür eingetragen, ohne Konto und ohne Preis.</div> : null}
        </div>
        {onClose ? (
          <button type="button" onClick={onClose} aria-label="Details schließen" className="tls-btn tls-btn--quiet shrink-0 p-2 rounded-sm"><X className="w-4 h-4" /></button>
        ) : null}
      </div>
      {row.walk_in ? <WalkInEdit row={row} busy={busy} onRename={onRename} onDelete={onDelete} /> : null}
      <dl className="mt-3 space-y-2 tls-type-small">
        <div className="flex items-center justify-between gap-3">
          <dt className="text-white/50">Plätze</dt>
          <dd className="font-bold text-white">{row.seat_count}</dd>
        </div>
        <div className="flex items-center justify-between gap-3">
          <dt className="text-white/50">Begleitpersonen</dt>
          <dd className="flex items-center gap-2">
            {maxCompanions ? (
              <button type="button" aria-label="Eine Begleitperson weniger" disabled={busy || row.companion_count <= 0} onClick={() => onChange({ companion_count: row.companion_count - 1 })} className="tls-btn tls-btn--quiet p-2 rounded-sm" data-testid="event-lead-companions-minus"><Minus className="w-4 h-4" /></button>
            ) : null}
            <span className="min-w-[2ch] text-center font-bold text-white" data-testid="event-lead-companions">{row.companion_count}</span>
            {maxCompanions ? (
              <button type="button" aria-label="Eine Begleitperson mehr" disabled={busy || row.companion_count >= maxCompanions} onClick={() => onChange({ companion_count: row.companion_count + 1 })} className="tls-btn tls-btn--quiet p-2 rounded-sm" data-testid="event-lead-companions-plus"><Plus className="w-4 h-4" /></button>
            ) : null}
          </dd>
        </div>
        {named && row.companions.length ? (
          <ul className="space-y-1.5" data-testid="event-lead-companion-list">
            {row.companions.map((companion) => (
              <li key={companion.id} className="flex items-center justify-between gap-3 rounded-sm border border-white/10 px-3 py-1.5" data-testid={`event-lead-companion-${companion.id}`}>
                <span className="min-w-0 tls-wrap text-white/85">{companion.name}{companion.account_linked ? <span className="block tls-type-small text-white/45">Konto verknüpft</span> : null}</span>
                {companion.account_linked && onUnlinkCompanion ? (
                  <button type="button" disabled={busy} onClick={() => onUnlinkCompanion(companion)} className="tls-btn tls-btn--quiet shrink-0 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid={`event-lead-companion-unlink-${companion.id}`}>Lösen</button>
                ) : null}
                {onRemoveCompanion ? (
                  <button type="button" disabled={busy} onClick={() => onRemoveCompanion(companion)} className="tls-btn tls-btn--quiet shrink-0 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid={`event-lead-companion-remove-${companion.id}`}>Entfernen</button>
                ) : null}
              </li>
            ))}
          </ul>
        ) : null}
        {canAdd ? (
          <div className="flex items-center gap-2" data-testid="event-lead-companion-add">
            <input value={newName} disabled={busy} onChange={(e) => setNewName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); addName(); } }}
              maxLength={80} autoComplete="off" placeholder="Name der Begleitung" aria-label="Name der Begleitung"
              className="min-w-0 flex-1 min-h-[44px] rounded-sm border border-white/10 bg-[#0A0A0A] px-3 text-sm normal-case tracking-normal text-white" data-testid="event-lead-companion-add-name" />
            <button type="button" disabled={busy || !newName.trim()} onClick={addName} className="tls-btn tls-btn--secondary shrink-0 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="event-lead-companion-add-save">Dazu</button>
          </div>
        ) : null}
        {row.has_note && !notes ? <div className="tls-type-small text-quiet">Notiz wird geladen …</div> : null}
        {notes?.error ? <div className="tls-type-small text-warn">Notiz konnte nicht geladen werden.</div> : null}
        {notes?.note ? (
          <div>
            <dt className="text-white/50">Notiz der Person</dt>
            <dd className="mt-0.5 whitespace-pre-line text-white/80 [overflow-wrap:anywhere]">{notes.note}</dd>
          </div>
        ) : null}
      </dl>
      <label className="mt-4 block tls-type-label text-white/50">
        Interne Notiz
        <textarea value={noteDraft} disabled={busy || notes?.error} onChange={(e) => setNoteDraft(e.target.value.slice(0, INTERNAL_NOTE_MAX))} rows={2} className="mt-1 block w-full rounded-sm border border-white/10 bg-[#0A0A0A] p-2 text-sm normal-case tracking-normal text-white" data-testid="event-lead-internal-note" />
      </label>
      {/* Ein Personendatum (Art. 15 DSGVO): nichts versprechen, was die Datenauskunft nicht hält. */}
      <p className="mt-1 tls-type-small text-white/45" data-testid="event-lead-internal-note-hint">Für die Turnierleitung. Die Person sieht sie nicht in der Anmeldung; bei einer Datenauskunft wird sie mitgeliefert.</p>
      {noteChanged ? (
        <button type="button" disabled={busy} onClick={saveNote} className="tls-btn tls-btn--secondary mt-2 min-h-[44px] px-3 py-2 rounded-sm tls-type-label" data-testid="event-lead-internal-note-save">Notiz speichern</button>
      ) : null}
      <label className="mt-4 block tls-type-label text-white/50">
        Status
        <select value={row.status || "registered"} disabled={busy} onChange={(e) => onStatus(e.target.value)} className="mt-1 block w-full min-h-[44px] rounded-sm border border-white/10 bg-[#0A0A0A] px-2 text-sm normal-case tracking-normal text-white" data-testid="event-lead-status">
          {STATUS_ORDER.map((status) => <option key={status} value={status}>{STATUS_LABELS[status]}</option>)}
        </select>
      </label>
      {row.created_at ? <div className="mt-3 tls-type-small text-quiet">Angemeldet am <When value={row.created_at} relative={false} /></div> : null}
    </div>
  );
}

function UndoBar({ undo, onUndo }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-40 px-4 pb-4 pointer-events-none print:hidden" data-testid="event-lead-undo-bar">
      <div className="pointer-events-auto mx-auto flex max-w-xl items-center gap-3 rounded-lg border border-[#29B6E8]/40 bg-[#0F1D23] px-4 py-3 shadow-2xl shadow-black/60" role="status" aria-live="polite">
        <div className="tls-wrap flex-1 tls-type-small text-white/85">{undo.sentence}</div>
        <button type="button" onClick={onUndo} className="tls-btn tls-btn--secondary shrink-0 inline-flex min-h-[44px] items-center gap-2 px-3 py-2 rounded-sm tls-type-label" data-testid="event-lead-undo-last">
          <Undo2 className="w-4 h-4" /> Rückgängig
        </button>
      </div>
    </div>
  );
}

function MessageDialog({ event, recipients, onClose, onSent }) {
  const [text, setText] = useState("");
  const [step, setStep] = useState("write");
  const [sending, setSending] = useState(false);
  const trimmed = text.trim();

  // Escape schließt, Tab bleibt im Dialog, die Liste dahinter ist gesperrt, danach steht der Fokus wieder auf dem Knopf
  // (#2412).
  const dialogRef = useModalBehavior(true, () => onClose());

  const send = async () => {
    setSending(true);
    try {
      const { data } = await api.post(`/events/${event.id}/lead/message`, { text: trimmed, confirm_count: recipients });
      toast.success(`Gesendet an ${data.recipient_count} ${data.recipient_count === 1 ? "Person" : "Personen"}.`);
      await onSent();
      onClose();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Nachricht ging nicht hinaus.");
      // Hat sich die Zahl geändert, zeigt die Vorschau nach dem Neuladen die neue - und es braucht eine neue Bestätigung.
      setStep("write");
      await onSent();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-end sm:items-center justify-center bg-black/70 p-0 sm:p-4 print:hidden" ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="event-lead-message-title" data-testid="event-lead-message">
      <div className="w-full max-w-lg rounded-t-lg sm:rounded-sm border border-white/10 bg-[#121212] p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="tls-type-label text-[#29B6E8]">Nachricht an alle Angemeldeten</div>
            <h2 id="event-lead-message-title" className="mt-1 tls-type-section [overflow-wrap:anywhere]">{event.name}</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Schließen" className="tls-btn tls-btn--quiet shrink-0 p-2 rounded-sm"><X className="w-4 h-4" /></button>
        </div>
        {step === "write" ? (
          <>
            <div className="mt-4 flex flex-wrap gap-2" data-testid="event-lead-templates">
              {MESSAGE_TEMPLATES.map((template) => (
                <button key={template} type="button" onClick={() => setText(template)} className="tls-btn tls-btn--quiet px-2 py-1 rounded-sm tls-type-small text-left">{template}</button>
              ))}
            </div>
            <label className="mt-4 block tls-type-label text-white/50">
              Text
              <textarea value={text} onChange={(e) => setText(e.target.value.slice(0, MESSAGE_MAX))} rows={4} className="mt-1 block w-full rounded-sm border border-white/10 bg-[#0A0A0A] p-3 text-sm normal-case tracking-normal text-white" data-testid="event-lead-message-text" />
            </label>
            <div className="mt-1 text-right tls-type-small text-quiet">{text.length} / {MESSAGE_MAX}</div>
            <p className="mt-2 flex items-start gap-2 tls-type-small text-white/70" data-testid="event-lead-message-preview"><Users className="mt-0.5 w-4 h-4 shrink-0 text-[#29B6E8]" /> {messagePreview(recipients)}</p>
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={onClose} className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm tls-type-label">Abbrechen</button>
              <button type="button" disabled={!trimmed || !recipients} onClick={() => setStep("confirm")} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label" data-testid="event-lead-message-next">Weiter</button>
            </div>
          </>
        ) : (
          <>
            <p className="mt-4 tls-type-small text-white/80" data-testid="event-lead-message-confirm">Wirklich an <strong>{recipients} {recipients === 1 ? "Person" : "Personen"}</strong> senden? Das lässt sich nicht zurückholen.</p>
            <blockquote className="mt-3 whitespace-pre-line border-l-2 border-[#29B6E8] pl-3 tls-type-small text-white/70 [overflow-wrap:anywhere]">{trimmed}</blockquote>
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" disabled={sending} onClick={() => setStep("write")} className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm tls-type-label">Zurück</button>
              <button type="button" disabled={sending} onClick={send} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label" data-testid="event-lead-message-send">{sending ? "Wird gesendet …" : `An ${recipients} senden`}</button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

// „Person an der Tür hinzufügen“ (#2127, EV17): nur ein Name, ohne Konto und ohne Preis - die Person ist danach gleich „Da“.
function WalkInDialog({ event, rows, onClose, onAdded }) {
  const [name, setName] = useState("");
  const [companions, setCompanions] = useState(0);
  const [saving, setSaving] = useState(false);
  const maxCompanions = event.allow_companions ? event.max_companions_per_registration || 0 : 0;
  const trimmed = name.trim();
  const twin = rows.find((row) => normalizeName(row.display_name) === normalizeName(trimmed) && trimmed);

  // Escape schließt, Tab bleibt im Dialog, die Liste dahinter ist gesperrt, danach steht der Fokus wieder auf dem Knopf
  // (#2412).
  const dialogRef = useModalBehavior(true, () => onClose());
  // Der Fokus springt gleich ins Namensfeld - erst nach dem Dialog-Hook, damit der sich den Knopf davor merkt (ein
  // `autoFocus` käme ihm zuvor, und der Fokus fände nach dem Schließen nicht zurück).
  const nameRef = useRef(null);
  useEffect(() => { nameRef.current?.focus(); }, []);

  const submit = async (e) => {
    e.preventDefault();
    if (!trimmed || saving) return;
    setSaving(true);
    try {
      const { data } = await api.post(`/events/${event.id}/lead/walk-in`, { display_name: trimmed, companion_count: Number(companions) || 0 });
      toast.success(`${data.display_name} ist da.`);
      await onAdded();
      onClose();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Die Person ließ sich nicht eintragen.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-[60] flex items-end sm:items-center justify-center bg-black/70 p-0 sm:p-4 print:hidden" ref={dialogRef} role="dialog" aria-modal="true" aria-labelledby="event-lead-walkin-title" data-testid="event-lead-walkin">
      <form onSubmit={submit} className="w-full max-w-lg rounded-t-lg sm:rounded-sm border border-white/10 bg-[#121212] p-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="tls-type-small font-bold text-[#29B6E8]">Person an der Tür hinzufügen</div>
            <h2 id="event-lead-walkin-title" className="mt-1 tls-type-section [overflow-wrap:anywhere]">{event.name}</h2>
          </div>
          <button type="button" onClick={onClose} aria-label="Schließen" className="tls-btn tls-btn--quiet shrink-0 p-2 rounded-sm"><X className="w-4 h-4" /></button>
        </div>
        <p className="mt-3 tls-type-body text-white/65">Ohne Konto und ohne Preis. Die Person ist danach gleich „Da“, belegt einen Platz und steht im Protokoll. Öffentlich steht ihr Name nicht.</p>
        <label className="mt-4 block tls-type-label text-white/50">
          Name
          <input value={name} onChange={(e) => setName(e.target.value)} ref={nameRef} maxLength={80} autoComplete="off" className="mt-1 block w-full min-h-[48px] rounded-sm border border-white/10 bg-[#0A0A0A] px-3 text-base normal-case tracking-normal text-white" data-testid="event-lead-walkin-name" />
        </label>
        {twin ? <p className="mt-2 tls-type-small text-warn" data-testid="event-lead-walkin-twin">„{twin.display_name}“ steht schon in der Liste ({STATUS_LABELS[twin.status] || twin.status}). Trotzdem eintragen, wenn es eine andere Person ist.</p> : null}
        {maxCompanions ? (
          <label className="mt-4 block tls-type-label text-white/50">
            Begleitpersonen
            <input type="number" min="0" max={maxCompanions} value={companions} onChange={(e) => setCompanions(e.target.value)} className="mt-1 block w-28 min-h-[44px] rounded-sm border border-white/10 bg-[#0A0A0A] px-3 text-sm normal-case tracking-normal text-white" data-testid="event-lead-walkin-companions" />
          </label>
        ) : null}
        <div className="mt-5 flex justify-end gap-2">
          <button type="button" onClick={onClose} className="tls-btn tls-btn--quiet min-h-[44px] px-4 py-2 rounded-sm tls-type-label">Abbrechen</button>
          <button type="submit" disabled={!trimmed || saving} className="tls-btn tls-btn--primary min-h-[44px] px-4 py-2 rounded-sm tls-type-label" data-testid="event-lead-walkin-save">{saving ? "Wird eingetragen …" : "Eintragen"}</button>
        </div>
      </form>
    </div>
  );
}

function MessageLog({ messages }) {
  if (!messages.length) return null;
  return (
    <div className="mt-8" data-testid="event-lead-log">
      <div className="tls-type-label text-quiet">Nachrichten an alle</div>
      <ul className="mt-2 space-y-2">
        {messages.map((message) => (
          <li key={message.id} className="rounded-sm border border-white/10 bg-[#121212] p-3">
            <div className="tls-type-small text-white/45"><When value={message.created_at} /> · {message.actor_name || "Turnierleitung"} · an {message.recipient_count}</div>
            <div className="mt-1 whitespace-pre-line tls-type-small text-white/80 [overflow-wrap:anywhere]">{message.text}</div>
          </li>
        ))}
      </ul>
    </div>
  );
}
