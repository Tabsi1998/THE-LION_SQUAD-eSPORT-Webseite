// Reiter „Ligen und Staffeln“ der Season-Seite (#2267): Liga N mit Beiname und Abweichungen, ihre Staffeln (ein Liga-Turnier je Staffel),
// die Staffelgröße und „Vorgaben auf Staffeln übertragen“. Was beim Übertragen nicht mehr darf, meldet der Server je Staffel mit Grund.
import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ArrowRightLeft, Pencil, Plus, Trash2 } from "lucide-react";
import { api, formatApiError } from "@/lib/api";
import { AdminSheet } from "@/components/tls/AdminSheet";
import { FormGrid, FormSection } from "@/components/tls/AdminForm";
import { SelectField, TextField } from "@/components/tls/FormFields";
import { prizesPayload, prizesToForm } from "@/lib/leagueLook";
import { ACTIVE_STATUS_OPTIONS, BEST_OF_OPTIONS, overridesPayload, overridesToForm, settingsLine, syncSummary } from "@/lib/league";
import { divisionPreview, nicknameRepeatsLevel, seasonWithEnd } from "@/lib/seasonTabs";
import { crossFieldsShown } from "@/lib/leagueCrossZones";
import { byMaps, zonesLine, zonesPayload, zonesToForm } from "@/lib/leagueTable";
import { staffelAdminUrl } from "@/lib/staffelTabs";
import { SOLO, TEAM, isSoloLeague, leagueTerms } from "@/lib/leagueParticipants";
import { PrizeEditor } from "./LeagueLookFields";
import { DivisionPlatformFields } from "./DivisionPlatformFields";
import { SeasonTabForm } from "./SeasonTabForm";
import { StaffelNeedsHint, StaffelStandBadge } from "../tournament/StaffelParts";
import { toast } from "sonner";

// Eine Staffel der Season-Seite als Turnier für Liga-Stand und „was fehlt“ (#2453) - die Season kennt die Seite selbst.
const asStaffel = (staffel, season) => ({ ...staffel, id: staffel.tournament_id, league_context: { season_id: season?.id, staffel: staffel.staffel } });
const ICON_BUTTON = "p-1.5 text-white/50 hover:text-brand focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand rounded-sm";
const ICON_DANGER = ICON_BUTTON.replace("hover:text-brand", "hover:text-live");
// Nr. 231: Sobald eine Staffel der Season abgeschlossen ist, stehen ihre Ligen fest - Auf- und Abstieg rechnen mit ihnen.
export const DIVISIONS_LOCKED_HINT = "Gesperrt: In dieser Season ist schon eine Staffel abgeschlossen. Eine Liga anlegen, archivieren oder löschen geht erst, wenn alle abgeschlossenen Staffeln im Reiter „Abschluss“ wieder geöffnet sind.";
// Staffeln stehen fest (#2404): In einer Liga mit Playoffs oder Relegation rechnet beides mit den Staffeln vom ersten Abschluss.
const STAFFELN_LOCKED = "Gesperrt: In dieser Liga ist schon eine Staffel abgeschlossen. Playoffs und Relegation rechnen mit den Staffeln, die es beim Abschluss gab – eine weitere Staffel geht erst, wenn alle abgeschlossenen Staffeln dieser Liga im Reiter „Abschluss“ wieder geöffnet sind.";

