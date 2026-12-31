import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, Link, useSearchParams } from "react-router-dom";
import { api } from "@/lib/api";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { TournamentTabs } from "@/components/tls/tournament/TournamentTabs";
import { BracketTree } from "@/components/tls/BracketTree";
import { PrintLink } from "@/components/tls/print/PrintLink";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useLeagueTrail } from "@/hooks/useLeagueTrail";
import { tournamentCrumbs } from "@/lib/leagueTrail";
import { SkeletonCards, SkeletonDetailHeader } from "@/components/tls/Skeleton";
import { PhaseBadge } from "@/components/tls/PhaseBadge";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { useChangedKeys } from "@/hooks/useLiveChanges";
import { matchResultSignature } from "@/lib/liveChanges";
import { useCanonicalSlugRedirect, useRequestSlug } from "@/hooks/useCanonicalSlugRedirect";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { formatTournamentDisplay, hasBracketTree } from "@/lib/tournamentLabels";
import { seoTextPreview } from "@/lib/textPreview";
import { Tv } from "lucide-react";

export default function TournamentBracketPage() {
  const { slug: routeSlug } = useParams();
  // Umbenannt (#2709): nach dem Tausch der Adresse lädt die Seite weiter mit dem angefragten Slug - kein zweites Laden.
  const slug = useRequestSlug(routeSlug);
  const [loadedFor, setLoadedFor] = useState(null);
  const [searchParams] = useSearchParams();
  const accessToken = searchParams.get("access") || "";
  const [data, setData] = useState(null);
  // Eigene Anmeldung (#399): „Dein nächstes Spiel“ und der Ring um die eigenen Knoten.
  const [mineId, setMineId] = useState(null);
  const [groupTables, setGroupTables] = useState(null);
  // Nach einer Neuverbindung (#1561): der nächste Stand holt Verpasstes nach - ohne Bewegung, sofort am Ende.
  const [quietUpdate, setQuietUpdate] = useState(false);
  const catchUp = useRef(false);
  const tournament = data?.tournament;
  const trail = useLeagueTrail(tournament);
  const seoDescription = seoTextPreview(tournament?.description, "Live-Turnierbaum von THE LION SQUAD - eSPORTS mit Runden, Matches und Ergebnissen.");
  useDocumentTitle(`${tournament?.title || "Turnier"} Turnierbaum`, seoDescription, {
    image: tournament?.banner_url,
    canonical: tournament?.slug ? `${window.location.origin}/tournaments/${tournament.slug}/bracket` : undefined,
  });
  useCanonicalSlugRedirect(routeSlug, tournament?.slug, "/tournaments", "/bracket", { loadedFor, id: tournament?.id });

  const load = useCallback(async () => {
    const accessConfig = { params: accessToken ? { access: accessToken } : undefined };
    const { data: t } = await api.get(`/tournaments/${slug}`, accessConfig);
    const { data: br } = await api.get(`/tournaments/${t.id}/bracket`, accessConfig);
    // Gruppenphase vor dem Baum (#1778): die Tabellen je Gruppe stehen mit auf der Seite - der Einzug startet dort.
    // Mit demselben Stand gesetzt, damit die Zeile schon da ist, wenn der Name losfährt.
    const hasGroups = t?.format === "groups" && (br?.matches_v2 || []).length > 0;
    const { data: table } = hasGroups ? await api.get(`/tournaments/${t.id}/standings`, accessConfig).catch(() => ({ data: null })) : { data: null };
    setGroupTables(table);
    setMineId(t?.my_registration?.id || null);
    setQuietUpdate(catchUp.current);
    catchUp.current = false;
    setData(br);
    setLoadedFor(slug);
  }, [slug, accessToken]);

  useEffect(() => {
    load();
  }, [load]);

  // Nur Änderungen dieses Turniers (#1801) - bis es geladen ist, jede.
  const connected = useLiveRefresh(load, ["tournaments", "matches"], { fallbackMs: 7000, tournamentId: tournament?.id });
  const wasConnected = useRef(connected);
  useEffect(() => {
    if (connected && !wasConnected.current) catchUp.current = true;
    wasConnected.current = connected;
  }, [connected]);
  // Das zuletzt geänderte Match bekommt für einige Sekunden einen Rahmen (#225).
  const changedMatches = useChangedKeys(data?.matches_v2, (match) => match.id, matchResultSignature);

  if (!data) {
    return (
      <PublicLayout>
        <div className="max-w-[1600px] min-[1920px]:max-w-[2400px] mx-auto px-4 sm:px-6 lg:px-8 py-10 space-y-8 min-h-[100svh]">
          <SkeletonDetailHeader label="Lade Turnierbaum" />
          <SkeletonCards count={4} columns={4} image={false} label="Lade Turnierbaum" />
        </div>
      </PublicLayout>
    );
  }
  const t = data.tournament;
  const tournamentUrl = `/tournaments/${t.slug || t.id}${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}`;
  const standingsUrl = `/tournaments/${t.slug || t.id}/standings${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}`;

  return (
    <PublicLayout>
      <div className="tls-bracket-wide max-w-[1600px] min-[1920px]:max-w-[2400px] mx-auto px-4 sm:px-6 lg:px-8 py-10">
        <div className="flex flex-wrap items-center justify-between gap-4 mb-8">
          <div>
            {/* Eine Brotkrumen-Kette (#2124): kein zusätzliches „← Zurück“ - die Reiter darunter führen weiter. */}
            <Breadcrumbs items={tournamentCrumbs(t, trail, { tournamentUrl, current: { label: "Turnierbaum" } })} className="mb-3" />
            <h1 className="mt-2 tls-type-title">{t.title}</h1>
            <div className="mt-2 flex gap-2 items-center">
              <PhaseBadge phase={t.public_phase} status={t.status} />
              <span className="text-quiet tls-type-small">{formatTournamentDisplay(t)}</span>
            </div>
            <TournamentTabs tournament={t} accessToken={accessToken} className="mt-4" />
          </div>
          <div className="flex flex-wrap gap-2">
          {/* Druckansicht (#1283): Plan B auf Papier - Baum auf A4 quer. */}
          <PrintLink slug={t.slug || t.id} parts="baum" from="baum" accessToken={accessToken} testId="bracket-print-link" />
          {t.can_view_display && (
            <Link to={`/display/bracket/${t.id}`} target="_blank" data-testid="bracket-tv-link" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2.5 font-bold uppercase tracking-wider rounded-sm tls-type-small">
              <Tv className="w-4 h-4" /> TV-/Beamer-Ansicht
            </Link>
          )}
          </div>
        </div>
        {!hasBracketTree(t) && (data.matches_v2?.length || 0) === 0 ? (
          // Ohne Turnierbaum (#2124): Zeitfahren und Rennserie bekommen nie einen - der Weg zur Rangliste.
          <div className="border border-white/10 rounded-sm bg-surface-1 p-12 text-center" data-testid="bracket-no-tree">
            <p className="text-muted-text">Bei diesem Format gibt es keinen Turnierbaum – den Stand zeigt die Rangliste.</p>
            <Link to={standingsUrl} className="tls-btn tls-btn--secondary mt-4 inline-flex px-4 py-2 rounded-sm tls-type-label">Zur Rangliste</Link>
          </div>
        ) : (data.matches_v2?.length || 0) === 0 ? (
          <div className="border border-white/10 rounded-sm bg-surface-1 p-12 text-center">
            <div className="text-muted-text font-display tracking-widest">TURNIERBAUM WURDE NOCH NICHT GENERIERT</div>
          </div>
        ) : (
          <BracketTree data={data} changedMatchIds={changedMatches} mineId={mineId} quietUpdate={quietUpdate} groupTables={groupTables}
            // Playoffs und Relegation einer Liga (#2404, Nr. 248): Die Staffel hat ihren Namen schon - kein Abschnittstitel darüber.
            quietSections={Boolean(t.league_context?.kind)} />
        )}
      </div>
    </PublicLayout>
  );
}
