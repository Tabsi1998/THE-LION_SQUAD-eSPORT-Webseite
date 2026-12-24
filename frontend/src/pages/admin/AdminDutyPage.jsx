// „Mein Dienst“ (#1352): der Eingang für Helfer und Moderation - statt „Kein Zugriff“. Oben die Moderation (nur mit dem
// Bereich), darunter die eigenen Turniere und Fast Laps, heute zuerst, je mit der eigenen Rolle; für die Turnierleitung
// zusätzlich alles, was heute läuft. Die Daten kommen aus dem Server-Dienst „deine Aufgaben“ (`/users/me/duty`), den
// später auch die Startseite je Rolle (#1286) und „Dein Dienst“ auf Home (#1175) nutzen. Captains externer Serien
// (#1749) sehen darunter „Meine Serien“, Zuständige einer Liga (#2203) „Meine Ligen“.
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { DutyList, ModerationDuty } from "@/pages/admin/duty/DutyList";
import { SeriesDutyList } from "@/pages/admin/duty/SeriesDutyList";
import { ContactDutyList, RosterDutyList, WishDutyList } from "@/pages/admin/duty/RosterDutyList";
import { DutyAttention, hasDutyAttention } from "@/pages/admin/duty/DutyAttention";
import { useAuth } from "@/context/AuthContext";
import { hasLeagueStaff, mfaSetupPath, needsSecondFactor } from "@/lib/permissions";
import { capabilityWords } from "@/pages/admin/league/LeagueStaffSheet";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { ShortCaps } from "@/components/tls/ShortCaps";

