import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Alert, Linking, Pressable, RefreshControl, ScrollView, StyleSheet, View } from "react-native";
import { Button } from "../../components/Button";
import { AddToCalendarButton } from "../../components/AddToCalendarButton";
import { Card } from "../../components/Card";
import { YouCorners, YouFill, YouTag } from "../../components/YouFrame";
import { saysYou } from "../../lib/youLabel";
import { ContentCard } from "../../components/ContentCard";
import { EventRecapCard } from "../../components/EventRecapCard";
import { FormInput } from "../../components/FormInput";
import { FriendsAtEventCard } from "../../components/FriendsAtEventCard";
import { offerFriendsHint } from "../../lib/friendsHint";
import { offerCalendarHint } from "../../lib/calendarHint";
import { afterOwnRegistration, registrationKey, rememberOwnRegistration } from "../../notifications/pushPrompt";
import { PushOffHint } from "../../components/PushOffHint";
import { ErrorState, PartialLoadNotice, SkeletonList } from "../../components/ListState";
import { MediaImage } from "../../components/MediaImage";
import { PlayAlongSheet } from "../../components/PlayAlongSheet";
import { RichText } from "../../components/RichText";
import { Screen } from "../../components/Screen";
import { seasonScrollProps } from "../../seasons/sky/scroll";
import { StatusBadge } from "../../components/StatusBadge";
import { Body, Heading, Muted, Title } from "../../components/Text";
import { useAuth } from "../../auth/AuthContext";
import { api, errorMessage } from "../../lib/api";
import { CHECKIN_UNDO_MS, checkInText, registeredText, waitlistNotice } from "../../lib/eventSeats";
import { admissionDesk, eventParticipantPhase, eventParticipantSummary, participantLists, seatsOf } from "../../lib/eventParticipants";
import { EventParticipants } from "../../components/EventParticipants";
import type { ContentTarget } from "../../lib/contentLinks";
import { openLink } from "../../lib/openLink";
import { companionChangeHint, eventBasisLabel, eventOfferSummary, formatCents, ownEventPriceLine, quoteTotal } from "../../lib/eventPrice";
import { eventDayItems, scheduleLine } from "../../lib/eventDays";
import { eventIsOver } from "../../lib/afterEnd";
import { formatDateTime, formatEventType, formatStatus, placeParts } from "../../lib/format";
import { HIGHLIGHT_ICONS, cancelledNotice, eventFacts, stripHeadingEmoji, visibilityChip, whatsOnRows } from "../../lib/eventPage";
import { EventPollsCard } from "../../components/EventPollsCard";
import { EventSitesCard } from "../../components/EventSitesCard";
import { EventSiteChoice } from "../../components/EventSiteChoice";
import { activeSites, attendingText, showsSchedule, skippedPayload } from "../../lib/eventSites";
import { EventTallyCard } from "../../components/EventTallyCard";
import { EventCompanionsField } from "../../components/EventCompanionsField";
import { EventCompanionList } from "../../components/EventCompanionList";
import { EventCompanionAccess } from "../../components/EventCompanionAccess";
import { EventRegistrationEdit } from "../../components/EventRegistrationEdit";
import { EventPartOf, EventSubEvents } from "../../components/EventSubEvents";
import { subEventParams, type ParentEvent, type SubEvent } from "../../lib/eventParent";
import { companionNamesText, companionRowsError, companionsPayload, type CompanionRow } from "../../lib/eventCompanions";
import { WEB_BASE_URL } from "../../lib/siteUrls";
import { internalLabel } from "../../lib/memberArea";
import { getRegistrationState } from "../../lib/registration";
import { offersPlayAlong } from "../../lib/playAlong";
import { isGuestUser } from "../../live";
import { openSignIn } from "../../navigation/rootNavigation";
import type { TournamentStackParamList } from "../../navigation/types";
import { colors, kindColors, radius, roles } from "../../theme";
import type { ClubEvent, EventRegistration, F1Challenge, NewsPost, Tournament } from "../../types";
import { useShareHeader } from "../../components/HeaderActions";
import { sharePage } from "../../lib/share";
import { idSegment } from "../../lib/apiIds";
import { NoticeBanner, useNotices } from "../../components/tournament/NoticeBanner";
import { useKeyedLoad } from "../../lib/useKeyedLoad";

// Einzahl und Mehrzahl (#1223): „1 Platz“, „2 Plätze“, „1 Begleitperson“, „2 Begleitpersonen“.
function placesLabel(count: number): string {
  return `${count} ${count === 1 ? "Platz" : "Plätze"}`;
}

function companionsLabel(count: number): string {
  return `${count} ${count === 1 ? "Begleitperson" : "Begleitpersonen"}`;
}

type Props = NativeStackScreenProps<TournamentStackParamList, "EventDetail">;

type EventDetail = ClubEvent & {
  description?: string | null;
  program?: string | null;
  tournaments?: Tournament[];
  f1_challenges?: F1Challenge[];
  news?: NewsPost[];
  sponsors?: Array<{ id: string; name: string; tier?: string; logo_url?: string | null; url?: string | null; link?: string | null }>;
  albums?: Array<{ id: string; slug?: string; title?: string; cover_url?: string | null; image_url?: string | null }>;
  // Unter-Events (#2663): nur, was die Person sehen darf - fehlt bei einem älteren Server oder ohne Unter-Events.
  sub_events?: SubEvent[];
  // Am Unter-Event der Rückverweis - nur, wenn das Haupt-Event für die Person sichtbar ist.
  parent_event?: ParentEvent | null;
};

