import { useCallback, useEffect, useMemo, useState } from "react";
import { useParams, useSearchParams } from "react-router-dom";
import { API, api } from "@/lib/api";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { TournamentTabs } from "@/components/tls/tournament/TournamentTabs";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { useLeagueTrail } from "@/hooks/useLeagueTrail";
import { tournamentCrumbs } from "@/lib/leagueTrail";
import { SkeletonDetailHeader, SkeletonTable } from "@/components/tls/Skeleton";
import { useLiveRefresh } from "@/hooks/useLiveRefresh";
import { useChangedKeys, useFlipRows } from "@/hooks/useLiveChanges";
import { standingSignature } from "@/lib/liveChanges";
import { useCanonicalSlugRedirect, useRequestSlug } from "@/hooks/useCanonicalSlugRedirect";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { seoTextPreview } from "@/lib/textPreview";
import { Award, FileDown } from "lucide-react";
import { StandingsTable, standingKey } from "@/components/tls/tournament/StandingsTable";
import { nameHead, standingSections, tableKind } from "@/lib/standingsTable";
import { isHeatSchedule } from "@/lib/tournamentLabels";
import { TOURNAMENT_TIEBREAK_LABELS, tableRuleLines } from "@/lib/tournamentTableSettings";
import { PrintLink } from "@/components/tls/print/PrintLink";
import { ShortCaps } from "@/components/tls/ShortCaps";

const PUBLIC_RESULT_STATUSES = new Set(["completed", "results_published", "archived"]);

