// „Mein Dienst“ (#2635): je Event mit veröffentlichtem eigenem Dienst eine Zeile - wann der nächste Block beginnt, wie viele es
// sind, und „neu“, solange die Person den Stand noch nicht angesehen hat. Führt auf /events/<slug>/dienst.
import { Link } from "react-router-dom";
import { ArrowRight, CalendarClock } from "lucide-react";
import { formatWhen } from "@/lib/datetime";
import { StatusChip } from "@/components/tls/StatusChip";

export function RosterDutyList({ rows }) {
  return (
    <ul className="space-y-2" data-testid="duty-rosters-mine">
      {rows.map((row) => (
        <li key={row.id} data-testid={`duty-roster-${row.id}`}
          className={`rounded-sm border bg-[#121212] p-4 md:flex md:items-center md:gap-4 ${row.unseen ? "border-[#29B6E8]/40" : "border-white/10"}`}>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <CalendarClock className="h-4 w-4 shrink-0 text-white/45" aria-hidden="true" />
              <span className="font-bold text-white tls-wrap">{row.title}</span>
              {row.unseen ? <StatusChip kind="joined" label="Neu für dich" /> : null}
              {row.cancelled ? <StatusChip status="cancelled" /> : null}
            </div>
            <div className="mt-1 tls-type-small text-white/60">
              {row.starts_at ? `Nächster Dienst ${formatWhen(row.starts_at)}` : "Ohne Uhrzeit"}
              {` · ${row.blocks === 1 ? "1 Dienst" : `${row.blocks} Dienste`}`}
              {row.parent ? ` · gehört zu ${row.parent}` : ""}
            </div>
          </div>
          <Link to={row.url} data-testid={`duty-roster-open-${row.id}`}
            className="tls-btn tls-btn--primary mt-3 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-sm px-4 py-2 tls-type-label md:mt-0 md:w-auto">
            Dienstplan ansehen <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
