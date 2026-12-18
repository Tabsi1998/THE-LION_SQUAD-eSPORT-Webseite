// Eine Season verwalten (docs/LIGA.md, #1622) unter /admin/leagues/seasons/<id> - seit #2267 in Reitern nach dem Muster der Spielseite
// (#2249): Überblick · Leitstand (E.4) · Spielbetrieb · Termine · Anmeldung und Kader · Tabelle · Regelwerk und Sperrliste · Ligen und Staffeln, per
// Sprungmarke ansteuerbar (#termine, Abschnitte wie #kader oder #anmeldungen führen in ihren Reiter, lib/seasonTabs.js). Jede Angabe steht
// an genau einer Stelle; welcher Reiter welche Felder trägt, steht in TAB_FIELDS.
//
// Speichern je Reiter: Jeder Reiter mit Formular schickt nur seine Felder. Ungespeichertes bleibt beim Reiterwechsel (Punkt am Reiter,
// Rückfrage mit „Jetzt speichern“), beim Verlassen der Seite fragt die Seite nach. Bausteine mit eigenem Speichern (Map-Pool,
// Ergebnisregeln, Terminregeln, Sperrliste, Anmeldungen, Kader) bleiben nach dem ersten Besuch ihres Reiters geladen - ein Wechsel
// verliert auch dort nichts.
//
// Eine Staffel ist ein Turnier - angelegt wird es hier, die Co-Teams teilt die Staffel-Seite zu (#2262). Änderungen an der Season
// gelten für bestehende Staffeln erst nach „Vorgaben auf Staffeln übertragen“.
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Link, useLocation, useNavigate, useParams } from "react-router-dom";
import { ArrowLeft, Ban, CalendarClock, CopyPlus, RefreshCw, RotateCcw, Trash2, X } from "lucide-react";
import { api, formatApiError } from "@/lib/api";
import { AdminLayout } from "@/components/tls/AdminLayout";
import { AdminTabBar } from "@/components/tls/AdminTabBar";
import { FormSection } from "@/components/tls/AdminForm";
import { useConfirm } from "@/components/tls/ConfirmDialog";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useNavigationGuard } from "@/lib/navigationGuard";
import { accentStyle } from "@/lib/leagueLook";
import { selectableModes } from "@/lib/gameMatchData";
import { LeagueEmblem } from "@/components/tls/league/public/LeagueLook";
import { formatWhen } from "@/lib/datetime";
import {
  VISIBILITY_SHORT, isCancelledSeason, longestSeries, modeOrderProblem, orderLengthNote, sameOrder, seasonToForm, settingsLine,
} from "@/lib/league";
import { SeasonCancelledNotice } from "@/components/tls/league/public/SeasonCancelledNotice";
import { SEASON_TABS, TAB_FIELDS, dirtyTabs, rebaseForm, rulesNotice as noticeOf, seasonTarget, tabPayload } from "@/lib/seasonTabs";
import { LeagueDeleteSheet } from "./LeagueDeleteSheet";
import { SeasonDatesTab } from "./SeasonDatesTab";
import { SeasonDeskTab } from "./SeasonDeskTab";
import { DivisionSheet, SeasonDivisionsTab, SyncResults } from "./SeasonDivisionsTab";
import { SeasonEntryTab } from "./SeasonEntryTab";
import { SeasonOverviewTab } from "./SeasonOverviewTab";
import { SeasonPlayTab } from "./SeasonPlayTab";
import { useSeasonReadiness } from "./SeasonReadinessPanel";
import { SeasonProtestsTab } from "./SeasonProtestsTab";
import { SeasonRulesTab } from "./SeasonRulesTab";
import { SeasonSanctionsTab } from "./SeasonSanctionsTab";
import { SeasonCloseTab } from "./SeasonCloseTab";
import { SeasonRewardsTab } from "./SeasonRewardsTab";
import { SeasonSuccessorSheet } from "./SeasonSuccessorSheet";
import { SeasonCancelSheet } from "./SeasonCancelSheet";
import { SeasonRestoreSheet } from "./SeasonRestoreSheet";
import { SeasonRecomputeSheet } from "./SeasonRecomputeSheet";
import { SeasonTableLinks } from "./SeasonTablePanel";
import { SeasonPointsFields, SeasonTableRules } from "./SeasonTableRules";
import { SeasonTabForm } from "./SeasonTabForm";
import { toast } from "sonner";
import { isSoloLeague, participantLabel } from "@/lib/leagueParticipants";

