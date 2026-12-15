import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import { useFocusEffect, useIsFocused } from "@react-navigation/native";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { KeyboardAvoidingView } from "react-native-keyboard-controller";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { FormInput } from "../../components/FormInput";
import { ErrorState, PartialLoadNotice, SkeletonList, loadProblem, type LoadProblem } from "../../components/ListState";
import { RichText } from "../../components/RichText";
import { Screen } from "../../components/Screen";
import { Body, Heading, Muted, Title } from "../../components/Text";
import { useAuth } from "../../auth/AuthContext";
import { markChatRead } from "../../lib/chats";
import { CommendButton } from "../../components/CommendButton";
import { isGuestUser } from "../../live";
import { api, errorMessage } from "../../lib/api";
import { invalidateCache } from "../../lib/cache";
import { idSegment } from "../../lib/apiIds";
import { useKeyedLoad } from "../../lib/useKeyedLoad";
import { useSingleFlight } from "../../lib/useSingleFlight";
import {
  continuesMessageGroup,
  formatChatTime,
  formatEventMode,
  formatResultEntryMode,
  formatScheduleMode,
  formatStatus,
  formatWhen,
} from "../../lib/format";
import { finishedMatchText, formatMatchKind, isMatchFinished, matchHeadline, slotName, slotStatusText, stationText } from "../../lib/matchText";
import { viennaWall, wallToIso } from "../../lib/dateChoice";
import { DateTimeChooser } from "../../components/DateTimeChooser";
import type { TournamentStackParamList } from "../../navigation/types";
import { colors, radius, roles, typeScale } from "../../theme";
import type { ChatMessage, Tournament } from "../../types";
import { AttachButton, AttachmentDraftsRow, MessageAttachments, useChatAttachmentDrafts } from "../../components/ChatAttachments";
import { MessageSticker, StickerButton, StickerPicker } from "../../components/ChatStickers";
import { MatchReportCard, type ReportPayload, type ReportState } from "../../components/MatchReportCard";
import type { ResultEntry } from "../../lib/resultEntry";
import { ProblemReportCard, type ProblemPayload } from "../../components/results/ProblemReportCard";
import { ResultEntrySheet, ResultUndoBar, useResultUndo } from "../../components/results/ResultEntrySheet";
import { disputeReasonLabel, type DisputeReason } from "../../lib/disputeReasons";
import { disputeDecisionText, ownDisputes } from "../../lib/ownDisputes";
import { countdown, type MatchCall } from "../../lib/matchCall";
import { asInstant, viennaTime } from "../../lib/vienna";
import type { CatalogSticker } from "../../lib/stickers";
import { useLiveRefresh } from "../../realtime/LiveChangesProvider";
import { playMoment } from "../../lib/tournamentHaptics";
import { CheckinCard } from "../../components/league/CheckinCard";
import { VetoCard } from "../../components/league/VetoCard";
import { LeagueReportCard, type LeagueReportSend } from "../../components/league/LeagueReportCard";
import { LeagueGamesView, LineupAmendForm, type LineupAmendSend } from "../../components/league/LeagueGamesView";
import { IncidentPanel, MapStateNotes, type IncidentLeague } from "../../components/league/IncidentPanel";
import { AppealForm, ProcedureCard, ProcedureGuidedForm } from "../../components/league/ProcedurePanel";
import type { Procedure, ProcedureGuide, ProcedurePayload } from "../../lib/leagueProcedures";
import { sidesInSlotOrder } from "../../lib/leagueGames";
import { teamLeadsWord } from "../../lib/leagueTeam";
import { flowBadge, type CheckinBlock, type FlowTone } from "../../lib/leagueCheckin";
import { keepNewerVeto, mergeLiveVeto, vetoClockOffset, type VetoBlock } from "../../lib/leagueVeto";
import { useVetoPolling } from "../../lib/useVetoPolling";
import { noteOwnMatches } from "../../seasons/matchPause";

const MATCH_LIVE_RESOURCES = ["matches", "matches-v2", "tournaments"];

type Props = NativeStackScreenProps<TournamentStackParamList, "MatchDetail">;

type MatchParticipant = {
  display_name?: string | null;
  registration_id?: string | null;
  slot?: number | string | null;
  status?: string | null;
  team?: { name?: string; tag?: string; logo_url?: string | null } | null;
  user?: { id?: string; username?: string; display_name?: string | null; avatar_url?: string | null } | null;
};

type ScheduleProposal = {
  actor_registration_id?: string | null;
  // Unbeteiligte bekommen Vorschläge nur mit Termin, Stand und Seite - ohne Kennung (#2201).
  id?: string;
  actor?: { username?: string; display_name?: string | null } | null;
  note?: string | null;
  scheduled_at?: string | null;
  status?: string | null;
};

type MatchPage = {
  acting_registration_id?: string | null;
  allows_draw?: boolean;
  can_act?: boolean;
  call?: MatchCall;
  // Liga-Spieltag (#2173, docs/LIGA.md D.2-D.4): Check-in mit Veto für Beteiligte und Leitung, das Veto lesend für Zuschauer und
  // der Satz, warum Melden noch nicht geht. Ältere Server schicken die Felder nicht - dann bleibt alles wie vorher.
  checkin?: CheckinBlock | null;
  veto_view?: VetoBlock | null;
  report_hint?: string | null;
  can_dispute?: boolean;
  dispute_until?: string | null;
  in_dispute?: boolean;
  can_forfeit?: boolean;
  can_manage_schedule?: boolean;
  can_player_report_result?: boolean;
  can_propose_schedule?: boolean;
  can_report_score?: boolean;
  can_staff_submit_result?: boolean;
  can_submit_result?: boolean;
  collection?: "matches" | "matches_v2" | string;
  event_mode?: "local" | "online" | "hybrid" | string;
  match?: any;
  matchday_label?: string;
  participants?: MatchParticipant[];
  report_state?: ReportState;
  // Ergebnis-Fenster (#1156) und Spieler-Meldung (#1157): Format, Seiten, wohin es weitergeht.
  report_entry?: ResultEntry | null;
  result_entry?: ResultEntry | null;
  result_entry_mode?: "staff_only" | "player_confirmed" | "hybrid" | string;
  schedule_proposals?: ScheduleProposal[];
  schedule_mode?: "fixed_by_staff" | "player_proposal" | "hybrid" | string;
  stage?: { name?: string; title?: string; stage_type?: string; match_type?: string; settings?: Record<string, unknown> } | null;
  tournament?: Tournament | null;
  // Liga-Staffel (#2173, docs/LIGA.md C.3): Maps, Pool, Veto-Reihenfolge, Kader und Regeln fürs Melden mit Maps. Ältere Server
  // schicken den Block nicht - dann meldet die App wie bisher ohne Maps.
  league?: (IncidentLeague & { procedure_form?: ProcedureGuide | null; procedures?: Procedure[] | null; contested?: boolean | null }) | null;
};

// Dieselben Wörter wie auf der Website (#1139, MatchPage.jsx).
const scheduleLabels: Record<string, string> = {
  accepted: "Termin bestätigt",
  countered: "Gegenvorschlag",
  declined: "Vorschlag abgelehnt",
  escalated: "Turnierleitung nötig",
  proposed: "Terminvorschlag offen",
};