export default function AdminDutyPage() {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const { user } = useAuth();
  const load = useCallback(() => {
    // Mit den Leitständen je Season (E.4) - die Startseite der Verwaltung fragt ohne, das spart dort alle Quellen der Liga.
    api.get("/users/me/duty", { params: { desks: 1 } })
      .then(({ data: next }) => { setData(next); setFailed(false); })
      .catch(() => setFailed(true));
  }, []);
  useEffect(() => { load(); }, [load]);
  useLiveRefresh(load, ["tournaments"], { fallbackMs: 60000 });

  const assignments = data?.assignments || [];
  const leadToday = data?.lead_today || [];
  const series = data?.series || [];
  const leagues = data?.leagues || [];
  const desks = data?.league_desks || [];
  // Dienstplan (#2635): je Event mit veröffentlichtem eigenem Dienst - auch für Community-Konten ohne Bereich.
  const rosters = data?.rosters || [];
  // Schicht-Wünsche (#2718): laufende Abfragen - auch für Gefragte ohne eingeteilten Dienst.
  const wishes = data?.shift_wishes || [];
  // Ansprechperson eines Bereichs (QA TAB-314): der Weg zu „Geleistet“ - auch ohne eigenen Dienst.
  const contacts = data?.contact_rosters || [];
  const hasRosters = rosters.length > 0 || wishes.length > 0 || contacts.length > 0;
  const leagueDuty = hasLeagueStaff(user);
  const nothing = data && !data.moderation && assignments.length === 0 && leadToday.length === 0 && series.length === 0 && !leagueDuty
    && !hasDutyAttention(data) && !hasRosters;

  return (
    <AdminLayout>
      <div className="mb-6">
        <span className="tls-type-label text-brand">Deine Arbeit</span>
        <h1 className="tls-type-title mt-1" data-testid="duty-heading"><ShortCaps>Mein Dienst</ShortCaps></h1>
        {/* Übungsmodus (#1685): den Turniertag an Testspielern üben - ohne echte Daten. */}
        <p className="mt-2 tls-type-small text-white/70">
          Neu am Turniertag?{" "}
          <Link to="/turniertag/uebung" className="underline hover:text-white" data-testid="duty-practice">Im Übungsturnier üben</Link>
          {" "}– ohne echte Daten, jederzeit auf Anfang.
        </p>
      </div>

      {failed && !data && (
        <p className="rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-white/70" data-testid="duty-error">
          Dein Dienst konnte nicht geladen werden. Versuch es gleich noch einmal.
        </p>
      )}
      {!data && !failed && <p className="tls-type-small text-white/45" data-testid="duty-loading">Lade deinen Dienst …</p>}

      {/* Was die Leitung entscheiden muss (#2194): nach dem Ende noch „Live“, überfällige Liga-Spiele. */}
      {hasDutyAttention(data) && (
        <section className="mb-8" aria-labelledby="duty-attention-heading">
          <h2 id="duty-attention-heading" className="tls-type-section mb-3">Braucht deine Entscheidung</h2>
          <DutyAttention duty={data} />
        </section>
      )}

      {/* Leitstand je Season (E.4, Nr. 152): Hier steht nur die eigene Liste - alles Offene der Season sammelt der Leitstand. */}
      {desks.length > 0 && (
        <section className="mb-8" aria-labelledby="duty-desks-heading" data-testid="duty-desks">
          <h2 id="duty-desks-heading" className="tls-type-section mb-3">Leitstand der Seasons</h2>
          <ul className="divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212]">
            {desks.map((row) => (
              <li key={row.season_id}>
                <Link to={row.url} data-testid={`duty-desk-${row.season_id}`}
                  className="flex min-h-11 items-center justify-between gap-3 px-4 py-3 hover:bg-white/[0.03] focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand">
                  <span className="min-w-0">
                    <span className="block font-semibold text-white [overflow-wrap:anywhere]">{row.league_name} · {row.season_name}</span>
                    <span className="block tls-type-small text-white/55">
                      {row.total ? `${row.mine === 1 ? "1 Aufgabe" : `${row.mine} Aufgaben`} für dich, ${row.total} offen in der Season` : "Alles erledigt"}
                    </span>
                  </span>
                  <span className="inline-flex shrink-0 items-center gap-1 tls-type-label text-brand">
                    Leitstand <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      {hasRosters && (
        <section className="mb-8" aria-labelledby="duty-rosters-heading">
          <h2 id="duty-rosters-heading" className="tls-type-section mb-3">Dienstpläne</h2>
          <div className="space-y-2">
            {wishes.length ? <WishDutyList rows={wishes} /> : null}
            {rosters.length ? <RosterDutyList rows={rosters} /> : null}
            {contacts.length ? <ContactDutyList rows={contacts} /> : null}
          </div>
        </section>
      )}

      {data?.moderation && (
        <section className="mb-8" aria-labelledby="duty-moderation-heading">
          <h2 id="duty-moderation-heading" className="sr-only">Moderation</h2>
          <ModerationDuty moderation={data.moderation} />
        </section>
      )}

      {data && (assignments.length > 0 || (!data.moderation && series.length === 0 && !leagueDuty && !hasRosters)) && (
        <section className="mb-8" aria-labelledby="duty-assignments-heading">
          <h2 id="duty-assignments-heading" className="tls-type-section mb-3">Deine Einsätze</h2>
          {assignments.length > 0 ? (
            <DutyList rows={assignments} testId="duty-assignments" />
          ) : (
            <p className="tls-type-small text-white/50" data-testid="duty-empty">
              {nothing ? "Gerade hast du keinen Einsatz. Sobald dich die Turnierleitung einträgt, steht er hier." : "Gerade hast du keinen eigenen Einsatz."}
            </p>
          )}
        </section>
      )}

      {series.length > 0 && (
        <section className="mb-8" aria-labelledby="duty-series-heading">
          <h2 id="duty-series-heading" className="tls-type-section mb-3">Meine Serien</h2>
          {needsSecondFactor(user) && (
            <p className="mb-3 rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-white/70" data-testid="duty-series-mfa">
              Captains brauchen die Zwei-Faktor-Anmeldung. <Link to={mfaSetupPath("/admin/dienst")} className="underline hover:text-white">Jetzt einrichten</Link>
            </p>
          )}
          <SeriesDutyList rows={series} />
        </section>
      )}

      {leagueDuty && (
        <section className="mb-8" aria-labelledby="duty-leagues-heading" data-testid="duty-leagues">
          <h2 id="duty-leagues-heading" className="tls-type-section mb-3">Meine Ligen</h2>
          {needsSecondFactor(user) ? (
            <p className="mb-3 rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-white/70" data-testid="duty-leagues-mfa">
              Zuständige brauchen die Zwei-Faktor-Anmeldung. <Link to={mfaSetupPath("/admin/dienst")} className="underline hover:text-white">Jetzt einrichten</Link>
            </p>
          ) : null}
          {leagues.length ? (
            <ul className="divide-y divide-white/5 rounded-sm border border-white/10 bg-[#121212]">
              {leagues.map((league) => (
                <li key={league.id}>
                  <Link to="/admin/leagues" className="block px-4 py-3 hover:bg-white/[0.03] focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand" data-testid={`duty-league-${league.id}`}>
                    <span className="block font-semibold text-white break-words">{league.name}</span>
                    <span className="block tls-type-small text-white/55">{capabilityWords(league.capabilities)}</span>
                  </Link>
                </li>
              ))}
            </ul>
          ) : null}
        </section>
      )}

      {leadToday.length > 0 && (
        <section aria-labelledby="duty-today-heading">
          <h2 id="duty-today-heading" className="tls-type-section mb-3">Heute in allen Turnieren</h2>
          <DutyList rows={leadToday} testId="duty-lead-today" />
        </section>
      )}
    </AdminLayout>
  );
}