const SAVE_LABELS = {
  ueberblick: "Überblick speichern", spielbetrieb: "Spielbetrieb speichern", termine: "Termine speichern", anmeldung: "Anmeldung und Kader speichern",
  tabelle: "Tabelle speichern", ligen: "Staffelgröße speichern",
};
const SAVED_TEXT = {
  ueberblick: "Überblick gespeichert.", spielbetrieb: "Spielbetrieb gespeichert.", termine: "Termine gespeichert.", anmeldung: "Anmeldung und Kader gespeichert.",
  tabelle: "Tabelle gespeichert.", ligen: "Staffelgröße gespeichert.",
};
const labelOf = (key) => SEASON_TABS.find((row) => row.key === key)?.label || key;

/** Rollt zu einem Abschnitt, sobald er da ist - manche Bausteine laden ihre Daten erst. Lädt darüber noch etwas nach und schiebt
 * den Abschnitt weg, rollt es nach, bis seine Lage drei Takte still steht (höchstens 4 s). Rollt die Person selbst, hört es auf. */
function useScrollToSection(section, tab, ready) {
  useEffect(() => {
    if (!section || !ready) return undefined;
    let tries = 0;
    let stable = 0;
    let lastTop = null;
    let userScrolled = false;
    const stopOnUser = () => { userScrolled = true; };
    window.addEventListener("wheel", stopOnUser, { passive: true });
    window.addEventListener("touchmove", stopOnUser, { passive: true });
    window.addEventListener("keydown", stopOnUser);
    const stop = () => {
      window.clearInterval(timer);
      window.removeEventListener("wheel", stopOnUser);
      window.removeEventListener("touchmove", stopOnUser);
      window.removeEventListener("keydown", stopOnUser);
    };
    const timer = window.setInterval(() => {
      tries += 1;
      const node = document.getElementById(section);
      if (userScrolled || tries > 40) {
        stop();
        return;
      }
      if (!node) return;
      const top = Math.round(node.getBoundingClientRect?.().top ?? 0);
      if (lastTop === null || Math.abs(top - lastTop) > 2) {
        node.scrollIntoView?.({ block: "start" });
        lastTop = Math.round(node.getBoundingClientRect?.().top ?? 0);
        stable = 0;
      } else if (++stable >= 3) {
        stop();
      }
    }, 100);
    return stop;
  }, [section, tab, ready]);
}