/** Was die Matchseite lädt; `round` zählt die geladenen Stände, `partProblem` sagt, wenn der Chat nicht kam (#1000). */
type MatchData = { page: MatchPage | null; chat: ChatMessage[]; round: number; partProblem: LoadProblem | null };
const NO_CHAT: ChatMessage[] = [];

export function MatchDetailScreen({ navigation, route }: Props) {
  const { user } = useAuth();
  // Laden je Kennung (#1000): ein anderes Match zeigt nie das vorige, verspätete Antworten (auch vom Live-Nachladen)
  // werden verworfen, ein gescheitertes Nachladen lässt den letzten Stand gekennzeichnet stehen. Der Chat ist ein Teil:
  // kommt er nicht, bleibt der letzte Stand, und die Seite sagt es.
  const fetchMatch = useCallback(async (id: string, previous: MatchData | null): Promise<MatchData> => {
    const segment = idSegment(id);
    const [pageResult, chatResult] = await Promise.allSettled([
      api.get<MatchPage>(`/matches/${segment}/page`),
      api.get<ChatMessage[]>(`/matches/${segment}/chat`),
    ]);
    if (pageResult.status === "rejected") throw pageResult.reason;
    loadRound.current += 1;
    const fresh = pageResult.value.data || null;
    return {
      // Ein voller Stand mit älterem Veto-Block als dem des kurzen Abrufs behält den neueren Block (#2173, wie im Web).
      page: fresh && previous?.page ? keepNewerVeto(previous.page, fresh) : fresh,
      chat: chatResult.status === "fulfilled" ? (Array.isArray(chatResult.value.data) ? chatResult.value.data : []) : previous?.chat || [],
      round: loadRound.current,
      partProblem: chatResult.status === "rejected" ? loadProblem(chatResult.reason) : null,
    };
  }, []);
  const loadRound = useRef(0);
  const { data, loading, error: loadError, problem, stale, reload, mutate } = useKeyedLoad(route.params.id, fetchMatch);
  const page = data?.page ?? null;
  const chat = data?.chat ?? NO_CHAT;
  // Turniertag (#1169): Ist das ein eigenes Spiel (schon bekannt), sagt die Matchseite, ob es läuft, aufgerufen ist oder
  // das Ergebnis da ist - dann kommt die Saison-Deko zurück. Fremde Spiele ändern nichts.
  const pausedMatch = page?.match;
  const pausedCall = Boolean(page?.call);
  useEffect(() => {
    if (pausedMatch?.id) noteOwnMatches([{ id: pausedMatch.id, status: pausedMatch.status, live_state: pausedCall ? "called" : null }], "match");
  }, [pausedMatch?.id, pausedMatch?.status, pausedCall]);
  const notice = (stale ? problem : null) || data?.partProblem || null;
  // Aufruf (#1168): kommt er, während die Seite offen ist, dreimal kurz - im selben Moment wie die Aufruf-Karte. Beim
  // Öffnen bleibt es still (da hat die Benachrichtigung schon vibriert).
  const callKey = page ? String(page.call?.called_at || (page.call ? "call" : "")) : null;
  const lastCall = useRef<string | null>(null);
  useEffect(() => {
    if (callKey === null) return undefined;
    const before = lastCall.current;
    lastCall.current = callKey;
    if (before === null || !callKey || callKey === before) return undefined;
    return playMoment("call");
  }, [callKey]);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [proposalAt, setProposalAt] = useState("");
  const [proposalNote, setProposalNote] = useState("");
  const [counterAt, setCounterAt] = useState("");
  const [decisionNote, setDecisionNote] = useState("");
  const [message, setMessage] = useState("");
  // Das eine Ergebnis-Fenster (#1156, #1370): dieselbe Eingabe wie in der Ansicht „Turnierleitung“.
  const [resultOpen, setResultOpen] = useState(false);

  const lastReadChat = useRef<string | null>(null);
  // Entwürfe (#1139): nach einer eigenen Aktion zeigt der Terminvorschlag den neuen Stand, beim Live-Nachladen bleibt,
  // was man gerade tippt.
  const preserveDrafts = useRef(true);
  const load = useCallback(async (options?: { preserveDrafts?: boolean }) => {
    preserveDrafts.current = options?.preserveDrafts !== false;
    await reload();
  }, [reload]);
  const refresh = useCallback(async () => {
    setRefreshing(true);
    await load({ preserveDrafts: false });
    setRefreshing(false);
  }, [load]);

  // Nach jedem geladenen Stand (nicht nach einer eigenen Chat-Nachricht): gelesen melden und den Terminvorschlag füllen.
  const round = data?.round;
  useEffect(() => {
    if (!round || !data) return;
    const match = data.page?.match || {};
    // Match-Chat gelesen (#1148) - nur für die, die mitschreiben dürfen, und nur bei einer neuen Nachricht.
    const newest = data.chat.length ? String(data.chat[data.chat.length - 1]?.id || data.chat.length) : "";
    if (data.page?.can_act && newest !== lastReadChat.current) {
      lastReadChat.current = newest;
      void markChatRead("match", route.params.id);
    }
    if (preserveDrafts.current) setProposalAt((current) => current || viennaWall(match.scheduled_at));
    else setProposalAt(viennaWall(match.scheduled_at));
  }, [round]);

  useEffect(() => {
    setProposalAt("");
    setProposalNote("");
    setCounterAt("");
    setDecisionNote("");
    setMessage("");
    setResultOpen(false);
    setSuccess("");
  }, [route.params.id]);

  const isFocused = useIsFocused();
  // Beim Wiederkommen frisch laden; das erste Öffnen lädt schon useKeyedLoad.
  const focusedBefore = useRef(false);
  useFocusEffect(useCallback(() => {
    if (!focusedBefore.current) {
      focusedBefore.current = true;
      return;
    }
    void load({ preserveDrafts: false });
  }, [load]));
  useLiveRefresh(() => load(), MATCH_LIVE_RESOURCES, { enabled: isFocused, fallbackMs: 10000 });

  // Map-Veto live (#2173, D.4): kurzer Abruf im Takt des Stands, nur sichtbar und im Vordergrund. Bleibt der Stand gleich, ersetzt
  // die Antwort nur den Veto-Block; beginnt oder endet das Veto, lädt die Seite einmal ganz (Start-Knopf, Meldeformular).
  const liveVeto = (page?.checkin ? page.checkin.veto : page?.veto_view) || null;
  const vetoOffset = useMemo(() => vetoClockOffset(liveVeto?.server_now, Date.now()), [liveVeto?.server_now]);
  const pollingVeto = useRef(false);
  // Der gezeigte Stand für den Abruf: gerechnet wird vor dem Schreiben, nicht im Updater (der soll frei von Nebenwirkungen bleiben).
  const pageRef = useRef(page);
  pageRef.current = page;
  const pollVeto = useCallback(async () => {
    if (pollingVeto.current) return;
    pollingVeto.current = true;
    try {
      const { data: live } = await api.get<{ veto?: VetoBlock | null; state?: string | null }>(`/matches/${idSegment(route.params.id)}/veto`);
      const base = pageRef.current;
      if (!base) return;
      const merged = mergeLiveVeto(base, live);
      if (merged === null) {
        // Das Veto beginnt, endet oder der Stand wechselt: einmal ganz laden (Start-Knopf, Meldeformular).
        await load();
        return;
      }
      // Nur übernehmen, wenn inzwischen kein anderer Stand angekommen ist - sonst gilt der neuere.
      if (merged !== base) mutate((current) => (current.page === base ? { ...current, page: merged } : current));
    } catch {
      // Der nächste Takt fragt wieder; das Live-Nachladen hält die Seite ohnehin frisch.
    } finally {
      pollingVeto.current = false;
    }
  }, [load, mutate, route.params.id]);
  useVetoPolling(liveVeto, pollVeto, { bothIn: page?.checkin?.state === "veto", offset: vetoOffset, enabled: isFocused });

  const refreshAfterResult = useCallback(async () => {
    await Promise.all([
      invalidateCache("/mobile/dashboard"),
      invalidateCache(`/matches/${route.params.id}`),
    ]);
    await load({ preserveDrafts: false });
  }, [load, route.params.id]);

  const match = page?.match || {};
  const participants = page?.participants || [];
  const pendingProposals = (page?.schedule_proposals || []).filter((proposal) => proposal.status === "pending");
  const isV2 = page?.collection === "matches_v2" || Boolean(match.slots?.length);
  const isCompleted = ["completed", "forfeit"].includes(String(match.status));
  const canUseChat = Boolean(page?.can_act);
  // Ergebnis (#1132): Spieler melden über das Meldeformular (/report), die Turnierleitung trägt über /result ein. Wer
  // beides dürfte, bekommt das Formular der Turnierleitung.
  const canStaffSubmitResult = Boolean(page?.can_staff_submit_result ?? page?.can_submit_result);
  const canPlayerReportResult = Boolean((page?.can_player_report_result ?? page?.can_report_score) && !canStaffSubmitResult && !isCompleted);
  // Team-Mitglieder ohne Leitung (#1159): sie sehen die Meldung der Gegenseite, bestätigen kann die Teamleitung.
  const showReportReadOnly = Boolean(!canPlayerReportResult && !canStaffSubmitResult && !isCompleted && page?.report_state?.status === "confirm");
  // „Stimmt nicht“ (#1159) öffnet „Problem melden“ mit „Falsches Ergebnis“.
  const [problemCategory, setProblemCategory] = useState<DisputeReason | null>(null);
  // Turnierleitung (#1370): ein Knopf öffnet das Ergebnis-Fenster - eintragen oder, wenn es schon eins gibt, korrigieren.
  const canSubmitV2Result = Boolean(canStaffSubmitResult && page?.result_entry && !page.result_entry.hold);
  const canProposeSchedule = Boolean(page?.can_propose_schedule);
  const canManageSchedule = Boolean(page?.can_manage_schedule);
  const hasScheduleProposals = pendingProposals.length > 0;
  // Klartext wie auf der Website (#1139): fertig heißt „Beendet“ mit Ergebnis, die Station steht einmal im Klartext.
  const finished = isMatchFinished(match);
  const station = stationText(match);
  // Nach dem Ende gibt es keine Terminabstimmung mehr (wie im Web, #1221).
  const showScheduleCard = Boolean(!finished && (canProposeSchedule || hasScheduleProposals || match.scheduled_at || station || page?.schedule_mode === "fixed_by_staff"));
  const eventModeLabel = formatEventMode(page?.event_mode);
  const resultModeLabel = formatResultEntryMode(page?.result_entry_mode);
  const scheduleModeLabel = formatScheduleMode(page?.schedule_mode);
  // Dispute (#1134): jeder Teilnehmer in jedem Modus, auch gegen ein eingetragenes Ergebnis - der Server sagt, bis wann.
  // Liga-Verfahren (E.2): Mit `procedure_form` wird „Problem melden“ geführt (Art, Grund, Pflichtangaben, Nachweise). Nach dem
  // Einreichen bleibt das Formular für die Nachweise offen, auch wenn der Server `open` schon zurücknimmt (wie im Web).
  const procedureForm = page?.league?.procedure_form || null;
  const procedures = page?.league?.procedures || [];
  const [procedureStep, setProcedureStep] = useState<string | null>(null);
  const canDispute = Boolean(procedureForm ? (page?.can_dispute && procedureForm.open) || procedureStep : page?.can_dispute);
  const myDisputes = useMemo(() => ownDisputes(page?.match, user?.id), [page?.match, user?.id]);
  const hasResultActions = Boolean(canPlayerReportResult || showReportReadOnly || canSubmitV2Result || canDispute);
  const showFlowNotice = Boolean(!hasResultActions && (page?.result_entry_mode || page?.schedule_mode));
  // Matchablauf (#2173): der Stand des Liga-Check-ins als Schild im Kopf - ohne Regeln an der Staffel nichts.
  const flow = flowBadge(page?.checkin);
  // Erst einchecken, dann melden (D.2): Der Server schickt den Satz, solange Melden noch nicht geht - er steht statt des Formulars.
  const reportHint = canPlayerReportResult ? page?.report_hint || null : null;
  // Liga mit Maps (C.3): die Seiten in der Reihenfolge der Plätze, wie im Web (sidesInSlotOrder).
  // Wie im Web (`data.league`): der Block entscheidet, nicht die Zahl der Seiten - fehlen sie, sagt ein Satz es statt des alten Formulars.
  const league = useMemo(() => (page?.league ? sidesInSlotOrder(page.league, page.match) : null), [page?.league, page?.match]);

  const propose = useCallback(async () => {
    // Datum und Uhrzeit zum Antippen (#1139) - als Wiener Uhr gewählt, als Zeitpunkt an den Server.
    const scheduledAt = wallToIso(proposalAt);
    if (!scheduledAt || busy) {
      setError("Bitte Tag und Uhrzeit wählen.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await api.post(`/matches/${idSegment(route.params.id)}/schedule-proposals`, { scheduled_at: scheduledAt, note: proposalNote.trim() || null });
      setProposalNote("");
      await load({ preserveDrafts: false });
    } catch (err) {
      setError(errorMessage(err, "Terminvorschlag konnte nicht gesendet werden."));
    } finally {
      setBusy(false);
    }
  }, [busy, load, proposalAt, proposalNote, route.params.id]);

  const decide = useCallback(async (proposal: ScheduleProposal, action: "accept" | "counter" | "decline") => {
    if (busy || !proposal.id) return;
    const payload: { action: string; note?: string | null; scheduled_at?: string } = { action, note: decisionNote.trim() || null };
    if (action === "counter") {
      const scheduledAt = wallToIso(counterAt || viennaWall(proposal.scheduled_at));
      if (!scheduledAt) {
        setError("Bitte für den Gegenvorschlag Tag und Uhrzeit wählen.");
        return;
      }
      payload.scheduled_at = scheduledAt;
    }
    setBusy(true);
    setError("");
    try {
      await api.post(`/matches/${idSegment(route.params.id)}/schedule-proposals/${proposal.id}/decision`, payload);
      setCounterAt("");
      setDecisionNote("");
      await load({ preserveDrafts: false });
    } catch (err) {
      setError(errorMessage(err, "Antwort konnte nicht gespeichert werden."));
    } finally {
      setBusy(false);
    }
  }, [busy, counterAt, decisionNote, load, route.params.id]);

  const chatAttachments = useChatAttachmentDrafts();
  const [stickersOpen, setStickersOpen] = useState(false);

  const sendSticker = useCallback(async (sticker: CatalogSticker) => {
    setStickersOpen(false);
    if (busy || !canUseChat) return;
    setBusy(true);
    setError("");
    try {
      const { data: sent } = await api.post<ChatMessage>(`/matches/${idSegment(route.params.id)}/chat`, { sticker_id: sticker.id });
      mutate((current) => ({ ...current, chat: [...current.chat, sent] }));
    } catch (err) {
      setError(errorMessage(err, "Sticker konnte nicht gesendet werden."));
    } finally {
      setBusy(false);
    }
  }, [busy, canUseChat, route.params.id]);

  const sendMessage = useCallback(async () => {
    const text = message.trim();
    if (!chatAttachments.canSend(text) || busy || !canUseChat) return;
    setBusy(true);
    setError("");
    try {
      const { data: sent } = await api.post<ChatMessage>(`/matches/${idSegment(route.params.id)}/chat`, { message: text, attachment_ids: chatAttachments.attachmentIds });
      mutate((current) => ({ ...current, chat: [...current.chat, sent] }));
      setMessage("");
      chatAttachments.reset();
    } catch (err) {
      setError(errorMessage(err, "Nachricht konnte nicht gesendet werden."));
    } finally {
      setBusy(false);
    }
  }, [busy, canUseChat, chatAttachments, message, route.params.id]);

  const addStaffMention = useCallback(() => {
    setMessage((current) => {
      const prefix = current.trim() ? `${current.trim()} ` : "";
      return `${prefix}@leitung `;
    });
  }, []);

  // Ergebnis melden (#1132): die Platzierungsliste an /report - der Server vergleicht die Meldungen beider Seiten.
  // Gegen Doppeltippen (#2173): eine Aktion zur Zeit - `busy` greift erst nach dem nächsten Zeichnen.
  const once = useSingleFlight();
  const submitReport = useCallback(async (payload: ReportPayload | LeagueReportSend) => {
    if (!canPlayerReportResult || busy) return false;
    const done = await once(async () => {
      setBusy(true);
      setError("");
      setSuccess("");
      try {
        const { data } = await api.post<{ awaiting_confirmation?: boolean }>(`/matches/${idSegment(route.params.id)}/report`, payload);
        playMoment("result");
        await refreshAfterResult();
        setSuccess(data?.awaiting_confirmation === false ? "Ergebnis bestätigt – das Spiel ist entschieden." : "Ergebnis gemeldet.");
        return true;
      } catch (err) {
        setError(errorMessage(err, "Ergebnis konnte nicht gemeldet werden."));
        // Ein veralteter Stand (409, die Gegenseite hat inzwischen gemeldet) ist meist der Grund - gleich frisch laden.
        void load({ preserveDrafts: true });
        return false;
      } finally {
        setBusy(false);
      }
    });
    return Boolean(done);
  }, [busy, canPlayerReportResult, load, once, refreshAfterResult, route.params.id]);

  // Aufstellung nachtragen (#1650, App #2590): die eigene Seite bis zur Frist - die Antwort ist das ganze Spiel, also frisch laden.
  const saveLineups = useCallback(async (payload: LineupAmendSend) => {
    if (busy) return false;
    return Boolean(await once(async () => {
      setBusy(true);
      setError("");
      setSuccess("");
      try {
        await api.put(`/matches/${idSegment(route.params.id)}/lineups`, payload);
        await invalidateCache(`/matches/${route.params.id}`);
        await load({ preserveDrafts: true });
        setSuccess("lineup" in payload ? "Teilnehmerliste gespeichert." : "Aufstellung gespeichert.");
        return true;
      } catch (err) {
        setError(errorMessage(err, "Aufstellung konnte nicht gespeichert werden."));
        void load({ preserveDrafts: true });
        return false;
      } finally {
        setBusy(false);
      }
    }));
  }, [busy, load, once, route.params.id]);

  const resultUndo = useResultUndo(() => { void refreshAfterResult(); });

  // Problem melden (#1158): Grund, Text und auf Wunsch ein Foto - die Turnierleitung entscheidet.
  const submitDispute = useCallback(async (payload: ProblemPayload | ProcedurePayload) => {
    if (busy || !page?.can_dispute) return false;
    return Boolean(await once(async () => {
      setBusy(true);
      setError("");
      try {
        const { data: answer } = await api.post<{ procedure_id?: string | null }>(`/matches/${idSegment(route.params.id)}/dispute`, payload);
        // Liga (E.2): Mit der Kennung des Verfahrens folgt gleich der Schritt „Nachweise“.
        if (answer?.procedure_id) setProcedureStep(answer.procedure_id);
        await load({ preserveDrafts: false });
        setSuccess(answer?.procedure_id ? "Eingereicht. Die Liga-Leitung schaut es sich an." : "Gemeldet. Die Turnierleitung schaut es sich an.");
        return true;
      } catch (err) {
        setError(errorMessage(err, "Problem konnte nicht gemeldet werden."));
        return false;
      } finally {
        setBusy(false);
      }
    }));
  }, [busy, load, once, page?.can_dispute, route.params.id]);

  // Liga-Spieltag (#2173): ein Weg für Einchecken, Start, Veto-Zug und „Bereit“ - Fehler und Erfolg stehen oben wie überall.
  const runLeague = useCallback(async (task: () => Promise<string | void>, fallback: string) => {
    if (busy) return;
    await once(async () => {
      setBusy(true);
      setError("");
      setSuccess("");
      try {
        const done = await task();
        if (done) setSuccess(done);
      } catch (err) {
        setError(errorMessage(err, fallback));
        // Ein veralteter Stand (409) ist meist der Grund - gleich frisch laden.
        void load({ preserveDrafts: true });
      } finally {
        setBusy(false);
      }
    });
  }, [busy, load, once]);
  const reloadLeague = useCallback(async () => {
    await invalidateCache(`/matches/${route.params.id}`);
    await load({ preserveDrafts: true });
  }, [load, route.params.id]);

  if (!page && loading) {
    return (
      <Screen>
        <SkeletonList count={4} hasImage={false} />
      </Screen>
    );
  }

  if (!page) {
    return (
      <Screen>
        <ErrorState title="Match nicht gefunden" detail={loadError ? errorMessage(loadError, "Match konnte nicht geladen werden.") : "Dieses Match ist nicht sichtbar oder wurde entfernt."} problem={problem} onRetry={() => { void load(); }} />
      </Screen>
    );
  }

  return (
    <Screen padded={false}>
      {/* Dieselbe Ansicht wie im Chat: der Block bekommt unten so viel Abstand, wie
          die Tastatur ihn überdeckt; automaticOffset misst die Lage am Bildschirm (#210). */}
      <KeyboardAvoidingView behavior="padding" automaticOffset style={styles.keyboard}>
      <ScrollView
        contentContainerStyle={styles.content}
        keyboardShouldPersistTaps="handled"
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { void refresh(); }} tintColor={colors.cyan} />}
      >
        {notice ? <PartialLoadNotice problem={notice} onRetry={() => { void load({ preserveDrafts: false }); }} testID="match-partial-load" /> : null}
        {/* Kopf im Klartext wie auf der Website (#1139, #1220): Runde und Namen statt „Match A“, das Kürzel nur klein.
            Vor dem Spiel der Termin, danach „Beendet“ mit dem Ergebnis; die Station genau einmal. */}
        <View style={styles.header}>
          <Muted>{page.matchday_label || match.round_name || "Match"}</Muted>
          <Title testID="match-headline">{matchHeadline(participants, match)}</Title>
          <Muted testID="match-key">{`${formatMatchKind(match)} ${match.match_key || ""}`.trim()}</Muted>
          {page.tournament ? (
            <Pressable onPress={() => navigation.navigate("TournamentDetail", { id: page.tournament?.slug || page.tournament?.id || match.tournament_id })} hitSlop={10}>
              <Muted style={styles.link}>{page.tournament.title}</Muted>
            </Pressable>
          ) : null}
          {finished ? (
            <View style={styles.finishedBox} testID="match-finished">
              <View style={styles.pillRow}>
                <Pill label="Beendet" />
                {match.scheduled_at ? <Muted>{formatWhen(match.scheduled_at)}</Muted> : null}
              </View>
              <Body style={styles.strong} testID="match-outcome">{finishedMatchText(participants, match)}</Body>
              {station ? <Muted style={styles.textCyan} testID="match-station">{station}</Muted> : null}
            </View>
          ) : (
            <View style={styles.pillRow}>
              {flow ? <Pill label={flow.label} tone={flow.tone} testID="match-flow-state" /> : null}
              <Pill label={scheduleHeadline(match)} accent="gold" />
              {eventModeLabel ? <Pill label={eventModeLabel} accent="cyan" /> : null}
              {resultModeLabel ? <Pill label={resultModeLabel} /> : null}
              {scheduleModeLabel ? <Pill label={scheduleModeLabel} /> : null}
              <Pill label={formatWhen(match.scheduled_at, { fallback: "Noch kein Termin" })} />
              {station ? <Pill label={station} accent="cyan" /> : null}
              {/* Die Dauer, die gilt (#1554): vom Server gerechnet, ältere Server nur am Spiel. */}
              {match.effective_duration_minutes || match.duration_minutes ? <Pill label={`${match.effective_duration_minutes || match.duration_minutes} Min.`} /> : null}
            </View>
          )}
          {/* GG (#616): nach dem Ende lobt eine Seite die andere - wie auf der Matchseite im Web. */}
          {isV2 ? <CommendButton matchId={route.params.id} completed={String(match.status) === "completed"} enabled={Boolean(user) && !isGuestUser(user)} /> : null}
        </View>

        {error ? <Muted style={styles.error}>{error}</Muted> : null}
        {success ? (
          <View style={styles.successNotice} accessibilityRole="alert">
            <Ionicons name="checkmark-circle-outline" color={colors.success} size={20} />
            <Body style={styles.successText}>{success}</Body>
          </View>
        ) : null}

        {page.checkin ? (
          <CheckinCard block={page.checkin} matchId={idSegment(route.params.id)} busy={busy} run={runLeague} onChanged={reloadLeague} />
        ) : page.veto_view ? (
          <VetoCard block={page.veto_view} matchId={idSegment(route.params.id)} readOnly />
        ) : null}

        <Card style={styles.card}>
          <Heading>Teilnehmer</Heading>
          {participants.length ? participants.map((participant) => (
            <View key={`${participant.slot}-${participant.registration_id || participant.display_name}`} style={styles.participantRow}>
              <View style={styles.slot}>
                <Body style={styles.slotText}>{participant.slot || "-"}</Body>
              </View>
              <View style={styles.flex}>
                <Body style={styles.strong}>{slotName(participant.display_name, participant, match)}</Body>
                {participant.team ? <Muted>{participant.team.tag ? `[${participant.team.tag}] ` : ""}{participant.team.name}</Muted> : null}
                {slotStatusText(participant.status) ? <Muted>{slotStatusText(participant.status)}</Muted> : null}
              </View>
            </View>
          )) : <Muted>Noch keine Teilnehmer zugewiesen.</Muted>}
        </Card>

        {/* Vorfälle (D.5): öffentlich nur „in Klärung“ bzw. „zählt nicht“ je Map - wie im Web unter dem Ergebnis. */}
        {league ? <MapStateNotes league={league} /> : null}

        {/* Liga (#1650, App #2590): gespielte Maps mit Sieger und Aufstellungen; fehlt die eigene noch, hier nachtragen. */}
        {league && (league.games || []).length ? (
          <Card style={styles.card} testID="match-league-games">
            <Heading>Maps</Heading>
            <LeagueGamesView league={league} />
            <LineupAmendForm key={`${(league.lineups_missing || []).join(",")}-${match.updated_at || ""}`} league={league} busy={busy}
              onSave={saveLineups} onAskStaff={canUseChat ? addStaffMention : null} />
          </Card>
        ) : null}

        {page.call ? <MatchCallCard call={page.call} /> : null}

        {/* Nur Turnierleitung (#1157): wer mitspielt, sieht statt eines Melde-Knopfs, wer das Ergebnis einträgt. */}
        {page.acting_registration_id && !canPlayerReportResult && !canStaffSubmitResult && !finished && page.result_entry_mode === "staff_only" && !page.in_dispute ? (
          <View style={styles.staffEnters} testID="match-staff-enters">
            <Ionicons name="flag-outline" color={colors.cyan} size={20} />
            <View style={styles.flex}>
              <Body style={styles.strong}>Das Ergebnis trägt die Turnierleitung ein.</Body>
              <Muted>Du musst nichts melden. Sobald es drin ist, bekommst du eine Benachrichtigung.</Muted>
            </View>
          </View>
        ) : null}

        {page.in_dispute ? (
          <View style={styles.disputeNotice} testID="match-in-dispute">
            <Ionicons name="alert-circle-outline" color={colors.live} size={20} />
            <Body style={styles.flex}>{page.league ? "In Klärung – zu diesem Spiel wurde ein Problem gemeldet. Die Liga-Leitung prüft und entscheidet." : "In Klärung – zu diesem Spiel wurde ein Problem gemeldet. Die Turnierleitung prüft und entscheidet."}</Body>
          </View>
        ) : null}

        {/* Deine Meldung – Entscheidung (#2173, #2124 TP4): was die Leitung zur eigenen Meldung entschieden hat - wie im Web. */}
        {myDisputes.map((row, index) => {
          const done = Boolean(row.resolved_at);
          return (
            <View key={`${row.at || ""}-${index}`} style={[styles.ownDispute, done ? styles.ownDisputeDone : null]} testID="match-own-dispute">
              <Ionicons name={done ? "checkmark-circle-outline" : "alert-circle-outline"} color={done ? colors.cyan : colors.gold} size={20} />
              <View style={styles.flex}>
                <Muted>Deine Meldung · {disputeReasonLabel(row.category)}{row.at ? ` · ${formatWhen(row.at)}` : ""}</Muted>
                {row.reason ? <Body>„{row.reason}“</Body> : null}
                <Heading testID="match-own-dispute-decision">{disputeDecisionText(row, Boolean(page.league))}</Heading>
                {done && row.decision_note ? <Muted testID="match-own-dispute-note">Begründung: {row.decision_note}</Muted> : null}
              </View>
            </View>
          );
        })}

        {/* Liga-Verfahren (E.2): öffentlich nur „in Klärung“ - Beteiligte sehen Stand, Fristen und Entscheidung. */}
        {page.league?.contested && !page.in_dispute ? (
          <View style={styles.disputeNotice} testID="match-contested">
            <Ionicons name="scale-outline" color={colors.gold} size={20} />
            <Body style={styles.flex}>In Klärung – das Ergebnis zählt vorläufig. Die Liga-Leitung prüft einen Protest und entscheidet.</Body>
          </View>
        ) : null}
        {/* Einspruch gegen eine Wertung kampflos oder eine Korrektur (Nr. 41, 45) - gegen einen Protestentscheid steht er an dessen Karte. */}
        {procedureForm?.appealable ? (
          <Card style={styles.card} testID="match-appealable">
            <Body>{procedureForm.appealable.type === "forfeit" ? "Dieses Spiel wurde kampflos gewertet." : "Das Ergebnis dieses Spiels wurde von der Liga-Leitung korrigiert."} Seid ihr nicht einverstanden, könnt ihr einmal Einspruch einlegen.</Body>
            <AppealForm matchId={idSegment(route.params.id)} against={procedureForm.appealable} until={procedureForm.appealable.until} onChanged={reloadLeague} testID="match-appeal" />
          </Card>
        ) : null}
        {procedures.length ? (
          <View style={styles.stack} testID="match-procedures" accessibilityLabel="Verfahren zu diesem Spiel">
            {procedures.map((procedure) => (
              <ProcedureCard key={procedure.id} matchId={idSegment(route.params.id)} procedure={procedure} onChanged={reloadLeague}
                sideNames={Object.fromEntries((league?.sides || []).map((side) => [side.registration_id, side.name || ""]))} />
            ))}
          </View>
        ) : null}

        {hasResultActions ? (
          <Card style={styles.card}>
            <Heading>{canPlayerReportResult ? "Ergebnis melden" : canSubmitV2Result ? "Ergebnis eintragen" : "Ergebnis"}</Heading>
            {reportHint ? (
              <View style={styles.reportHint} testID="match-report-hint">
                <Ionicons name="time-outline" color={colors.cyan} size={20} />
                <Body style={styles.flex}>{reportHint}</Body>
              </View>
            ) : (canPlayerReportResult || showReportReadOnly) && league && !league.sides?.length ? (
              <View style={styles.reportHint} testID="league-report-no-sides">
                <Ionicons name="time-outline" color={colors.cyan} size={20} />
                <Body style={styles.flex}>Für dieses Liga-Spiel stehen noch nicht beide Co-Teams fest. Melden geht, sobald beide eingetragen sind.</Body>
              </View>
            ) : (canPlayerReportResult || showReportReadOnly) && league ? (
              <LeagueReportCard
                league={league}
                readOnly={!canPlayerReportResult}
                onWrongResult={() => setProblemCategory("wrong_result")}
                state={page.report_state || null}
                busy={busy}
                onReport={submitReport}
              />
            ) : canPlayerReportResult || showReportReadOnly ? (
              <MatchReportCard
                readOnly={!canPlayerReportResult}
                onWrongResult={() => setProblemCategory("wrong_result")}
                participants={participants}
                match={match}
                entry={page.report_entry || null}
                state={page.report_state || null}
                allowsDraw={Boolean(page.allows_draw)}
                busy={busy}
                onReport={submitReport}
              />
            ) : null}
            {canSubmitV2Result && page.result_entry ? (
              <View style={styles.stack} testID="match-staff-result">
                <Button label={page.result_entry.has_result ? "Ergebnis korrigieren" : "Ergebnis eintragen"} onPress={() => setResultOpen(true)} testID="match-staff-result-open" />
                <Muted>{page.result_entry.has_result ? "Korrigieren geht nur mit Grund – er steht im Protokoll." : "Mit „Nicht erschienen“ und „Aufgegeben“ je Seite. Danach 10 Sekunden „Rückgängig“."}</Muted>
              </View>
            ) : null}
            {canStaffSubmitResult && page.result_entry?.hold ? (
              <Muted style={styles.textCyan} testID="match-staff-result-held">{page.result_entry.hold.mine ? "Gespeichert – in wenigen Sekunden geht es raus." : `${page.result_entry.hold.actor_name || "Die Turnierleitung"} trägt gerade das Ergebnis ein.`}</Muted>
            ) : null}
            {canDispute && procedureForm ? (
              <ProcedureGuidedForm matchId={idSegment(route.params.id)} guide={procedureForm} busy={busy} initialReason={problemCategory}
                sides={(league?.sides || []).map((side) => ({ id: side.registration_id, name: side.name || "" }))}
                createdId={procedureStep} onSubmit={submitDispute} onDone={() => setProcedureStep(null)} />
            ) : canDispute ? (
              <ProblemReportCard matchId={route.params.id} until={page.dispute_until} busy={busy} onSubmit={submitDispute} initialCategory={problemCategory} />
            ) : null}
          </Card>
        ) : null}

        {/* Vorfälle im Spiel (D.5, #1619): melden, antworten, Nachweise - nur Beteiligte und Leitung bekommen den Block. */}
        {league?.incident_info ? (
          <IncidentPanel league={league} matchId={idSegment(route.params.id)} busy={busy} run={runLeague} onChanged={reloadLeague} />
        ) : null}

        {showScheduleCard ? (
        <Card style={styles.card}>
          <Heading>{canProposeSchedule || hasScheduleProposals ? "Terminabstimmung" : "Termin"}</Heading>
          <Muted>{formatWhen(match.scheduled_at, { fallback: "Noch kein Termin" })}{station ? ` · ${station}` : ""}</Muted>
          {canProposeSchedule ? (
            <>
              <DateTimeChooser label="Vorschlag" value={proposalAt || viennaWall(match.scheduled_at)} onChange={setProposalAt} testID="match-proposal-at" />
              <FormInput label="Notiz optional" value={proposalNote} onChangeText={setProposalNote} placeholder="z.B. nach 20:00 Uhr möglich" />
              <Button label={busy ? "Sendet ..." : "Termin vorschlagen"} onPress={propose} disabled={busy} />
            </>
          ) : page?.schedule_mode === "fixed_by_staff" ? (
            <Muted>Termin und Station werden durch die Turnierleitung festgelegt.</Muted>
          ) : (
            <Muted>Termine können Teilnehmer, {teamLeadsWord(Boolean(league))} oder Turnierleitung vorschlagen.</Muted>
          )}
          {pendingProposals.length ? (
            <View style={styles.stack}>
              {pendingProposals.map((proposal, index) => (
                <View key={proposal.id || `proposal-${index}`} style={styles.proposal}>
                  <Body style={styles.strong}>{formatWhen(proposal.scheduled_at, { fallback: "ohne Zeit" })}</Body>
                  <Muted>{proposal.actor?.display_name || proposal.actor?.username || "Teilnehmer"}{proposal.note ? ` · ${proposal.note}` : ""}</Muted>
                  {canManageSchedule && proposal.id && canDecideScheduleProposal(page, proposal) ? (
                    <>
                      <View style={styles.buttonRow}>
                        <Button label="Annehmen" onPress={() => decide(proposal, "accept")} disabled={busy} />
                        <Button label="Ablehnen" variant="secondary" onPress={() => decide(proposal, "decline")} disabled={busy} />
                      </View>
                      <DateTimeChooser label="Gegenvorschlag" value={counterAt || viennaWall(proposal.scheduled_at)} onChange={setCounterAt} testID={`match-counter-at-${proposal.id}`} />
                      <FormInput label="Antwort optional" value={decisionNote} onChangeText={setDecisionNote} placeholder="Grund oder Hinweis" />
                      <Button label="Gegenvorschlag senden" variant="secondary" onPress={() => decide(proposal, "counter")} disabled={busy} />
                    </>
                  ) : canManageSchedule ? (
                    <Muted>Wartet auf Bestätigung durch Gegenseite oder Turnierleitung.</Muted>
                  ) : null}
                </View>
              ))}
            </View>
          ) : (
            canProposeSchedule ? <Muted>Kein offener Terminvorschlag.</Muted> : null
          )}
        </Card>
        ) : null}

        {showFlowNotice ? (
          <Card style={styles.card}>
            <Heading>Ablauf</Heading>
            <FlowNotice page={page} canUseChat={canUseChat} />
          </Card>
        ) : null}

        <Card style={styles.card}>
          <Heading>Matchchat</Heading>
          {chat.length ? chat.map((item, index) => (
            <ChatBubble key={item.id} message={item} own={item.user_id === user?.id} grouped={continuesMessageGroup(chat[index - 1], item)} />
          )) : <Muted>Noch keine Nachrichten.</Muted>}
          {canUseChat ? (
            <View style={styles.chatComposer}>
              <View style={styles.mentionQuickRow}>
                <Pressable onPress={addStaffMention} style={styles.mentionChip}>
                  <Muted style={styles.textCyan}>@leitung</Muted>
                </Pressable>
              </View>
              <FormInput label="Nachricht" value={message} onChangeText={setMessage} placeholder="Nachricht schreiben, @leitung oder @username markieren ..." style={styles.chatInput} />
              <AttachmentDraftsRow drafts={chatAttachments.drafts} onRemove={chatAttachments.remove} />
              <View style={styles.mentionQuickRow}>
                <AttachButton disabled={busy} onPress={() => { void chatAttachments.pick(); }} />
                <StickerButton disabled={busy} onPress={() => setStickersOpen(true)} />
              </View>
              <Button label="Senden" onPress={sendMessage} disabled={busy || !chatAttachments.canSend(message)} />
              <StickerPicker visible={stickersOpen} onClose={() => setStickersOpen(false)} onPick={(sticker) => { void sendSticker(sticker); }} />
            </View>
          ) : (
            <Muted>Schreiben können Teilnehmer, {teamLeadsWord(Boolean(league))} oder Turnierleitung.</Muted>
          )}
        </Card>
      </ScrollView>
      </KeyboardAvoidingView>
      <ResultEntrySheet entry={resultOpen ? page.result_entry || null : null} onClose={() => setResultOpen(false)} onSaved={resultUndo.start} />
      <ResultUndoBar undo={resultUndo} onMessage={setSuccess} />
    </Screen>
  );
}

