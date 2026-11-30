// Teams der Season (#2268) unter /liga/<liga>/<season>/teams: je Liga N und Staffel die Teams mit großem Logo (Teamseite), Platz
// und Punkten - jede Karte führt zur Teamseite. Sprungziel je Staffel: #staffel-<staffel>. In der Solo-Liga (S12, #1629 P4) dieselbe
// Seite mit „Spieler“ statt „Teams“.
import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import { StaggerIn } from "@/components/tls/motion";
import { SeasonShell } from "@/components/tls/league/public/SeasonShell";
import { SeasonPlaceholder } from "@/components/tls/league/public/SeasonParts";
import { TeamMark, useStaffel } from "@/components/tls/league/public/StaffelPanel";
import { staffelList } from "@/lib/leagueSeasonPage";
import { RankBannerCopy } from "@/components/tls/league/RankBannerCopy";
import { GuestBadge } from "@/components/tls/league/GuestBadge";
import { countOf, leagueTerms } from "@/lib/leagueParticipants";

function TeamCard({ team, standing }) {
  const meta = standing && Number(standing.played) > 0 ? `Platz ${standing.rank} · ${standing.points ?? 0} ${Number(standing.points) === 1 ? "Punkt" : "Punkte"}` : "noch ohne Spiel";
  const body = (
    <>
      <TeamMark name={team.display_name} logo={team.logo_url} size={72} className="tls-season-team__logo" />
      <span className="tls-season-team__name">{team.display_name}</span>
      {team.guest_badge ? <GuestBadge badge={team.guest_badge} testId={`season-team-${team.id}-guest`} /> : null}
      <span className="tls-season-team__meta">{meta}</span>
    </>
  );
  return (
    <li className="min-w-0 tls-season-team__slot" data-testid={`season-team-${team.id}`}>
      {team.team_id
        ? <Link to={`/teams/${team.team_id}`} className="tls-season-team">{body}</Link>
        : <div className="tls-season-team">{body}</div>}
      {/* Rankingbanner (Nr. 60, #2425): fester Bild-Link mit Platz und Bilanz - nur in einer öffentlichen Season. */}
      {team.rank_banner_url ? (
        <div className="tls-season-team__banner">
          <RankBannerCopy path={team.rank_banner_url} compact testId={`season-team-${team.id}-banner`} />
        </div>
      ) : null}
    </li>
  );
}

function StaffelTeams({ leagueSlug, seasonSlug, staffel, terms }) {
  // Ohne Live-Nachladen: N Staffeln im Takt wären N Abfragen alle 15 s - Platz und Punkte stehen beim nächsten Aufruf frisch da.
  const { data, error } = useStaffel(leagueSlug, seasonSlug, staffel.tournament_id, { live: false });
  const standings = Object.fromEntries((data?.standings || []).map((row) => [row.registration_id, row]));
  const teams = data?.teams || [];
  return (
    <section className="mt-10 scroll-mt-24" id={`staffel-${staffel.key}`} aria-labelledby={`teams-${staffel.key}`} data-testid={`season-teams-${staffel.key}`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-white/10 pb-3">
        <h2 id={`teams-${staffel.key}`} className="tls-type-section [overflow-wrap:anywhere]">{staffel.label}</h2>
        {data ? <span className="tls-type-label text-white/45">{countOf(teams.length, terms.side)}</span> : null}
      </div>
      {error && !data ? <p className="mt-4 tls-type-small text-warn" role="status">Die {terms.side.many} konnten gerade nicht geladen werden.</p> : null}
      {!data && !error ? <div className="tls-league-skeleton mt-4" aria-busy="true" aria-label={`Lade ${terms.side.many}`} /> : null}
      {data && !teams.length ? <p className="mt-4 tls-type-small text-white/55">{terms.kind === "solo" ? "Noch keine Spieler zugeteilt." : "Noch keine Teams zugeteilt."}</p> : null}
      {teams.length ? (
        <StaggerIn as="ul" className="tls-season-teams">
          {teams.map((team) => <TeamCard key={team.id} team={team} standing={standings[team.id]} />)}
        </StaggerIn>
      ) : null}
    </section>
  );
}

function Teams({ data }) {
  const { hash } = useLocation();
  const list = staffelList(data.divisions);
  useEffect(() => {
    if (!hash) return undefined;
    const timer = window.setTimeout(() => document.getElementById(decodeURIComponent(hash.slice(1)))?.scrollIntoView({ block: "start" }), 120);
    return () => window.clearTimeout(timer);
  }, [hash]);
  const terms = leagueTerms(data.league);
  if (!list.length) return <SeasonPlaceholder season={data.season} application={data.application} solo={terms.kind === "solo"} />;
  return list.map((staffel) => (
    <StaffelTeams key={staffel.tournament_id} leagueSlug={data.league.slug} seasonSlug={data.season.slug} staffel={staffel} terms={terms} />
  ));
}

export default function LeagueSeasonTeamsPage() {
  return <SeasonShell section="teams">{(data) => <Teams data={data} />}</SeasonShell>;
}