export function EventDetailScreen({ navigation, route }: Props) {
  const { user } = useAuth();
  // Laden je Kennung (#1000): ein anderes Event zeigt nie das vorige, verspätete Antworten werden verworfen, und ein
  // gescheitertes Nachladen lässt den letzten Stand gekennzeichnet stehen.
  // Zugang aus dem persönlichen Link einer Begleitung (#2615, `?access=` im App-Link): nur als Parameter des Screens im
  // Speicher - nie abgelegt, nie geloggt. Wie im Web geht er bei jedem Abruf der Event-Seite mit, der ihn kennt.
  const access = route.params.access || "";
  const fetchEvent = useCallback(async (id: string) => {
    const path = `/events/${idSegment(id)}`;
    return (await (access ? api.get<EventDetail>(path, { params: { access } }) : api.get<EventDetail>(path))).data || null;
  }, [access]);
  const { data: event, loading, error: loadError, problem, stale, reload: load } = useKeyedLoad(route.params.id, fetchEvent);
  // Nach dem Anmelden (oder mit einem neuen Link) neu laden: dieselbe Seite, jetzt mit Konto - etwa für „Mit meinem Konto
  // verknüpfen“. Beim ersten Zeichnen lädt useKeyedLoad schon selbst.
  const reloadKey = `${user?.id || ""}|${access}`;
  const firstKey = useRef(reloadKey);
  useEffect(() => {
    if (firstKey.current === reloadKey) return;
    firstKey.current = reloadKey;
    void load();
  }, [load, reloadKey]);
  // Hinweis der Turnierleitung (#1166, #2393): die an das ganze Event und die seiner Turniere - oben auf der Seite.
  const notices = useNotices(route.params.id ? `/events/${idSegment(route.params.id)}/notices` : null, { access });
  // Teilen oben rechts (#1154): die Adresse der Website - in der App öffnet sie diesen Screen, sonst die Website.
  const share = useMemo(() => (event ? () => { void sharePage({ kind: "event", id: String(event.slug || event.id), title: event.title || event.name || "Event", start: (event.start_date || event.date) as string, end: event.end_date }); } : null), [event]);
  useShareHeader(navigation, share);
  const [refreshing, setRefreshing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // Begleitpersonen mit Namen (#2615): die Zahl ist die Zahl der Zeilen.
  const [companions, setCompanions] = useState<CompanionRow[]>([]);
  const [formError, setFormError] = useState("");
  const [note, setNote] = useState("");
  // „Komme nur zu …“ (#2636): die abgewählten Standorte - leer heißt überall dabei.
  const [skipped, setSkipped] = useState<string[]>([]);
  // Kosten (#396): wählbare Positionen und der Kostenhaken - wie beim Startgeld am Turnier.
  const [selectedPositions, setSelectedPositions] = useState<string[]>([]);
  const [acceptCosts, setAcceptCosts] = useState(false);
  // Teilnehmer (#397): für die Verwaltung ausklappbar; wer gerade eingecheckt wird. `null`: wie vorgegeben - beim Einlass
  // aufgeklappt, sonst zu (Review #2676); ein Tipp auf die Zeile entscheidet danach selbst.
  const [showParticipants, setShowParticipants] = useState<boolean | null>(null);
  const [checkingIn, setCheckingIn] = useState("");
  // Was der Server zur eigenen Anmeldung entschied (EV7) und was die Verwaltung gerade tat (EV14, EV15).
  const [message, setMessage] = useState("");
  const [staffMessage, setStaffMessage] = useState("");
  // Einchecken mit Rückgängig (#2542, #2127 EV14): 10 Sekunden lang lässt sich der Check-in zurücknehmen.
  const [undo, setUndo] = useState<{ id: string; name: string; previous: string } | null>(null);
  // Interne Notiz (EV15): Entwurf je Anmeldung - leer gespeichert löscht sie.
  const [noteDrafts, setNoteDrafts] = useState<Record<string, string>>({});
  useEffect(() => {
    if (!undo) return undefined;
    const timer = setTimeout(() => setUndo(null), CHECKIN_UNDO_MS);
    return () => clearTimeout(timer);
  }, [undo]);
  const guest = isGuestUser(user);
  // „Spielst du auch mit?“ (#1184): nach der Event-Anmeldung die Turniere des Events. Kam man von einem Turnier mit
  // Event-Pflicht (#875), geht es danach dorthin zurück.
  const [playAlongFor, setPlayAlongFor] = useState<string | null>(null);
  // Die Frage nach Benachrichtigungen (#1208) wartet, bis „Spielst du auch mit?“ zu ist - nie zwei Blätter übereinander.
  const pushAfterPlayAlong = useRef<{ key: string | null; after: Promise<unknown> } | null>(null);
  const pushUserId = user?.id;
  useEffect(() => {
    if (playAlongFor || !pushAfterPlayAlong.current) return;
    const pending = pushAfterPlayAlong.current;
    pushAfterPlayAlong.current = null;
    afterOwnRegistration(pushUserId, pending.key, pending.after);
  }, [playAlongFor, pushUserId]);
  const returnTournament = route.params.returnTournament || null;

  const refresh = useCallback(async () => {
    setRefreshing(true);
    await load();
    setRefreshing(false);
  }, [load]);

  useEffect(() => {
    setCompanions([]);
    setFormError("");
    setNote("");
    setSkipped([]);
    setSelectedPositions([]);
    setAcceptCosts(false);
    setShowParticipants(null);
    setMessage("");
    setStaffMessage("");
    setUndo(null);
    setNoteDrafts({});
  }, [event?.id]);

  const hasRegistration = Boolean(event?.has_registration || event?.registration_url);
  const registration = useMemo(() => getRegistrationState(event, "Anmeldung"), [event]);
  const registered = event?.own_registration && !["cancelled", "no_show"].includes(String(event.own_registration.status || ""));
  // Abgesagt (#2118, Grund #2614): oben und deutlich - statt Anmeldung, „Du bist dabei“ und Abstimmungen.
  const cancelled = cancelledNotice(event);
  const maxCompanions = event?.allow_companions ? Number(event.max_companions_per_registration || 0) : 0;
  const companionNumber = Math.min(companions.length, maxCompanions);
  const offer = event?.offer?.enabled ? event.offer : null;
  const seats = 1 + companionNumber;
  const total = offer ? quoteTotal(offer, seats, selectedPositions) : 0;
  // Kommt die Anmeldung auf die Warteliste (EV7)? Dieselbe Rechnung wie der Server - auch wenn es nur an den Begleitpersonen liegt.
  const waitlisted = waitlistNotice(event, seats);
  const currency = offer?.currency || "EUR";
  const participants = event?.registrations || [];
  const staffView = event?.participant_view === "staff";
  // Einlass (Entscheidung im Review, #2676): Ist das Event im Check-in oder läuft es und darf die Person einchecken, steht
  // „Anmeldungen & Einlass“ oben über den Gesichtern und ist aufgeklappt - dort wird gerade gearbeitet. Sonst eingeklappt darunter.
  // Nicht an `admission_active` geknüpft: das wird erst mit dem ersten Eingelassenen wahr, die Liste spränge dabei (Nachprüfung).
  const atDesk = staffView && admissionDesk(event) && participants.length > 0;
  const staffExpanded = showParticipants ?? atDesk;
  const over = event ? eventIsOver(event) : false;
  // Rückblick (#1187): nach dem letzten Event-Tag (nicht bei Absage) statt Anmeldung und „Was läuft“.
  const recap = over && event?.status !== "cancelled";
  // Gesichter (#2676, wie im Web): solange die Anmeldung zählt (nicht nach dem Ende, nicht abgesagt). Die Kopfzeile ist die
  // eine Stelle für die Zahlen - auch ohne öffentliche Liste; beim externen Anmeldelink gibt es keine.
  const facePhase = eventParticipantPhase(event);
  const faceLists = useMemo(() => participantLists(event), [event]);
  const faceSummary = event && !event.registration_url ? eventParticipantSummary(event, faceLists.active, facePhase) : null;
  const faces = Boolean(event?.has_registration && !recap && !cancelled && (faceSummary || faceLists.active.length || faceLists.waitlist.length));
  const rows = useMemo(() => whatsOnRows(event), [event]);
  const facts = useMemo(() => eventFacts(event, { over }), [event, over]);
  // Standorte mit Plänen oder einer Absage (#2636): oben der Ablauf, unten die Karten nur der Standorte, die stattfinden.
  const schedule = showsSchedule(event?.locations);
  const places = activeSites(event?.locations);
  const banner = event?.banner || (event?.banner_url ? { url: event.banner_url, kind: "photo" as const } : null);
  // „Anmelden“ im Fakten-Kasten springt zu „Dein Event“.
  const scrollRef = useRef<ScrollView>(null);
  const [yoursY, setYoursY] = useState(0);

  const openContentTarget = useCallback((target: ContentTarget) => {
    if (target.type === "event") {
      navigation.navigate("EventDetail", { id: target.id });
      return;
    }
    if (target.type === "tournament") {
      navigation.navigate("TournamentDetail", { id: target.id });
      return;
    }
    if (target.type === "fastlap") {
      navigation.navigate("FastLapDetail", { id: target.id });
      return;
    }
    if (target.type === "news") {
      navigation.navigate("NewsDetail", { id: target.id });
      return;
    }
    if (target.type === "team") {
      navigation.navigate("TeamDetail", { id: target.id });
      return;
    }
    navigation.navigate("PublicProfile", { username: target.id });
  }, [navigation]);

  const openParent = useCallback((target: { id: string }) => {
    const parent = event?.parent_event;
    const state = navigation.getState?.();
    const previous = state && state.index > 0 ? state.routes[state.index - 1] : null;
    const previousId = previous?.name === "EventDetail" ? String((previous.params as { id?: string } | undefined)?.id || "") : "";
    if (previousId && parent && [parent.id, parent.slug].includes(previousId)) navigation.goBack();
    else navigation.push("EventDetail", target);
  }, [event?.parent_event, navigation]);

  const finishPlayAlong = useCallback(() => {
    setPlayAlongFor(null);
    if (!returnTournament) return;
    if (navigation.canGoBack?.()) navigation.goBack();
    else navigation.navigate("TournamentDetail", { id: returnTournament });
  }, [navigation, returnTournament]);

  const register = useCallback(async () => {
    if (!event || busy) return;
    setError("");
    // Begleitpersonen mit Namen (#2615): Name Pflicht, Mail freiwillig - geprüft wie im Web, der Server prüft noch einmal.
    // Der Satz steht direkt über dem Knopf - dort, wo man gerade ist.
    const problem = event.allow_companions ? companionRowsError(companions, maxCompanions) : "";
    setFormError(problem);
    if (problem) return;
    setBusy(true);
    try {
      // „Komme nur zu …“ (#2636): nur Standorte, die gerade stattfinden - wurde seit dem Abwählen einer abgesagt, fällt er raus.
      const skippedNow = skippedPayload(event.locations, skipped);
      const body = {
        companion_count: companionNumber,
        ...(event.allow_companions ? { companions: companionsPayload(companions) } : {}),
        note: note.trim() || null,
        selected_positions: selectedPositions,
        ...(skippedNow.length ? { skipped_locations: skippedNow } : {}),
      };
      // Wie im Web geht ein Zugang aus dem Link mit (ein Anmelde-Link öffnet so die Anmeldung, #2615).
      const path = `/events/${event.id}/registrations`;
      const response = access ? await api.post<{ status?: string }>(path, body, { params: { access } }) : await api.post<{ status?: string }>(path, body);
      // Was der Server entschieden hat (EV7) - in der Zwischenzeit kann der letzte Platz weg sein.
      setMessage(registeredText(response?.data?.status));
      await load();
      // Der einmalige Hinweis direkt nach der ersten Anmeldung (#1188 Teil 2).
      const friends = offerFriendsHint();
      // Der Abo-Hinweis (#1788): nur ohne aktives Abo und nur einmal - der Server entscheidet.
      void offerCalendarHint();
      // „Sollen wir dich rufen?“ (#1208): nach dem Freunde-Hinweis und nach „Spielst du auch mit?“.
      const pushKey = registrationKey("event", event.id);
      if (offersPlayAlong(event, Boolean(user) && !guest)) {
        pushAfterPlayAlong.current = { key: pushKey, after: friends };
        setPlayAlongFor(event.id);
      } else {
        afterOwnRegistration(user?.id, pushKey, friends);
        finishPlayAlong();
      }
    } catch (err) {
      setError(errorMessage(err, "Event-Anmeldung konnte nicht gespeichert werden."));
    } finally {
      setBusy(false);
    }
  }, [access, busy, companionNumber, companions, event, finishPlayAlong, guest, load, maxCompanions, note, selectedPositions, skipped, user]);

  // Einchecken (#397): dieselbe Route wie die Verwaltung im Web; ob der Knopf da ist, sagt der Server.
  const checkIn = useCallback(async (entry: EventRegistration) => {
    if (!event || !entry.id || checkingIn) return;
    setCheckingIn(entry.id);
    setError("");
    setStaffMessage("");
    try {
      await api.patch(`/events/${event.id}/registrations/${entry.id}`, { status: "checked_in" });
      setUndo({ id: entry.id, name: entry.display_name || "", previous: String(entry.status || "registered") });
      await load();
    } catch (err) {
      setError(errorMessage(err, "Check-in konnte nicht gespeichert werden."));
    } finally {
      setCheckingIn("");
    }
  }, [checkingIn, event, load]);

  const undoCheckIn = useCallback(async () => {
    if (!event || !undo || checkingIn) return;
    const last = undo;
    setUndo(null);
    setCheckingIn(last.id);
    try {
      await api.patch(`/events/${event.id}/registrations/${last.id}`, { status: last.previous });
      setStaffMessage(checkInText(last.name, "registered"));
      await load();
    } catch (err) {
      setError(errorMessage(err, "Zurücknehmen hat nicht geklappt."));
    } finally {
      setCheckingIn("");
    }
  }, [checkingIn, event, load, undo]);

  const saveNote = useCallback(async (entry: EventRegistration) => {
    if (!event || !entry.id || checkingIn) return;
    const value = String(noteDrafts[entry.id] ?? entry.internal_note ?? "").trim();
    setCheckingIn(entry.id);
    setError("");
    setStaffMessage("");
    try {
      await api.patch(`/events/${event.id}/registrations/${entry.id}`, { internal_note: value || null });
      setStaffMessage(value ? "Notiz gespeichert." : "Notiz gelöscht.");
      setNoteDrafts((current) => {
        const next = { ...current };
        delete next[entry.id as string];
        return next;
      });
      await load();
    } catch (err) {
      setError(errorMessage(err, "Notiz konnte nicht gespeichert werden."));
    } finally {
      setCheckingIn("");
    }
  }, [checkingIn, event, load, noteDrafts]);

  const openExternalRegistration = useCallback(async () => {
    if (!event?.registration_url) return;
    try {
      await Linking.openURL(event.registration_url);
    } catch {
      setError("Externer Anmeldelink konnte nicht geöffnet werden.");
    }
  }, [event?.registration_url]);

  const unregister = useCallback(async () => {
    if (!event || busy) return;
    Alert.alert("Event abmelden?", "Deine Event-Anmeldung wird storniert.", [
      { text: "Abbrechen", style: "cancel" },
      {
        text: "Abmelden",
        style: "destructive",
        onPress: async () => {
          setBusy(true);
          setError("");
          try {
            await api.delete(`/events/${event.slug || event.id}/registrations/me`);
            await load();
          } catch (err) {
            setError(errorMessage(err, "Event-Abmeldung konnte nicht gespeichert werden."));
          } finally {
            setBusy(false);
          }
        },
      },
    ]);
  }, [busy, event, load]);

  if (!event && loading) {
    return (
      <Screen>
        <SkeletonList count={4} />
      </Screen>
    );
  }

  if (!event) {
    return (
      <Screen>
        <ErrorState title="Event nicht gefunden" detail={loadError ? errorMessage(loadError, "Event konnte nicht geladen werden.") : "Dieses Event ist nicht sichtbar oder wurde entfernt."} problem={problem} onRetry={() => { void load(); }} />
      </Screen>
    );
  }

  // Einchecken mit Rückgängig (EV14): 10 Sekunden lang, danach ändert man den Stand wie bisher. „Rückgängig“ steht an der Zeile,
  // die man gerade eingecheckt hat (Review #2676) - nur bei zugeklappter Liste oben als Leiste.
  const undoBar = (inline: boolean) => (undo ? (
    <View style={[styles.undoBar, inline && styles.undoInline]} testID="event-checkin-undo">
      <Body style={styles.flex} accessibilityLiveRegion="polite">{checkInText(undo.name, "checked_in")}</Body>
      <Button compact variant="secondary" icon="arrow-undo" arrow={false} label="Rückgängig" accessibilityLabel={`Check-in von ${undo.name || "der Person"} zurücknehmen`}
        disabled={Boolean(checkingIn)} onPress={() => { void undoCheckIn(); }} testID="event-checkin-undo-button" />
    </View>
  ) : null);
  // Verwaltung (#397): alle Stände mit Einchecken, Hinweis und interner Notiz. Die Zahlen stehen nur in der Kopfzeile (#2676).
  const undoAtRow = Boolean(staffExpanded && undo && participants.some((entry) => entry.id === undo.id));
  const staffList = staffView && participants.length ? (
    <View style={styles.staffList} testID="event-staff-list">
      {staffMessage ? <Muted style={styles.success} accessibilityLiveRegion="polite" testID="event-staff-message">{staffMessage}</Muted> : null}
      {undoAtRow ? null : undoBar(false)}
      <Pressable
        onPress={() => setShowParticipants(!staffExpanded)}
        style={styles.toggleRow}
        accessibilityRole="button"
        accessibilityState={{ expanded: staffExpanded }}
        testID="event-participants-toggle"
      >
        <Heading style={styles.flex}>{"Anmeldungen & Einlass"}</Heading>
        <Ionicons name={staffExpanded ? "chevron-up" : "chevron-down"} color={colors.muted} size={18} />
      </Pressable>
      {staffExpanded ? participants.map((entry) => (
        <View key={entry.id} style={styles.participantRow} testID={`event-staff-row-${entry.id}`}>
          <View style={styles.participantHead}>
            <Body style={[styles.strong, styles.flex]}>{entry.display_name || "Teilnehmer"}</Body>
            <StatusBadge label={formatStatus(entry.status)} status={entry.status} />
          </View>
          <Muted>
            {placesLabel(seatsOf(entry))}
            {entry.companion_count ? `, davon ${companionsLabel(entry.companion_count)}` : ""}
            {entry.email ? ` · ${entry.email}` : ""}
          </Muted>
          {/* Nur in der Liste der Verwaltung (#2615): die öffentliche Liste bekommt die Namen nie vom Server. */}
          {entry.companions?.length ? <Muted testID={`event-staff-row-${entry.id}-companions`}>mit {companionNamesText(entry.companions)}</Muted> : null}
          {entry.note ? <Muted>Hinweis: {entry.note}</Muted> : null}
          {/* Interne Notiz (EV15): die Verwaltung schreibt sie hier - leer gespeichert löscht sie. Nur, wenn der Server sie mitschickt
              (Schlüssel da, auch leer): Der Vereinsverwaltung ohne Turnierleitung nimmt er sie weg - dann gibt es kein Feld, sonst
              überschriebe Speichern eine Notiz, die man nicht sieht. */}
          {entry.id && Object.prototype.hasOwnProperty.call(entry, "internal_note") ? (
            <>
              <FormInput
                label="Interne Notiz"
                value={noteDrafts[entry.id] ?? entry.internal_note ?? ""}
                multiline
                maxLength={500}
                autoCapitalize="sentences"
                onChangeText={(text) => setNoteDrafts((current) => ({ ...current, [entry.id as string]: text }))}
                testID={`event-internal-note-${entry.id}`}
              />
              {entry.id in noteDrafts && noteDrafts[entry.id].trim() !== String(entry.internal_note || "").trim() ? (
                <Button compact variant="secondary" arrow={false} label={checkingIn === entry.id ? "Speichert ..." : "Notiz speichern"} disabled={Boolean(checkingIn)}
                  onPress={() => { void saveNote(entry); }} testID={`event-internal-note-save-${entry.id}`} />
              ) : null}
            </>
          ) : entry.internal_note ? <Muted>Intern: {entry.internal_note}</Muted> : null}
          {event.can_check_in && entry.status === "registered" && entry.id && undo?.id !== entry.id ? (
            <Button
              label={checkingIn === entry.id ? "Wird eingecheckt ..." : "Einchecken"}
              variant="secondary"
              onPress={() => checkIn(entry)}
              disabled={Boolean(checkingIn)}
              testID={`event-checkin-${entry.id}`}
            />
          ) : null}
          {undoAtRow && undo?.id === entry.id ? undoBar(true) : null}
        </View>
      )) : null}
    </View>
  ) : null;

  return (
    <Screen padded={false}>
      <ScrollView
        ref={scrollRef}
        {...seasonScrollProps("EventDetail")}
        contentContainerStyle={styles.content}
        refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => { void refresh(); }} tintColor={colors.cyan} />}
      >
        {/* Nachladen gescheitert (#1000): das Event ist ausdrücklich der letzte Stand. */}
        {stale && problem ? <PartialLoadNotice problem={problem} onRetry={() => { void load(); }} testID="event-stale" /> : null}
        <NoticeBanner items={notices} />
        {/* Kopfbild (#1273): ein Foto füllt das Banner, ein Logo steht klein auf einer Fläche in Event-Violett. */}
        {banner?.kind === "logo" ? (
          <View style={styles.logoStage} testID="event-banner-logo">
            <MediaImage uri={banner.url} resizeMode="contain" style={styles.logoStageImage} fallback={<Ionicons name="calendar-outline" color={colors.white} size={42} />} />
          </View>
        ) : (
          <MediaImage
            uri={banner?.url || event.banner_url}
            style={styles.heroImage}
            fallback={<Ionicons name="calendar-outline" color={colors.cyan} size={42} />}
          />
        )}

        <View style={styles.header}>
          <View style={styles.headerMeta}>
            <StatusBadge phase={event.public_phase} status={event.status} />
            <Muted testID="event-when">{scheduleLine(event.schedule) || formatDateTime(event.start_date || event.date)}</Muted>
          </View>
          <Title>{event.title || event.name || "Event"}</Title>
          {/* Teil von … (#2663): am Unter-Event der Sprung zum Haupt-Event. Kam man gerade von dort (über „Dazu gehört“),
              geht es zurück statt ein zweites Mal obendrauf. */}
          <EventPartOf parent={event.parent_event} onOpen={openParent} />
          <View style={styles.metaRow}>
            <Pill label={formatEventType(event.event_type || event.type) || "Event"} />
            {event.visibility && event.visibility !== "public" && !internalLabel(event) ? <Pill label={visibilityChip(event.visibility)} tone="gold" /> : null}
            {internalLabel(event) ? <Pill label={internalLabel(event) === "Vorstand" ? "Vorstand" : "Vereinsintern"} tone="gold" /> : null}
            {placeParts(event.location, event.city).length ? <Pill label={placeParts(event.location, event.city).join(", ")} tone="gold" /> : null}
            {event.has_registration ? <Pill label={registered ? "Angemeldet" : "Anmeldung"} /> : null}
          </View>
        </View>

        {error ? <Muted style={styles.error}>{error}</Muted> : null}
        {message ? <Muted style={styles.success} accessibilityLiveRegion="polite" testID="event-register-message">{message}</Muted> : null}

        {cancelled ? (
          <View style={styles.cancelled} accessibilityRole="alert" testID="event-cancelled">
            <View style={styles.cancelledHead}>
              <Ionicons name="close-circle-outline" size={16} color={roles.quiet} />
              <Muted style={styles.cancelledLabel}>Event abgesagt</Muted>
            </View>
            <Body style={styles.cancelledText}>{cancelled}</Body>
          </View>
        ) : null}

        {/* Fakten-Kasten (#1346): Wann, Wo, Eintritt, Mitbringen - direkt unter dem Titel, wie im Web; darunter „Anmelden“
            bzw. der eigene Stand und „In den Kalender“ (nach dem Ende kein Kalender-Knopf mehr, #1221). */}
        <Card style={styles.card} testID="event-facts">
          {facts.map((row) => (
            <View key={row.key} style={styles.factRow} testID={`event-facts-${row.key}`}>
              <Ionicons name={FACT_ICONS[row.key]} size={18} color={EVENT_VIOLET} />
              <View style={styles.flex}>
                <Muted style={styles.factLabel}>{row.label}</Muted>
                <Body style={[styles.strong, row.free && styles.free]}>{row.title}</Body>
                {row.lines.map((line) => <Muted key={line}>{line}</Muted>)}
                {row.route ? (
                  <Pressable onPress={() => openLink(row.route as string)} accessibilityRole="link" testID="event-facts-route">
                    <Body style={styles.placeLink}>Route planen</Body>
                  </Pressable>
                ) : null}
              </View>
            </View>
          ))}
          {cancelled ? null : registered && !(recap && event.own_registration?.status === "waitlist") ? (
            <Muted style={styles.success} testID="event-facts-own">{event.own_registration?.status === "waitlist" ? "Warteliste" : recap ? "Du warst dabei" : "Du bist dabei"}</Muted>
          ) : event.has_registration && !event.registration_url && registration.canRegister && !over && !event.companion_access ? (
            <Button label={guest ? "Anmelden oder registrieren" : "Anmelden"} onPress={() => (guest ? openSignIn() : scrollRef.current?.scrollTo({ y: Math.max(0, yoursY - 12), animated: true }))} testID="event-facts-register" />
          ) : null}
        {/* Nach dem Ende (#1221) kein Kalender-Knopf mehr. */}
          {(event.start_date || event.date) && !eventIsOver(event) ? (
            <AddToCalendarButton items={eventDayItems(event)} item={{
            id: event.id, kind: "event", title: event.title || event.name || "Event", start: (event.start_date || event.date) as string, end: event.end_date,
            location: placeParts(event.location, event.city).join(", ") || null, detail: event.event_type || event.type || null,
            url: event.slug ? `https://lionsquad.at/events/${event.slug}` : null,
          }} />
          ) : null}
          {/* Aufrufe abgelehnt (#1208): eine leise Zeile statt eines Dialogs bei jedem Öffnen. */}
          <PushOffHint show={!over} testID="event-push-off" />
        </Card>

        {recap ? (
          <EventRecapCard
            eventKey={String(event.slug || event.id)}
            access={access}
            onOpen={(kind, key) => {
              if (kind === "news") navigation.navigate("NewsDetail", { id: key });
              else navigation.navigate(kind === "fastlap" ? "FastLapDetail" : "TournamentDetail", { id: key });
            }}
          />
        ) : null}

        {/* 1. Dein Event: der eigene Stand - oder die Anmeldung, solange sie offen ist. */}
        <View onLayout={(layout) => setYoursY(layout.nativeEvent.layout.y)} testID="event-yours">
        {hasRegistration && !recap && !cancelled ? (
          <Card style={styles.card}>
            <Heading>{event.registration_url ? "Registrierung" : "Anmeldung"}</Heading>
            {/* Anmeldungen, Plätze und Warteliste stehen an einer Stelle (#2676): in der Kopfzeile über „Angemeldet“ unten. */}
            <Muted>{registration.label}</Muted>
            {event.registration_opens_at || event.registration_closes_at ? (
              <Muted>
                {event.registration_opens_at ? `Öffnet: ${formatDateTime(event.registration_opens_at)}` : ""}
                {event.registration_opens_at && event.registration_closes_at ? " · " : ""}
                {event.registration_closes_at ? `Schließt: ${formatDateTime(event.registration_closes_at)}` : ""}
              </Muted>
            ) : null}
            {offer && !event.registration_url ? (
              <View style={styles.feeBox} testID="event-offer">
                <Muted style={styles.feeLabel}>Kosten</Muted>
                <Body style={styles.strong}>{eventOfferSummary(offer, registered ? Number(event.own_registration?.seat_count || 1) : seats)}</Body>
                {offer.positions.filter((position) => !position.optional).map((position) => (
                  <Muted key={position.key}>
                    {position.label}: {formatCents(position.amount_cents, currency)} {eventBasisLabel(position.basis)}{position.description ? ` – ${position.description}` : ""}
                  </Muted>
                ))}
              </View>
            ) : null}
            {event.registration_url ? (
              <Button label="Extern anmelden" onPress={openExternalRegistration} />
            ) : registered ? (
              <>
                <Muted style={styles.success} testID="event-own-seats">
                  {formatStatus(event.own_registration?.status)}
                  {event.own_registration?.seat_count ? ` · ${placesLabel(event.own_registration.seat_count)}` : ""}
                  {event.own_registration?.companion_count ? `, davon ${companionsLabel(event.own_registration.companion_count)}` : ""}
                </Muted>
                {attendingText(event.locations, event.own_registration?.skipped_locations) ? (
                  <Muted testID="event-own-sites">{attendingText(event.locations, event.own_registration?.skipped_locations)}</Muted>
                ) : null}
                {event.own_registration?.price ? (
                  <View style={styles.feeBox} testID="event-own-price">
                    <Body>{ownEventPriceLine(event.own_registration.price)}</Body>
                    {event.own_registration.status === "waitlist" ? <Muted>Bezahlt wird erst, wenn du nachrückst.</Muted> : null}
                    {/* Mit „Anmeldung ändern“ (#2113) braucht es den Umweg über Abmelden nicht mehr - außer der Beleg besteht
                        schon: dann ändert die Zahl nur die Verwaltung (der Server lehnt sonst mit 409 ab). */}
                    {event.allow_companions && (!event.own_registration.can_edit || ["invoiced", "paid"].includes(String(event.own_registration.price.billing_status || "")))
                      && companionChangeHint(event.own_registration.price) ? <Muted testID="event-companion-change-hint">{companionChangeHint(event.own_registration.price)}</Muted> : null}
                  </View>
                ) : event.own_registration?.status === "waitlist" && offer ? (
                  <Muted>Bezahlt wird erst, wenn du nachrückst – dann gilt der Preis von diesem Tag.</Muted>
                ) : null}
                {event.own_registration?.note ? <Muted testID="event-own-note">Dein Hinweis: {event.own_registration.note}</Muted> : null}
                {/* Deine Begleitung (#2615): Namen, Stand und persönlicher Link - nur hier, nie in der öffentlichen Liste. */}
                {event.own_registration ? <EventCompanionList eventId={event.id} own={event.own_registration} onChanged={load} /> : null}
                {/* Selbst ändern (#2113): Begleitpersonen und Hinweis, solange der Server es erlaubt. */}
                {event.own_registration ? <EventRegistrationEdit event={event} own={event.own_registration} onSaved={load} /> : null}
                {/* Abmelden nur, solange der Server es erlaubt (#1223) - bis zum Beginn, nicht nach dem Check-in. Ein älterer
                    Server ohne das Feld verhält sich wie bisher. */}
                {event.own_registration?.can_cancel !== false ? (
                  <Button label={busy ? "Wird abgemeldet ..." : "Vom Event abmelden"} variant="secondary" onPress={unregister} disabled={busy} testID="event-unregister" />
                ) : null}
              </>
            ) : event.companion_access ? (
              // Als Begleitung da (#2615): über den persönlichen Link oder das verknüpfte Konto - keine eigene Anmeldung.
              <EventCompanionAccess access={event.companion_access} eventId={event.id} accessToken={access} signedIn={Boolean(user) && !guest}
                onSignIn={() => openSignIn()} onChanged={load} />
            ) : guest ? (
              // Gast zuerst (#918): der Weg zum Konto gleich hier - nach der Anmeldung geht es zurück zu diesem Event.
              <>
                <Muted>Teilnehmen kannst du mit einem Konto.</Muted>
                <Button label="Anmelden oder registrieren" variant="secondary" onPress={() => openSignIn()} testID="event-sign-in" />
              </>
            ) : registration.canRegister && event.has_registration ? (
              <>
                <EventSiteChoice sites={event.locations} skipped={skipped} disabled={busy} testID="event-register-sites" onChange={(next) => { setSkipped(next); setFormError(""); }} />
                {event.allow_companions ? (
                  <EventCompanionsField rows={companions} max={maxCompanions} disabled={busy} testID="event-register-companions"
                    onChange={(next) => { setCompanions(next); setFormError(""); }} />
                ) : null}
                {offer?.positions.some((position) => position.optional) ? (
                  <View style={styles.optionGroup}>
                    <Muted style={styles.feeLabel}>Zusätzlich wählbar</Muted>
                    {offer.positions.filter((position) => position.optional).map((position) => {
                      const chosen = selectedPositions.includes(position.key);
                      return (
                        <Pressable
                          key={position.key}
                          onPress={() => setSelectedPositions((current) => (chosen ? current.filter((key) => key !== position.key) : [...current, position.key]))}
                          style={styles.checkRow}
                          accessibilityRole="checkbox"
                          accessibilityState={{ checked: chosen }}
                          testID={`event-offer-option-${position.key}`}
                        >
                          <View style={[styles.checkbox, chosen && styles.checkboxActive]} />
                          <Body style={styles.flex}>{position.label} <Muted>{formatCents(position.amount_cents, currency)} {eventBasisLabel(position.basis)}</Muted></Body>
                        </Pressable>
                      );
                    })}
                  </View>
                ) : null}
                <FormInput
                  label="Hinweis optional"
                  value={note}
                  multiline
                  numberOfLines={3}
                  maxLength={500}
                  style={styles.noteInput}
                  onChangeText={setNote}
                  placeholder="z.B. komme etwas später"
                />
                {/* Voll, auch nur wegen der Begleitpersonen (EV7): vor dem Absenden sagen, dass es die Warteliste wird - ohne Preis. */}
                {waitlisted ? <Muted style={styles.success} testID="event-waitlist-notice">{waitlisted}{offer && total > 0 ? " Bezahlt wird erst, wenn du nachrückst." : ""}</Muted> : null}
                {offer && !waitlisted ? (
                  <View style={styles.feeBox}>
                    <View style={styles.feeTotalRow}>
                      <Muted>Summe für {seats} Person{seats === 1 ? "" : "en"}</Muted>
                      <Body style={styles.strong} testID="event-quote">{formatCents(total, currency)}</Body>
                    </View>
                    <Pressable
                      onPress={() => setAcceptCosts((current) => !current)}
                      style={styles.checkRow}
                      accessibilityRole="checkbox"
                      accessibilityState={{ checked: acceptCosts }}
                      testID="event-accept-costs"
                    >
                      <View style={[styles.checkbox, acceptCosts && styles.checkboxActive]} />
                      <View style={styles.flex}>
                        <Body>Ich übernehme die Kosten (Rechnung an mich).</Body>
                        <Muted>Die Rechnung kommt in dein Konto unter „Meine Rechnungen“. Auf der Warteliste wird noch nichts berechnet.</Muted>
                      </View>
                    </Pressable>
                  </View>
                ) : null}
                {formError ? <Muted style={styles.warn} accessibilityLiveRegion="polite" testID="event-register-error">{formError}</Muted> : null}
                <Button
                  label={busy ? "Wird angemeldet ..." : waitlisted ? "Auf die Warteliste" : offer && total > 0 ? `Verbindlich anmelden · ${formatCents(total, currency)}` : "Zum Event anmelden"}
                  onPress={register}
                  disabled={busy || Boolean(!waitlisted && offer && total > 0 && !acceptCosts)}
                  testID="event-register-submit"
                />
              </>
            ) : (
              <Muted>Anmeldung ist aktuell nicht offen.</Muted>
            )}
          </Card>
        ) : null}

        {faces || (staffView && participants.length) ? (
          <Card style={styles.card} testID="event-participants">
            {/* Beim Einlass oben die Liste, an der gerade gearbeitet wird (Review #2676), sonst unter den Gesichtern (Kopfzeile mit den
                Zahlen, „Angemeldet“ und die Warteliste für sich). Beide mit fester Kennung in derselben Liste: Wechselt die Reihenfolge,
                verschiebt React sie nur - nichts wird neu gebaut, Eingaben und „Rückgängig“ bleiben. */}
            {(atDesk ? ["staff", "faces"] : ["faces", "staff"]).map((part) => (part === "staff"
              ? (staffList ? <React.Fragment key="staff">{staffList}</React.Fragment> : null)
              : (faces ? <EventParticipants key="faces" summary={faceSummary} active={faceLists.active} waitlist={faceLists.waitlist} phase={facePhase} userId={user?.id} /> : null)))}
          </Card>
        ) : null}

        </View>

        {/* Ablauf (#2636): Standorte mit Zeit, Ort und Plan - abgesagte durchgestrichen mit Grund, die Abstimmung beim Standort. */}
        {!cancelled && schedule ? (
          <EventSitesCard eventId={event.id} sites={event.locations} polls={event.polls} skipped={registered ? event.own_registration?.skipped_locations : null}
            signedIn={Boolean(user) && !guest} onSignIn={() => openSignIn()} access={access} />
        ) : null}

        {/* Dazu gehört (#2663): Unter-Events, etwa die interne LAN nach der Messe - nur, was der Server dieser Person zeigt.
            Antippen öffnet das Unter-Event obendrauf (zurück geht's zum Haupt-Event), mit dem Zugang aus dem Speziallink,
            wenn die Person nur über ihn hineinkommt - wie im Web. */}
        <EventSubEvents items={event.sub_events} onOpen={(item) => navigation.push("EventDetail", subEventParams(item, access))} />

        {/* Abstimmungen (#2612): wer darf, stimmt ab; alle sehen Frage, Frist und - wie eingestellt - den Stand. Die über die
            Pläne eines Standorts stehen beim Standort im Ablauf (#2636). */}
        {!cancelled ? (
          <EventPollsCard eventId={event.id} polls={event.polls} signedIn={Boolean(user) && !guest} onSignIn={() => openSignIn()} access={access}
            exclude={schedule ? (poll) => Boolean(poll.location_key) : undefined} />
        ) : null}

        {/* Getränke-Strichliste (#2616): Getränke für alle; Angemeldete setzen ihre Striche selbst und sehen ihre Summe.
            Abgesagt: keine Karte, wie im Web (EventDetailPage). */}
        {!cancelled ? <EventTallyCard eventId={event.id} tally={event.tally} signedIn={Boolean(user) && !guest} onSignIn={() => openSignIn()} access={access} /> : null}

        {/* Freunde beim Event (#1188): nur mit Konto, nur bestätigte Freunde, die es erlauben. */}
        <FriendsAtEventCard
          eventKey={String(event.slug || event.id)}
          access={access}
          signedIn={Boolean(user) && !guest}
          over={over}
          onOpenProfile={(username) => navigation.navigate("PublicProfile", { username })}
        />

        {/* 2. Was läuft beim Event (#1183): jedes Turnier und jede Fast Lap mit Tag, Uhrzeit, Spielart und eigenem Stand. */}
        {rows.length && !recap ? (
          <Card style={styles.card} testID="event-whatson">
            <Heading>Was läuft beim Event</Heading>
            {rows.map((row) => (
              <Pressable
                key={`${row.kind}-${row.id}`}
                onPress={() => navigation.navigate(row.kind === "fastlap" ? "FastLapDetail" : "TournamentDetail", { id: row.key })}
                accessibilityRole="button"
                style={({ pressed }) => [styles.row, pressed && styles.pressed]}
                testID={`event-row-${row.kind}-${row.id}`}
              >
                {/* Ecken-Klammern (#1316): dein Turnier bzw. deine Fast Lap - „Du“ nur, wenn der Stand es nicht schon sagt. */}
                {row.mine ? <YouFill radius={8} /> : null}
                <View style={styles.rowWhen}>
                  {row.dayLabel ? <Muted style={styles.rowDay}>{row.dayLabel}</Muted> : null}
                  <Body style={styles.strong}>{row.timeLabel || "–"}</Body>
                </View>
                <View style={styles.flex}>
                  <Body style={styles.strong} numberOfLines={2}>{row.title}</Body>
                  {row.mine && !saysYou(row.mine.label) ? <YouTag testID="event-row-you" style={styles.youTag} /> : null}
                  <Muted numberOfLines={1}>{[row.mode, row.detail].filter(Boolean).join(" · ")}</Muted>
                </View>
                {row.mine ? (
                  <Muted style={styles.rowMine} testID="event-row-mine">{row.mine.label}{row.mine.team ? ` · ${row.mine.team}` : ""}</Muted>
                ) : row.action === "register" ? (
                  <Muted style={styles.rowRegister} testID="event-row-register">Anmelden</Muted>
                ) : (
                  <StatusBadge phase={row.phase} status={row.status} />
                )}
                {row.mine ? <YouCorners /> : null}
              </Pressable>
            ))}
          </Card>
        ) : null}

        {/* 3. Live verfolgen: der Reiter „Live“ der Website, bis die App eigene Live-Ansichten bekommt (Events II). */}
        {rows.length && !over ? (
          <Button label="Live verfolgen" variant="secondary" onPress={() => openLink(`${WEB_BASE_URL}/events/${event.slug || event.id}?tab=live`)} testID="event-live" />
        ) : null}

        {event.albums?.length ? (
          <Card style={styles.card}>
            <Heading>Fotos</Heading>
            <View style={styles.albumGrid}>
              {/* Fotos gehören zum Event (#1185): eine Kachel öffnet das Album. */}
              {event.albums.map((album) => (
                <Pressable
                  key={album.id}
                  style={({ pressed }) => [styles.albumItem, pressed && styles.albumPressed]}
                  onPress={() => navigation.navigate("GalleryAlbum", { id: album.slug || album.id })}
                  accessibilityRole="button"
                  accessibilityLabel={album.title ? `Album ${album.title} öffnen` : "Album öffnen"}
                  testID={`event-album-${album.id}`}
                >
                  <MediaImage uri={album.cover_url || album.image_url} style={styles.albumImage} fallback={<Ionicons name="images-outline" color={colors.cyan} size={24} />} />
                  <Muted numberOfLines={2}>{album.title || "Album"}</Muted>
                </Pressable>
              ))}
            </View>
          </Card>
        ) : null}

        {event.news?.length ? (
          <Card style={styles.card}>
            <Heading>News zum Event</Heading>
            {event.news.map((post) => (
              <ContentCard
                key={post.id}
                kind="news"
                title={post.title}
                image={post.banner_url}
                date={post.published_at || post.created_at}
                description={post.excerpt || post.summary}
                onPress={() => navigation.navigate("NewsDetail", { id: post.slug || post.id })}
              />
            ))}
          </Card>
        ) : null}

        {/* 6. Infos: Highlights als Kacheln, Beschreibung (ohne Emoji-Zwischentitel), die Tage, Standorte, Programm. */}
        <Card style={styles.card} testID="event-infos">
          <Heading>Infos</Heading>
          {event.highlights?.length ? (
            <View style={styles.highlights} testID="event-highlights">
              {event.highlights.map((highlight) => (
                <View key={`${highlight.icon}-${highlight.text}`} style={styles.highlight} accessibilityLabel={`${HIGHLIGHT_ICONS[highlight.icon] || "Highlight"}: ${highlight.text}`}>
                  <Ionicons name={HIGHLIGHT_IONICONS[highlight.icon] || "star-outline"} size={16} color={EVENT_VIOLET} />
                  <Body style={styles.highlightText}>{highlight.text}</Body>
                </View>
              ))}
            </View>
          ) : null}
          {event.description ? <RichText text={stripHeadingEmoji(event.description)} embeds={event.content_embeds} onOpenContent={openContentTarget} /> : null}
          {!event.description && !event.program && !event.highlights?.length ? <Muted>Keine weiteren Event-Infos hinterlegt.</Muted> : null}
        </Card>
        {event.schedule?.multi_day ? (
          <Card style={styles.card} testID="event-days" perch="event-days">
            <Heading>Die Tage</Heading>
            {event.schedule.now?.text ? <Muted testID="event-days-now">{event.schedule.now.text}</Muted> : null}
            {event.schedule.days.map((day) => (
              <View key={day.index} style={[styles.place, day.state === "running" ? styles.dayRunning : null, day.state === "next" ? styles.dayNext : null, day.state === "past" ? styles.dayPast : null]} testID={`event-day-${day.index}`}>
                <View style={styles.dayHead}>
                  <Muted style={styles.placeIndex}>Tag {day.index}/{event.schedule!.count}</Muted>
                  {day.state === "running" ? <Muted style={[styles.placeIndex, styles.dayTag, styles.dayTagLive]}>Läuft</Muted> : null}
                  {day.state === "next" ? <Muted style={[styles.placeIndex, styles.dayTag]}>Als Nächstes</Muted> : null}
                  {day.state === "past" ? <Muted style={styles.placeIndex}>Vorbei</Muted> : null}
                </View>
                <Body style={styles.placeName}>{day.label} · {day.time_label}{day.ends_next_day ? " (bis in den nächsten Morgen)" : ""}</Body>
                {day.door ? <Muted>Einlass {day.door}</Muted> : null}
                {day.title ? <Body>{day.title}</Body> : null}
                {day.location_name ? <Muted>{day.location_name}</Muted> : null}
              </View>
            ))}
          </Card>
        ) : null}

        {/* Abgesagte Standorte (#2636) stehen nur im Ablauf - hier die, die stattfinden. */}
        {places.length > 1 ? (
          <Card style={styles.card} testID="event-locations" perch="event-locations">
            <Heading>Standorte</Heading>
            {places.map((place, index) => (
              <Pressable key={place.key || index} onPress={() => openMap(place.map_query)} disabled={!place.map_query} accessibilityRole="button" style={styles.place}>
                <Muted style={styles.placeIndex}>Standort {index + 1}</Muted>
                {place.name ? <Body style={styles.placeName}>{place.name}</Body> : null}
                {place.start_date ? <Muted>{formatDateTime(place.start_date)}{place.end_date ? ` – ${formatDateTime(place.end_date)}` : ""}</Muted> : null}
                {place.address_line ? <Muted>{place.address_line}</Muted> : null}
                {place.max_participants != null ? <Muted>{place.max_participants} Plätze</Muted> : null}
                {place.note ? <Muted>{place.note}</Muted> : null}
                {place.map_query ? <Muted style={styles.placeLink}>Karte öffnen</Muted> : null}
              </Pressable>
            ))}
          </Card>
        ) : null}

        {event.program ? (
          <Card style={styles.card} testID="event-program">
            <Heading>Programm</Heading>
            <RichText text={event.program} embeds={event.content_embeds} onOpenContent={openContentTarget} />
          </Card>
        ) : null}

        {event.sponsors?.length ? (
          <Card style={styles.card}>
            <Heading>Sponsoren</Heading>
            <View style={styles.logoGrid}>
              {event.sponsors.map((sponsor) => (
                <Pressable key={sponsor.id} onPress={() => openSponsor(sponsor)} style={({ pressed }) => [styles.logoItem, pressed && styles.pressed]}>
                  <MediaImage uri={sponsor.logo_url} resizeMode="contain" style={styles.logo} fallback={<Body style={styles.logoText}>{sponsor.name.slice(0, 2).toUpperCase()}</Body>} />
                  <Muted numberOfLines={2}>{sponsor.name}</Muted>
                </Pressable>
              ))}
            </View>
          </Card>
        ) : null}
      </ScrollView>
      <PlayAlongSheet
        eventId={playAlongFor}
        multiDay={Boolean(event.schedule?.multi_day)}
        from={returnTournament}
        onClose={finishPlayAlong}
        onRegistered={(ids) => {
          if (user?.id) for (const id of ids) void rememberOwnRegistration(user.id, registrationKey("tournament", id) as string);
        }}
        onOpenTournament={(key) => {
          setPlayAlongFor(null);
          navigation.navigate("TournamentDetail", { id: key });
        }}
      />
    </Screen>
  );
}