export function DivisionSheet({ division, season, nextLevel, divisionsLocked = false, solo = false, onClose, onSaved }) {
  const [nickname, setNickname] = useState(division?.nickname || "");
  const [displayName, setDisplayName] = useState(division?.display_name || "");
  const [status, setStatus] = useState(division?.status || "active");
  const [form, setForm] = useState(() => overridesToForm(division?.overrides || {}));
  const [prizes, setPrizes] = useState(() => prizesToForm(division?.prizes));
  const [zones, setZones] = useState(() => zonesToForm(division?.zones));
  const [saving, setSaving] = useState(false);
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const level = division?.level || nextLevel || 1;
  const repeats = nicknameRepeatsLevel(nickname);
  const submit = async (event) => {
    event.preventDefault();
    setSaving(true);
    try {
      // Der Stand (#2106): die API kannte ihn, das Formular schickt ihn jetzt mit - archiviert fällt aus der Ligaseite.
      const body = { nickname: nickname.trim() || null, display_name: displayName.trim() || null, overrides: overridesPayload(form, { mapPoints: byMaps(season.scoring_rules) }), ...(division ? { status } : {}) };
      // Auf- und Abstieg (F.2, #1627): die Zonen je Staffel dieser Liga N - nur, wenn sie sich ändern (leer heißt 1/1 ohne Relegation).
      const ownZones = zonesPayload(zones);
      if (JSON.stringify(ownZones) !== JSON.stringify(zonesPayload(zonesToForm(division?.zones)))) body.zones = ownZones;
      // Eigene Gewinne (#2107) nur, wenn sie sich ändern - leer heißt wieder „wie die Season“.
      const ownPrizes = prizesPayload(prizes);
      if (JSON.stringify(ownPrizes) !== JSON.stringify(prizesPayload(prizesToForm(division?.prizes)))) body.prizes = ownPrizes;
      const response = division ? await api.patch(`/admin/leagues/divisions/${division.id}`, body)
        : await api.post(`/admin/leagues/seasons/${season.id}/divisions`, body);
      toast.success(division ? "Liga gespeichert." : "Liga angelegt.");
      (response?.data?.warnings || []).forEach((text) => toast.warning(text));
      onSaved();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
      setSaving(false);
    }
  };
  const points = season.scoring_rules?.match_points || {};
  // Punkte nach gewonnenen Maps (#2312): Die Punkteart kommt immer von der Season, eine Liga N legt dann keine eigenen Punkte fest.
  const mapPoints = byMaps(season.scoring_rules);
  return (
    <AdminSheet title={division ? `${division.label} bearbeiten` : `Liga ${level} anlegen`} eyebrow={season.name} onClose={onClose} onSubmit={submit} saving={saving}
      submitLabel={division ? "Speichern" : "Anlegen"} submitTestId="division-save" testId="division-sheet">
      {/* Beiname (#2267): Die Stufe zählt von selbst - der Obmann hatte „Liga 1“ als Beinamen eingetragen, der Titel hieß „Liga 1 · Liga 1“. */}
      <TextField label="Beiname (freiwillig)" maxLength={40} value={nickname} onChange={setNickname} placeholder="z. B. Elite"
        hint={`„Liga ${level}“ zählt die Seite von selbst – hier nur ein Zusatz. Anzeige: „${divisionPreview(level, displayName, nickname)}“.`}
        testId="division-nickname" />
      {/* Freier Name (#2405): statt „Liga N“ überall derselbe Name - Ligaseite, TV, PDF, Profile, App. Die Stufe bleibt die Zahl. */}
      <TextField label="Eigener Name (freiwillig)" maxLength={40} value={displayName} onChange={setDisplayName} placeholder="z. B. Premier Division"
        hint={`Ersetzt „Liga ${level}“ auf allen Seiten. Anzeige: „${divisionPreview(level, displayName, nickname)}“.`}
        testId="division-display-name" />
      {repeats ? (
        <p className="-mt-2 tls-type-small text-warn" data-testid="division-nickname-repeat">
          „Liga {level}“ steht schon von selbst davor – so hieße es „Liga {level} · {nickname.trim()}“. Lass das Feld leer oder nimm einen Beinamen wie „Elite“.
        </p>
      ) : null}
      {division ? (
        <SelectField label="Stand" value={status} onChange={setStatus} options={ACTIVE_STATUS_OPTIONS} disabled={divisionsLocked}
          hint={divisionsLocked ? DIVISIONS_LOCKED_HINT : "Archiviert: nicht mehr auf der Ligaseite, Staffeln und Ergebnisse bleiben erhalten."} testId="division-status" />
      ) : null}
      <p className="tls-type-small text-white/55">Leer lassen heißt: wie die Season. Nur was diese Liga anders macht, eintragen.</p>
      <FormGrid>
        <SelectField label="Best of" value={form.best_of} onChange={(value) => set("best_of", value)}
          options={[["", `wie Season (Best of ${season.best_of})`], ...BEST_OF_OPTIONS]} testId="override-best-of" />
        {/* Solo-Liga (#1629): 1 gegen 1 und der Kader ist die Person - Teamgröße und Mindestkader gibt es dort nicht abweichend. */}
        {solo ? null : (
          <>
            <TextField label="Teamgröße" type="number" min={1} max={20} value={form.team_size} onChange={(value) => set("team_size", value)}
              placeholder={`wie Season (${season.team_size})`} testId="override-team-size" />
            <TextField label="Mindestkader" type="number" min={1} max={40} value={form.min_squad_size} onChange={(value) => set("min_squad_size", value)}
              placeholder={`wie Season (${season.min_squad_size})`} testId="override-min-squad" />
          </>
        )}
        <TextField label={solo ? "Spieler je Staffel höchstens" : "Teams je Staffel höchstens"} type="number" min={2} max={20} value={form.max_staffel_size}
          onChange={(value) => set("max_staffel_size", value)} placeholder={`wie Season (${season.max_staffel_size})`} testId="override-staffel-size" />
        <TextField label="Antwort auf Terminvorschlag (Stunden)" type="number" min={1} max={720} value={form.match_schedule_response_hours}
          onChange={(value) => set("match_schedule_response_hours", value)} testId="override-response"
          placeholder={season.match_schedule_response_hours ? `wie Season (${season.match_schedule_response_hours})` : "wie Season"} />
      </FormGrid>
      <DivisionPlatformFields form={form} set={set} seasonId={season.id} />
      {mapPoints ? (
        <p className="tls-type-small text-white/55" data-testid="override-points-maps">
          Punkte: wie die Season – je gewonnene Map ein Punkt. Eigene Punkte für Sieg, Remis und Niederlage gibt es dann nicht.
        </p>
      ) : (
      <FormGrid cols={3}>
        <TextField label="Punkte Sieg" type="number" step="any" value={form.points_win} onChange={(value) => set("points_win", value)} placeholder={String(points.win ?? 3)} testId="override-points-win" />
        <TextField label="Remis" type="number" step="any" value={form.points_draw} onChange={(value) => set("points_draw", value)} placeholder={String(points.draw ?? 1)} testId="override-points-draw" />
        <TextField label="Niederlage" type="number" step="any" value={form.points_loss} onChange={(value) => set("points_loss", value)} placeholder={String(points.loss ?? 0)} testId="override-points-loss" />
      </FormGrid>
      )}
      <ZoneFields zones={zones} onChange={setZones} effective={division?.zones_effective} level={level} staffelCount={division?.staffeln?.length || 0}
        crossLocked={Boolean(division?.zones_cross_locked)} solo={solo} />
      <PrizeEditor rows={prizes} onChange={setPrizes} testId="division-prizes"
        emptyHint={season.prizes?.length ? `Wie die Season: ${season.prizes.map((row) => `${row.place}. ${row.text}`).join(" · ")}` : "Wie die Season – dort sind noch keine Gewinne eingetragen."} />
    </AdminSheet>
  );
}