// Aufruf (#1137): wohin und wie lange noch - derselbe Countdown wie am TV; das Ende rechnet der Server.
function MatchCallCard({ call }: { call: NonNullable<MatchCall> }) {
  const dueAt = call.report_by ? asInstant(call.report_by).getTime() : null;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (dueAt === null) return undefined;
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [dueAt]);
  const left = countdown(dueAt, now);
  return (
    <View style={styles.callCard} accessibilityRole="alert" testID="match-call">
      <View style={styles.flex}>
        <Muted style={styles.callEyebrow}>Aufgerufen</Muted>
        <Heading testID="match-call-station">Bitte jetzt zu {call.station_text || "deiner Station"}</Heading>
        {call.report_by ? <Muted>Antreten bis {viennaTime(call.report_by, { hour: "2-digit", minute: "2-digit" })}</Muted> : null}
      </View>
      {left.seconds !== null ? (
        <View style={styles.callClock} testID="match-call-countdown">
          {left.done ? <Body style={styles.callGo}>Jetzt geht es los</Body> : (
            <>
              <Muted>noch</Muted>
              <Title style={styles.callTime}>{left.text}</Title>
            </>
          )}
        </View>
      ) : null}
    </View>
  );
}

function ChatBubble({ message, own, grouped }: { message: ChatMessage; own: boolean; grouped: boolean }) {
  const author = message.author || message.sender;
  return (
    <View style={[styles.chatBubble, own && styles.chatBubbleOwn]}>
      {grouped ? null : (
        <View style={styles.chatHead}>
          <Body style={styles.chatAuthor}>{own ? "Du" : author?.display_name || author?.username || "Spieler"}</Body>
          {message.created_at ? <Muted>{formatChatTime(message.created_at)}</Muted> : null}
        </View>
      )}
      {message.message ? <RichText text={message.message} compact /> : null}
      <MessageAttachments attachments={message.attachments} />
      <MessageSticker sticker={message.sticker} />
    </View>
  );
}