// Event-Violett (#1305): die Farbe der Art „Event“ - wie im Web (#9F7AEA).
const EVENT_VIOLET = "#9F7AEA";

const FACT_ICONS: Record<string, React.ComponentProps<typeof Ionicons>["name"]> = {
  when: "calendar-outline", where: "location-outline", entry: "ticket-outline", bring: "bag-handle-outline",
  // „Mindestzahl“ (#2614): findet ab X statt.
  minimum: "people-outline",
};

// Highlights (#1346): dieselbe feste Liste wie im Web, je ein Symbol.
const HIGHLIGHT_IONICONS: Record<string, React.ComponentProps<typeof Ionicons>["name"]> = {
  gamepad: "game-controller-outline", trophy: "trophy-outline", flag: "flag-outline", monitor: "desktop-outline", vr: "glasses-outline",
  retro: "joystick-outline" as React.ComponentProps<typeof Ionicons>["name"], music: "musical-notes-outline", food: "pizza-outline", drink: "beer-outline",
  wifi: "wifi-outline", gift: "gift-outline", users: "people-outline", camera: "camera-outline", star: "star-outline",
};

function Pill({ label, tone = "cyan" }: { label: string; tone?: "cyan" | "gold" }) {
  return (
    <View style={[styles.pill, tone === "gold" && styles.pillGold]}>
      <Muted style={[styles.pillText, tone === "gold" && styles.pillGoldText]}>{label}</Muted>
    </View>
  );
}

