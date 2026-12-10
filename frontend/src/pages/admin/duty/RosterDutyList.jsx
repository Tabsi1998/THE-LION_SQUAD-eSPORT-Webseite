// „Mein Dienst“ (#2635): je Event mit veröffentlichtem eigenem Dienst eine Zeile - wann der nächste Block beginnt, wie viele es
// sind, und „neu“, solange die Person den Stand noch nicht angesehen hat. Führt auf /events/<slug>/dienst.
import { Link } from "react-router-dom";
import { ArrowRight, CalendarClock, ClipboardCheck, ListChecks } from "lucide-react";
import { formatWhen } from "@/lib/datetime";
import { StatusChip } from "@/components/tls/StatusChip";

/** Schicht-Wünsche (#2718): laufende Abfragen, zu denen die Person eingeladen ist - mit Frist und ob schon geantwortet. */
export function WishDutyList({ rows }) {
  return (
    <ul className="space-y-2" data-testid="duty-wishes-mine">
      {rows.map((row) => (
        <li key={row.id} data-testid={`duty-wishes-${row.id}`}
          className={`rounded-sm border bg-[#121212] p-4 md:flex md:items-center md:gap-4 ${row.answered ? "border-white/10" : "border-brand/40"}`}>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <ListChecks className="h-4 w-4 shrink-0 text-white/45" aria-hidden="true" />
              <span className="font-bold text-white tls-wrap">Schicht-Wünsche · {row.title}</span>
              {row.answered ? <StatusChip kind="done" label="Abgegeben" /> : <StatusChip kind="waiting" label="Offen" />}
            </div>
            <div className="mt-1 tls-type-small text-white/60">
              {row.days === 1 ? "1 Tag" : `${row.days} Tage`} · änderbar bis {formatWhen(Date.parse(row.deadline_at) - 60000, { time: false, relative: false })}
            </div>
          </div>
          <Link to={row.url} data-testid={`duty-wishes-open-${row.id}`}
            className={`tls-btn ${row.answered ? "tls-btn--secondary" : "tls-btn--primary"} mt-3 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-sm px-4 py-2 tls-type-label md:mt-0 md:w-auto`}>
            {row.answered ? "Wünsche ansehen" : "Wünsche abgeben"} <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}

export function RosterDutyList({ rows }) {
  return (
    <ul className="space-y-2" data-testid="duty-rosters-mine">
      {rows.map((row) => (
        <li key={row.id} data-testid={`duty-roster-${row.id}`}
          className={`rounded-sm border bg-[#121212] p-4 md:flex md:items-center md:gap-4 ${row.unseen ? "border-brand/40" : "border-white/10"}`}>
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

/** Ansprechperson eines Bereichs (QA TAB-314): je Event der Weg zu „Geleistet“ - auch ohne eigenen Dienst. */
export function ContactDutyList({ rows }) {
  return (
    <ul className="space-y-2" data-testid="duty-contacts-mine">
      {rows.map((row) => (
        <li key={row.id} data-testid={`duty-contact-${row.id}`}
          className={`rounded-sm border bg-[#121212] p-4 md:flex md:items-center md:gap-4 ${row.open ? "border-brand/40" : "border-white/10"}`}>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <ClipboardCheck className="h-4 w-4 shrink-0 text-white/45" aria-hidden="true" />
              <span className="font-bold text-white tls-wrap">Geleistet · {row.title}</span>
              {row.cancelled ? <StatusChip status="cancelled" /> : null}
            </div>
            <div className="mt-1 tls-type-small text-white/60 tls-wrap">
              {`Ansprechperson für ${(row.areas || []).join(", ")}`}
              {row.open ? ` · ${row.open} offen` : " · nichts offen"}
            </div>
          </div>
          <Link to={row.url} data-testid={`duty-contact-open-${row.id}`}
            className={`tls-btn ${row.open ? "tls-btn--primary" : "tls-btn--secondary"} mt-3 inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-sm px-4 py-2 tls-type-label md:mt-0 md:w-auto`}>
            Geleistet erfassen <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </li>
      ))}
    </ul>
  );
}
