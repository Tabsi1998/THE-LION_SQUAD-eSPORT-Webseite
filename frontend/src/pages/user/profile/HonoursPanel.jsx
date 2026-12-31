import { useCallback, useEffect, useState } from "react";
import { Award } from "lucide-react";
import { toast } from "sonner";
import { api, formatApiError } from "@/lib/api";
import { SwitchRow } from "@/pages/user/profile/SwitchRow";
import { formatWhen } from "@/lib/datetime";
import { SkeletonLines } from "@/components/tls/Skeleton";

// Ehrungen aus der Mitgliederakte (#848): alle eigenen Ehrungen mit dem Hinweis, welche der Verein veröffentlichen
// lässt; aufs öffentliche Profil kommen sie nur mit dem eigenen Schalter. Dieselbe Karte zeigt das öffentliche Profil.
// Darunter die eigenen Teilnahmen (#906) - nur für die Person selbst, nie öffentlich.

export function honourDay(day) {
  return day ? formatWhen(String(day).slice(0, 10), { time: false }) : "";
}

/** „14.03.2026 · Wettbewerb · 2,5 Std. · von der Website gemeldet“ */
export function participationLine(row) {
  const hours = typeof row.hours === "number" && row.hours > 0 ? `${String(row.hours).replace(".", ",")} Std.` : "";
  return [honourDay(row.day), row.kind_label, hours, row.source_label].filter(Boolean).join(" · ");
}

/** Neueste zuerst, je Jahr eine Gruppe - so wie Dolibarr sie liefert. */
export function participationsByYear(rows) {
  const groups = [];
  for (const row of rows || []) {
    const year = String(row.day || "").slice(0, 4) || "ohne Datum";
    const last = groups[groups.length - 1];
    if (last && last.year === year) last.rows.push(row);
    else groups.push({ year, rows: [row] });
  }
  return groups;
}

export function HonourCard({ honour, showReach = false }) {
  return (
    <li className="relative overflow-hidden border border-honor/35 rounded-sm bg-gradient-to-br from-honor/10 via-[#121212] to-[#121212] p-4" data-testid="honour-card">
      <div className="flex items-start gap-3">
        <span className="shrink-0 w-10 h-10 rounded-full border border-honor/60 bg-honor/10 grid place-items-center text-honor" aria-hidden="true">
          <Award className="w-5 h-5" />
        </span>
        <div className="min-w-0">
          <div className="tls-type-label text-honor">{honour.kind_label || "Ehrung"}</div>
          <div className="tls-type-card leading-tight text-white">{honour.title}</div>
          {honour.label ? <div className="tls-type-small text-white/65 mt-0.5">{honour.label}</div> : null}
          <div className="tls-type-small text-white/45 mt-1">
            {honour.given_on ? `Verliehen am ${honourDay(honour.given_on)}` : null}
            {honour.years ? ` · ${honour.years} Jahre im Verein` : null}
          </div>
          {showReach ? (
            <div className={`tls-type-small mt-2 ${honour.publishable ? "text-ok" : "text-quiet"}`}>
              {honour.publishable ? "Darf aufs Profil – mit deinem Schalter oben" : "Nur für dich – der Verein gibt sie nicht frei"}
            </div>
          ) : null}
        </div>
      </div>
    </li>
  );
}

function ParticipationsSection({ view }) {
  const groups = participationsByYear(view.participations);
  return (
    <section className="space-y-3" data-testid="participations-panel">
      <div>
        <h2 className="tls-type-section">Meine Teilnahmen</h2>
        <p className="tls-type-body text-white/55 mt-1">
          Was deine Mitgliederakte als Teilnahme führt: Vereinsevents mit Check-in, Turniere, Helferdienste und was der Vorstand einträgt. Nur du siehst das.
        </p>
      </div>
      {view.participations_text ? (
        <p className="tls-type-body text-white/60 border border-white/10 rounded-sm p-4" data-testid="participations-reason">{view.participations_text}</p>
      ) : groups.length ? (
        groups.map((group) => (
          <div key={group.year} className="space-y-1" data-testid={`participations-${group.year}`}>
            <div className="tls-type-label text-white/45">
              {group.year} · {group.rows.length} {group.rows.length === 1 ? "Teilnahme" : "Teilnahmen"}
            </div>
            <ul className="divide-y divide-white/5 border border-white/10 rounded-sm">
              {group.rows.map((row, index) => (
                <li key={`${row.day}-${row.title}-${index}`} className="px-3 py-2" data-testid="participation-row">
                  <div className="tls-type-small font-bold text-white">{row.title}</div>
                  <div className="tls-type-small text-white/45">{participationLine(row)}</div>
                </li>
              ))}
            </ul>
          </div>
        ))
      ) : (
        <p className="tls-type-small text-white/45" data-testid="participations-empty">In deiner Mitgliederakte steht noch keine Teilnahme.</p>
      )}
    </section>
  );
}

export function HonoursPanel() {
  const [view, setView] = useState(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const { data } = await api.get("/me/honours");
      setView(data);
    } catch (err) {
      setView({ available: false, text: formatApiError(err.response?.data?.detail) || "Ehrungen sind gerade nicht lesbar.", honours: [] });
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const toggle = async (on) => {
    setBusy(true);
    try {
      const { data } = await api.put("/me/honours/public", { on });
      setView(data);
      toast.success(on ? "Deine Ehrungen stehen jetzt auf deinem Profil." : "Deine Ehrungen sind nicht mehr öffentlich.");
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail) || "Nicht gespeichert.");
    } finally {
      setBusy(false);
    }
  };

  if (!view) return <SkeletonLines lines={4} label="Lade Ehrungen" testId="honours-loading" />;
  const honours = view.honours || [];
  return (
    <div className="space-y-8">
      <section className="space-y-4" data-testid="honours-panel">
        <div>
          <h2 className="tls-type-section">Meine Ehrungen</h2>
          <p className="tls-type-body text-white/55 mt-1">Ehrenmitgliedschaft, Verdienstnadel, Jubiläum – was der Vorstand in deiner Mitgliederakte als Ehrung einträgt.</p>
        </div>
        {!view.available ? (
          <p className="tls-type-body text-white/60 border border-white/10 rounded-sm p-4" data-testid="honours-reason">{view.text}</p>
        ) : (
          <>
            <SwitchRow
              label="Ehrungen auf meinem öffentlichen Profil zeigen"
              description="Nur Ehrungen, die der Verein veröffentlichen lässt. Aus heißt: Sie stehen nur hier."
              hint={view.public ? `Gerade öffentlich: ${view.shown || 0}` : ""}
              checked={!!view.public}
              onCheckedChange={toggle}
              disabled={busy}
              testId="honours-public"
            />
            {honours.length ? (
              <ul className="grid gap-3 sm:grid-cols-2" data-testid="honours-list">
                {honours.map((honour) => <HonourCard key={`${honour.kind}-${honour.given_on}-${honour.title}`} honour={honour} showReach />)}
              </ul>
            ) : (
              <p className="tls-type-small text-white/45" data-testid="honours-empty">In deiner Mitgliederakte steht noch keine Ehrung.</p>
            )}
          </>
        )}
      </section>
      {view.available ? <ParticipationsSection view={view} /> : null}
    </div>
  );
}