export default function TournamentStandingsPage() {
  const { slug: routeSlug } = useParams();
  // Umbenannt (#2709): nach dem Tausch der Adresse lädt die Seite weiter mit dem angefragten Slug - kein zweites Laden.
  const slug = useRequestSlug(routeSlug);
  const [loadedFor, setLoadedFor] = useState(null);
  const [searchParams] = useSearchParams();
  const accessToken = searchParams.get("access") || "";
  const [t, setT] = useState(null);
  const trail = useLeagueTrail(t);
  const [rows, setRows] = useState([]);
  const seoDescription = seoTextPreview(t?.description, "Rangliste und Ergebnisse des eSports Turniers von THE LION SQUAD - eSPORTS.");
  useDocumentTitle(`${t?.title || "Turnier"} Rangliste`, seoDescription, {
    image: t?.banner_url,
    canonical: t?.slug ? `${window.location.origin}/tournaments/${t.slug}/standings` : undefined,
  });
  useCanonicalSlugRedirect(routeSlug, t?.slug, "/tournaments", "/standings", { loadedFor, id: t?.id });

  const load = useCallback(async () => {
    const accessConfig = { params: accessToken ? { access: accessToken } : undefined };
    const { data: tr } = await api.get(`/tournaments/${slug}`, accessConfig);
    setT(tr);
    setLoadedFor(slug);
    const { data } = await api.get(`/tournaments/${tr.id}/standings`, accessConfig);
    setRows(data);
  }, [slug, accessToken]);

  useEffect(() => {
    load();
  }, [load]);

  // Nur Änderungen dieses Turniers (#1801) - bis es geladen ist, jede.
  useLiveRefresh(load, ["tournaments", "matches"], { fallbackMs: 7000, tournamentId: t?.id });
  // Gruppen kommen als [{group, standings}] (#1562): je Gruppe eine Tabelle. Live-Rahmen und Gleiten über alle Zeilen.
  const sections = useMemo(() => standingSections(rows), [rows]);
  const flatRows = useMemo(() => sections.flatMap((section) => section.rows), [sections]);
  // Kommt ein Ergebnis, gleiten die Zeilen auf ihren neuen Platz und die geänderte leuchtet kurz (#225).
  const changed = useChangedKeys(flatRows, standingKey, standingSignature);
  const registerRow = useFlipRows(flatRows, standingKey);
  const tournamentUrl = t ? `/tournaments/${t.slug || t.id}${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}` : "/tournaments";
  const resultPdfUrl = t ? `${API}/exports/tournaments/${t.slug || t.id}/standings.pdf${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}` : "";
  const certificatePdfUrl = t ? `${API}/exports/tournaments/${t.slug || t.id}/certificates.pdf${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}` : "";
  // Urkunden gibt es für die ersten vier Plätze einer Rangliste (#2121) - Gruppen haben keinen Endstand, ohne Platz 1-4
  // führte der Knopf auf eine rohe Fehlermeldung.
  const grouped = sections.some((section) => section.label);
  const hasCertificates = !grouped && flatRows.some((row) => Number(row?.rank) >= 1 && Number(row?.rank) <= 4);
  const heats = isHeatSchedule(t);
  // Unter der Tabelle (#1559): Abschlussregel des Schweizer Systems und die Reihenfolge bei Punktgleichheit - eine Liga-Staffel
  // nennt ihre Regeln auf der Ligaseite und behält hier ihre Wörter.
  const ruleLines = tableRuleLines(t, tableKind(flatRows, { heats }));
  const tiebreakLabels = t?.league_context || t?.scoring_rules ? undefined : TOURNAMENT_TIEBREAK_LABELS;
  const certificateHref = (row) => `${API}/exports/tournaments/${t.slug || t.id}/certificates/${row.registration_id}.pdf${accessToken ? `?access=${encodeURIComponent(accessToken)}` : ""}`;

  if (!t) {
    return (
      <PublicLayout>
        <div className="tls-container tls-section">
          <div className="max-w-4xl space-y-8">
            <SkeletonDetailHeader label="Lade Rangliste" />
            <SkeletonTable rows={8} columns={5} label="Lade Rangliste" />
          </div>
        </div>
      </PublicLayout>
    );
  }

  return (
    <PublicLayout>
      <div className="tls-container tls-section">
        <div className="max-w-4xl">
          {/* Eine Brotkrumen-Kette (#2124): kein zusätzliches „← Turnier“ - die Reiter darunter führen weiter. */}
          <Breadcrumbs items={tournamentCrumbs(t, trail, { tournamentUrl, current: { label: "Rangliste" } })} className="mb-3" />
          <TournamentTabs tournament={t} accessToken={accessToken} className="mt-3 mb-4" />
          <div className="mt-2 flex flex-wrap items-end justify-between gap-3">
            <h1 className="tls-type-title"><ShortCaps>Rangliste</ShortCaps></h1>
            <div className="flex flex-wrap gap-2">
              <PrintLink slug={t.slug || t.id} parts="tabelle" from="rangliste" accessToken={accessToken} testId="standings-print-link" className="text-xs! py-2!" />
              {PUBLIC_RESULT_STATUSES.has(t.status) && (
                <>
                  <a href={resultPdfUrl} target="_blank" rel="noreferrer" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label">
                    <FileDown className="w-3.5 h-3.5" /> Ergebnis-PDF
                  </a>
                  {hasCertificates && (
                    <a href={certificatePdfUrl} target="_blank" rel="noreferrer" data-testid="standings-certificates" className="tls-btn tls-btn--secondary inline-flex items-center gap-2 px-4 py-2 rounded-sm tls-type-label">
                      <Award className="w-3.5 h-3.5" /> Urkunden
                    </a>
                  )}
                </>
              )}
            </div>
          </div>
          {sections.length > 2 && (
            <nav className="mt-6 flex flex-wrap gap-2" aria-label="Gruppen" data-testid="standings-group-nav">
              {sections.map((section) => (
                <a key={section.key} href={`#gruppe-${section.key}`} className={`tls-type-label tls-btn ${section.mine ? "tls-btn--secondary" : "tls-btn--quiet"} px-3 py-1.5 rounded-sm`}>
                  {section.label}
                </a>
              ))}
            </nav>
          )}
          <div className="mt-8 space-y-10">
            {sections.map((section) => (
              <section key={section.key} id={section.label ? `gruppe-${section.key}` : undefined} aria-labelledby={section.label ? `gruppe-${section.key}-titel` : undefined} className="scroll-mt-24">
                {section.label && (
                  <h2 id={`gruppe-${section.key}-titel`} className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-1 tls-type-section">
                    {section.label}
                    {section.mine && <span className="tls-standing-me tls-type-small">Deine Gruppe</span>}
                  </h2>
                )}
                <StandingsTable
                  rows={section.rows}
                  kind={tableKind(section.rows, { heats })}
                  nameLabel={nameHead(t)}
                  changed={changed}
                  registerRow={registerRow}
                  label={section.label ? `Tabelle ${section.label}` : "Rangliste"}
                  certificateHref={PUBLIC_RESULT_STATUSES.has(t.status) && hasCertificates ? certificateHref : null}
                  tiebreakLabels={tiebreakLabels}
                />
              </section>
            ))}
          </div>
          {ruleLines.length > 0 && (
            <div className="mt-4 space-y-1 tls-type-small text-white/55" data-testid="standings-rules">
              {ruleLines.map((line) => <p key={line.key} data-rule={line.key}>{line.text}</p>)}
            </div>
          )}
        </div>
      </div>
    </PublicLayout>
  );
}
