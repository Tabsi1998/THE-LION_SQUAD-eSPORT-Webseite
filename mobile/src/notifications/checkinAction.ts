/**
 * Check-in direkt aus der Benachrichtigung (#1165).
 *
 * Online und hybrid schickt der Server die Check-in-Meldung mit der Kategorie `tournament_checkin`
 * (backend/services/push_notifications.py, CHECKIN_CATEGORY). Die App legt dazu die Aktion „Jetzt einchecken“ an:
 * ein Tipp ruft `POST /tournaments/{id}/checkin`, ohne die App nach vorne zu holen, und ersetzt die Meldung durch
 * „Eingecheckt ✓“. Geht es nicht, sagt die neue Meldung „Check-in nicht möglich – tippen für Details“; ein Tipp darauf
 * öffnet das Turnier. Vor Ort schickt der Server keine Kategorie - dann gibt es keinen Knopf.
 *
 * Der Server checkt doppelt sicher ein: ein zweiter Tipp (oder Kapitän und Co-Kapitän zugleich) meldet nur „schon da“.
 */
import { Platform } from "react-native";
import { api, errorMessage } from "../lib/api";

export const CHECKIN_CATEGORY = "tournament_checkin";
export const CHECKIN_ACTION = "checkin";
export const CHECKIN_DONE_TITLE = "Eingecheckt ✓";
export const CHECKIN_FAILED_TITLE = "Check-in nicht möglich – tippen für Details";
const CHECKIN_ID = /^[A-Za-z0-9_-]{1,64}$/;
const TOURNAMENT_CHANNEL = "lion_tournaments";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type NotificationsModule = any;

type CheckinResponse = {
  actionIdentifier?: string;
  notification?: { request?: { identifier?: string; content?: { data?: Record<string, unknown> } } };
};

/** Die Aktion in der Leiste - einmal beim Start angelegt. Eine Meldung ohne Kategorie bleibt ohne Knopf. */
export async function setupCheckinCategory(Notifications: NotificationsModule): Promise<void> {
  if (!Notifications?.setNotificationCategoryAsync) return;
  try {
    await Notifications.setNotificationCategoryAsync(CHECKIN_CATEGORY, [
      { identifier: CHECKIN_ACTION, buttonTitle: "Jetzt einchecken", options: { opensAppToForeground: false } },
    ]);
  } catch {
    // Ohne Kategorie zeigt Android die Meldung ohne Knopf - ein Tipp öffnet weiter das Turnier.
  }
}

/** Die Turnier-Kennung, wenn der Tipp „Jetzt einchecken“ war - sonst null. */
export function checkinTournamentId(response: unknown): string | null {
  const value = response as CheckinResponse | null;
  if (value?.actionIdentifier !== CHECKIN_ACTION) return null;
  const meta = value.notification?.request?.content?.data?.meta as Record<string, unknown> | undefined;
  const id = typeof meta?.tournament_id === "string" ? meta.tournament_id : "";
  return CHECKIN_ID.test(id) ? id : null;
}

type Outcome = "checked_in" | "failed";

/** Checkt ein und ersetzt die Meldung - „Eingecheckt ✓“ oder der Grund, warum es nicht ging. */
export async function runCheckinAction(Notifications: NotificationsModule, response: unknown): Promise<Outcome | null> {
  const tournamentId = checkinTournamentId(response);
  if (!tournamentId) return null;
  const request = (response as CheckinResponse).notification?.request;
  const data = request?.content?.data || {};
  const meta = (data.meta || {}) as Record<string, unknown>;
  const title = typeof meta.tournament_title === "string" ? meta.tournament_title : "";
  let outcome: Outcome;
  let body: string;
  try {
    await api.post(`/tournaments/${encodeURIComponent(tournamentId)}/checkin`);
    outcome = "checked_in";
    body = title || "Du bist eingecheckt.";
  } catch (error) {
    outcome = "failed";
    body = errorMessage(error, "Bitte im Turnier nachsehen.");
  }
  try {
    if (request?.identifier) await Notifications.dismissNotificationAsync?.(request.identifier);
  } catch {
    // Bleibt die alte Meldung stehen, schadet ein zweiter Tipp nicht.
  }
  try {
    await Notifications.scheduleNotificationAsync?.({
      content: {
        title: outcome === "checked_in" ? CHECKIN_DONE_TITLE : CHECKIN_FAILED_TITLE,
        body,
        // Ein Tipp öffnet das Turnier - ohne Kategorie, also ohne Knopf.
        data: { kind: "tournament_checkin_result", url: data.url, account: data.account, meta: { tournament_id: tournamentId } },
      },
      trigger: Platform.OS === "android" ? { channelId: TOURNAMENT_CHANNEL } : null,
    });
  } catch {
    // Ohne neue Meldung bleibt der Stand im Turnier sichtbar.
  }
  return outcome;
}
