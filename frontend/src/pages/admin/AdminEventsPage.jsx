import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { api, formatRequestError } from "@/lib/api";
import { toastLoadFailed } from "@/lib/loadProblem";
import { eventTypeLabel } from "@/lib/eventTypes";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { downloadCsv, formatAdminDate, normalizeSearch } from "@/lib/adminListTools";
import { sortByNearestDate } from "@/lib/contentSort";
import { toast } from "sonner";
import { Plus, Trash2, Calendar, UserCheck, Search, Download, FileText, Copy } from "lucide-react";
import { CopyItemSheet } from "./CopyItemSheet";
import { formatWhen } from "@/lib/datetime";
import { affectedRegistrations, deleteConfirmText, eventIsOver, visibilityWord } from "@/lib/eventAdmin";
import { ShortCaps } from "@/components/tls/ShortCaps";

// Event-Liste. Anlegen und Bearbeiten sind seit #434 eigene Seiten (`/admin/events/new`,
// `/admin/events/:id`) statt eines Fensters über der Liste - mit Zurück im Browser und Links aus
// dem Dashboard. Die Anmeldungen stehen seit #1372 auf der Arbeitsseite /events/<slug>/leitung (Suche, Einlass,
// Nachricht an alle) - „Anm.“ führt dorthin.
const PAGE_SIZE = 100;

