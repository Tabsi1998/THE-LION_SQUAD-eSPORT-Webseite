/**
 * „Jetzt einchecken“ in der Check-in-Meldung (#1165).
 *
 * Online und hybrid schickt der Server die Check-in-Meldung mit der Kategorie `tournament_checkin`
 * (backend/services/push_notifications.py, CHECKIN_CATEGORY). Die App legt dazu den Knopf „Jetzt einchecken“ an.
 * Entscheidung vom 07.12.2026: kein Check-in vom Sperrbildschirm - der Knopf öffnet die App (mit App-Sperre erst nach dem
 * Entsperren), und das Turnier checkt dort ein. Vor Ort schickt der Server keine Kategorie, dann gibt es keinen Knopf.
 */
export const CHECKIN_CATEGORY = "tournament_checkin";
export const CHECKIN_ACTION = "checkin";
const CHECKIN_ID = /^[A-Za-z0-9_-]{1,64}$/;

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type NotificationsModule = any;

type CheckinResponse = {
  actionIdentifier?: string;
  notification?: { request?: { content?: { data?: Record<string, unknown> } } };
};

/** Der Knopf in der Leiste - einmal beim Start angelegt. Er holt die App nach vorne, eingecheckt wird erst dort. */
export async function setupCheckinCategory(Notifications: NotificationsModule): Promise<void> {
  if (!Notifications?.setNotificationCategoryAsync) return;
  try {
    await Notifications.setNotificationCategoryAsync(CHECKIN_CATEGORY, [
      { identifier: CHECKIN_ACTION, buttonTitle: "Jetzt einchecken", options: { opensAppToForeground: true } },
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