const FLOW_COLORS: Record<FlowTone, string> = { brand: roles.brand, ok: roles.ok, warn: roles.warn, live: roles.live, quiet: roles.quiet };

function Pill({ label, accent, tone, testID }: { label: string; accent?: "cyan" | "gold"; tone?: FlowTone; testID?: string }) {
  const color = tone ? FLOW_COLORS[tone] : null;
  return (
    <View style={[styles.pill, accent === "cyan" && styles.pillCyan, accent === "gold" && styles.pillGold, color ? { borderColor: color } : null]} testID={testID}>
      <Muted style={[styles.pillText, accent === "cyan" && styles.textCyan, accent === "gold" && styles.textGold, color ? { color } : null]}>{label}</Muted>
    </View>
  );
}

function FlowNotice({ page, canUseChat }: { page: MatchPage; canUseChat: boolean }) {
  const resultMode = String(page.result_entry_mode || "");
  const scheduleMode = String(page.schedule_mode || "");
  const eventMode = String(page.event_mode || "");
  const resultText = resultMode === "staff_only"
    ? "Ergebnisse werden durch Turnierleitung, Station-Crew oder Ergebnis-Erfasser eingetragen."
    : resultMode === "player_confirmed"
      ? "Bei Online-Matches melden beide Seiten ihr Ergebnis. Gleiche Meldungen werden automatisch bestätigt."
      : resultMode === "hybrid"
        ? "Teilnehmer können Ergebnisse melden, Staff kann jederzeit prüfen und korrigieren."
        : "Der Ergebnisablauf wird durch die Turnierleitung gesteuert.";
  const scheduleText = scheduleMode === "fixed_by_staff"
    ? "Termin und Station werden durch die Turnierleitung festgelegt."
    : scheduleMode === "player_proposal"
      ? `Terminvorschläge sind für Teilnehmer oder ${teamLeadsWord(Boolean(page.league))} vorgesehen.`
      : scheduleMode === "hybrid"
        ? "Termine können vorgeschlagen oder durch Staff festgelegt werden."
        : "";
  const eventText = eventMode === "local"
    ? "Vor-Ort-Match: bitte Infos, Station und Staff-Hinweise beachten."
    : eventMode === "online"
      ? "Online-Match: Absprachen laufen über Matchchat und Terminabstimmung, sofern freigeschaltet."
      : eventMode === "hybrid"
        ? "Hybrid-Match: Online- und Vor-Ort-Regeln können je Stage abweichen."
        : "";

  return (
    <View style={styles.flowNotice}>
      {eventText ? <Muted>{eventText}</Muted> : null}
      <Muted>{resultText}</Muted>
      {scheduleText ? <Muted>{scheduleText}</Muted> : null}
      {canUseChat ? <Muted style={styles.textCyan}>Du kannst den Matchchat für Rückfragen nutzen.</Muted> : null}
    </View>
  );
}

