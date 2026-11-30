// Dienstpläne (#2635): der Eingang für Turnierleitung und Vereinsverwaltung - die Events der nächsten Zeit (und der letzten
// 30 Tage) mit dem Stand ihres Dienstplans. Der Plan selbst wohnt am Event (/admin/events/:id/dienstplan); hier findet ihn auch der
// Vorstand, der die Event-Verwaltung nicht hat. Unter-Events stehen mit dem Event, zu dem sie gehören.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, CalendarClock } from "lucide-react";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { StatusChip } from "@/components/tls/StatusChip";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { api, formatRequestError } from "@/lib/api";
import { formatRange, formatWhen } from "@/lib/datetime";

function rosterChip(roster) {
  if (!roster) return { kind: "waiting", label: "Noch kein Plan" };
  if (roster.status !== "published") return { kind: "waiting", label: "Entwurf" };
  if (roster.pending) return { kind: "problem", label: "Änderungen offen" };
  return { kind: "free", label: "Veröffentlicht" };
}

function rosterLine(roster) {
  if (!roster) return "Bereiche anlegen und einteilen.";
  const parts = [`${roster.areas === 1 ? "1 Bereich" : `${roster.areas} Bereiche`}`, `${roster.people === 1 ? "1 Person" : `${roster.people} Personen`}`];
  if (roster.published_at) parts.push(`veröffentlicht ${formatWhen(roster.published_at)}`);
  return parts.join(" · ");
}

export default function AdminDutyRostersPage() {
  const [rows, setRows] = useState(null);
  const [failed, setFailed] = useState("");
  useDocumentTitle("Dienstpläne", "Dienstpläne der Events.", { robots: "noindex, nofollow" });
  useEffect(() => {
    api.get("/admin/duty-rosters").then(({ data }) => setRows(data.events || []))
      .catch((err) => setFailed(formatRequestError(err, "Die Dienstpläne konnten nicht geladen werden.")));
  }, []);

  return (
    <AdminLayout>
      <header className="mb-6 max-w-3xl">
        <h1 className="tls-type-title" data-testid="duty-rosters-title">Dienstpläne</h1>
        <p className="mt-2 text-white/70">
          Je Event Bereiche anlegen, Helfer mit Uhrzeit und Pausen einteilen und veröffentlichen. Eingeteilt werden kann jedes Konto.
        </p>
      </header>
      {failed ? <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-white/75" role="alert">{failed}</p> : null}
      {!rows && !failed ? <p className="tls-type-small text-white/50">Lade Dienstpläne …</p> : null}
      {rows && rows.length === 0 ? (
        <p className="rounded-sm border border-dashed border-white/15 px-5 py-8 text-center text-white/65" data-testid="duty-rosters-empty">
          Gerade steht kein Event an. Sobald eines angelegt ist, lässt sich hier sein Dienstplan bauen.
        </p>
      ) : null}
      {rows && rows.length > 0 ? (
        <ul className="divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212]" data-testid="duty-rosters">
          {rows.map((row) => {
            const chip = rosterChip(row.roster);
            return (
              <li key={row.id}>
                <Link to={`/admin/events/${encodeURIComponent(row.id)}/dienstplan`} data-testid={`duty-rosters-row-${row.id}`}
                  className="flex min-h-11 flex-col gap-2 px-4 py-3 hover:bg-white/[0.03] focus-visible:outline focus-visible:outline-1 focus-visible:outline-[#29B6E8] sm:flex-row sm:items-center sm:justify-between">
                  <span className="min-w-0">
                    <span className="block font-semibold text-white tls-wrap">{row.name}</span>
                    <span className="block tls-type-small text-white/55">
                      {row.start_date ? formatRange(row.start_date, row.end_date || row.start_date) : "Noch ohne Termin"}
                      {row.parent ? ` · gehört zu ${row.parent}` : ""}
                      {row.status === "cancelled" ? " · abgesagt" : ""}
                    </span>
                    <span className="block tls-type-small text-white/45">{rosterLine(row.roster)}</span>
                  </span>
                  <span className="flex shrink-0 flex-wrap items-center gap-3">
                    {row.roster?.schedule_changed ? (
                      <span className="inline-flex items-center gap-1 tls-type-small text-warn"><CalendarClock className="h-4 w-4" aria-hidden="true" /> verschoben</span>
                    ) : null}
                    <StatusChip kind={chip.kind} label={chip.label} />
                    <ArrowRight className="h-4 w-4 text-[#29B6E8]" aria-hidden="true" />
                  </span>
                </Link>
              </li>
            );
          })}
        </ul>
      ) : null}
    </AdminLayout>
  );
}