export default function AdminEventsPage() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [list, setList] = useState([]);
  const [total, setTotal] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const pagesRef = useRef(1);
  const [meta, setMeta] = useState({ types: [], statuses: [], visibilities: [] });
  const [creatingRecapId, setCreatingRecapId] = useState(null);
  const [query, setQuery] = useState(searchParams.get("q") || "");
  const [statusFilter, setStatusFilter] = useState(searchParams.get("status") || "");
  const [typeFilter, setTypeFilter] = useState(searchParams.get("type") || "");
  const [visibilityFilter, setVisibilityFilter] = useState(searchParams.get("visibility") || "");
  const confirm = useConfirm();
  const [copying, setCopying] = useState(null);

  // Blättern (#2127, EV19): erst die neuesten, „Weitere laden“ holt die nächsten. Nachladen bei einer Änderung holt dieselbe
  // Menge wie vorher, damit die Liste nicht wieder zusammenschrumpft.
  const load = useCallback(async () => {
    const rows = [];
    let count = 0;
    for (let page = 0; page < pagesRef.current; page += 1) {
      const { data } = await api.get(`/events?include_drafts=true&paged=true&limit=${PAGE_SIZE}&offset=${page * PAGE_SIZE}`);
      const items = Array.isArray(data) ? data : data?.items || [];
      rows.push(...items);
      count = Array.isArray(data) ? items.length : Number(data?.total) || items.length;
      if (!items.length || rows.length >= count) break;
    }
    setList(rows);
    setTotal(count);
  }, []);
  const loadMore = async () => {
    pagesRef.current += 1;
    setLoadingMore(true);
    try {
      await load();
    } catch (err) {
      pagesRef.current -= 1;
      toast.error(formatRequestError(err, "Weitere Events ließen sich nicht laden."));
    } finally {
      setLoadingMore(false);
    }
  };
  useEffect(() => {
    load();
    api.get("/events/meta").then(({ data }) => setMeta(data)).catch(toastLoadFailed("Die Auswahllisten konnten nicht geladen werden."));
  }, [load]);
  useApiInvalidation(load, ["events"]);

  useEffect(() => {
    const nextQuery = searchParams.get("q") || "";
    const nextStatus = searchParams.get("status") || "";
    const nextType = searchParams.get("type") || "";
    const nextVisibility = searchParams.get("visibility") || "";
    if (nextQuery !== query) setQuery(nextQuery);
    if (nextStatus !== statusFilter) setStatusFilter(nextStatus);
    if (nextType !== typeFilter) setTypeFilter(nextType);
    if (nextVisibility !== visibilityFilter) setVisibilityFilter(nextVisibility);
  }, [query, searchParams, statusFilter, typeFilter, visibilityFilter]);

  const updateFilterParams = (patch) => {
    const nextQuery = Object.prototype.hasOwnProperty.call(patch, "q") ? patch.q : query;
    const nextStatus = Object.prototype.hasOwnProperty.call(patch, "status") ? patch.status : statusFilter;
    const nextType = Object.prototype.hasOwnProperty.call(patch, "type") ? patch.type : typeFilter;
    const nextVisibility = Object.prototype.hasOwnProperty.call(patch, "visibility") ? patch.visibility : visibilityFilter;
    setQuery(nextQuery);
    setStatusFilter(nextStatus);
    setTypeFilter(nextType);
    setVisibilityFilter(nextVisibility);
    setSearchParams((current) => {
      const params = new URLSearchParams(current);
      if (nextQuery) params.set("q", nextQuery);
      else params.delete("q");
      if (nextStatus) params.set("status", nextStatus);
      else params.delete("status");
      if (nextType) params.set("type", nextType);
      else params.delete("type");
      if (nextVisibility) params.set("visibility", nextVisibility);
      else params.delete("visibility");
      return params;
    }, { replace: true });
  };

  // Löschen (#2118): mit Anmeldungen geht es erst nach der Absage - der Dialog sagt das und führt zum Formular.
  // Der Server prüft dasselbe (auch Rechnungen und Turniere mit Anmeldungen) und antwortet sonst mit einem Satz.
  const remove = async (event) => {
    if (affectedRegistrations(event)) {
      if (await confirm({
        title: "Erst absagen",
        description: deleteConfirmText(event),
        confirmLabel: "Event bearbeiten",
        cancelLabel: "Schließen",
        tone: "info",
      })) navigate(`/admin/events/${event.id}`);
      return;
    }
    if (!await confirm({
      title: "Event löschen?",
      description: deleteConfirmText(event),
      confirmLabel: "Endgültig löschen",
    })) return;
    try { await api.delete(`/events/${event.id}`); toast.success("Gelöscht."); load(); } catch (err) { toast.error(formatRequestError(err, "Event konnte nicht gelöscht werden.")); }
  };

  const createRecapDraft = async (event) => {
    setCreatingRecapId(event.id);
    try {
      const { data } = await api.post(`/events/${event.id}/recap-draft`);
      toast.success(data.created ? "Rückblick-Entwurf erstellt." : "Rückblick-Entwurf war schon vorhanden.");
      navigate(`/admin/news/${encodeURIComponent(data.post.id)}`);
    } catch (err) {
      toast.error(formatRequestError(err, "Rückblick konnte nicht vorbereitet werden."));
    } finally {
      setCreatingRecapId(null);
    }
  };

  const sortedList = useMemo(() => sortByNearestDate(list), [list]);
  const filteredList = useMemo(() => {
    const needle = normalizeSearch(query);
    return sortedList.filter((event) => {
      if (statusFilter && event.status !== statusFilter) return false;
      if (typeFilter && event.event_type !== typeFilter) return false;
      if (visibilityFilter && event.visibility !== visibilityFilter) return false;
      if (!needle) return true;
      const haystack = normalizeSearch([
        event.name,
        event.slug,
        event.description,
        event.event_type,
        event.status,
        event.visibility,
        event.location,
        event.city,
      ].filter(Boolean).join(" "));
      return haystack.includes(needle);
    });
  }, [query, sortedList, statusFilter, typeFilter, visibilityFilter]);

  const statusOptions = useMemo(() => {
    const rows = (meta.statuses || []).map((item) => [item.k, item.l || item.k]);
    const known = new Set(rows.map(([key]) => key));
    list.forEach((event) => {
      if (event.status && !known.has(event.status)) rows.push([event.status, event.status]);
    });
    return rows;
  }, [list, meta.statuses]);
  const typeOptions = useMemo(() => {
    const rows = (meta.types || []).map((item) => [item.k, item.l || item.k]);
    const known = new Set(rows.map(([key]) => key));
    list.forEach((event) => {
      if (event.event_type && !known.has(event.event_type)) rows.push([event.event_type, event.event_type]);
    });
    return rows;
  }, [list, meta.types]);
  const visibilityOptions = useMemo(() => {
    const rows = (meta.visibilities || []).map((item) => [item.k, item.l || item.k]);
    const known = new Set(rows.map(([key]) => key));
    list.forEach((event) => {
      if (event.visibility && !known.has(event.visibility)) rows.push([event.visibility, event.visibility]);
    });
    return rows;
  }, [list, meta.visibilities]);

  const exportCsv = () => {
    downloadCsv(
      `tls-events-${new Date().toISOString().slice(0, 10)}.csv`,
      ["Name", "Slug", "Typ", "Status", "Sichtbarkeit", "Start", "Ort", "Anmeldungen", "Plätze"],
      filteredList.map((event) => [
        event.name,
        event.slug,
        eventTypeLabel(event.event_type, meta.types),
        meta.statuses.find((status) => status.k === event.status)?.l || event.status,
        visibilityWord(event.visibility, meta.visibilities),
        formatAdminDate(event.start_date),
        [event.location, event.city].filter(Boolean).join(", "),
        event.registration_summary?.registered_count || 0,
        event.max_participants || "",
      ]),
    );
  };

  return (
    <AdminLayout>
      <div className="flex items-center justify-between mb-6 flex-wrap gap-3">
        <div>
          <span className="tls-type-label text-[#9F7AEA]">Vereinsleben</span>
          <h1 className="tls-type-title mt-1"><ShortCaps>Events</ShortCaps></h1>
          <p className="tls-type-small text-white/60 mt-1">Vereinsabende, LAN-Partys, Grillabende, Messen — alles zentral verwaltet.</p>
        </div>
        <Link to="/admin/events/new" data-testid="events-new" className="inline-flex items-center gap-2 px-4 py-2 bg-[#9F7AEA] text-black tls-type-label rounded-sm hover:bg-[#7C5CE0] transition">
          <Plus className="w-3.5 h-3.5" /> Neues Event
        </Link>
      </div>

      {list.length > 0 && (
        <div className="mb-4 rounded-sm border border-white/10 bg-[#121212] p-3">
          <div className="grid grid-cols-1 gap-2 xl:grid-cols-[minmax(16rem,1fr)_12rem_12rem_12rem_auto]">
            <label className="relative block">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-quiet" />
              <input
                value={query}
                onChange={(event) => updateFilterParams({ q: event.target.value })}
                placeholder="Event, Slug, Ort oder Beschreibung suchen"
                data-testid="events-admin-search"
                className="w-full rounded-sm border border-white/10 bg-[#0A0A0A] py-2 pl-9 pr-3 text-sm focus:border-[#9F7AEA] focus:outline-hidden"
              />
            </label>
            <select value={statusFilter} onChange={(event) => updateFilterParams({ status: event.target.value })} data-testid="events-admin-status-filter" className="rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 text-sm">
              <option value="">Alle Status</option>
              {statusOptions.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
            <select value={typeFilter} onChange={(event) => updateFilterParams({ type: event.target.value })} data-testid="events-admin-type-filter" className="rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 text-sm">
              <option value="">Alle Typen</option>
              {typeOptions.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
            <select value={visibilityFilter} onChange={(event) => updateFilterParams({ visibility: event.target.value })} data-testid="events-admin-visibility-filter" className="rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 text-sm">
              <option value="">Alle Sichtbarkeiten</option>
              {visibilityOptions.map(([key, label]) => <option key={key} value={key}>{label}</option>)}
            </select>
            <button
              type="button"
              onClick={exportCsv}
              disabled={filteredList.length === 0}
              className="inline-flex items-center justify-center gap-2 rounded-sm border border-white/15 px-3 py-2 tls-type-label text-white/65 hover:border-[#9F7AEA]/45 hover:text-white disabled:opacity-40"
            >
              <Download className="h-3.5 w-3.5" /> CSV
            </button>
          </div>
          <div className="mt-2 tls-type-small text-white/45" data-testid="events-admin-count">
            {filteredList.length} / {list.length} Events sichtbar
            {total > list.length ? ` – ${total} insgesamt, Suche und Filter gelten für die geladenen` : ""}
          </div>
        </div>
      )}

      {list.length === 0 ? (
        <div className="border border-dashed border-white/15 rounded-sm p-12 text-center text-white/50">
          <Calendar className="w-10 h-10 mx-auto opacity-40 mb-3" />
          <div className="font-bold">Noch keine Events</div>
        </div>
      ) : (
        <>
        {/* Handy (#1373): eine Karte je Event statt der breiten Tabelle - „Rückblick schreiben“ steht in der Karte. */}
        <ul className="md:hidden space-y-3" data-testid="events-admin-cards">
          {filteredList.map((e) => (
            <li key={e.id} className="border border-white/10 rounded-sm bg-[#121212] p-4" data-testid={`event-card-${e.id}`}>
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <div className="font-bold wrap-break-word">{e.name}</div>
                  <div className="mt-1 tls-type-small text-white/55">
                    {[e.start_date ? formatWhen(e.start_date, { time: false }) : "", e.location, meta.statuses.find((s) => s.k === e.status)?.l || e.status].filter(Boolean).join(" · ")}
                  </div>
                  <div className="mt-1 tls-type-small text-white/45">Sichtbar für: {visibilityWord(e.visibility, meta.visibilities)}</div>
                </div>
              </div>
              <div className="mt-3 flex flex-wrap gap-2">
                {eventIsOver(e) && <RecapButton event={e} busy={creatingRecapId === e.id} onClick={() => createRecapDraft(e)} testPrefix="event-card-recap" />}
                {e.has_registration && !e.registration_url && (
                  <button type="button" onClick={() => navigate(`/events/${e.slug || e.id}/leitung`)} data-testid={`event-card-registrations-${e.id}`} className="tls-type-label px-3 py-2 rounded-sm border border-brand/40 text-brand inline-flex items-center gap-1">
                    <UserCheck className="w-3 h-3" /> Anmeldungen
                  </button>
                )}
                <Link to={`/admin/events/${e.id}`} className="inline-flex tls-type-label px-3 py-2 rounded-sm border border-[#9F7AEA]/40 text-[#9F7AEA]">Bearbeiten</Link>
                <button type="button" onClick={() => setCopying(e)} data-testid={`event-card-copy-${e.id}`} className="tls-type-label px-3 py-2 rounded-sm border border-brand/40 text-brand inline-flex items-center gap-1">
                  <Copy className="w-3 h-3" aria-hidden="true" /> Als Vorlage kopieren
                </button>
              </div>
            </li>
          ))}
          {filteredList.length === 0 && <li className="py-10 text-center tls-type-small text-quiet">Keine Events für diesen Filter.</li>}
        </ul>
        <div className="hidden md:block border border-white/10 rounded-sm bg-[#121212] overflow-hidden">
          <div className="tls-swipe pb-0">
            <table className="w-full tls-type-small min-w-[900px]">
              <thead className="bg-[#0A0A0A] tls-type-label text-white/50">
                <tr>
                  <th className="text-left px-4 py-3">Name</th>
                  <th className="text-left px-4 py-3">Typ</th>
                  <th className="text-left px-4 py-3">Status</th>
                  <th className="text-left px-4 py-3">Sichtbar</th>
                  <th className="text-left px-4 py-3">Start</th>
                  <th className="text-left px-4 py-3">Ort</th>
                  <th className="text-left px-4 py-3">Anmeldung</th>
                  <th className="text-right px-4 py-3">Aktion</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {filteredList.map((e) => (
                  <tr key={e.id}>
                    <td className="px-4 py-3"><div className="font-bold">{e.name}</div><div className="tls-type-small text-white/50">/{e.slug}</div></td>
                    <td className="px-4 py-3 tls-type-label text-[#9F7AEA]">{eventTypeLabel(e.event_type, meta.types)}</td>
                    <td className="px-4 py-3 tls-type-label text-white/70">{meta.statuses.find((s) => s.k === e.status)?.l || e.status}</td>
                    <td className="px-4 py-3 tls-type-small text-white/60" data-testid={`event-visibility-${e.id}`}>{visibilityWord(e.visibility, meta.visibilities)}</td>
                    <td className="px-4 py-3 tls-type-small text-white/70">{e.start_date ? formatWhen(e.start_date, { time: false }) : "—"}</td>
                    <td className="px-4 py-3 tls-type-small text-white/55">{e.location || "—"}</td>
                    <td className="px-4 py-3 tls-type-small text-white/65">
                      {/* Externer Anmeldelink (#2127, EV11): die Anmeldungen stehen woanders - keine Plätze, kein „Anm.“. */}
                      {e.has_registration && e.registration_url ? (
                        <span data-testid={`event-external-${e.id}`}>Extern</span>
                      ) : e.has_registration ? (
                        <div>
                          <div className="font-bold text-white">{e.registration_summary?.reserved_seats || 0}{e.max_participants ? `/${e.max_participants}` : ""} Plätze</div>
                          <div className="tls-type-small text-quiet">{e.registration_summary?.registered_count || 0} Anm. · {e.registration_summary?.companion_count || 0} Begleitp.</div>
                          {e.registration_summary?.waitlist_count ? (
                            <div className="tls-type-small text-quiet" data-testid={`event-waitlist-${e.id}`}>
                              {e.registration_summary.waitlist_count} Warteliste{e.registration_summary?.spots_left ? ` · ${e.registration_summary.spots_left} frei` : ""}
                            </div>
                          ) : null}
                        </div>
                      ) : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap items-center justify-end gap-1">
                      {/* Rückblick (#1373): erst wenn das Event vorbei ist - dann als erster Knopf. */}
                      {eventIsOver(e) && <RecapButton event={e} busy={creatingRecapId === e.id} onClick={() => createRecapDraft(e)} />}
                      {e.has_registration && !e.registration_url && (
                        <button onClick={() => navigate(`/events/${e.slug || e.id}/leitung`)} data-testid={`event-registrations-${e.id}`} className="tls-type-label px-3 py-1 rounded-sm border border-brand/40 text-brand hover:bg-brand/10 inline-flex items-center gap-1">
                          <UserCheck className="w-3 h-3" /> Anm.
                        </button>
                      )}
                      <Link to={`/admin/events/${e.id}`} data-testid={`event-edit-${e.id}`} className="inline-flex tls-type-label px-3 py-1 rounded-sm border border-[#9F7AEA]/40 text-[#9F7AEA] hover:bg-[#9F7AEA]/10">Bearbeiten</Link>
                      {/* Als Vorlage kopieren (#1658): fragt Name und Beginn, wahlweise mit Turnieren und Fast Laps. */}
                      <button type="button" onClick={() => setCopying(e)} title="Als Vorlage kopieren" aria-label={`Als Vorlage kopieren: ${e.name}`} data-testid={`event-copy-${e.id}`} className="tls-type-label px-3 py-1 rounded-sm border border-brand/40 text-brand hover:bg-brand/10 inline-flex items-center"><Copy className="w-3 h-3" aria-hidden="true" /></button>
                      <button onClick={() => remove(e)} data-testid={`event-delete-${e.id}`} className="tls-type-label px-3 py-1 rounded-sm border border-live/40 text-live hover:bg-live/10 inline-flex items-center"><Trash2 className="w-3 h-3" /></button>
                      </div>
                    </td>
                  </tr>
                ))}
                {filteredList.length === 0 && (
                  <tr>
                    <td colSpan="8" className="px-4 py-10 text-center tls-type-small text-quiet">Keine Events für diesen Filter.</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
        {total > list.length && (
          <div className="mt-4 text-center">
            <button type="button" onClick={loadMore} disabled={loadingMore} data-testid="events-admin-more" className="tls-btn tls-btn--secondary min-h-[44px] px-4 py-2 rounded-sm tls-type-label">
              {loadingMore ? "Wird geladen …" : `Weitere laden (noch ${total - list.length})`}
            </button>
          </div>
        )}
        </>
      )}
      {copying ? <CopyItemSheet kind="event" item={copying} onClose={() => setCopying(null)} /> : null}
    </AdminLayout>
  );
}

// „Rückblick schreiben“ (#1373): legt den News-Entwurf an (oder öffnet den vorhandenen) - nur bei vergangenen Events.
function RecapButton({ event, busy, onClick, testPrefix = "event-recap" }) {
  return (
    <button type="button" onClick={onClick} disabled={busy} data-testid={`${testPrefix}-${event.id}`}
      className="tls-type-label px-3 py-1 rounded-sm bg-[#9F7AEA] text-black hover:bg-[#7C5CE0] inline-flex items-center gap-1 disabled:opacity-50">
      <FileText className="w-3 h-3" /> {busy ? "…" : "Rückblick schreiben"}
    </button>
  );
}
