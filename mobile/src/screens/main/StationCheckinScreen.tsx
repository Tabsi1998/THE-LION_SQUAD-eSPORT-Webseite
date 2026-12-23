import { Ionicons } from "@expo/vector-icons";
import type { NativeStackScreenProps } from "@react-navigation/native-stack";
import * as Haptics from "expo-haptics";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { StyleSheet, View } from "react-native";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/Button";
import { Card } from "../../components/Card";
import { Glow, StaggerIn } from "../../components/motion";
import { Screen } from "../../components/Screen";
import { Body, Heading, Muted } from "../../components/Text";
import { api, errorMessage } from "../../lib/api";
import { idSegment } from "../../lib/apiIds";
import { STATION_CHECKIN_POLL_MS, checkinHeadline, keepPolling, type CheckinView } from "../../lib/stationCheckin";
import { vibrateImpact, vibrateNotify } from "../../lib/vibration";
import { openDetail, openSignIn } from "../../navigation/rootNavigation";
import type { AppStackParamList } from "../../navigation/types";
import { colors, roles } from "../../theme";

// Selbst-Check-in an der Station per QR (#1654, Web: StationCheckinPage): der QR-Code an der Station öffnet diesen Screen.
// Er meldet einmal „angetreten“ und fragt danach im Takt, bis alle da sind und das Spiel läuft. Ruhig: der Haken setzt sich
// sanft, wer da ist, rückt in der Aufstellung nach vorn, beim Start leuchtet der Rahmen einmal auf - dazu eine leichte
// Vibration (nur mit Schalter „an“). Mit „Bewegung reduzieren“ steht alles sofort.

type Props = NativeStackScreenProps<AppStackParamList, "StationCheckin">;

export function StationCheckinScreen({ route }: Props) {
  const { id, station, code } = route.params;
  const { user } = useAuth();
  const [view, setView] = useState<CheckinView | null>(null);
  const [error, setError] = useState("");
  const sent = useRef(false);
  const lastState = useRef("");
  // Ein kaputter Link (ungültige Kennung) zeigt einen Satz statt abzustürzen.
  const path = useMemo(() => {
    try {
      return `/tournaments/${idSegment(id)}/station-checkin/${idSegment(station)}`;
    } catch {
      return "";
    }
  }, [id, station]);
  const shownError = error || (path ? "" : "Dieser QR-Code passt nicht. Bitte den Code an der Station noch einmal scannen.");

  const apply = useCallback((data: CheckinView) => {
    if (data.state !== lastState.current) {
      if (data.state === "running") vibrateNotify(Haptics.NotificationFeedbackType.Success);
      else if (data.state === "called" && data.mine) vibrateImpact(Haptics.ImpactFeedbackStyle.Light);
    }
    lastState.current = data.state;
    setView(data);
  }, []);

  useEffect(() => {
    if (!user || !path || sent.current) return;
    sent.current = true;
    api.post<CheckinView>(path, { code })
      .then(({ data }) => apply(data))
      .catch((err) => setError(errorMessage(err, "Das Antreten hat nicht geklappt.")));
  }, [apply, code, path, user]);

  useEffect(() => {
    if (!keepPolling(view)) return undefined;
    const timer = setTimeout(() => {
      api.get<CheckinView>(path, { params: { code } })
        .then(({ data }) => apply(data))
        .catch(() => setView((current) => (current ? { ...current } : current)));
    }, STATION_CHECKIN_POLL_MS);
    return () => clearTimeout(timer);
  }, [apply, code, path, view]);

  if (!user) {
    return (
      <Screen>
        <Card testID="station-checkin-signin">
          <Heading>Antreten</Heading>
          <Body>Melde dich an, dann zählt dein Scan an der Station.</Body>
          <Button label="Anmelden" onPress={() => openSignIn()} testID="station-checkin-login" />
        </Card>
      </Screen>
    );
  }

  return (
    <Screen>
      <Card testID="station-checkin">
        <Glow trigger={view?.state === "running" ? "running" : null} radius={8} testID="station-checkin-glow" />
        <Muted>Antreten</Muted>
        <Heading testID="station-checkin-station">{view?.station_text || "Station"}</Heading>
        {view?.tournament?.title ? <Muted>{view.tournament.title}</Muted> : null}
        {shownError ? <Body style={styles.error} testID="station-checkin-error">{shownError}</Body> : null}
        {!view && !shownError ? <Muted>Einen Moment …</Muted> : null}
        {view ? (
          <>
            <Body style={styles.headline} accessibilityLiveRegion="polite" testID="station-checkin-headline">{checkinHeadline(view)}</Body>
            {(view.lineup || []).map((row) => (
              // Wer neu angetreten ist, kommt als neue Zeile vorn herein (StaggerIn beim ersten Zeichnen, nur mit Bewegung).
              <StaggerIn key={`${row.registration_id}-${row.appeared ? "da" : "fehlt"}`} play={row.appeared}>
                <View style={styles.row} testID={`station-checkin-row-${row.registration_id}`} accessibilityLabel={`${row.name}${row.appeared ? ", angetreten" : ", noch nicht da"}`}>
                  <Ionicons name={row.appeared ? "checkmark-circle" : "time-outline"} size={18} color={row.appeared ? roles.ok : colors.muted} />
                  <Body style={row.appeared ? undefined : styles.waiting}>{row.name}{row.own ? " (du)" : ""}</Body>
                </View>
              </StaggerIn>
            ))}
            {view.match_id ? (
              <Button label="Zum Spiel" variant="secondary" onPress={() => openDetail("MatchDetail", { id: String(view.match_id) })} testID="station-checkin-match" />
            ) : null}
          </>
        ) : null}
      </Card>
    </Screen>
  );
}

const styles = StyleSheet.create({
  headline: { fontWeight: "700", marginTop: 12 },
  error: { color: roles.warn, marginTop: 12 },
  row: { flexDirection: "row", alignItems: "center", gap: 8, paddingVertical: 8, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  waiting: { color: colors.muted },
});