export default function AdminLeagueSeasonPage() {
  const { seasonId } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const confirm = useConfirm();
  const idBase = useId().replace(/:/g, "");
  const target = seasonTarget(location.hash);
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [form, setForm] = useState(null);
  const [saving, setSaving] = useState("");
  const [pendingSync, setPendingSync] = useState(0);
  const [syncRows, setSyncRows] = useState(null);
  const [syncing, setSyncing] = useState(false);
  const [divisionSheet, setDivisionSheet] = useState(null);
  const [deleting, setDeleting] = useState(null);
  const [successorOpen, setSuccessorOpen] = useState(false);
  const [cancelOpen, setCancelOpen] = useState(false);
  // Absage zurücknehmen (#2745): Blatt offen bzw. danach der Hinweis „Jetzt neue Termine setzen“ samt Hinweisen des Servers.
  const [restoreOpen, setRestoreOpen] = useState(false);
  const [restored, setRestored] = useState(null);
  const [recomputeOpen, setRecomputeOpen] = useState(false);
  const [overrideReason, setOverrideReason] = useState("");
  const [seasonModes, setSeasonModes] = useState(null);
  const [poolDirty, setPoolDirty] = useState(false);
  const [rulesView, setRulesView] = useState(null);
  const [visited, setVisited] = useState(() => [target.tab]);
  const savedRef = useRef(null);

  // Eine andere Season in derselben Seite (z. B. nach „Neue Season aus …“, F.2): nichts vom alten Stand mitnehmen.
  useEffect(() => () => {
    savedRef.current = null;
    setData(null);
    setForm(null);
    setRestored(null);
  }, [seasonId]);

  const load = useCallback(async (reset = []) => {
    try {
      const { data: body } = await api.get(`/admin/leagues/seasons/${seasonId}`);
      const fresh = seasonToForm(body.season);
      const old = savedRef.current;
      savedRef.current = fresh;
      setData(body);
      setError("");
      setForm((current) => rebaseForm(current, old, fresh, reset));
    } catch (err) {
      setError(formatApiError(err.response?.data?.detail));
    }
  }, [seasonId]);
  useEffect(() => { load(); }, [load]);
  const reload = useCallback(() => load(), [load]);
  useApiInvalidation(reload, ["leagues", "map-pools"]);

  // Zuständigkeiten (#2203): Der Server schickt, was diese Person hier darf - und prüft selbst noch einmal.
  const can = (capability) => !data?.capabilities || data.capabilities.includes(capability);
  const canSeason = can("season");
  const canRules = can("rules");
  const season = data?.season;
  // Solo-Liga (#1629, P1): 1 gegen 1, Spieler statt Co-Teams - die Reiter blenden aus, was es für Spieler (noch) nicht gibt.
  const solo = isSoloLeague(data?.league);
  // Abgesagt (#2607): oben Schild, Grund und der Weg zum Neustart; Absagen, Löschen und „Neue Season aus …“ entfallen.
  const cancelled = isCancelledSeason(season);
  const saved = useMemo(() => (season ? seasonToForm(season) : null), [season]);
  const staffelCount = (data?.divisions || []).reduce((sum, division) => sum + division.staffeln.length, 0);
  const readinessVersion = data ? `${season.updated_at}-${data.map_pool?.version ?? 0}-${data.divisions.length}-${staffelCount}` : "";
  const readiness = useSeasonReadiness(seasonId, readinessVersion);

  // Stand des Regelwerks (B.2) für Überblick und Reiter Regelwerk - lesen darf es nur „Regeln veröffentlichen“.
  useEffect(() => {
    if (!data || !canRules) return undefined;
    let alive = true;
    api.get(`/admin/league-rules/league_season/${seasonId}`).then(({ data: body }) => alive && setRulesView(body || null)).catch(() => alive && setRulesView(null));
    return () => { alive = false; };
  }, [data, canRules, seasonId]);
  const notice = noticeOf(rulesView, readiness.result);
  const rulesLink = canRules ? `/admin/leagues/rules/league_season/${seasonId}` : "";

  // Welche Reiter diese Person sieht: Termine nur mit „Season konfigurieren“, Anmeldung und Kader mit einer der passenden Zuständigkeiten.
  const tabs = SEASON_TABS.filter((row) => (row.key === "termine" ? canSeason : row.key === "anmeldung" ? canSeason || can("applications") || can("roster")
    : row.key === "strafen" ? can("sanctions") : true));
  const tab = tabs.some((row) => row.key === target.tab) ? target.tab : tabs[0].key;
  useEffect(() => { setVisited((current) => (current.includes(tab) ? current : [...current, tab])); }, [tab]);
  useScrollToSection(target.section, tab, Boolean(data));

  const formDirty = useMemo(() => dirtyTabs(form, saved), [form, saved]);
  const dirty = { ...formDirty, spielbetrieb: formDirty.spielbetrieb || poolDirty };
  const dirtyLabels = tabs.filter((row) => dirty[row.key]).map((row) => row.label);
  const set = (key, value) => setForm((current) => ({ ...current, [key]: value }));
  const discard = (key) => setForm((current) => ({ ...current, ...Object.fromEntries(TAB_FIELDS[key].map((field) => [field, saved[field]])) }));

  // Seite verlassen mit Ungespeichertem: nachfragen. Ein anderer Reiter ist kein Verlassen (gleiche Adresse, andere Sprungmarke).
  const asking = useRef(false);
  useNavigationGuard({
    blocks: (nextPathname) => nextPathname !== location.pathname && dirtyLabels.length > 0,
    onBlocked: (proceed) => {
      if (asking.current) return;
      asking.current = true;
      confirm({
        title: "Nicht gespeicherte Änderungen",
        description: `In ${dirtyLabels.join(", ")} ist noch etwas nicht gespeichert. Verlässt du die Seite, geht es verloren.`,
        confirmLabel: "Verwerfen und weiter",
        cancelLabel: "Zurück zur Seite",
        tone: "danger",
      }).then((leave) => {
        asking.current = false;
        if (leave) proceed();
      });
    },
  });
  useEffect(() => {
    if (!dirtyLabels.length) return undefined;
    const warn = (event) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirtyLabels.length]);

  // Modus je Map (#2206): inaktive und archivierte Modi nur, wo die Season sie schon hat.
  const modes = useMemo(() => selectableModes(data?.game?.modes, data?.season?.game_mode_order), [data]);
  // „Modus je Map“ ist so lang wie die längste Serie (#2207): Best of der Season oder einer Liga N.
  const longest = longestSeries(form?.best_of, data?.divisions);
  // Altbestand (#2207): Eine gespeicherte Reihenfolge, die nicht zur Serie passt, bleibt unverändert speicherbar.
  const savedOrder = season?.game_mode_order || [];
  const orderEdited = form ? !sameOrder(form.game_mode_order, savedOrder) : false;
  const bestOfEdited = form ? String(form.best_of) !== String(season?.best_of) : false;
  const draft = (season?.status || "draft") === "draft";
  const orderNote = form && !orderEdited ? orderLengthNote(savedOrder, longest) : "";

  const save = async (key) => {
    if (!form || saving) return false;
    if (key === "spielbetrieb") {
      const problem = orderEdited || (draft && bestOfEdited) ? modeOrderProblem(form.game_mode_order, longest) : "";
      if (problem) {
        toast.error(problem);
        return false;
      }
    }
    const body = tabPayload(key, form, saved, { maps: longest, savedOrder });
    // Notausnahme des Superadmins beim Veröffentlichen trotz Problemen (#2207) - der Server prüft selbst.
    if (key === "ueberblick" && overrideReason.trim()) body.readiness_override_reason = overrideReason.trim();
    setSaving(key);
    let ok = false;
    try {
      const { data: answer } = await api.patch(`/admin/leagues/seasons/${seasonId}`, body);
      toast.success(answer.changed?.length ? SAVED_TEXT[key] : "Keine Änderung.");
      (answer.warnings || []).forEach((text) => toast.warning(text));
      if (key === "ueberblick") setOverrideReason("");
      if (answer.visibility_applied) toast.success(`Sichtbarkeit für ${answer.visibility_applied === 1 ? "1 Staffel" : `${answer.visibility_applied} Staffeln`} geändert.`);
      setPendingSync(answer.staffeln_to_sync || 0);
      await load([key]);
      ok = true;
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
    setSaving("");
    return ok;
  };

  // Reiter wechseln: Ungespeichertes bleibt, die Seite fragt aber einmal, ob jetzt gespeichert werden soll.
  const go = async (anchor) => {
    const next = seasonTarget(`#${anchor}`).tab;
    // Der Map-Pool speichert für sich („Modi und Maps speichern“): Er bleibt beim Wechsel erhalten, die Seite sagt es aber.
    if (next !== tab && tab === "spielbetrieb" && poolDirty && !formDirty[tab]) {
      const stay = await confirm({
        title: "Modi und Maps sind nicht gespeichert",
        description: "Der Map-Pool bleibt erhalten, solange die Seite offen ist – der Reiter trägt dann einen Punkt. Gespeichert wird er mit „Modi und Maps speichern“.",
        confirmLabel: "Zurück zum Map-Pool",
        cancelLabel: "Später speichern",
        tone: "info",
      });
      if (stay) return;
    }
    if (next !== tab && formDirty[tab] && SAVE_LABELS[tab]) {
      const now = await confirm({
        title: `„${labelOf(tab)}“ ist nicht gespeichert`,
        description: "Deine Änderungen bleiben erhalten, solange die Seite offen ist – der Reiter trägt dann einen Punkt. Jetzt speichern?",
        confirmLabel: "Jetzt speichern",
        cancelLabel: "Später speichern",
        tone: "info",
      });
      if (now && !await save(tab)) return;
    }
    navigate({ pathname: location.pathname, search: location.search, hash: anchor === SEASON_TABS[0].key ? "" : `#${anchor}` }, { replace: true });
  };

  // Das Ergebnis je Staffel steht dort, wo übertragen wurde: oben unter dem Hinweis (aus jedem Reiter) oder im Reiter Ligen und Staffeln.
  const sync = async (from = "ligen") => {
    setSyncing(true);
    try {
      const { data: body } = await api.post(`/admin/leagues/seasons/${seasonId}/sync`);
      setSyncRows({ from, rows: body.staffeln || [] });
      setPendingSync(0);
      toast.success("Vorgaben übertragen.");
      await reload();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
    setSyncing(false);
  };

  const createStaffel = async (division) => {
    const ok = await confirm({
      title: `Staffel in ${division.label} anlegen?`,
      // Liga-Wörter (Paket D, #2262): kein „Liga-Turnier“, kein „Entwurf“.
      description: `Eine Staffel mit allen Vorgaben der Season (${settingsLine(division.settings, { solo })}), noch vor dem Start. Danach teilst du auf der Staffel-Seite die ${solo ? "Spieler" : "Co-Teams"} zu.`,
      confirmLabel: "Staffel anlegen",
    });
    if (!ok) return;
    try {
      const { data: created } = await api.post(`/admin/leagues/divisions/${division.id}/staffeln`, {});
      toast.success(`Staffel ${created.staffel} angelegt.`);
      await reload();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
  };

  // Löschen und „Archivieren statt löschen“ (#2106): eine gelöschte Season führt zurück zur Übersicht.
  const afterDelete = (kind) => {
    setDeleting(null);
    if (kind === "season") navigate("/admin/leagues");
    else reload();
  };
  const archive = async ({ kind, target: item, name }) => {
    try {
      if (kind === "season") await api.patch(`/admin/leagues/seasons/${item.id}`, { status: "archived" });
      else await api.patch(`/admin/leagues/divisions/${item.id}`, { status: "archived" });
      toast.success(`${name} archiviert.`);
      setDeleting(null);
      await load(kind === "season" ? ["ueberblick"] : []);
      return true;
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
      return false;
    }
  };

  const savePool = async (body) => {
    try {
      const response = await api.put(`/admin/leagues/seasons/${seasonId}/map-pool`, body);
      toast.success("Map-Pool gespeichert.");
      (response?.data?.warnings || []).forEach((text) => toast.warning(text));
      await reload();
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
    }
  };
  const clearPool = async () => {
    if (!await confirm({ title: "Map-Pool entfernen?", description: "Ohne Pool kann in der Liga niemand mit Maps melden. Bestehende Staffeln verlieren ihre Kopie erst beim nächsten Übertragen – und nur, solange sie noch kein Ergebnis haben.", confirmLabel: "Entfernen" })) return false;
    try {
      const response = await api.delete(`/admin/leagues/seasons/${seasonId}/map-pool`);
      toast.success("Map-Pool entfernt.");
      (response?.data?.warnings || []).forEach((text) => toast.warning(text));
      await reload();
      return true;
    } catch (err) {
      toast.error(formatApiError(err.response?.data?.detail));
      return false;
    }
  };

  const formProps = (key) => ({ tab: key, submitLabel: SAVE_LABELS[key], dirty: formDirty[key], saving: saving === key, onSave: save, onDiscard: discard });
  const panels = data && form ? {
    ueberblick: () => (
      <SeasonOverviewTab data={data} form={form} set={set} setForm={setForm} saved={saved} canSeason={canSeason} readiness={readiness}
        overrideReason={overrideReason} onOverrideReason={setOverrideReason} onJump={go} rulesNotice={notice} rulesLink={rulesLink}
        formProps={formProps("ueberblick")} now={new Date()} />
    ),
    // Leitstand (E.4, Nr. 152): offene Aufgaben, Protokoll und Rundnachricht - lesen darf jede Zuständigkeit, der Server filtert.
    leitstand: () => <SeasonDeskTab seasonId={seasonId} divisions={data.divisions} solo={solo} />,
    spielbetrieb: () => (
      <SeasonPlayTab seasonId={seasonId} data={data} form={form} set={set} canSeason={canSeason} readiness={readiness} formProps={formProps("spielbetrieb")} solo={solo}
        modes={modes} longest={longest} orderNote={orderNote} seasonModes={seasonModes} onSeasonModes={setSeasonModes} onPoolDirty={setPoolDirty}
        onSavePool={savePool} onClearPool={clearPool} onPendingSync={setPendingSync} reload={reload} />
    ),
    termine: () => <SeasonDatesTab seasonId={seasonId} data={data} form={form} set={set} canSeason={canSeason} formProps={formProps("termine")} />,
    anmeldung: () => (
      <SeasonEntryTab seasonId={seasonId} season={season} form={form} set={set} canSeason={canSeason} canApplications={can("applications")} canRoster={can("roster")}
        formProps={formProps("anmeldung")} onJump={go} applicationsWaiting={data.applications_waiting || 0} solo={solo}
        lateRegistration={data.late_registration || null} onReload={reload} />
    ),
    tabelle: () => (
      <div className="space-y-6">
        {canSeason ? (
          <SeasonTabForm {...formProps("tabelle")}>
            <FormSection title="Punkte und Gleichstand" id="punkte" className="scroll-mt-24" testId="season-points"
              hint="Wie die Tabelle rechnet. Liga N kann die Punkte abweichend festlegen.">
              <SeasonPointsFields form={form} set={set} />
              <SeasonTableRules form={form} set={set} />
            </FormSection>
          </SeasonTabForm>
        ) : null}
        {/* Tabelle und Gleichstand-Entscheid je Staffel stehen auf der Staffel-Seite (#2262, Nr. 190) - hier nur der Weg dorthin. */}
        <div id="gleichstand" className="scroll-mt-24"><SeasonTableLinks divisions={data.divisions} /></div>
      </div>
    ),
    // Proteste (E.2, #1619): Eingang für „Proteste“, Einstellungen für „Season konfigurieren“ (lesen darf jede Zuständigkeit).
    proteste: () => <SeasonProtestsTab seasonId={seasonId} canSeason={canSeason} canDisputes={can("disputes")} />,
    // Strafen (E.3): eigener Reiter - Formular oben, darunter die Strafen der Season.
    strafen: () => <SeasonSanctionsTab seasonId={seasonId} league={data.league} />,
    // Abschluss (F.1, #1645): Endstand je Staffel festhalten - eigenes Laden, eigene Knöpfe.
    abschluss: () => <SeasonCloseTab seasonId={seasonId} canResults={can("results")} canMatches={can("matches")} league={data.league} />,
    // Belohnungen (F.4, #2214): eigenes Laden und Speichern - lesen jede Zuständigkeit, ändern „Season konfigurieren“ (der Server prüft).
    belohnungen: () => <SeasonRewardsTab seasonId={seasonId} league={data.league} />,
    regelwerk: () => (
      <SeasonRulesTab seasonId={seasonId} season={season} canSeason={canSeason} canRules={canRules} rulesView={rulesView} rulesNotice={notice}
        rulesLink={rulesLink} onPendingSync={setPendingSync} />
    ),
    ligen: () => (
      <SeasonDivisionsTab data={data} form={form} set={set} canSeason={canSeason} formProps={formProps("ligen")} staffelCount={staffelCount} syncing={syncing}
        syncRows={syncRows?.from === "ligen" ? syncRows.rows : null} onSync={() => sync("ligen")} onAddDivision={() => setDivisionSheet({})} onEditDivision={setDivisionSheet} onDelete={setDeleting}
        onCreateStaffel={createStaffel} />
    ),
  } : {};

  return (
    <AdminLayout>
      <Link to="/admin/leagues" data-testid="season-back" className="inline-flex items-center gap-1.5 tls-type-label text-white/50 hover:text-brand">
        <ArrowLeft className="w-3.5 h-3.5" aria-hidden="true" /> Liga
      </Link>
      {error ? <p className="mt-6 tls-type-small text-warn" role="alert" data-testid="season-error">{error}</p> : null}
      {data && form ? (
        <>
          <div className="mt-3 mb-5 flex flex-wrap items-end justify-between gap-3">
            <div className="flex min-w-0 items-center gap-3" style={accentStyle(data.league.accent_color)}>
              <LeagueEmblem src={data.look?.emblem_url} size={48} testId="season-head-emblem" />
              <div className="min-w-0">
                <h1 className="tls-type-title break-words">{data.league.name} · {season.name}</h1>
                <p className="mt-1 tls-type-small text-white/60" data-testid="season-head">
                  {data.game?.name || "Spiel fehlt"} · {participantLabel(data.league)} · ab {formatWhen(season.start_date, { time: false })} · Sichtbarkeit: {VISIBILITY_SHORT[season.visibility]}
                </p>
              </div>
            </div>
            {/* Löschen (#2106): nur als Entwurf ohne Staffel mit Co-Teams oder Spielen - sonst bietet das Blatt Archivieren an.
                Daneben „Neue Season aus …“ (F.2, #1627): Die Vorschau sagt, ob es geht - erst eine abgeschlossene Season. */}
            {can("manage") ? (
              <div className="flex flex-wrap items-center gap-2">
                {/* Aus dem Vorgänger übernommen (F.2, Nr. 162): Wurde dessen Endstand korrigiert, rechnet der Knopf die Übernahme neu - nur vor dem Start. */}
                {cancelled ? null : season.predecessor_id ? (
                  <button type="button" onClick={() => setRecomputeOpen(true)} data-testid="season-recompute"
                    className="tls-btn tls-btn--quiet px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5">
                    <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" /> Übernahme neu berechnen
                  </button>
                ) : null}
                {/* Solo-Liga (#1629, P4, S9): Folge-Season und Startrechte je Person wie bei Co-Teams.
                    Abgesagt (#2607): Aus einer abgesagten Season gibt es keine neue - der Hinweis oben zeigt den Weg über den Vorgänger. */}
                {cancelled ? null : (
                  <button type="button" onClick={() => setSuccessorOpen(true)} data-testid="season-successor"
                    className="tls-btn tls-btn--secondary px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5 disabled:opacity-50">
                    <CopyPlus className="w-3.5 h-3.5" aria-hidden="true" /> Neue Season aus {season.name}
                  </button>
                )}
                {/* Absage zurücknehmen (#2745, Nr. 310): das Gegenstück - mit Vorschau, Grund und Nachricht „findet doch statt“. */}
                {/* Brach ein Zurücknehmen ab (`restore_pending`), steht derselbe Knopf als „Zurücknehmen fortsetzen“ da. */}
                {cancelled || data.restore_pending ? (
                  <button type="button" onClick={() => setRestoreOpen(true)} data-testid="season-restore"
                    className="tls-btn tls-btn--primary px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5">
                    <RotateCcw className="w-3.5 h-3.5" aria-hidden="true" /> {cancelled ? "Absage zurücknehmen" : "Zurücknehmen fortsetzen"}
                  </button>
                ) : null}
                {/* Season absagen (#2607, Nr. 302): ein Knopf mit Grund und Nachricht an alle - nur bis zum Start. */}
                {/* Solange ein Zurücknehmen offen ist (Review #2745), erst fortsetzen - der Server sperrt das Absagen dann ebenso. */}
                {cancelled || data.restore_pending || ["completed", "archived"].includes(season.status) ? null : (
                  <button type="button" onClick={() => setCancelOpen(true)} data-testid="season-cancel"
                    className="tls-btn tls-btn--secondary px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5">
                    <Ban className="w-3.5 h-3.5" aria-hidden="true" /> Season absagen
                  </button>
                )}
                {cancelled ? null : (
                  <button type="button" onClick={() => setDeleting({ kind: "season", target: season, name: season.name })} data-testid="season-delete"
                    className="tls-btn tls-btn--danger px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5">
                    <Trash2 className="w-3.5 h-3.5" aria-hidden="true" /> Season löschen
                  </button>
                )}
              </div>
            ) : null}
          </div>
          {cancelled ? (
            <SeasonCancelledNotice season={season} className="mb-5" testId="season-admin-cancelled">
              <p className="mt-2 tls-type-small text-white/70" data-testid="season-admin-cancelled-next">
                Soll die Season doch stattfinden, nimmst du die Absage mit „Absage zurücknehmen“ zurück – Season, Staffeln und Anmeldungen
                bekommen ihren Stand von vorher. Für einen Neustart ohne die alten Anmeldungen legst du eine neue Season an
                {season.predecessor?.id ? (
                  <> – mit <Link to={`/admin/leagues/seasons/${season.predecessor.id}`} className="font-semibold text-brand underline-offset-2 hover:underline"
                    data-testid="season-admin-cancelled-predecessor">„Neue Season aus {season.predecessor.name}“</Link> gelten dessen Startrechte weiter.</>
                ) : (
                  <> in der <Link to="/admin/leagues" className="font-semibold text-brand underline-offset-2 hover:underline">Liga-Übersicht</Link>.</>
                )}
              </p>
            </SeasonCancelledNotice>
          ) : null}
          {/* Nach „Absage zurücknehmen“ (#2745): der nächste Schritt - neue Termine - und was der Server dazu sagt. */}
          {restored && !cancelled ? (
            <div role="status" className="mb-5 rounded-sm border border-brand/40 bg-brand/5 px-4 py-3" data-testid="season-restored">
              <div className="flex flex-wrap items-center justify-between gap-3">
                {/* Stehen schon Termine in der Zukunft (`dates_set`), nur kurz prüfen - sonst neue setzen. */}
                <p className="tls-type-body text-white" data-testid="season-restored-text">
                  <strong className="font-semibold">Absage zurückgenommen.</strong>{" "}
                  {restored.datesSet ? "Termine stehen – prüf sie kurz." : "Jetzt neue Termine setzen – Start, Anmeldefenster und Spielwochen."}
                </p>
                <div className="flex items-center gap-2">
                  {tabs.some((row) => row.key === "termine") ? (
                    <button type="button" onClick={() => go("termine")} data-testid="season-restored-dates"
                      className="tls-btn tls-btn--primary px-3 py-1.5 rounded-sm tls-type-label inline-flex items-center gap-1.5">
                      <CalendarClock className="w-3.5 h-3.5" aria-hidden="true" /> Zu den Terminen
                    </button>
                  ) : null}
                  <button type="button" onClick={() => setRestored(null)} aria-label="Hinweis schließen" data-testid="season-restored-close"
                    className="rounded-sm p-1.5 text-white/50 hover:text-white focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand">
                    <X className="h-4 w-4" aria-hidden="true" />
                  </button>
                </div>
              </div>
              {restored.hints?.length ? (
                <ul className="mt-2 list-disc space-y-1 pl-5 tls-type-small text-warn" data-testid="season-restored-hints">
                  {restored.hints.map((text) => <li key={text} className="break-words">{text}</li>)}
                </ul>
              ) : null}
            </div>
          ) : null}

          {pendingSync > 0 ? (
            <div role="status" className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-warn" data-testid="season-sync-hint">
              <span>Gespeichert. Die {pendingSync === 1 ? "bestehende Staffel trägt" : `${pendingSync} bestehenden Staffeln tragen`} noch die alten Werte.</span>
              <button type="button" onClick={() => sync("oben")} disabled={syncing} data-testid="season-sync-now"
                className="tls-btn tls-btn--primary px-3 py-1.5 rounded-sm tls-type-label disabled:opacity-50">Jetzt übertragen</button>
            </div>
          ) : null}
          {syncRows?.from === "oben" ? (
            <div className="mb-5 rounded-sm border border-white/10 bg-[#121212] p-4" data-testid="season-sync-top">
              <div className="mb-2 flex items-center justify-between gap-3">
                <span className="tls-type-label text-brand">Übertragen</span>
                <button type="button" onClick={() => setSyncRows(null)} aria-label="Ergebnis schließen" data-testid="season-sync-top-close"
                  className="rounded-sm p-1.5 text-white/50 hover:text-white focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand">
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
              <SyncResults rows={syncRows.rows} />
            </div>
          ) : null}

          <AdminTabBar tabs={tabs} active={tab} dirty={dirty} onSelect={go} idBase={idBase} label="Bereiche der Season" testPrefix="season" />
          {tabs.filter((row) => visited.includes(row.key) || row.key === tab).map((row) => (
            <div key={row.key} role="tabpanel" id={`${idBase}-panel-${row.key}`} aria-labelledby={`${idBase}-tab-${row.key}`} hidden={row.key !== tab}
              data-testid={`season-panel-${row.key}`} className="min-w-0">
              {panels[row.key]()}
            </div>
          ))}

          {divisionSheet ? (
            <DivisionSheet division={divisionSheet.id ? divisionSheet : null} season={season} nextLevel={(data.divisions.at(-1)?.level || 0) + 1}
              divisionsLocked={Boolean(data.divisions_locked)} solo={solo}
              onClose={() => setDivisionSheet(null)} onSaved={() => { setDivisionSheet(null); reload(); }} />
          ) : null}
          {recomputeOpen ? (
            <SeasonRecomputeSheet season={season} onClose={() => setRecomputeOpen(false)} onDone={() => { setRecomputeOpen(false); reload(); }} />
          ) : null}
          {cancelOpen ? (
            <SeasonCancelSheet season={season} onClose={() => setCancelOpen(false)} onDone={() => { setCancelOpen(false); setRestored(null); reload(); }} />
          ) : null}
          {restoreOpen ? (
            <SeasonRestoreSheet season={season} onClose={() => setRestoreOpen(false)}
              onDone={(answer) => { setRestoreOpen(false); setRestored({ hints: answer?.hints || [], datesSet: Boolean(answer?.dates_set) }); reload(); }} />
          ) : null}
          {successorOpen ? (
            <SeasonSuccessorSheet season={season} solo={solo} onClose={() => setSuccessorOpen(false)}
              onCreated={(created) => { setSuccessorOpen(false); navigate(`/admin/leagues/seasons/${created.id}`); }} />
          ) : null}
          {deleting ? (
            <LeagueDeleteSheet kind={deleting.kind} target={deleting.target} name={deleting.name} onClose={() => setDeleting(null)}
              onDeleted={() => afterDelete(deleting.kind)} onArchive={deleting.kind === "staffel" ? undefined : () => archive(deleting)} />
          ) : null}
        </>
      ) : null}
    </AdminLayout>
  );
}
