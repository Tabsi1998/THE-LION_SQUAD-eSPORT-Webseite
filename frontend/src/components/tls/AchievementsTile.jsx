import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Medal, Star, Target } from "lucide-react";
import { api } from "@/lib/api";
import { Badge } from "@/components/achievements/Badge";
import { sceneProps } from "@/components/achievements/scenes/band";
import { MedalTap } from "@/components/achievements/MedalTap";
import { stageLabel } from "@/components/achievements/stage";
import { medalTextColor } from "@/components/achievements/materials";
import { tapMaterial } from "@/components/achievements/tap";
import { AccountLevelProgress, accountLevelTier } from "@/components/tls/AccountLevel";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";

import { ROLE_COLORS } from "@/lib/categoryColors";
// Dashboard-Kachel „Deine Erfolge“ (#619): Level-Leiste, „Als Nächstes“ in einer Zeile, die letzte
// Freischaltung - aus /achievements/me/summary, damit das Dashboard nicht den ganzen Katalog lädt.
/** Stand der Erfolge (Level, XP, Als Nächstes, Zuletzt) aus /achievements/me/summary. Der Start (#2753) holt ihn einmal und
 *  gibt ihn an Kopf und Kachel weiter; ohne `enabled` fragt der Baustein nicht. */
export function useAchievementSummary({ enabled = true } = {}) {
  const [summary, setSummary] = useState(null);
  const [failed, setFailed] = useState(false);
  const load = useCallback(async () => {
    if (!enabled) return;
    try {
      const { data } = await api.get("/achievements/me/summary");
      const next = data && typeof data === "object" ? data : null;
      setSummary(next);
      setFailed(false);
      return next;
    } catch {
      setFailed(true);
    }
  }, [enabled]);
  useEffect(() => { load(); }, [load]);
  useApiInvalidation(load, ["achievements", "users"]);
  return { summary, failed, reload: load };
}

