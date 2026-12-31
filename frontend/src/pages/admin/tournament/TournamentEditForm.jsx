// Turnier-Bearbeitung (#223): das Formular des Turniers (Stammdaten, Format, Regeln, Preise, Abrechnung).
import { useEffect, useState } from "react";
import { api, formatApiError, formatRequestError } from "@/lib/api";
import { FormActions, FormColumns, FormGrid, FormSection } from "@/components/tls/AdminForm";
import { PartnerPicker } from "@/components/tls/PartnerPicker";
import { PlatformField } from "@/components/tls/PlatformField";
import { cleanPlatforms, platformsOf } from "@/lib/platforms";
import { AutoBannerStats } from "@/components/tls/AutoBannerStats";
import { CheckField, TextField, SelectField as SelectInput } from "@/components/tls/FormFields";
import { ImageUpload } from "@/components/tls/ImageUpload";
import { EventMembershipLine } from "@/pages/admin/event/EventProgramPanel";
import { EventBillingSection } from "@/components/tls/EventBillingSection";
import { normalizeDateTimeFields, toDateTimeLocalInput } from "@/lib/datetime";
import { buildDirtyPayload, hasPayloadChanges } from "@/lib/dirtyPayload";
import { billingFormError, formToBilling, tournamentBillingToForm } from "@/lib/pricing";
import { toast } from "sonner";
import { AlertTriangle, RefreshCw } from "lucide-react";
import { dateWarnings } from "@/lib/tournamentDateWarnings";
import { useAuth } from "@/context/AuthContext";
import { gameOptionLabel, selectableGames } from "@/lib/gameLabels";
import { RULE_PRESETS, ruleModeSummary, rulePresetKey, rulePresetWarnings } from "@/lib/tournamentRulePresets";
import { tournamentFormatOptions } from "@/lib/tournamentLabels";
import { durationSourceText, gameModes, matchDurationSource, ownDurationInput, ownDurationPayload } from "@/lib/matchDuration";
import { gamePresets, selectableModes } from "@/lib/gameMatchData";
import { PrizeEditor, Txt } from "./PrizeEditor";
import { DeadlineFields } from "./DeadlineFields";
import { deadlineFormValues, deadlinePayload } from "@/lib/tournamentDeadlines";
import { ADVANCEMENT_MODE_OPTIONS, BRONZE_FORMATS, DRAW_SHOW_MINUTES_DEFAULT, DRAW_SHOW_MINUTES_HINT, advancementModeHint, drawShowMinutesPayload, CUSTOM_BRACKET_FORMATS, EVENT_MODE_OPTIONS, GRAND_FINAL_FORMATS, GRAND_FINAL_HINT, GRAND_FINAL_OPTIONS, HEAT_REBUILD_FORMATS, HEAT_REBUILD_HINT, HEAT_REBUILD_OPTIONS, RESULT_ENTRY_MODE_OPTIONS, SCHEDULE_MODE_OPTIONS, SEEDING_OPTIONS, seedingModeOf, STREAM_PLATFORM_OPTIONS, TEAM_MODE_OPTIONS, TOURNAMENT_SEASON_WEIGHT_OPTIONS, VISIBILITY_OPTIONS, WEEKDAY_OPTIONS, advancementModeOf } from "./shared";
import { isStaffel } from "./StaffelParts";
import { SwissSettingsFields, TableTiebreakField } from "./TableSettingsFields";
import { TABLE_BEFORE, swissForm, swissFormError, swissPayload, usesTableTiebreakers } from "@/lib/tournamentTableSettings";
import { FormatHint } from "./FormatHint";
import { STREAM_ADDRESS_HINT, streamFormValues, streamPayload } from "@/lib/tournamentStream";
import { BEST_OF_RUNS_HINT, MATCHDAY_DRAW_HINT, NO_MATCH_FORMATS, matchdayDrawMode, matchdayDrawOn, tournamentFieldRules } from "@/lib/tournamentFormFields";

import { ROLE_COLORS } from "@/lib/categoryColors";
// „Gewinne erzeugen“ erst ab dem Ende (#2123, TA23) - wie der Server (services/tournament_guard.py FINISHED_STATUSES).
const PRIZE_READY_STATUSES = new Set(["completed", "results_published", "archived"]);

