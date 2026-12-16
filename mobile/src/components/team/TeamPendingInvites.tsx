import React, { useCallback, useEffect, useRef, useState } from "react";
import { Alert, StyleSheet, View } from "react-native";
import { Button } from "../Button";
import { Body, Muted } from "../Text";
import { api, errorMessage } from "../../lib/api";
import { idSegment, isValidId } from "../../lib/apiIds";
import { formatWhen } from "../../lib/format";
import { colors } from "../../theme";

// Offene Einladungen (#2173 Teil 3, Web #2113 L-A1): wen das Team eingeladen hat und wer es war. „Zurückziehen“ nimmt die
// Einladung nach einer Rückfrage zurück, sie verschwindet bei der Person aus den Benachrichtigungen. Ohne offene
// Einladung kein Abschnitt. Nur für Teamleitung und Co-Leitung (der Server prüft das ebenso).

type Person = { id?: string; username?: string; display_name?: string | null } | null;
export type PendingInvite = { id: string; team_id?: string; status?: string; created_at?: string | null; user?: Person; inviter?: Person };

const nameOf = (person?: Person) => person?.display_name || person?.username || "";

export function TeamPendingInvites({ teamId, reloadKey = 0, onWithdrawn }: { teamId: string; reloadKey?: number; onWithdrawn?: (userId?: string) => void }) {
  const [rows, setRows] = useState<PendingInvite[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const busyRef = useRef(false);

  const load = useCallback(async () => {
    if (!isValidId(teamId)) {
      setLoadError(true);
      return;
    }
    try {
      const { data } = await api.get<PendingInvite[]>(`/teams/${idSegment(teamId)}/invites`);
      setRows(Array.isArray(data) ? data : []);
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, [teamId]);

  useEffect(() => {
    load();
  }, [load, reloadKey]);

  const withdrawNow = useCallback(async (invite: PendingInvite, name: string) => {
    if (busyRef.current) return;
    busyRef.current = true;
    setBusy(true);
    setError("");
    try {
      await api.delete(`/teams/${idSegment(teamId)}/invites/${idSegment(invite.id)}`);
      setRows((current) => current.filter((row) => row.id !== invite.id));
      onWithdrawn?.(invite.user?.id);
      Alert.alert("Zurückgezogen", `Einladung an ${name} zurückgezogen.`);
    } catch (err) {
      setError(errorMessage(err, "Die Einladung konnte nicht zurückgezogen werden."));
      load();
    } finally {
      busyRef.current = false;
      setBusy(false);
    }
  }, [load, onWithdrawn, teamId]);

  const withdraw = useCallback((invite: PendingInvite) => {
    const name = nameOf(invite.user) || "diese Person";
    Alert.alert("Einladung zurückziehen?", `${name} kann der Einladung dann nicht mehr folgen. Du kannst später neu einladen.`, [
      { text: "Behalten", style: "cancel" },
      { text: "Zurückziehen", style: "destructive", onPress: () => { withdrawNow(invite, name); } },
    ]);
  }, [withdrawNow]);

  if (loadError) {
    return (
      <View style={styles.box} testID="team-pending-invites-error">
        <Muted>Die offenen Einladungen konnten nicht geladen werden.</Muted>
        <Button compact variant="secondary" label="Erneut laden" onPress={load} />
      </View>
    );
  }
  if (!rows.length) return null;
  return (
    <View style={styles.box} testID="team-pending-invites">
      <Body style={styles.title}>Offene Einladungen ({rows.length})</Body>
      {rows.map((invite) => (
        <View key={invite.id} style={styles.row} testID={`team-pending-invite-${invite.id}`}>
          <View style={styles.main}>
            <Body style={styles.name}>{nameOf(invite.user) || "Unbekannt"}</Body>
            <Muted>
              {invite.inviter ? `eingeladen von ${nameOf(invite.inviter)}` : "wartet auf Antwort"}
              {invite.created_at ? ` · ${formatWhen(invite.created_at, { time: false })}` : ""}
            </Muted>
          </View>
          <Button
            compact
            variant="secondary"
            label="Zurückziehen"
            accessibilityLabel={`Einladung an ${nameOf(invite.user) || "diese Person"} zurückziehen`}
            disabled={busy}
            onPress={() => withdraw(invite)}
            testID={`team-pending-invite-withdraw-${invite.id}`}
          />
        </View>
      ))}
      {error ? <Muted style={styles.error} accessibilityRole="alert">{error}</Muted> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  box: { borderTopColor: colors.border, borderTopWidth: 1, gap: 10, paddingTop: 10 },
  title: { fontWeight: "900" },
  row: { alignItems: "center", flexDirection: "row", gap: 10 },
  main: { flex: 1, gap: 4 },
  name: { fontWeight: "900" },
  error: { color: colors.live, fontWeight: "800" },
});