export function AchievementsTile({ className = "", state = null }) {
  const own = useAchievementSummary({ enabled: !state });
  const { summary, failed } = state || own;

  const level = summary?.level || null;
  const next = summary?.next_up || null;
  const last = summary?.last_award || null;
  const tier = accountLevelTier(level?.level || 1);
  const prestige = Number(level?.prestige || 0);
  // Die ganze Kachel führt zu den Erfolgen (#619) - über einen Link, der die Kachel überspannt. Die Medaille der letzten
  // Freischaltung liegt darüber und ist ein eigener Button zum Feiern (#2763); ein Button im Link wäre kein gültiges HTML.
  return (
    <div
      data-testid="dashboard-achievements"
      className={`relative border border-[#A855F7]/30 hover:border-[#A855F7]/70 rounded-sm p-5 bg-gradient-to-br from-[#A855F7]/10 to-transparent transition block ${className}`}
    >
      <div className="flex items-center justify-between">
        <Link to="/u/me?tab=achievements" className="tls-type-label text-[#A855F7] after:absolute after:inset-0 after:content-[''] focus-visible:outline-none focus-visible:after:outline focus-visible:after:outline-2 focus-visible:after:outline-[#A855F7] focus-visible:after:rounded-sm" data-testid="dashboard-achievements-open">Deine Erfolge</Link>
        <Medal className="w-4 h-4 text-[#A855F7]" aria-hidden="true" />
      </div>
      {failed && !summary ? (
        <div className="mt-2 tls-type-card">Erfolge</div>
      ) : !summary ? (
        <div className="mt-2 tls-type-small text-quiet" data-testid="dashboard-achievements-loading">Wird geladen …</div>
      ) : (
        <>
          <div className="mt-2 flex items-baseline gap-2 flex-wrap">
            <span className="tls-type-card" data-testid="dashboard-achievements-level">Level {level?.level || 1}</span>
            <span className="tls-type-label" style={{ color: tier.color }}>{level?.title || tier.title}</span>
            {prestige > 0 && (
              <span className="inline-flex items-center gap-0.5 text-honor" title={`Prestige ${prestige}`} data-testid="dashboard-achievements-prestige">
                {Array.from({ length: Math.min(5, prestige) }).map((_, i) => <Star key={i} className="w-3 h-3 fill-current" />)}
              </span>
            )}
            <span className="ml-auto tls-type-label text-quiet tabular-nums" data-testid="dashboard-achievements-count">
              {summary.count} Erfolge · {Number(summary.points || 0).toLocaleString("de-DE")} Pkt.
            </span>
          </div>
          {/* Der Balken liegt (positioniert) über dem Link der Kachel - ohne Zeiger-Ereignisse führt auch ein Klick auf ihn weiter. */}
          {level && (
            <div className="mt-2 pointer-events-none" data-testid="dashboard-achievements-xp">
              <AccountLevelProgress level={level.level} points={level.xp ?? level.points ?? 0} nextLevelPoints={level.next_level_xp ?? level.next_level_points ?? 100} progress={level.progress ?? 0} compact />
              <div className="mt-1 tls-type-label text-quiet tabular-nums">{Number(level.xp ?? 0).toLocaleString("de-DE")} / {Number(level.next_level_xp ?? 0).toLocaleString("de-DE")} XP</div>
            </div>
          )}
          {/* Namen der Erfolge stehen ganz in einer eigenen Zeile (#1314): oben Symbol, Etikett und Zahl, darunter der
              Name in voller Breite - neben Etikett und Zahl blieben ihm in der schmalen Kachel 15 bis 140 px. Vorgelesen
              wird in der Reihenfolge Etikett, Name, Zahl. */}
          {next ? (
            <div className="mt-3 flex flex-wrap items-center gap-x-2 gap-y-0.5 tls-type-small" data-testid="dashboard-achievements-next">
              <Target className="w-3.5 h-3.5 shrink-0" style={{ color: next.group_accent || ROLE_COLORS.ok }} />
              <span className="text-quiet tls-type-label shrink-0">Als Nächstes</span>
              <span className="order-last basis-full min-w-0 tls-wrap font-semibold" data-testid="dashboard-achievements-next-name">{next.name}</span>
              <span className="ml-auto tls-type-small text-white/50 tabular-nums shrink-0" data-testid="dashboard-achievements-next-progress">{next.hint || `${next.current}/${next.target}`}</span>
            </div>
          ) : null}
          {last ? (
            <div className="mt-2 flex items-center gap-2 tls-type-small" data-testid="dashboard-achievements-last">
              {/* Antippen feiert die Medaille (#2763) - sie liegt über dem Link der Kachel. */}
              <MedalTap award={last} testId="dashboard-achievements-last-medal" className="relative z-[1] -ml-1">
                <Badge material={last.material} level={last.level} rank={last.rank} art={last.art} icon={last.icon} size="md" title={last.name} {...sceneProps(last)} />
              </MedalTap>
              <div className="min-w-0 flex-1 flex flex-wrap items-center gap-x-2 gap-y-0.5">
                <span className="text-quiet tls-type-label shrink-0">Zuletzt</span>
                {/* Die Stufe ohne Zahl - „Gold“, nicht „Gold V“ (Fabian, 02.12.2026). */}
                <span className="ml-auto tls-type-label shrink-0" style={{ color: medalTextColor(tapMaterial(last)) }} data-testid="dashboard-achievements-last-stage">{stageLabel(last)}</span>
                <span className="order-last basis-full min-w-0 tls-wrap font-semibold" data-testid="dashboard-achievements-last-name">{last.name}</span>
              </div>
            </div>
          ) : (
            <div className="mt-2 tls-type-small text-quiet" data-testid="dashboard-achievements-empty">Noch keine Freischaltung – spiel mit, dann geht es los.</div>
          )}
        </>
      )}
    </div>
  );
}