// Staffel-Modus (#2262): Nur die Staffel-Seite der Liga-Verwaltung zeigt das Formular für eine Staffel. „Aus der Season“ steht dort als
// eigener Abschnitt und „Vorschau neu mischen“ im Reiter Spielplan - das Formular zeigt beides nicht noch einmal.
// `onDirtyChange` (#2262): meldet, ob ungespeicherte Eingaben da sind - die Staffel-Seite übernimmt einen neuen Stand dann nicht still.
export function TournamentEditForm({ tournament, stages = [], onSaved, onRebuildFromFormat, structureFixed = false, onDirtyChange }) {
  const dt = toDateTimeLocalInput;
  // Liga-Staffel (#2109): Season-Werte nur lesend in der Seitenleiste, Liga-fremde Felder fehlen ganz.
  const staffel = isStaffel(tournament);
  const show = !staffel;
  // Ab dem Ende des Check-ins steht der Baum (#2120, TA9): Format, Teilnahme, Teamgröße und Spiel nur lesend - der
  // Server lehnt Änderungen daran ab.
  const fixedHint = structureFixed ? FIXED_FIELD_HINT : undefined;
  const [games, setGames] = useState([]);
  const [partners, setPartners] = useState([]);
  const [events, setEvents] = useState([]);
  // Startgeld (#319, #322): eigener Zustand wie beim Event, nur für den Bereich Finanzen sichtbar
  // und nur dann Teil des Speicherns - der Server lehnt es sonst mit 403 ab.
  const { can } = useAuth();
  const canFinance = typeof can === "function" && can("finance");
  const [billingForm, setBillingForm] = useState(() => tournamentBillingToForm(tournament.billing));
  const billingDirty = JSON.stringify(billingForm) !== JSON.stringify(tournamentBillingToForm(tournament.billing));
  const formFromTournament = (source = tournament) => ({
    title: source.title || "",
    slug: source.slug || "",
    description: source.description || "",
    game_id: source.game_id || "",
    partner_ids: source.partner_ids || [],
    platforms: platformsOf(source),
    event_id: source.event_id || "",
    format: source.format || "single_elim",
    format_label: source.format_label || "",
    team_mode: source.team_mode === "solo" ? "solo" : "team",
    team_size: source.team_mode === "solo" ? 1 : (source.team_size || 2),
    substitutes_allowed: !!source.substitutes_allowed,
    rules: source.rules || "",
    prize_pool: source.prize_pool || "",
    prize_places: source.prize_places || [],
    banner_url: source.banner_url || "",
    // Ohne diese Zeile ging „award_images“ bei jedem Speichern als Änderung mit (#2109).
    award_images: source.award_images || {},
    stream_link: source.stream_link || "",
    discord_link: source.discord_link || "",
    location: source.location || "",
    registration_enabled: source.registration_enabled !== false,
    is_invite_only: !!source.is_invite_only,
    block_club_member_registration: !!source.block_club_member_registration,
    requires_event_registration: !!source.requires_event_registration,
    discord_registration: source.discord_registration !== false,
    registration_open_from: dt(source.registration_open_from),
    registration_open_until: dt(source.registration_open_until),
    check_in_from: dt(source.check_in_from),
    check_in_until: dt(source.check_in_until),
    start_date: dt(source.start_date),
    end_date: dt(source.end_date),
    max_participants: source.max_participants || 16,
    min_participants: source.min_participants || 2,
    best_of: source.best_of || 1,
    // Leer heißt: die Dauer kommt vom Spiel (Modus), sonst 30 Minuten (#1554).
    match_duration_minutes: ownDurationInput(source.match_duration_minutes),
    game_mode: source.game_mode || "",
    bronze_match: !!source.bronze_match,
    grand_final_mode: source.grand_final_mode || "reset",
    heat_rebuild_mode: source.heat_rebuild_mode || "suggest",
    // Schweizer System und Gleichstand (#1559): ohne gespeicherte Einstellung `null` - dann ändert das Speichern nichts.
    swiss_settings: source.swiss_settings ? swissForm(source.swiss_settings) : null,
    table_tiebreakers: Array.isArray(source.table_tiebreakers) ? source.table_tiebreakers : null,
    seeding_mode: seedingModeOf(source.seeding_mode),
    advancement_mode: advancementModeOf(source),
    draw_show_minutes: source.draw_show_minutes ?? "",
    is_public: source.is_public !== false,
    visibility: source.visibility || "public",
    site_banner_enabled: !!source.site_banner_enabled,
    discord_skip: !!source.discord_skip,
    auto_start_enabled: !!source.auto_start_enabled,
    station_self_checkin: !!source.station_self_checkin,
    event_mode: source.event_mode || "online",
    result_entry_mode: source.result_entry_mode || "",
    schedule_mode: source.schedule_mode || "",
    matchday_days: source.matchday_days ?? 7,
    default_match_weekday: source.default_match_weekday ?? 6,
    default_match_time: source.default_match_time || "20:00",
    match_schedule_response_hours: source.match_schedule_response_hours ?? 72,
    match_break_minutes: source.match_break_minutes ?? 5,
    // Stream (#2111, F5): Plattform, Kanal oder Adresse, ein Haken - gespeichert in den bekannten Feldern.
    ...streamFormValues(source),
    stream_title: source.stream_title || "",
    show_chat: !!source.show_chat,
    season_weight: source.season_weight ?? 2,
    ...deadlineFormValues(source),
  });
  const [f, setF] = useState({
    title: tournament.title || "",
    slug: tournament.slug || "",
    description: tournament.description || "",
    game_id: tournament.game_id || "",
    partner_ids: tournament.partner_ids || [],
    platforms: platformsOf(tournament),
    event_id: tournament.event_id || "",
    format: tournament.format || "single_elim",
    format_label: tournament.format_label || "",
    team_mode: tournament.team_mode === "solo" ? "solo" : "team",
    team_size: tournament.team_mode === "solo" ? 1 : (tournament.team_size || 2),
    substitutes_allowed: !!tournament.substitutes_allowed,
    rules: tournament.rules || "",
    prize_pool: tournament.prize_pool || "",
    prize_places: tournament.prize_places || [],
    banner_url: tournament.banner_url || "",
    award_images: tournament.award_images || {},
    stream_link: tournament.stream_link || "",
    discord_link: tournament.discord_link || "",
    location: tournament.location || "",
    registration_enabled: tournament.registration_enabled !== false,
    is_invite_only: !!tournament.is_invite_only,
    block_club_member_registration: !!tournament.block_club_member_registration,
    requires_event_registration: !!tournament.requires_event_registration,
    discord_registration: tournament.discord_registration !== false,
    registration_open_from: dt(tournament.registration_open_from),
    registration_open_until: dt(tournament.registration_open_until),
    check_in_from: dt(tournament.check_in_from),
    check_in_until: dt(tournament.check_in_until),
    start_date: dt(tournament.start_date),
    end_date: dt(tournament.end_date),
    max_participants: tournament.max_participants || 16,
    min_participants: tournament.min_participants || 2,
    best_of: tournament.best_of || 1,
    match_duration_minutes: ownDurationInput(tournament.match_duration_minutes),
    game_mode: tournament.game_mode || "",
    bronze_match: !!tournament.bronze_match,
    grand_final_mode: tournament.grand_final_mode || "reset",
    heat_rebuild_mode: tournament.heat_rebuild_mode || "suggest",
    swiss_settings: tournament.swiss_settings ? swissForm(tournament.swiss_settings) : null,
    table_tiebreakers: Array.isArray(tournament.table_tiebreakers) ? tournament.table_tiebreakers : null,
    seeding_mode: seedingModeOf(tournament.seeding_mode),
    advancement_mode: advancementModeOf(tournament),
    draw_show_minutes: tournament.draw_show_minutes ?? "",
    is_public: tournament.is_public !== false,
    visibility: tournament.visibility || "public",
    site_banner_enabled: !!tournament.site_banner_enabled,
    discord_skip: !!tournament.discord_skip,
    auto_start_enabled: !!tournament.auto_start_enabled,
    station_self_checkin: !!tournament.station_self_checkin,
    event_mode: tournament.event_mode || "online",
    result_entry_mode: tournament.result_entry_mode || "",
    schedule_mode: tournament.schedule_mode || "",
    matchday_days: tournament.matchday_days ?? 7,
    default_match_weekday: tournament.default_match_weekday ?? 6,
    default_match_time: tournament.default_match_time || "20:00",
    match_schedule_response_hours: tournament.match_schedule_response_hours ?? 72,
    match_break_minutes: tournament.match_break_minutes ?? 5,
    ...streamFormValues(tournament),
    stream_title: tournament.stream_title || "",
    show_chat: !!tournament.show_chat,
    season_weight: tournament.season_weight ?? 2,
    ...deadlineFormValues(tournament),
  });
  const firstStage = stages[0] || null;
  const stageSettings = firstStage?.settings || {};
  const [structure, setStructure] = useState({
    // Ohne vorhandene Phase bleibt der Strukturtyp leer: welcher zu welchem
    // Format gehört, weiß das Backend (services/competition_formats.py). Hier
    // stand früher eine zweite, unvollständige Zuordnung.
    stage_type: firstStage?.stage_type || null,
    match_type: firstStage?.match_type || null,
    match_size: stageSettings.match_size || (tournament.format === "ffa_custom_bracket" ? 4 : 2),
    min_players: stageSettings.min_players || 2,
    qualifiers_per_match: stageSettings.qualifiers_per_match || (tournament.format === "ffa_custom_bracket" ? 2 : 1),
    // Leer heißt automatisch (#1549): Läufe nach Spielgröße und Quote, Ebene für Ebene bis zum Finale. Ein vorbelegtes
    // Beispiel-Schema hätte beim „Struktur anwenden“ diese Automatik verdrängt.
    schema: stageSettings.schema || "",
  });
  useEffect(() => {
    api.get("/games").then(({ data }) => setGames(data || [])).catch(() => setGames([]));
    api.get("/partners").then(({ data }) => setPartners(Array.isArray(data) ? data : [])).catch(() => setPartners([]));
    api.get("/events?include_drafts=true").then(({ data }) => setEvents(data || [])).catch(() => setEvents([]));
  }, []);
  const set = (k, v) => setF((x) => ({ ...x, [k]: v }));
  const timeWarnings = dateWarnings(f);
  // Nur, was zu Format und Austragung passt (#2111): Spielwochen, Fristen, Weiterkommen, Best of, Mindestpause.
  const rules = tournamentFieldRules(f);
  // Spiel-Daten (#1554): woher die Dauer kommt, und was das Spiel für Best-of und Laufgröße vorschlägt.
  const selectedGame = games.find((game) => game.id === f.game_id) || null;
  const allModes = gameModes(selectedGame);
  // Spielmodus (#2206): inaktive und archivierte nur, wenn dieses Turnier ihn schon hat - neu wählen geht nicht.
  const modes = selectableModes(allModes, tournament.game_id && tournament.game_id === f.game_id ? [tournament.game_mode] : []);
  const inherited = matchDurationSource({}, { tournament: { ...f, match_duration_minutes: null }, game: selectedGame });
  const presets = gamePresets(selectedGame, f);
  const runWhere = f.event_mode === "online" ? "online" : "vor Ort";
  const setGame = (value) => {
    const game = games.find((row) => row.id === value) || null;
    const next = gamePresets(game, f);
    setF((current) => ({
      ...current,
      game_id: value,
      best_of: next.bestOf ?? current.best_of,
      game_mode: selectableModes(gameModes(game), value === tournament.game_id ? [tournament.game_mode] : []).some((mode) => mode.mode === current.game_mode) ? current.game_mode : "",
    }));
    if (next.runSize && f.format === "ffa_custom_bracket") setStructure((current) => ({ ...current, match_size: next.runSize }));
  };
  const applyRulePreset = (preset) => setF((x) => ({ ...x, ...preset.values }));
  const setStructureField = (k, v) => setStructure((x) => ({ ...x, [k]: v }));
  // Nach einem Formatwechsel folgt die Struktur wieder dem Format: der eigene
  // Vorschlag wird gelöscht, nicht neu geraten. Vorher landete hier alles außer
  // drei Sonderfällen auf "single_elimination" - aus einer Liga, Gruppen, Round
  // Robin oder FFA wurde beim Anwenden stillschweigend eine Einzelausscheidung.
  const setFormat = (value) => {
    setF((current) => ({ ...current, format: value, bronze_match: BRONZE_FORMATS.has(value) ? current.bronze_match : false }));
    setStructure((current) => ({
      ...current,
      stage_type: null,
      match_type: null,
      match_size: value === "ffa_custom_bracket" ? (current.match_size || 4) : 2,
      min_players: 2,
      qualifiers_per_match: value === "ffa_custom_bracket" ? (current.qualifiers_per_match || 2) : 1,
      schema: CUSTOM_BRACKET_FORMATS.has(value) ? current.schema : "",
    }));
  };
  const normalizeTournamentPayload = (source) => {
    const payload = { ...source };
    payload.slug = slugify(payload.slug);
    // Gespeichert wird die Liste (#2679), den Text `platform` bildet der Server daraus.
    payload.platforms = cleanPlatforms(payload.platforms);
    delete payload.platform;
    if (!payload.event_id) {
      payload.event_id = null;
      payload.requires_event_registration = false;
    }
    Object.assign(payload, streamPayload(payload));
    delete payload.stream_address;
    delete payload.stream_embed;
    if (!payload.result_entry_mode) payload.result_entry_mode = null;
    if (!payload.schedule_mode) payload.schedule_mode = null;
    payload.match_duration_minutes = ownDurationPayload(payload.match_duration_minutes);
    payload.game_mode = payload.game_mode || null;
    payload.format_label = (payload.format_label || "").trim() || null;
    if (!BRONZE_FORMATS.has(payload.format)) payload.bronze_match = false;
    // Schweizer System (#1559): Zahlen als Zahlen; `null` heißt „nichts gewählt“ und bleibt unverändert.
    payload.swiss_settings = swissPayload(payload.swiss_settings);
    // Show-Auslosung (#1590): leer heißt Vorgabe; die Minuten zählen nur in diesem Modus.
    payload.draw_show_minutes = payload.advancement_mode === "draw_show" ? drawShowMinutesPayload(payload.draw_show_minutes) : null;
    normalizeDateTimeFields(payload, ["registration_open_from", "registration_open_until", "check_in_from", "check_in_until", "start_date", "end_date"]);
    ["team_size", "max_participants", "min_participants", "best_of",
      "matchday_days", "default_match_weekday", "match_schedule_response_hours", "match_break_minutes"].forEach((key) => {
      if (payload[key] !== "" && payload[key] != null) payload[key] = Number(payload[key]);
    });
    payload.season_weight = Number(payload.season_weight || 0);
    Object.assign(payload, deadlinePayload(payload));
    payload.prize_places = (payload.prize_places || [])
      .filter((p) => p.value && String(p.value).trim())
      .map((p) => ({
        group: p.group || "overall",
        place: p.place === "last" ? "last" : Number(p.place) || 0,
        label: p.label || (p.place === "last" ? "Letzter Platz" : `Platz ${p.place}`),
        value: p.value,
      }));
    if (payload.prize_places.length === 0) payload.prize_places = null;
    return payload;
  };
  // Mitgeschickt wird nur, was hier wirklich gewählt wurde. Was fehlt, leitet
  // das Backend aus dem Turnierformat ab; ein mitgeschickter Strukturtyp würde
  // diese Ableitung überstimmen. Spielgrößen und Schema gibt es nur bei den
  // freien Turnierbäumen - bei allen anderen Formaten sind sie nicht bedienbar
  // und würden nur die passenden Vorgaben überschreiben.
  const structurePayload = () => {
    const custom = CUSTOM_BRACKET_FORMATS.has(f.format);
    // Keine Dauer in die Phase (#1554): ohne eigenen Wert folgen die Spiele dem Turnier und dem Spiel.
    const settings = {
      score_type: "points",
      calculation: "points",
    };
    if (custom) {
      const ffa = f.format === "ffa_custom_bracket";
      settings.schema = structure.schema || "";
      settings.match_size = Number(structure.match_size) || (ffa ? 4 : 2);
      settings.min_players = Number(structure.min_players) || 2;
      settings.qualifiers_per_match = Number(structure.qualifiers_per_match) || (ffa ? 2 : 1);
    }
    const payload = { name: "Turnierbaum", settings };
    if (structure.stage_type) payload.stage_type = structure.stage_type;
    if (structure.match_type) payload.match_type = structure.match_type;
    return payload;
  };
  const setTeamMode = (value) => setF((current) => ({
    ...current,
    team_mode: value,
    team_size: value === "solo" ? 1 : Math.max(2, Number(current.team_size) || 2),
  }));
  const dirtyPayload = buildDirtyPayload(normalizeTournamentPayload(f), normalizeTournamentPayload(formFromTournament()));
  const sendBilling = canFinance && billingDirty;
  const hasFormChanges = hasPayloadChanges(dirtyPayload) || sendBilling;
  useEffect(() => { onDirtyChange?.(hasFormChanges); }, [hasFormChanges, onDirtyChange]);
  // Ohne force (#2120, TA17): im laufenden Turnier fragt der Server mit Zahlen nach, echte Spiele ersetzt eine
  // Vorschau nie.
  const rebuild = () => onRebuildFromFormat?.({ preview: true, structure: structurePayload() });
  const save = async ({ rebuildPreview = false } = {}) => {
    try {
      const billingProblem = sendBilling ? billingFormError(billingForm) : "";
      if (billingProblem) { toast.error(billingProblem); return; }
      const swissProblem = f.format === "swiss" ? swissFormError(f.swiss_settings) : "";
      if (swissProblem) { toast.error(swissProblem); return; }
      const patch = sendBilling ? { ...dirtyPayload, billing: formToBilling(billingForm) } : dirtyPayload;
      if (!hasPayloadChanges(patch)) {
        if (rebuildPreview) {
          await rebuild();
          return;
        }
        toast.info("Keine Änderungen zum Speichern.");
        return;
      }
      const response = await api.patch(`/tournaments/${tournament.id}`, patch);
      // Format oder Teilnahme geändert (#2120, TA9): der Server baut die Vorschau gleich mit.
      const rebuilt = response?.data?.auto_generated_bracket;
      toast.success(rebuilt?.preview && !rebuildPreview
        ? (rebuilt.match_count ? `Gespeichert. Vorschau mit ${rebuilt.match_count} Spielen neu gebaut.` : "Gespeichert. Die Vorschau entsteht mit den Anmeldungen.")
        : "Gespeichert.");
      if (rebuildPreview) {
        await rebuild();
      } else {
        onSaved();
      }
    } catch (e) { toast.error(formatRequestError(e, staffel ? "Die Staffel konnte nicht gespeichert werden." : "Turnier konnte nicht gespeichert werden.", { title: f.title })); }
  };
  const prizesFinished = PRIZE_READY_STATUSES.has(tournament?.status);
  const createPrizePickups = async () => {
    try {
      const { data } = await api.post(`/prizes/auto-create/${tournament.id}`);
      const created = Number(data?.created || 0);
      toast.success(created === 1 ? "1 Gewinn angelegt." : `${created} Gewinne angelegt.`);
      onSaved();
    } catch (e) {
      toast.error(formatApiError(e.response?.data?.detail) || "Gewinne konnten nicht erzeugt werden.");
    }
  };
  // Reiter „Bearbeiten“ im Formular-Rahmen (#434): links Basis, Spielweise, Struktur, Abrechnung
  // und alles Aufklappbare, rechts Zeitplan und Anmeldung, unten die feststehende Speichern-Leiste.
  return (
    <div className="min-w-0">
      <FormColumns
        aside={staffel ? null : (
          <FormSection title="Zeitplan und Anmeldung" hint="Anmeldung und Check-in wechseln zeitgesteuert; der Live-Start bleibt bei der Turnierleitung, solange unten nichts anderes gesetzt ist.">
            <TextField label="Start Event/Turnier" type="datetime-local" value={f.start_date} onChange={(v)=>set("start_date",v)} testId="tr-edit-start"/>
            <TextField label="Ende Event/Turnier" type="datetime-local" value={f.end_date} onChange={(v)=>set("end_date",v)} testId="tr-edit-end"/>
            <TextField label="Anmeldung öffnet" type="datetime-local" value={f.registration_open_from} onChange={(v)=>set("registration_open_from",v)} testId="tr-edit-reg-from"/>
            <TextField label="Anmeldung endet" type="datetime-local" value={f.registration_open_until} onChange={(v)=>set("registration_open_until",v)} testId="tr-edit-reg-until"/>
            <TextField label="Check-in öffnet" type="datetime-local" value={f.check_in_from} onChange={(v)=>set("check_in_from",v)} testId="tr-edit-checkin-from"/>
            <TextField label="Check-in endet" type="datetime-local" value={f.check_in_until} onChange={(v)=>set("check_in_until",v)} testId="tr-edit-checkin-until"/>
            {/* Planung prüfen (#1938): widersprüchliche Zeiten wie beim Anlegen - gespeichert wird trotzdem. */}
            {timeWarnings.length > 0 && (
              <div className="rounded-sm border border-warn/30 bg-warn/5 p-4 tls-type-small text-warn" role="status" data-testid="tr-edit-planning-warnings">
                <div className="flex items-start gap-3">
                  <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                  <div className="space-y-1">
                    <div className="tls-type-label">Planung prüfen</div>
                    {timeWarnings.map((warning) => <div key={warning}>{warning}</div>)}
                  </div>
                </div>
              </div>
            )}
            <CheckField label="Öffentliche Anmeldung erlauben" checked={f.registration_enabled} onChange={(v)=>set("registration_enabled",v)} />
            {/* Anmeldung im Discord (#885): Vorgabe an. */}
            <CheckField label="Anmeldung über Discord erlauben" hint="Mit verknüpftem Konto über /anmelden oder den Knopf „Anmelden“ – privat, mit denselben Regeln; Teams meldet die Teamleitung an." checked={f.discord_registration} onChange={(v)=>set("discord_registration",v)} accent="#5865F2" testId="tr-edit-discord-registration" />
            <CheckField label="Nur Einladung/manuelle Teilnehmer" checked={f.is_invite_only} onChange={(v)=>set("is_invite_only",v)} />
            <CheckField label="Automatisches Turnier-Hinweisbanner anzeigen" checked={f.site_banner_enabled} onChange={(v)=>set("site_banner_enabled",v)} accent={ROLE_COLORS.brand} />
            {/* Zahlen der automatischen Banner (#2352): je Vorlage, auch nach dem Ende des Banners. */}
            <AutoBannerStats kind="tournament" refId={tournament.id} />
            {/* Vor Ort startet die Turnierleitung selbst (#2111, W4): der Schalter steht dort nur noch, solange er an ist. */}
            {(f.event_mode !== "local" || f.auto_start_enabled) && <CheckField label="Start-/Endzeit darf Turnier automatisch live/beendet schalten" hint={f.event_mode === "local" ? "Vor Ort startet die Turnierleitung selbst – besser ausschalten." : undefined} checked={f.auto_start_enabled} onChange={(v)=>set("auto_start_enabled",v)} testId="tr-edit-auto-start" />}
            {/* Selbst-Check-in an der Station per QR (#1654): nur vor Ort, Standard aus - ohne ihn ruft und startet die Leitung wie bisher. */}
            {(f.event_mode === "local" || f.station_self_checkin) && <CheckField label="Selbst-Check-in an der Station per QR" hint="Spieler scannen den QR-Code an der aufgerufenen Station und gelten als angetreten. Sind alle da, startet das Spiel von selbst – sonst bleibt es beim Aufruf mit Frist." checked={f.station_self_checkin} onChange={(v)=>set("station_self_checkin",v)} testId="tr-edit-station-checkin" />}
            <CheckField label="Vereinsmitglieder von der Selbstanmeldung ausschließen, z.B. wenn wir das Turnier für externe Teilnehmer veranstalten" checked={f.block_club_member_registration} onChange={(v)=>set("block_club_member_registration",v)} accent={ROLE_COLORS.honor} />
            {/* Turnier nur mit Event-Anmeldung (#875): nur sinnvoll, wenn das Turnier zu einem Event gehört. */}
            {f.event_id && <CheckField label="Anmeldung nur mit Event-Anmeldung – wer nicht beim Event angemeldet ist, kann sich nicht anmelden (Teams: so viele Spieler wie die Teamgröße)" checked={f.requires_event_registration} onChange={(v)=>set("requires_event_registration",v)} accent="#23AAE1" testId="tr-edit-event-gate" />}
          </FormSection>
        )}
      >
        <FormSection title="Basis">
          <FormGrid>
            <TextField label="Titel" value={f.title} onChange={(v)=>set("title",v)} testId="tr-edit-title"/>
            <TextField label="Adresse (URL)" value={f.slug} onChange={(v)=>set("slug", slugify(v, { typing: true }))} testId="tr-edit-slug"/>
            {show && <SelectInput label="Spiel" value={f.game_id} onChange={setGame} disabled={structureFixed} hint={fixedHint} testId="tr-edit-game" options={[["", "— auswählen —"], ...selectableGames(games, f.game_id).map((g) => [g.id, gameOptionLabel(g)])]} />}
            {/* Plattformen als Chips aus der Liste, mehrere = Crossplay (#2679), Freitext nur unter „Andere“ (#1282) - alte
                Texte („PC / PS5 / Xbox“) kommen vom Server schon als Liste. */}
            <PlatformField value={f.platforms} onChange={(v)=>set("platforms",v)} testId="tr-edit-platform" className="col-span-full"/>
            {/* Kein Statusfeld (#2109, S2): der Status wechselt nur oben über den Ablauf - mit Spielplan, Check-in und
                Protokoll. Das Formular schrieb ihn am Ablauf vorbei. */}
            {show && <SelectInput label="Sichtbarkeit" value={f.visibility} onChange={(v)=>set("visibility",v)} options={VISIBILITY_OPTIONS} />}
            {show && <CheckField label="Auf Public-Seiten sichtbar, sobald nicht Entwurf" checked={f.is_public} onChange={(v)=>set("is_public",v)} className="self-end pb-2" />}
            {show && <CheckField label="Ohne Discord" hint="Keine Meldung, kein Thread, kein Bracket und kein Termin im Discord – etwa für Probe- oder interne Turniere." checked={f.discord_skip} onChange={(v)=>set("discord_skip",v)} accent="#5865F2" testId="tr-edit-discord-skip" />}
          </FormGrid>
          {/* Event als Klammer (#1371): verbunden wird nur im Event - hier steht nur, wozu das Turnier gehört. */}
          {/* Eine Staffel gehört nie zu einem Event - der Satz „im Event unter Programm“ hätte dort keinen Weg. */}
          {show || f.event_id ? <EventMembershipLine eventId={f.event_id} events={events} testId="tr-edit-event" /> : null}
        </FormSection>

        <FormSection title="Spielweise" hint={staffel
          ? "Die Liga spielt online in Spielwochen: Captains schlagen Termine vor, beide Seiten melden und bestätigen Ergebnisse."
          : "Vor-Ort-Turniere werden standardmäßig durch die Turnierleitung gewertet und geplant. Online-Turniere erlauben standardmäßig Ergebnisberichte beider Parteien und Terminvorschläge."}>
          {show && <RulePresetPicker form={f} onApply={applyRulePreset} />}
          {show && (
            <FormGrid cols={3}>
              <SelectInput label="Austragung" value={f.event_mode} onChange={(v)=>set("event_mode",v)} options={EVENT_MODE_OPTIONS} />
              <SelectInput label="Ergebniserfassung" value={f.result_entry_mode || ""} onChange={(v)=>set("result_entry_mode",v || "")} options={RESULT_ENTRY_MODE_OPTIONS} />
              <SelectInput label="Terminplanung" value={f.schedule_mode || ""} onChange={(v)=>set("schedule_mode",v || "")} options={SCHEDULE_MODE_OPTIONS} />
            </FormGrid>
          )}
          {/* Antwortfrist einer Staffel (#2106, F3): kommt aus der Season und steht rechts unter „Aus der Season“. */}
          {/* Spielwochen nur online und hybrid (#2111, T1) - vor Ort plant der Stationsplaner Runden an einem Tag. */}
          {show && rules.matchdays && (
            <div className="border border-brand/20 bg-brand/5 rounded-sm p-4 space-y-3" data-testid="tr-edit-matchdays">
              <div className="tls-type-label text-brand">Spielwochen</div>
              <p className="tls-type-small text-white/55">
                Ein Spieltag ist ein Zeitraum, kein Zeitpunkt. Beide Seiten dürfen darin Termine vorschlagen;
                was die Gegenseite annimmt, gilt. Schlägt nur die Heimseite vor, gilt ihre Zeit. Wählt niemand,
                greift die Standardzeit unten.
              </p>
              <FormGrid cols={3}>
                <TextField label="Spieltag dauert (Tage)" type="number" min="1" max="31" value={f.matchday_days} onChange={(v)=>set("matchday_days", v)} testId="tr-edit-matchday-days" />
                <SelectInput label="Standardtag" value={String(f.default_match_weekday ?? 6)} onChange={(v)=>set("default_match_weekday", Number(v))} options={WEEKDAY_OPTIONS} />
                <TextField label="Standarduhrzeit" type="time" value={f.default_match_time} onChange={(v)=>set("default_match_time", v)} testId="tr-edit-matchday-time" />
                <TextField label="Antwortfrist (Stunden)" type="number" min="1" max="720" value={f.match_schedule_response_hours} onChange={(v)=>set("match_schedule_response_hours", v)} hint="So lange hat die Gegenseite Zeit, auf einen Terminvorschlag zu antworten. Danach meldet es der Lauf der Turnierleitung." testId="tr-edit-response-hours" />
              </FormGrid>
            </div>
          )}
        </FormSection>

        <FormSection title="Struktur" hint={staffel
          ? "Eine Staffel spielt im Format Liga mit Co-Teams; Teamgröße und Staffelgröße gibt die Season vor."
          : "Teilnahme legt fest, wer sich anmelden darf: Einzelspieler melden sich selbst an, bei Team melden Teamleitung oder Co-Leitung das Team an."}>
          <FormGrid cols={3}>
            {show && <SelectInput label="Turnierstruktur" value={f.format} onChange={setFormat} options={tournamentFormatOptions(tournament.format)} disabled={structureFixed} hint={fixedHint || <FormatHint format={f.format} testId="tr-edit-format-hint" />} testId="tr-edit-format" />}
            <TextField label="Format-Anzeigename" value={f.format_label} onChange={(v)=>set("format_label",v)} placeholder={staffel ? "z. B. Liga · Staffel A" : "z.B. Gamers Heaven F1 Heat"} testId="tr-edit-format-label"/>
            {show && <SelectInput label="Teilnahme" value={f.team_mode} onChange={setTeamMode} options={TEAM_MODE_OPTIONS} disabled={structureFixed} testId="tr-edit-team-mode" />}
            {show && f.team_mode !== "solo" && <TextField label="Spieler pro Team" type="number" min="2" max="6" value={f.team_size} onChange={(v)=>set("team_size",v)} disabled={structureFixed} testId="tr-edit-team-size"/>}
            {show && <TextField label={f.team_mode === "solo" ? "Min Spieler" : "Min Teams"} type="number" value={f.min_participants} onChange={(v)=>set("min_participants",v)} testId="tr-edit-min"/>}
            {show && <TextField label={f.team_mode === "solo" ? "Max Spieler" : "Max Teams"} type="number" value={f.max_participants} onChange={(v)=>set("max_participants",v)} testId="tr-edit-max"/>}
          </FormGrid>
          {/* Schweizer System (#1559): Abschlussregel, nächste Runde automatisch, Reihenfolge bei Punktgleichheit - direkt beim
              Format, nicht in den erweiterten Optionen: Das sind die Regeln des Formats. */}
          {show && f.format === "swiss" && (
            <SwissSettingsFields value={f.swiss_settings || swissForm(null)} onChange={(v)=>set("swiss_settings",v)} participants={f.max_participants} testPrefix="tr-edit-swiss" />
          )}
          {/* Gruppenphase und Jeder gegen jeden (#1559): Reihenfolge bei Punktgleichheit - eine Staffel nimmt die ihrer Season. */}
          {show && usesTableTiebreakers(f.format) && (
            <TableTiebreakField value={f.table_tiebreakers || [...TABLE_BEFORE]} onChange={(v)=>set("table_tiebreakers",v)} testPrefix="tr-edit-table" />
          )}
          <FormSection title="Erweiterte Spieloptionen" collapsible plain>
            <FormGrid cols={3}>
              {show && <SelectInput label="Setzliste" value={f.seeding_mode} onChange={(v)=>set("seeding_mode",v)} options={SEEDING_OPTIONS} testId="tr-edit-seeding" />}
              {show && rules.advancement === "select" && (
                <div className="md:col-span-2">
                  {/* Weiterkommen in vier Modi (#1548, #1590): fester Baum, Auslosung nach der Runde, Show, sofort zufällig.
                      Nur, wo Sieger in ein nächstes Spiel gehen (#2111, T4). */}
                  <SelectInput label="Weiterkommen (Gegner der nächsten Runde)" value={f.advancement_mode} onChange={(v)=>set("advancement_mode", v)} options={ADVANCEMENT_MODE_OPTIONS} hint={<span data-testid="tr-edit-advancement-hint">{advancementModeHint(f.advancement_mode)}</span>} testId="tr-edit-advancement" />
                </div>
              )}
              {show && rules.advancement === "matchday_draw" && (
                <CheckField label="Spieltage auslosen" hint={MATCHDAY_DRAW_HINT} checked={matchdayDrawOn(f.advancement_mode)} onChange={(v)=>set("advancement_mode", matchdayDrawMode(v))} testId="tr-edit-matchday-draw" className="md:col-span-2 self-end pb-2" />
              )}
              {show && rules.advancement === "select" && f.advancement_mode === "draw_show" && (
                <TextField label="Show-Auslosung: Erinnerung nach Minuten" type="number" min="1" max="240" value={f.draw_show_minutes} onChange={(v)=>set("draw_show_minutes", v)} placeholder={String(DRAW_SHOW_MINUTES_DEFAULT)} hint={DRAW_SHOW_MINUTES_HINT} testId="tr-edit-draw-show-minutes" />
              )}
              {allModes.length > 0 && (
                <SelectInput label="Spielmodus" value={f.game_mode} onChange={(v)=>set("game_mode", v)} testId="tr-edit-game-mode"
                  options={[["", `Erster Modus (${allModes[0].label || "ohne Namen"})`], ...modes.map((mode) => [mode.mode, `${mode.label || mode.mode}${mode.minutes ? ` · ${mode.minutes} Min.${mode.per_game ? " je Spiel" : ""}` : ""}`])]}
                  hint="Bestimmt die Dauer, wenn unten keine eigene steht." />
              )}
              {/* Ohne Spiele kein Best of und keine Dauer (#2111, TA4); in Läufen heißt es „Runden je Lauf“ und zählt nur für
                  die geplante Dauer. */}
              {show && rules.bestOf && <TextField label={rules.bestOfIsRuns ? "Runden je Lauf" : "Best of"} type="number" min="1" value={f.best_of} onChange={(v)=>set("best_of",v)} testId="tr-edit-bo"
                hint={presets.bestOf ? <span data-testid="tr-edit-bo-source">vom Spiel: Best of {presets.bestOf}</span> : rules.bestOfIsRuns ? BEST_OF_RUNS_HINT : null}/>}
              {rules.bestOf && <TextField label="Matchdauer Min." type="number" min="1" value={f.match_duration_minutes} onChange={(v)=>set("match_duration_minutes",v)} testId="tr-edit-duration"
                placeholder={String(inherited.minutes)}
                hint={<span data-testid="tr-edit-duration-source">{f.match_duration_minutes === "" ? durationSourceText(inherited) : `Leer lassen: ${durationSourceText(inherited)}`}</span>}/>}
              {/* Die Mindestpause hält nur der Stationsplaner ein - vor Ort und hybrid (#2111, TA4). */}
              {rules.matchBreak && <TextField label="Mindestpause Min." type="number" min="0" max="240" value={f.match_break_minutes} onChange={(v)=>set("match_break_minutes",v)} hint="So lange hat ein Spieler zwischen zwei Spielen mindestens frei; der Stationsplaner hält das ein." testId="tr-edit-break"/>}
              {/* Staffeln zählen nie für die Jahreswertung (docs/LIGA.md, Abschnitt 7). */}
              {show && <SeasonWeightField value={f.season_weight} onChange={(v)=>set("season_weight",v)} />}
            </FormGrid>
            {/* Die Bestätigungsfrist der Liga kommt aus der Season (Seitenleiste); vor Ort/online gibt es in der Liga nicht. */}
            {show && <DeadlineFields form={f} onChange={set} />}
            {show && (
              <div className="flex flex-wrap gap-4">
                {BRONZE_FORMATS.has(f.format) && <CheckField label="Spiel um Platz 3" checked={f.bronze_match} onChange={(v)=>set("bronze_match",v)} />}
                <CheckField label="Ersatzspieler erlauben" checked={f.substitutes_allowed} onChange={(v)=>set("substitutes_allowed",v)} />
              </div>
            )}
            {GRAND_FINAL_FORMATS.has(f.format) && (
              <SelectInput label="Grand Final" value={f.grand_final_mode} onChange={(v)=>set("grand_final_mode",v)} options={GRAND_FINAL_OPTIONS} hint={GRAND_FINAL_HINT} testId="tr-edit-grand-final" />
            )}
            {HEAT_REBUILD_FORMATS.has(f.format) && (
              <SelectInput label="Läufe umbauen" value={f.heat_rebuild_mode} onChange={(v)=>set("heat_rebuild_mode",v)} options={HEAT_REBUILD_OPTIONS} hint={HEAT_REBUILD_HINT} testId="tr-edit-heat-rebuild" />
            )}
          </FormSection>
          {CUSTOM_BRACKET_FORMATS.has(f.format) && (
            <div className="border border-brand/20 bg-brand/5 rounded-sm p-4 space-y-3">
              <div className="tls-type-label text-brand">Freier Turnierbaum</div>
              <FormGrid cols={3}>
                {f.format === "ffa_custom_bracket" && <TextField label="Spielgröße" type="number" value={structure.match_size} onChange={(v)=>setStructureField("match_size", v)} testId="tr-edit-stage-size"
                  hint={presets.runSize ? <span data-testid="tr-edit-stage-size-source">vom Spiel: {presets.runSize} je Lauf {runWhere}</span> : null} />}
                {f.format === "ffa_custom_bracket" && <TextField label="Qualifizierte" type="number" value={structure.qualifiers_per_match} onChange={(v)=>setStructureField("qualifiers_per_match", v)} testId="tr-edit-stage-qualifiers" />}
              </FormGrid>
              <label className="block">
                <div className="tls-type-label text-white/60 mb-1.5">Schema</div>
                <textarea value={structure.schema} onChange={(e)=>setStructureField("schema", e.target.value)} rows={12} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm font-mono" data-testid="tr-edit-structure-schema" />
              </label>
              {f.format === "ffa_custom_bracket" && (
                <p className="tls-type-small text-white/45" data-testid="tr-edit-structure-auto-hint">
                  Leer lassen für die Automatik: Die Teilnehmer werden gleichmäßig auf Läufe bis zur Spielgröße verteilt
                  (nie ein Lauf mit nur einem Spieler), die Besten kommen Ebene für Ebene weiter, bis ein Finale von höchstens
                  Spielgröße übrig ist. Kleinere Läufe schicken anteilig weniger weiter.
                </p>
              )}
            </div>
          )}
        </FormSection>

        {canFinance && (
          <EventBillingSection kind="tournament" value={billingForm} onChange={setBillingForm} canEdit={canFinance} hasEvent={Boolean(f.event_id)} />
        )}

        <FormSection title="Darstellung" collapsible>
          <ImageUpload value={f.banner_url} onChange={(v)=>set("banner_url",v)} label={staffel ? "Banner der Staffel" : "Turnier-Banner"} testId="tr-edit-banner-upload" variant="wide" allowLibrary />
          {/* Auszeichnungen (#230): gestaltete Gewinnerbanner für Platz 1–3; ohne Bild bekommt der Platz die feste Vorlage aus Platz, Bilanz und Turnier.
              Staffeln haben kein Podest (docs/LIGA.md, Abschnitt 7) - der Saison-Meister folgt mit #1627. */}
          {show && (
            <FormGrid cols={3}>
              {["1", "2", "3"].map((slot) => (
                <ImageUpload key={slot} value={f.award_images?.[slot] || ""} onChange={(v)=>set("award_images", { ...(f.award_images || {}), [slot]: v })} label={`Gewinnerbanner Platz ${slot}`} testId={`tr-edit-award-${slot}`} variant="wide" allowLibrary />
              ))}
            </FormGrid>
          )}
          {show && <p className="tls-type-small text-white/45">Ohne eigenes Bild zeigt die Website je Platz ein Banner aus Platz, Bilanz und Turniername. Ein Bild gilt für den jeweiligen Platz dieses Turniers und wandert bei einer Korrektur der Ergebnisse mit.</p>}
          <Txt label="Beschreibung" value={f.description} onChange={(v)=>set("description",v)} testId="tr-edit-desc"/>
          {/* Den Regeltext einer Staffel pflegt die Season (Seitenleiste) - jedes Übertragen setzt ihn neu. */}
          {show && <Txt label="Regeln" value={f.rules} onChange={(v)=>set("rules",v)} testId="tr-edit-rules"/>}
          <PartnerPicker partners={partners} value={f.partner_ids} onChange={(v)=>set("partner_ids", v)} testPrefix="tr-edit-partner" hint="Das Turnier erscheint auf der Partnerseite unter „Gemeinsam“, und die Turnierseite nennt den Partner." />
        </FormSection>

        {show && <FormSection title="Preise" collapsible accent={ROLE_COLORS.honor}>
          <PrizeEditor value={f.prize_places} onChange={(v)=>set("prize_places", v)} format={f.format} />
          <Txt label="Preise" value={f.prize_pool} onChange={(v)=>set("prize_pool",v)} testId="tr-edit-prizes"/>
          <div className="border border-honor/20 bg-honor/5 rounded-sm p-3 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
            {/* Erst ab „Beendet“ (#2123, TA23): vorher gäbe es Gewinne und „Gewinn vorgemerkt“ für einen Zwischenstand. */}
            <p className="tls-type-small text-white/55" data-testid="tr-edit-create-prizes-hint">
              {prizesFinished
                ? "Erzeugt die Einträge für die Gewinnabholung aus der Rangfolge. Nach einer Korrektur kommen fehlende dazu; Gewinne, deren Platz nicht mehr stimmt, stehen unter „Gewinne“ zum Prüfen. Sonderpreise vergebt ihr dort von Hand."
                : "Gewinne entstehen, sobald das Turnier beendet ist – vorher stünde nur ein Zwischenstand fest."}
            </p>
            <button
              type="button"
              onClick={createPrizePickups}
              disabled={!prizesFinished || !((f.prize_places || []).length)}
              data-testid="tr-edit-create-prizes"
              className="inline-flex items-center justify-center gap-2 rounded-sm border border-honor/40 px-4 py-2 tls-type-label text-honor hover:bg-honor/10 disabled:opacity-50"
            >
              <RefreshCw className="h-4 w-4" />
              Gewinne erzeugen
            </button>
          </div>
        </FormSection>}

        <FormSection title="Streaming und externe Links" collapsible accent="#9146FF">
          <FormGrid>
            {f.event_id ? (
              <div className="tls-type-small text-white/70 self-end pb-2" data-testid="tr-edit-location-event">Ort: vom Event{f.location ? ` (${f.location})` : ""}</div>
            ) : (
              <TextField label="Ort" value={f.location} onChange={(v)=>set("location",v)} testId="tr-edit-location"/>
            )}
            {show && <TextField label="Discord-Verweis" value={f.discord_link} onChange={(v)=>set("discord_link",v)} testId="tr-edit-discord"/>}
            {/* Ein Weg für den Stream (#2111, F5): Plattform und Kanal oder Adresse. Der alte Stream-Verweis steht nur
                noch da, solange er befüllt ist. */}
            <SelectInput label="Stream-Plattform" value={f.stream_platform} onChange={(v)=>set("stream_platform",v)} options={STREAM_PLATFORM_OPTIONS} testId="tr-edit-stream-platform" />
            <TextField label="Kanal oder Adresse" value={f.stream_address} onChange={(v)=>set("stream_address",v)} placeholder={STREAM_ADDRESS_HINT[f.stream_platform] || STREAM_ADDRESS_HINT[""]} testId="tr-edit-stream-url"/>
            <TextField label="Stream-Titel" value={f.stream_title} onChange={(v)=>set("stream_title",v)} placeholder="Leer: LIVE STREAM" testId="tr-edit-stream-title"/>
            {tournament.stream_link ? <TextField label="Alter Stream-Verweis" value={f.stream_link} onChange={(v)=>set("stream_link",v)} hint="Steht als Link „Stream“ auf der Turnierseite. Leeren, wenn der Stream oben eingetragen ist." testId="tr-edit-stream"/> : null}
          </FormGrid>
          <div className="flex flex-wrap gap-4">
            <CheckField label="Stream auf der Turnierseite zeigen" checked={f.stream_embed} onChange={(v)=>set("stream_embed",v)} accent="#9146FF" testId="tr-edit-stream-embed" />
            <CheckField label="Turnier-Chat für Teilnehmer anzeigen" checked={f.show_chat} onChange={(v)=>set("show_chat",v)} accent="#9146FF" testId="tr-edit-show-chat" />
          </div>
        </FormSection>
      </FormColumns>
      {hasFormChanges && (
        <div className="mt-5 rounded-sm border border-warn/30 bg-warn/5 px-4 py-3 tls-type-small text-warn" data-testid="tr-edit-unsaved">
          {staffel ? "Ungespeicherte Änderungen an der Staffel." : "Ungespeicherte Änderungen im Turnierformular."}
        </div>
      )}
      <FormActions onSubmitClick={() => save()} submitTestId="tr-edit-save" icon={null} hint={hasFormChanges ? "Ungespeicherte Änderungen" : undefined}>
        {staffel ? null : structureFixed ? (
          // Der Baum steht (#2120, TA17): „Struktur anwenden“ ersetzte hier alle echten Spiele samt Ergebnissen.
          <span className="tls-type-small text-white/50 self-center" data-testid="tr-edit-structure-fixed">{FIXED_FIELD_HINT}</span>
        ) : rules.structureRebuild ? (
          // Ohne Turnierbaum zum Vorausbauen (Schweizer System, Zeitfahren, Rennserie) endete der Knopf mit einem Fehler
          // (#2111, TA4).
          <button onClick={() => save({ rebuildPreview: true })} type="button" data-testid="tr-edit-save-rebuild" className="px-5 py-2.5 border border-brand/50 text-brand tls-type-label rounded-sm hover:bg-brand/10">
            Speichern & Struktur anwenden
          </button>
        ) : null}
      </FormActions>
    </div>
  );
}