/** Auf- und Abstieg dieser Liga N (F.2, #1627, Nr. 158): je Staffel, die Randfälle sagt der Hinweis. */
// `solo` (S12, #1629 P4): Spieler statt Teams in den Hinweisen.
function ZoneFields({ zones, onChange, effective, level, staffelCount = 0, crossLocked = false, solo = false }) {
  const teams = leagueTerms(solo ? SOLO : TEAM).side.many;
  const set = (key) => (value) => onChange((current) => ({ ...current, [key]: value }));
  // Plätze über alle Staffeln (#1627): nur dort zeigen, wo sie gelten - mehrere Staffeln, nicht nach oben in der obersten, nicht nach
  // unten in der untersten Liga. Ab dem ersten Abschluss einer Staffel sind sie gesperrt (Nr. 228).
  const cross = crossFieldsShown({ staffelCount, top: Boolean(effective?.top), bottom: Boolean(effective?.bottom), zones });
  const edge = [effective?.top ? "Als oberste Liga gibt es hier keinen Aufstieg." : "", effective?.bottom ? "Als unterste Liga gibt es hier keinen Abstieg." : ""]
    .filter(Boolean).join(" ");
  return (
    <fieldset className="space-y-2" data-testid="division-zones">
      <legend className="tls-type-small font-bold text-white/70">Auf- und Abstieg je Staffel</legend>
      <p className="tls-type-small text-white/55">
        Ergibt sich beim Abschluss aus dem Endstand und gilt für die nächste Season. Ausgeschiedene stehen hinten und belegen zuerst die Abstiegsplätze.
        {edge ? ` ${edge}` : level === 1 ? " Liga 1 ist die oberste: Ein Aufstieg zählt hier nicht." : ""}
      </p>
      <FormGrid cols={2}>
        <TextField label="Aufsteiger" type="number" min={0} max={10} value={zones.promote} onChange={set("promote")} testId="zones-promote" />
        <TextField label="Absteiger" type="number" min={0} max={10} value={zones.relegate} onChange={set("relegate")} testId="zones-relegate" />
        <TextField label="Relegation oben (freiwillig)" type="number" min={0} max={10} value={zones.playoff_promote} onChange={set("playoff_promote")}
          hint={`Vorbereitet: farbig in der Tabelle, die ${teams} bleiben vorerst in ihrer Liga.`} testId="zones-playoff-promote" />
        <TextField label="Relegation unten (freiwillig)" type="number" min={0} max={10} value={zones.playoff_relegate} onChange={set("playoff_relegate")}
          testId="zones-playoff-relegate" />
      </FormGrid>
      {/* Zielregel über Staffeln hinweg (#1627): nur, wo sie gilt. */}
      {cross.promote_best || cross.relegate_worst ? (
        <div className="space-y-2" data-testid="zones-cross">
          <p className="pt-1 tls-type-small font-bold text-white/70">Dazu über alle Staffeln dieser Liga</p>
          <p className="tls-type-small text-white/55">
            Etwa „Platz 1 jeder Staffel und die zwei besten Zweiten“. Kandidat ist je Staffel der erste Platz nach den Aufsteigern und den Relegationsplätzen, unten
            entsprechend. Verglichen wird nach Punkten je Spiel, dann nach Map-Differenz je Spiel; bei Gleichstand entscheidet die Leitung, ohne Los. Fest steht es erst, wenn
            alle Staffeln der Liga abgeschlossen sind. Leer oder 0: nur die Plätze je Staffel.
          </p>
          {crossLocked ? (
            <p className="tls-type-small text-warn" data-testid="zones-cross-locked">
              Gesperrt: In dieser Liga ist schon eine Staffel abgeschlossen. Ändern geht erst, wenn alle abgeschlossenen Staffeln dieser Liga im Reiter „Abschluss“ wieder geöffnet sind.
            </p>
          ) : null}
          <FormGrid cols={2}>
            {cross.promote_best ? (
              <TextField label="Beste Nächstplatzierte steigen auf" type="number" min={0} max={10} value={zones.promote_best ?? ""} onChange={set("promote_best")} placeholder="0"
                disabled={crossLocked} hint={`Die besten ${teams} auf dem ersten Platz nach Aufsteigern und Relegation.`} testId="zones-promote-best" />
            ) : null}
            {cross.relegate_worst ? (
              <TextField label="Schlechteste vor dem Abstieg steigen ab" type="number" min={0} max={10} value={zones.relegate_worst ?? ""} onChange={set("relegate_worst")} placeholder="0"
                disabled={crossLocked} hint={`Die schlechtesten ${teams} auf dem letzten Platz vor Relegation und Absteigern.`} testId="zones-relegate-worst" />
            ) : null}
          </FormGrid>
        </div>
      ) : null}
    </fieldset>
  );
}