/** Karte im System öffnen - mit der Adresse, nicht mit dem Namen des Orts (#204). */
function openMap(query?: string | null) {
  if (!query) return;
  Linking.openURL(`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(query)}`).catch(() => {});
}

function openSponsor(sponsor: { url?: string | null; link?: string | null }) {
  const raw = String(sponsor.url || sponsor.link || "").trim();
  if (!raw) return;
  const url = /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
  openLink(url);
}

const styles = StyleSheet.create({
  staffList: { gap: 10 },
  undoInline: { marginTop: 4 },
  undoBar: { alignItems: "center", backgroundColor: "rgba(41,182,232,0.1)", borderColor: "rgba(41,182,232,0.35)", borderRadius: 2, borderWidth: 1, flexDirection: "row", flexWrap: "wrap", gap: 10, padding: 10 },
  content: {
    gap: 16,
    paddingBottom: 30,
  },
  logoStage: {
    alignItems: "center",
    backgroundColor: "#4b3592",
    height: 200,
    justifyContent: "center",
    width: "100%",
  },
  logoStageImage: {
    backgroundColor: "transparent",
    borderWidth: 0,
    height: 90,
    width: "55%",
  },
  factRow: {
    alignItems: "flex-start",
    flexDirection: "row",
    gap: 10,
  },
  factLabel: {
    fontSize: 11,
    fontWeight: "800",
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  free: {
    color: colors.success,
  },
  row: {
    alignItems: "center",
    borderColor: colors.border,
    borderRadius: 8,
    borderWidth: 1,
    flexDirection: "row",
    gap: 10,
    padding: 10,
  },
  rowWhen: {
    alignItems: "center",
    width: 58,
  },
  rowDay: {
    color: EVENT_VIOLET,
    fontSize: 10,
    fontWeight: "800",
    textTransform: "uppercase",
  },
  youTag: {
    alignSelf: "flex-start",
  },
  rowMine: {
    color: colors.cyan,
    fontWeight: "800",
    maxWidth: 120,
  },
  rowRegister: {
    color: colors.cyan,
    fontWeight: "900",
  },
  highlights: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  highlight: {
    alignItems: "center",
    backgroundColor: "rgba(255,255,255,0.05)",
    borderRadius: 8,
    flexDirection: "row",
    gap: 6,
    paddingHorizontal: 10,
    paddingVertical: 8,
  },
  highlightText: {
    fontWeight: "700",
  },
  heroImage: {
    borderWidth: 0,
    height: 220,
    width: "100%",
  },
  header: {
    gap: 10,
    paddingHorizontal: 18,
  },
  headerMeta: {
    alignItems: "center",
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  metaRow: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 8,
  },
  card: {
    gap: 12,
    marginHorizontal: 18,
  },
  place: {
    borderLeftColor: "rgba(159, 122, 234, 0.6)",
    borderLeftWidth: 2,
    gap: 2,
    paddingLeft: 10,
  },
  placeIndex: {
    fontSize: 11,
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  dayHead: {
    alignItems: "center",
    flexDirection: "row",
    justifyContent: "space-between",
  },
  dayTag: {
    color: kindColors.event,
    fontWeight: "800",
  },
  dayTagLive: {
    color: colors.live,
  },
  dayRunning: {
    borderLeftColor: colors.live,
  },
  dayNext: {
    borderLeftColor: kindColors.event,
  },
  dayPast: {
    opacity: 0.6,
  },
  placeName: {
    fontWeight: "900",
  },
  placeLink: {
    color: colors.cyan,
    fontWeight: "800",
  },
  pill: {
    backgroundColor: "rgba(41, 182, 232, 0.12)",
    borderColor: "rgba(41, 182, 232, 0.3)",
    borderRadius: radius.lg,
    borderWidth: 1,
    paddingHorizontal: 8,
    paddingVertical: 4,
  },
  pillGold: {
    backgroundColor: "rgba(240, 180, 41, 0.12)",
    borderColor: "rgba(240, 180, 41, 0.34)",
  },
  pillText: {
    color: colors.cyan,
    fontSize: 12,
    fontWeight: "900",
  },
  pillGoldText: {
    color: colors.gold,
  },
  linkRow: {
    alignItems: "center",
    borderTopColor: colors.border,
    borderTopWidth: 1,
    flexDirection: "row",
    gap: 10,
    paddingTop: 10,
  },
  flex: {
    flex: 1,
    gap: 2,
    minWidth: 0,
  },
  strong: {
    fontWeight: "900",
  },
  success: {
    color: colors.success,
    fontWeight: "900",
  },
  error: {
    color: colors.live,
    marginHorizontal: 18,
  },
  warn: {
    color: roles.warn,
    fontWeight: "800",
  },
  cancelled: {
    backgroundColor: "rgba(142,142,153,0.1)",
    borderColor: "rgba(142,142,153,0.35)",
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 4,
    marginHorizontal: 18,
    paddingHorizontal: 14,
    paddingVertical: 12,
  },
  cancelledHead: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8,
  },
  cancelledLabel: {
    color: roles.quiet,
    fontSize: 11,
    fontWeight: "900",
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  cancelledText: {
    color: "rgba(255,255,255,0.8)",
  },
  pressed: {
    opacity: 0.72,
  },
  logoGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  logoItem: {
    alignItems: "center",
    gap: 6,
    width: 96,
  },
  logo: {
    borderRadius: radius.lg,
    height: 58,
    width: 90,
  },
  logoText: {
    color: colors.cyan,
    fontWeight: "900",
  },
  albumGrid: {
    flexDirection: "row",
    flexWrap: "wrap",
    gap: 10,
  },
  albumItem: {
    gap: 6,
    width: 132,
  },
  albumPressed: {
    opacity: 0.8,
  },
  albumImage: {
    borderRadius: radius.lg,
    height: 84,
    width: 132,
  },
  noteInput: {
    minHeight: 92,
    textAlignVertical: "top",
  },
  feeBox: {
    backgroundColor: "rgba(255, 215, 0, 0.06)",
    borderColor: "rgba(255, 215, 0, 0.35)",
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 8,
    padding: 12,
  },
  feeLabel: {
    color: colors.gold,
    fontSize: 11,
    fontWeight: "900",
    letterSpacing: 1,
    textTransform: "uppercase",
  },
  feeTotalRow: {
    alignItems: "baseline",
    flexDirection: "row",
    gap: 10,
    justifyContent: "space-between",
  },
  optionGroup: {
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    gap: 8,
    padding: 12,
  },
  checkRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10,
  },
  checkbox: {
    backgroundColor: colors.black,
    borderColor: colors.border,
    borderRadius: radius.lg,
    borderWidth: 1,
    height: 20,
    width: 20,
  },
  checkboxActive: {
    backgroundColor: colors.cyan,
    borderColor: colors.cyan,
  },
  toggleRow: {
    alignItems: "center",
    flexDirection: "row",
    gap: 10,
  },
  participantRow: {
    borderTopColor: colors.border,
    borderTopWidth: 1,
    gap: 6,
    paddingTop: 10,
  },
  participantHead: {
    alignItems: "center",
    flexDirection: "row",
    gap: 8,
  },
});
