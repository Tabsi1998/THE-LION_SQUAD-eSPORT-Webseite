import { useCallback, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { Eye, EyeOff, RefreshCw, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { api, formatRequestError } from "@/lib/api";
import { shareAchievement } from "@/lib/shareAchievement";
import { AchievementGroupsView, applyTierFilters } from "@/components/tls/AchievementGroups";
import {
  AchievementFilters, AchievementLevelHeader, AchievementStatsRow, CategoryShowcase, MAX_PINS, NextUpPanel, PinnedPanel,
} from "./AchievementPanels";
import { SeasonFindsPanel } from "./SeasonFindsPanel";
import { WeeklyTasks } from "@/components/tls/WeeklyTasks";
import { rankCount } from "@/lib/weeklyTasks";

// Reiter „Achievements“ (#619): Kopf (Level, Titel, Prestige, XP), Zahlen, „Als Nächstes“, Angeheftete,
// Saison-Fundstücke (#678), Vitrinen je Kategorie, Filter (Status, Material) und darunter der Katalog mit
// „Anheften“ an jeder erreichten Stufe. Alles außer den Fundstücken kommt aus /achievements/me.
export function AchievementsTab({ achData, achInsights, completeness, evaluateAchievements, evaluatingAchievements, onAchDataChange }) {
  const [category, setCategory] = useState(null);
  const [filters, setFilters] = useState({ status: "all", material: "" });
  const [savingPins, setSavingPins] = useState(false);
  const pinnedCodes = useMemo(() => (Array.isArray(achData?.pinned_codes) ? achData.pinned_codes : (achData?.pinned || []).map((a) => a.code)), [achData]);
  const groups = useMemo(() => (Array.isArray(achData?.groups) ? achData.groups : []), [achData]);
  const visibleCount = useMemo(() => applyTierFilters(category ? groups.filter((g) => g.category === category) : groups, filters).filter((g) => !g.is_negative).length, [groups, category, filters]);

  const savePins = useCallback(async (codes) => {
    if (savingPins) return;
    setSavingPins(true);
    try {
      const { data } = await api.put("/achievements/me/pins", { tier_codes: codes });
      onAchDataChange?.((current) => (current ? { ...current, pinned_codes: data?.pinned_codes || codes, pinned: data?.pinned || [] } : current));
    } catch (err) {
      toast.error(formatRequestError(err, "Anheften hat nicht geklappt."));
    } finally {
      setSavingPins(false);
    }
  }, [onAchDataChange, savingPins]);

  const togglePin = useCallback((code) => {
    if (pinnedCodes.includes(code)) return savePins(pinnedCodes.filter((c) => c !== code));
    if (pinnedCodes.length >= MAX_PINS) {
      toast.error(`Höchstens ${MAX_PINS} Erfolge lassen sich anheften.`);
      return undefined;
    }
    return savePins([...pinnedCodes, code]);
  }, [pinnedCodes, savePins]);

  // Prestige (#617) liefert den neuen Level-Stand zurück - er ersetzt den alten im Kopf.
  const onLevelChange = useCallback((level) => {
    onAchDataChange?.((current) => (current ? { ...current, level } : current));
  }, [onAchDataChange]);

  // Erfolgsnamen (Fabian): wer „weiblich“ angegeben und noch nicht gewählt hat, wird einmal gefragt. „Nein danke“ speichert
  // die heutige Form - dann kommt die Frage nicht wieder. Danach lädt die Seite den Stand mit den neuen Namen.
  const [savingForm, setSavingForm] = useState(false);
  const chooseNameForm = useCallback(async (form) => {
    if (savingForm) return;
    setSavingForm(true);
    try {
      await api.patch("/users/me", { achievement_name_form: form });
      const { data } = await api.get("/achievements/me");
      onAchDataChange?.(() => data);
      if (form === "female") toast.success("Deine Erfolge heißen jetzt in der weiblichen Form.");
    } catch (err) {
      toast.error(formatRequestError(err, "Speichern hat nicht geklappt."));
    } finally {
      setSavingForm(false);
    }
  }, [onAchDataChange, savingForm]);

  // Wochen-Aufgabe geschafft (#1669): den Rang neu laden und die XP vom alten Stand hochzählen lassen.
  const [rankCountState, setRankCount] = useState(null);
  const onWeeklyAwarded = useCallback(async (fresh) => {
    try {
      const { data } = await api.get("/achievements/me");
      if (!data) return;
      const after = Number(data?.level?.xp);
      setRankCount(rankCount(after - fresh, after, Date.now()));
      onAchDataChange?.(() => data);
    } catch {
      // Still: der alte Stand bleibt stehen, beim nächsten Laden stimmt er wieder.
    }
  }, [onAchDataChange]);

  const publicSwitch = achData && achData.privacy_achievements_public === false;
  // Teilen (#619): je erreichter Stufe die Vergabe-Kennung; private Erfolge lassen sich nicht teilen, geheime auch nicht -
  // die Teilen-Seite verriete Namen und Hinweis an alle, die sie nicht gefunden haben.
  const shareIds = useMemo(() => Object.fromEntries((achData?.awards || []).filter((a) => a.award_id && !a.is_negative && a.group_category !== "hidden").map((a) => [a.code, a.award_id])), [achData]);
  const onShare = useCallback(async ({ awardId, tier }) => {
    if (publicSwitch) {
      toast.error("Deine Erfolge sind privat – zum Teilen erst „Erfolge öffentlich“ einschalten.");
      return;
    }
    const result = await shareAchievement({ awardId, name: tier.name, materialName: tier.material_name || tier.level_name });
    if (result.status === "copied") toast.success("Link zur Teilen-Karte kopiert.");
    else if (result.status === "failed") toast.error("Teilen geht in diesem Browser nicht.");
  }, [publicSwitch]);

  return (
    <div className="space-y-6" data-testid="profile-achievements-tab">
      <AchievementLevelHeader level={achData?.level} earnedPercent={achInsights?.earnedPercent ?? completeness?.score ?? 0} onLevelChange={onLevelChange} count={rankCountState}>
        <button type="button" onClick={evaluateAchievements} disabled={evaluatingAchievements} data-testid="profile-achievements-evaluate" className="inline-flex items-center gap-2 px-4 py-2 border border-[#A855F7]/50 text-[#c084fc] tls-type-label rounded-sm hover:bg-[#A855F7]/10 disabled:opacity-50">
          <RefreshCw className={`w-3.5 h-3.5 ${evaluatingAchievements ? "animate-spin" : ""}`} /> Aktualisieren
        </button>
      </AchievementLevelHeader>

      {/* Wochen-Aufgaben (#1669): Fortschritt und Extra-XP direkt unter dem Löwen-Rang. */}
      <WeeklyTasks onAwarded={onWeeklyAwarded} />

      {achData && (
        <div className={`flex items-center gap-2 tls-type-small px-4 py-2.5 border rounded-sm ${publicSwitch ? "border-honor/40 text-honor/90 bg-honor/5" : "border-white/10 text-white/50"}`} data-testid="achievement-visibility-note">
          {publicSwitch ? <EyeOff className="w-3.5 h-3.5 shrink-0" /> : <Eye className="w-3.5 h-3.5 shrink-0" />}
          <span className="flex-1">
            {publicSwitch
              ? "Deine Erfolge sind privat: andere sehen weder Angeheftete noch Stufen, und du stehst auf keiner Rangliste."
              : "Deine Erfolge sind öffentlich: Angeheftete und erreichte Stufen stehen in deinem Profil, die Verein-Kategorie sehen nur Mitglieder."}
          </span>
          <Link to="/einstellungen/datenschutz" className="tls-btn tls-btn--quiet inline-flex min-h-11 shrink-0 items-center px-3 py-2 rounded-sm tls-type-label">Ändern</Link>
        </div>
      )}

      {achData?.name_form_hint && (
        <div className="flex flex-wrap items-center gap-2 tls-type-small px-4 py-2.5 border rounded-sm border-[#A855F7]/40 text-white/80 bg-[#A855F7]/5" data-testid="achievement-name-form-hint">
          <Sparkles className="w-3.5 h-3.5 shrink-0 text-[#c084fc]" aria-hidden="true" />
          <span className="flex-1 min-w-[12rem]">Möchtest du die weibliche Form deiner Erfolge (z. B. Siegerin)? Ändern kannst du das jederzeit in den Grunddaten.</span>
          <button type="button" onClick={() => chooseNameForm("female")} disabled={savingForm} data-testid="achievement-name-form-yes" className="tls-btn tls-btn--secondary inline-flex min-h-11 shrink-0 items-center px-3 py-2 rounded-sm tls-type-label disabled:opacity-50">Ja, gerne</button>
          <button type="button" onClick={() => chooseNameForm("male")} disabled={savingForm} data-testid="achievement-name-form-no" className="tls-btn tls-btn--quiet inline-flex min-h-11 shrink-0 items-center px-3 py-2 rounded-sm tls-type-label disabled:opacity-50">Nein danke</button>
        </div>
      )}

      {achData ? (
        <>
          <AchievementStatsRow insights={achInsights} profileScore={completeness?.score || 0} hidden={achData.hidden} />
          <NextUpPanel items={achData.next_up || []} />
          <PinnedPanel pinned={achData.pinned || []} codes={pinnedCodes} onChange={savePins} />
          <SeasonFindsPanel />
          {/* Stand je Kategorie vom Server (Review N2) - dieselbe Zahl wie auf der Erfolge-Seite. */}
          <CategoryShowcase progress={achData.progress} active={category} onPick={setCategory} />
          <AchievementFilters filters={filters} onChange={setFilters} resultCount={visibleCount} />
          <AchievementGroupsView
            groups={groups}
            categoryFilter={category}
            filters={filters}
            hidden={achData.hidden}
            pins={{ codes: pinnedCodes, max: MAX_PINS, onToggle: togglePin }}
            share={{ ids: shareIds, onShare }}
            emptyText={filters.material || filters.status !== "all" || category
              ? "Nichts passt zu diesem Filter."
              : "Spiel mit, melde dich für Turniere an oder schalte Fast-Lap-Runden frei – dann tauchen hier deine ersten Achievements auf."}
          />
        </>
      ) : (
        <div className="text-center py-20 text-quiet font-display tracking-widest">LADE ACHIEVEMENTS …</div>
      )}
    </div>
  );
}