export function SyncResults({ rows }) {
  if (!rows) return null;
  if (!rows.length) return <p className="tls-type-small text-white/55" data-testid="sync-results">Noch keine Staffel – nichts zu übertragen.</p>;
  return (
    <ul className="space-y-2" data-testid="sync-results" aria-live="polite">
      {rows.map((row) => {
        const summary = syncSummary(row);
        return (
          <li key={row.tournament_id} className="rounded-sm border border-white/10 bg-[#0A0A0A] px-3 py-2 tls-type-small">
            <div className="font-semibold text-white">{row.title}</div>
            <div className="tls-type-small text-white/65">{summary.head}{summary.applied.length ? ` · ${summary.applied.join(", ")}` : ""}</div>
            {summary.skipped.map((text) => <div key={text} className="mt-1 tls-type-small text-warn">Nicht übertragen – {text}</div>)}
          </li>
        );
      })}
    </ul>
  );
}

export function SeasonDivisionsTab({ data, form, set, canSeason, formProps, staffelCount, syncing, syncRows, onSync, onAddDivision, onEditDivision, onDelete,
  onCreateStaffel }) {
  const now = new Date();
  // Mit dem wirksamen Ende der Anmeldung (Nachmeldefrist #2422) vom Server.
  const season = seasonWithEnd(data);
  // Solo-Liga (#1629): Spieler statt Teams je Staffel.
  const solo = isSoloLeague(data.league);
  const { side } = leagueTerms(data.league);
  return (
    <div className="space-y-6">
      <section id="staffeln" className="scroll-mt-24 space-y-4 rounded-sm border border-white/10 bg-[#121212] p-4 md:p-5" aria-label="Ligen und Staffeln" data-testid="season-divisions">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="min-w-0">
            <h2 className="tls-type-section">Ligen und Staffeln</h2>
            <p className="mt-0.5 tls-type-small text-white/50">Liga 1, 2 … sind die Stufen der Season. In jeder entstehen Staffeln – je Staffel ein Liga-Turnier mit den Vorgaben der Season.</p>
          </div>
          {canSeason ? (
            <button type="button" onClick={onAddDivision} disabled={Boolean(data.divisions_locked)} data-testid="division-add"
              className="tls-btn tls-btn--quiet px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5 disabled:opacity-50">
              <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Liga {(data.divisions.at(-1)?.level || 0) + 1} anlegen
            </button>
          ) : null}
        </div>
        {canSeason && data.divisions_locked ? <p className="tls-type-small text-warn" data-testid="divisions-locked">{DIVISIONS_LOCKED_HINT}</p> : null}
        {!data.divisions.length ? <p className="tls-type-small text-white/55">Noch keine Liga. Lege Liga 1 an – darin entstehen die Staffeln.</p> : null}
        {data.divisions.map((division) => (
          <div key={division.id} className="border-t border-white/10 pt-4 first:border-t-0 first:pt-0" data-testid={`division-${division.level}`}>
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div className="min-w-0">
                <h3 className="font-bold text-white [overflow-wrap:anywhere]">
                  {division.label}
                  {division.status === "archived" ? <span className="ml-2 rounded-sm bg-white/5 px-2 py-0.5 align-middle tls-type-label text-white/55" data-testid={`division-archived-${division.level}`}>Archiviert</span> : null}
                </h3>
                {nicknameRepeatsLevel(division.nickname) ? (
                  <p className="tls-type-small text-warn" data-testid={`division-nickname-repeat-${division.level}`}>Der Beiname wiederholt die Stufe. Über den Stift leeren oder ändern.</p>
                ) : null}
                <p className="tls-type-small text-white/55">{settingsLine(division.settings, { solo })}{Object.keys(division.overrides || {}).length ? " · weicht von der Season ab" : ""}</p>
                <p className="tls-type-small text-white/55">{division.calendar.active_weeks} Spielwochen – höchstens {division.calendar.max_teams_per_staffel} {side.many} je Staffel</p>
                {division.zones_effective ? (
                  <p className="tls-type-small text-white/55" data-testid={`division-zones-${division.level}`}>Auf- und Abstieg: {zonesLine(division.zones_effective)}</p>
                ) : null}
              </div>
              {canSeason ? (
                <div className="flex items-center gap-1">
                  <button type="button" className={ICON_BUTTON} onClick={() => onEditDivision(division)} aria-label={`${division.label} bearbeiten`} data-testid={`division-edit-${division.level}`}>
                    <Pencil className="w-4 h-4" aria-hidden="true" />
                  </button>
                  <button type="button" className={`${ICON_DANGER} disabled:opacity-40 disabled:hover:text-white/50`} disabled={Boolean(data.divisions_locked)}
                    onClick={() => onDelete({ kind: "division", target: division, name: division.label })}
                    aria-label={`${division.label} löschen`} data-testid={`division-delete-${division.level}`}>
                    <Trash2 className="w-4 h-4" aria-hidden="true" />
                  </button>
                  {/* Mit Playoffs, Relegation (#2404) oder „beste Zweite“ (#2567) stehen die Staffeln ab dem ersten Abschluss fest - der Server sagt es je Liga. */}
                  <button type="button" onClick={() => onCreateStaffel(division)} data-testid={`staffel-add-${division.level}`}
                    disabled={Boolean(division.staffeln_locked)} aria-describedby={division.staffeln_locked ? `staffeln-locked-${division.level}` : undefined}
                    className="tls-btn tls-btn--primary px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5 disabled:opacity-40 disabled:cursor-not-allowed">
                    <Plus className="w-3.5 h-3.5" aria-hidden="true" /> Staffel anlegen
                  </button>
                </div>
              ) : null}
            </div>
            {canSeason && division.staffeln_locked ? (
              <p className="mt-2 tls-type-small text-white/60" id={`staffeln-locked-${division.level}`} data-testid={`staffeln-locked-${division.level}`}>
                {/* Der Grund kommt vom Server (#2567: auch „beste Zweite“) - ohne ihn der Text für Playoffs und Relegation. */}
                {division.staffeln_locked_reason ? `Gesperrt: ${division.staffeln_locked_reason}` : STAFFELN_LOCKED}
              </p>
            ) : null}
            {/* Wer auf eine Staffel wartet (#2539): angenommen, noch ohne Zuteilung - zuteilen im Eingang oder per Los. */}
            {division.waiting?.length ? (
              <div className="mt-2 tls-type-small text-white/70" data-testid={`division-waiting-${division.level}`}>
                <p className="font-semibold text-white">
                  {division.waiting.length === 1 ? `1 ${solo ? "Spieler wartet" : "Co-Team wartet"}` : `${division.waiting.length} ${solo ? "Spieler warten" : "Co-Teams warten"}`} auf eine Staffel
                </p>
                <p className="[overflow-wrap:anywhere]">
                  {division.waiting.map((row) => `${row.display_name || "Team"}${row.carry_over ? " (übernommen)" : ""}`).join(" · ")}
                </p>
              </div>
            ) : null}
            {/* Wie im Los: Wer das Startrecht noch nicht angenommen hat, wartet nicht auf eine Staffel - getrennt genannt. */}
            {division.waiting_start_right?.length ? (
              <p className="mt-1 tls-type-small text-white/60 [overflow-wrap:anywhere]" data-testid={`division-open-rights-${division.level}`}>
                Zusage offen: {division.waiting_start_right.map((row) => row.display_name || "Team").join(" · ")}
              </p>
            ) : null}
            {division.staffeln.length ? (
              <ul className="mt-3 divide-y divide-white/5 rounded-sm border border-white/10 bg-[#0A0A0A]">
                {division.staffeln.map((staffel) => (
                  <li key={staffel.tournament_id} className="flex flex-wrap items-center gap-x-3 gap-y-1 px-3 py-2" data-testid={`staffel-${division.level}-${staffel.staffel}`}>
                    <span className="font-semibold text-white">Staffel {staffel.staffel}</span>
                    <span className="tls-type-small text-white/55 tabular-nums">{staffel.participant_count} von {staffel.max_participants} {side.dative}</span>
                    {/* Stand aus der Season statt „Entwurf“ (#2453), dazu was fehlt - dieselbe Ableitung wie die Ablaufleiste im Überblick. */}
                    <StaffelStandBadge tournament={asStaffel(staffel, season)} season={season} now={now} testId={`staffel-stand-${division.level}-${staffel.staffel}`} />
                    <StaffelNeedsHint tournament={asStaffel(staffel, season)} season={season} now={now} testId={`staffel-needs-${division.level}-${staffel.staffel}`} />
                    <span className="ml-auto inline-flex flex-wrap items-center gap-x-3 gap-y-1">
                      {/* Staffel-Seite der Liga-Verwaltung (#2262): dort teilst du die Co-Teams zu und bedienst die Staffel. */}
                      <Link to={staffelAdminUrl(staffel.tournament_id)} data-testid={`staffel-open-${division.level}-${staffel.staffel}`}
                        className="inline-flex min-h-[44px] items-center gap-1 tls-type-label text-brand hover:text-white">
                        Staffel öffnen <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
                      </Link>
                      {/* Staffel löschen (#2106) nur vor dem Start - die Sperre prüft der Server. */}
                      {staffel.status === "draft" && canSeason ? (
                        <button type="button" className={ICON_DANGER} onClick={() => onDelete({ kind: "staffel", target: staffel, name: `${division.label} · Staffel ${staffel.staffel}` })}
                          aria-label={`Staffel ${staffel.staffel} löschen`} data-testid={`staffel-delete-${division.level}-${staffel.staffel}`}>
                          <Trash2 className="w-4 h-4" aria-hidden="true" />
                        </button>
                      ) : null}
                    </span>
                  </li>
                ))}
              </ul>
            ) : <p className="mt-2 tls-type-small text-white/50">Noch keine Staffel.</p>}
          </div>
        ))}
      </section>

      {canSeason ? (
        <SeasonTabForm {...formProps}>
          <FormSection title="Staffelgröße" testId="season-staffel-size"
            hint={`Wie viele ${side.many} höchstens in eine Staffel kommen. Der Kalender lässt gerade höchstens ${data.calendar?.max_teams_per_staffel ?? "–"} zu; mehr ${side.many} brauchen eine zweite Staffel.`}>
            <TextField label={`${side.many} je Staffel höchstens`} type="number" min={2} max={20} value={form.max_staffel_size} onChange={(value) => set("max_staffel_size", value)}
              testId="season-form-staffel-size" className="max-w-xs" />
          </FormSection>
        </SeasonTabForm>
      ) : null}

      {canSeason ? (
        <FormSection title="Vorgaben auf Staffeln übertragen" testId="season-sync" id="uebertragen" className="scroll-mt-24"
          hint="Regeltext und Map-Pool immer, auch bei gesperrten Staffeln; die Antwortfrist auf Terminvorschläge auch während der Season, nur nicht bei gesperrten; Termine und Kalender nur vor dem Start; Best of, Teamgröße, Mindestkader, Punkte und Fristen nur vor dem ersten Ergebnis. Die Sichtbarkeit gilt schon beim Speichern.">
          <button type="button" onClick={onSync} disabled={syncing || !staffelCount} data-testid="season-sync-run"
            className="tls-btn tls-btn--quiet px-4 py-2 rounded-sm tls-type-label inline-flex items-center gap-1.5 disabled:opacity-50">
            <ArrowRightLeft className="w-3.5 h-3.5" aria-hidden="true" /> {syncing ? "Übertrage …" : "Vorgaben übertragen"}
          </button>
          <SyncResults rows={syncRows} />
        </FormSection>
      ) : null}
    </div>
  );
}