// Ein laufendes Spiel nennt im Kopf seinen Zustand statt des Termins (wie scheduleHeadline der Website, #1220).
const LIVE_MATCH_STATUSES = new Set(["in_progress", "running", "waiting_result", "disputed"]);

function scheduleHeadline(match: { status?: string | null; schedule_status?: string | null; scheduled_at?: string | null }) {
  if (LIVE_MATCH_STATUSES.has(String(match.status))) return formatStatus(match.status);
  if (match.schedule_status && scheduleLabels[match.schedule_status]) return scheduleLabels[match.schedule_status];
  return match.scheduled_at ? "Termin steht" : "Noch offen";
}

function canDecideScheduleProposal(page: MatchPage | null, proposal: ScheduleProposal) {
  if (!page?.can_manage_schedule) return false;
  if (!page.acting_registration_id) return true;
  return proposal.actor_registration_id !== page.acting_registration_id;
}

const styles = StyleSheet.create({
  buttonRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  card: {
    gap: 12,
  },
  chatAuthor: {
    color: colors.cyan,
    fontWeight: "900",
  },
  chatBubble: {
    alignSelf: "flex-start",
    backgroundColor: colors.black,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    maxWidth: "92%",
    padding: 10,
  },
  chatBubbleOwn: {
    alignSelf: "flex-end",
    backgroundColor: "rgba(35,170,225,0.14)",
    borderColor: "rgba(35,170,225,0.35)",
  },
  chatComposer: {
    gap: 10,
  },
  chatHead: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
    marginBottom: 4,
  },
  chatInput: {
    minHeight: 72,
    textAlignVertical: "top",
  },
  choice: {
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 9,
  },
  choiceActive: {
    backgroundColor: "rgba(240,180,41,0.16)",
    borderColor: "rgba(240,180,41,0.45)",
  },
  choiceTextActive: {
    color: colors.gold,
    fontWeight: "900",
  },
  content: {
    gap: 16,
    padding: 18,
    paddingBottom: 32,
  },
  error: {
    color: colors.live,
  },
  callCard: {
    alignItems: "center",
    backgroundColor: "rgba(240,180,41,0.12)",
    borderColor: "rgba(240,180,41,0.5)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 12,
    padding: 14,
  },
  callClock: {
    alignItems: "flex-end",
  },
  callEyebrow: {
    color: colors.gold,
    fontWeight: "900",
    letterSpacing: 1.5,
    textTransform: "uppercase",
  },
  callGo: {
    color: colors.gold,
    fontWeight: "900",
  },
  callTime: {
    fontVariant: ["tabular-nums"],
  },
  ownDispute: {
    alignItems: "flex-start",
    backgroundColor: "rgba(255,215,0,0.08)",
    borderColor: "rgba(255,215,0,0.4)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 9,
    padding: 12,
  },
  ownDisputeDone: {
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
  },
  disputeNotice: {
    alignItems: "center",
    backgroundColor: "rgba(255,59,48,0.1)",
    borderColor: "rgba(255,59,48,0.4)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 9,
    padding: 12,
  },
  reportHint: {
    alignItems: "center",
    backgroundColor: "rgba(35,170,225,0.06)",
    borderColor: "rgba(35,170,225,0.32)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 9,
    padding: 12,
  },
  staffEnters: {
    alignItems: "center",
    backgroundColor: "rgba(35,170,225,0.06)",
    borderColor: "rgba(35,170,225,0.32)",
    borderRadius: 8,
    borderWidth: 1,
    flexDirection: "row",
    gap: 9,
    padding: 12,
  },
  successNotice: {
    alignItems: "center",
    backgroundColor: "rgba(0,255,136,0.08)",
    borderColor: "rgba(0,255,136,0.32)",
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 9,
    padding: 12,
  },
  successText: {
    color: colors.success,
    flex: 1,
    fontWeight: "800",
  },
  flex: {
    flex: 1,
    minWidth: 0,
  },
  finishedBox: {
    backgroundColor: colors.surface,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 6,
    padding: 12,
  },
  flagRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 7,
    marginTop: 7,
  },
  flowNotice: {
    gap: 8,
  },
  mentionChip: {
    backgroundColor: "rgba(35,170,225,0.08)",
    borderColor: "rgba(35,170,225,0.35)",
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 7,
  },
  mentionQuickRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  header: {
    gap: 9,
  },
  keyboard: {
    flex: 1,
  },
  link: {
    color: colors.cyan,
    fontWeight: "900",
  },
  participantRow: {
    alignItems: "center",
    borderTopColor: colors.border,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 12,
    paddingTop: 10,
  },
  pill: {
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 9,
    paddingVertical: 5,
  },
  pillCyan: {
    backgroundColor: "rgba(35,170,225,0.14)",
    borderColor: "rgba(35,170,225,0.32)",
  },
  pillGold: {
    backgroundColor: "rgba(240,180,41,0.13)",
    borderColor: "rgba(240,180,41,0.36)",
  },
  pillRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  pillText: {
    fontSize: 12,
    fontWeight: "800",
  },
  proposal: {
    backgroundColor: "rgba(255,255,255,0.04)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 10,
    padding: 10,
  },
  slot: {
    alignItems: "center",
    backgroundColor: "rgba(35,170,225,0.12)",
    borderColor: "rgba(35,170,225,0.3)",
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 38,
    justifyContent: "center",
    width: 38,
  },
  slotText: {
    color: colors.cyan,
    fontWeight: "900",
  },
  smallInput: {
    minWidth: 72,
  },
  stack: {
    gap: 10,
  },
  strong: {
    fontWeight: "900",
  },
  textCyan: {
    color: colors.cyan,
  },
  textGold: {
    color: colors.gold,
  },
  toggleChip: {
    backgroundColor: "rgba(255,255,255,0.05)",
    borderColor: colors.border,
    borderRadius: 999,
    borderWidth: 1,
    paddingHorizontal: 9,
    paddingVertical: 6,
  },
  toggleChipCyan: {
    backgroundColor: "rgba(35,170,225,0.16)",
    borderColor: "rgba(35,170,225,0.4)",
  },
  toggleChipDanger: {
    backgroundColor: "rgba(255,59,48,0.16)",
    borderColor: "rgba(255,59,48,0.42)",
  },
  toggleChipGold: {
    backgroundColor: "rgba(240,180,41,0.16)",
    borderColor: "rgba(240,180,41,0.42)",
  },
  toggleChipText: {
    fontSize: typeScale.label,
    fontWeight: "900",
  },
  toggleChipTextActive: {
    color: colors.white,
  },
  v2Row: {
    alignItems: "flex-end",
    backgroundColor: "rgba(255,255,255,0.04)",
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    padding: 10,
  },
  warning: {
    color: colors.gold,
    fontWeight: "800",
  },
});
