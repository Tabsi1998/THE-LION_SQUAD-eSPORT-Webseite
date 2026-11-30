import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Search } from "lucide-react";
import { api } from "@/lib/api";
import { StatusBadge } from "@/components/tls/StatusBadge";
import { When } from "@/components/tls/When";
import { filterParentOptions, parentOptions, subEventLabel } from "@/lib/eventParent";

// „Gehört zu Event“ (#2663): Ein Event hängt an einem anderen - etwa die vereinsinterne LAN an der öffentlichen Messe. Eine
// Ebene: Wer selbst Unter-Events hat, hängt an keinem (dann steht hier die Liste der Unter-Events). Zur Wahl stehen nur andere
// Events, keine Unter-Events und keine archivierten - der Server prüft dasselbe noch einmal. Geht mit „Speichern“.

const NONE = "";

/** Die Wahl in der Maske - mit Suche, eine Zeile je Event. */
export function EventParentSection({ value = NONE, onChange, currentId = "", savedParent = null, subEvents = [] }) {
  const [events, setEvents] = useState(null);
  const [query, setQuery] = useState("");
  const children = Array.isArray(subEvents) ? subEvents : [];
  const isParent = children.length > 0;

  useEffect(() => {
    if (isParent) return undefined;
    let alive = true;
    api.get("/events", { params: { include_drafts: true } })
      .then(({ data }) => { if (alive) setEvents(Array.isArray(data) ? data : data?.items || []); })
      .catch(() => { if (alive) setEvents([]); });
    return () => { alive = false; };
  }, [isParent]);

  if (isParent) return <SubEventList items={children} />;

  const options = parentOptions(events || [], { currentId, selected: value });
  // Das gespeicherte Haupt-Event steht in der Wahl, auch wenn es (noch) nicht in der geladenen Liste ist.
  if (value && savedParent?.id === value && !options.some((item) => item.id === value)) options.unshift(savedParent);
  const rows = filterParentOptions(options, { query, selected: value });
  const chosen = options.find((item) => item.id === value);
  return (
    <div className="space-y-3" data-testid="event-parent">
      <p className="tls-type-small text-white/65 break-words" data-testid="event-parent-current">
        {chosen ? <>Gehört zu <strong className="text-white">{chosen.name}</strong>. Auf dessen Seite steht es unter „Dazu gehört“ – nur für alle, die es sehen dürfen.</>
          : "Gehört zu keinem Event."}
      </p>
      <div className="border border-white/10 rounded-sm bg-[#0A0A0A] p-2 space-y-2">
        {options.length > 5 && (
          <div className="relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-white/35" aria-hidden="true" />
            <input value={query} onChange={(ev) => setQuery(ev.target.value)} placeholder="Event suchen" aria-label="Haupt-Event suchen" data-testid="event-parent-search"
              className="w-full bg-[#121212] border border-white/10 pl-8 pr-2 py-2 rounded-sm tls-type-small focus:outline-none focus:border-[#29B6E8]" />
          </div>
        )}
        <div className="max-h-56 overflow-y-auto space-y-1" role="radiogroup" aria-label="Gehört zu Event">
          <ParentChoice id={NONE} label="Gehört zu keinem Event" checked={!value} onChange={onChange} />
          {events === null && <p className="px-2 py-1 tls-type-small text-white/45">Lade Events …</p>}
          {events !== null && rows.length === 0 && <p className="px-2 py-1 tls-type-small text-white/45">{query ? "Nichts gefunden." : "Kein anderes Event zur Wahl."}</p>}
          {rows.map((item) => (
            <ParentChoice key={item.id} id={item.id} label={item.name} start={item.start_date} status={item.status} checked={value === item.id} onChange={onChange} />
          ))}
        </div>
      </div>
    </div>
  );
}

function ParentChoice({ id, label, start, status, checked, onChange }) {
  return (
    <label className="flex items-center gap-2 tls-type-small hover:bg-white/5 px-2 py-1.5 rounded-sm cursor-pointer min-w-0" data-testid={`event-parent-option-${id || "none"}`}>
      <input type="radio" name="event-parent" checked={checked} onChange={() => onChange(id)} className="accent-[#29B6E8] shrink-0" />
      <span className="min-w-0 flex-1 tls-wrap">{label}</span>
      {start ? <span className="shrink-0 text-white/45"><When value={start} time={false} relative={false} /></span> : null}
      {status === "draft" ? <span className="shrink-0 rounded-sm border border-white/15 px-1.5 tls-type-label text-white/50">Entwurf</span> : null}
    </label>
  );
}

/** Ein Haupt-Event zeigt seine Unter-Events - auch Entwürfe und Abgesagte, die die Seite nicht zeigt. */
function SubEventList({ items }) {
  return (
    <div className="space-y-2" data-testid="event-sub-events-admin">
      <p className="tls-type-small text-white/65">
        Dazu gehören {items.length === 1 ? "1 Event" : `${items.length} Events`}. Die Event-Seite zeigt sie unter „Dazu gehört“ – jeder Person nur,
        was sie sehen darf; Entwürfe und Abgesagte nie. Ein Haupt-Event hängt selbst an keinem anderen.
      </p>
      <ul className="space-y-1">
        {items.map((item) => (
          <li key={item.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-sm bg-white/[0.04] px-3 py-2 min-w-0">
            <Link to={`/admin/events/${encodeURIComponent(item.id)}`} className="min-w-0 flex-1 tls-type-small font-bold text-brand hover:text-white break-words">{item.name}</Link>
            {subEventLabel(item.visibility) ? <span className="tls-type-label text-honor">{subEventLabel(item.visibility)}</span> : null}
            <StatusBadge status={item.status} />
          </li>
        ))}
      </ul>
    </div>
  );
}