const FIXED_FIELD_HINT = "Der Turnierbaum steht seit dem Ende des Check-ins fest – Format, Teilnahme und Spiel bleiben. Neu aufbauen geht nur über „Zurücksetzen“.";

// Beim Tippen bleibt ein Bindestrich am Ende stehen (#2111) - sonst ließe sich „herbst-cup“ nicht eintippen; beim
// Speichern wird er abgeschnitten.
function slugify(value, { typing = false } = {}) {
  return (value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/ß/g, "ss")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(typing ? /^-/ : /(^-|-$)/g, "")
    .slice(0, 80);
}

export function modeLabel(options, value) {
  return options.find(([optionValue]) => optionValue === value)?.[1] || value;
}

export function SelectField({ label, value, onChange, options, testId }) {
  return (
    <label className="block">
      <div className="tls-type-label text-white/60 mb-1.5">{label}</div>
      <select value={value || ""} onChange={(e) => onChange(e.target.value)} data-testid={testId} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-white">
        {options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );
}

// Ein leerer Turnierbaum hat je nach Format einen ganz anderen Grund. "Nicht
// generiert" ließ offen, ob etwas fehlt, kaputt ist oder so sein soll.

const MAX_PREVIEW_MATCHES = 512;

function emptyBracketReason(tournament) {
  const format = tournament?.format;
  const size = Number(tournament?.max_participants) || 0;

  if (format === "swiss") {
    return {
      title: "Noch keine Runde erzeugt",
      detail: "Beim Schweizer System gibt es keine Vorschau: wer gegen wen spielt, "
        + "ergibt sich erst aus den Ergebnissen der Vorrunde.",
      action: "Teilnehmer bestätigen, dann „Schweizer Runde“ drücken.",
    };
  }
  if (NO_MATCH_FORMATS.has(format)) {
    // Zeitfahren und Rennserie (#2111, TA6): es gibt weder Spiele noch eine Zeiteingabe - vorher stand hier, das Format
    // werde über Rundenzeiten gewertet.
    return {
      title: "Kein Turnierbaum, keine Spiele",
      detail: "Zeitfahren und Rennserie bekommen im Turnier keine Spiele und keine Zeiteingabe.",
      action: "Zeitfahren laufen über Fast Lap, Rennserien über Serien.",
    };
  }
  const pairings = format === "league" ? size * (size - 1)
    : format === "round_robin" ? (size * (size - 1)) / 2
      : 0;
  if (pairings > MAX_PREVIEW_MATCHES) {
    return {
      title: "Zu viele Begegnungen für eine Vorschau",
      detail: `Jeder gegen jeden ergibt bei ${size} Teilnehmern ${pairings} Spiele. `
        + `Ab ${MAX_PREVIEW_MATCHES} Spielen wird kein Entwurf mehr gezeichnet.`,
      action: "Teilnehmerzahl senken oder in Gruppen aufteilen.",
    };
  }
  return {
    title: "Turnierbaum noch nicht erzeugt",
    detail: "Für dieses Turnier liegt noch keine Struktur vor.",
    action: "Unter „Struktur“ erzeugen oder Teilnehmer bestätigen.",
  };
}

export function EmptyBracketNotice({ tournament }) {
  const { title, detail, action } = emptyBracketReason(tournament);
  return (
    <div className="text-center py-14 px-6 space-y-2">
      <div className="text-white/60 tls-type-num">{title}</div>
      <p className="text-quiet tls-type-small max-w-lg mx-auto">{detail}</p>
      {action && <p className="text-brand/70 tls-type-small">{action}</p>}
    </div>
  );
}

function RulePresetPicker({ form, onApply }) {
  const activeKey = rulePresetKey(form);
  const warnings = rulePresetWarnings(form);
  return (
    <div className="border border-white/10 bg-[#121212] rounded-sm p-3">
      <div className="flex flex-wrap gap-2">
        {RULE_PRESETS.map((preset) => (
          <button
            key={preset.key}
            type="button"
            onClick={() => onApply(preset)}
            className={`px-3 py-2 border rounded-sm tls-type-label ${activeKey === preset.key ? "border-brand bg-brand/10 text-brand" : "border-white/10 text-white/60 hover:text-white"}`}
          >
            {preset.label}
          </button>
        ))}
      </div>
      <div className="mt-2 tls-type-small text-white/55">{ruleModeSummary(form)}</div>
      {warnings.length > 0 && <div className="mt-2 tls-type-small text-warn">{warnings.join(" ")}</div>}
    </div>
  );
}

function SeasonWeightField({ value, onChange }) {
  const normalized = String(value ?? "2");
  const isPreset = TOURNAMENT_SEASON_WEIGHT_OPTIONS.some(([optionValue]) => optionValue === normalized);
  return (
    <label className="block md:col-span-3">
      <div className="tls-type-label text-white/60 mb-1.5">Jahreswertung</div>
      <div className="grid sm:grid-cols-[1fr_120px] gap-2">
        <select value={isPreset ? normalized : "__custom"} onChange={(e) => onChange(e.target.value === "__custom" ? value : e.target.value)} className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-white">
          {TOURNAMENT_SEASON_WEIGHT_OPTIONS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
          <option value="__custom">Eigener Faktor</option>
        </select>
        <input type="number" step="0.05" min="0" value={value ?? ""} onChange={(e)=>onChange(e.target.value)} data-testid="tr-edit-season-weight" className="w-full bg-[#0A0A0A] border border-white/10 px-3 py-2 rounded-sm text-sm" aria-label="Jahreswertungs-Faktor" />
      </div>
      <div className="tls-type-small text-quiet mt-1.5">
        Das hier bestimmt Major/Normal/Mini: Die Jahreswertung nimmt Platzierungs- oder Teilnahmepunkte und multipliziert sie mit diesem Faktor. 0 bedeutet: Dieses Turnier gibt keine Jahrespunkte.
      </div>
    </label>
  );
}

// Werkzeuge und Downloads lagen bisher offen im Kopf, zusammen mit den
// Ablaufaktionen: dreizehn Bedienelemente in einer Reihe. Sie sind selten nötig
// und stehen jetzt hinter einer Beschriftung, die sagt, was drin ist und wie
// viel. Bewusst ein <details> statt eines Menüs - das ist die Form, die diese
// Anwendung überall verwendet, und sie funktioniert ohne weiteres Zutun mit
// Tastatur und Vorlesehilfen.

export function ActionGroup({ title, count, testId, children }) {
  return (
    <details className="group" data-testid={testId}>
      <summary className="cursor-pointer list-none inline-flex items-center gap-2 rounded-sm border border-white/10 bg-[#121212] px-3 py-2 tls-type-label text-white/60 hover:border-brand/50 hover:text-white">
        {title}
        <span className="text-quiet tabular-nums">{count}</span>
        <span className="text-brand transition-transform group-open:rotate-90">→</span>
      </summary>
      <div className="mt-2 flex flex-wrap gap-2 rounded-sm border border-white/10 bg-[#0A0A0A] p-3">{children}</div>
    </details>
  );
}
