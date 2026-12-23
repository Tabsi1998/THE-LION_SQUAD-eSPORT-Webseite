/**
 * Die gemerkte Sitzung ohne gestartete App (#1165): Tippt jemand „Jetzt einchecken“ bei geschlossener App, startet
 * Android nur den JS-Teil im Hintergrund - ohne Anmeldung. Hier liest der Check-in die Sitzung aus dem sicheren Speicher.
 * Ein erneuertes Token legt er dort wieder ab, damit die App beim nächsten Start mit der gültigen Sitzung weitermacht.
 * Löschen tut er nichts: Lehnt der Server die Sitzung ab, merkt das die App beim nächsten Start selbst.
 */
import * as SecureStore from "expo-secure-store";
import { configureAuthBridge } from "../lib/api";
import type { AuthResponse } from "../types";
import { ACCESS_KEY, RECEIVED_KEY, REFRESH_KEY, REMEMBER_KEY, USER_KEY } from "./sessionKeys";

/** Bindet die gemerkte Sitzung an und liefert die Nutzer-ID - null ohne gemerkte Sitzung. */
export async function restoreStoredSessionInBackground(): Promise<string | null> {
  let stored: Array<string | null>;
  try {
    stored = await Promise.all([
      SecureStore.getItemAsync(ACCESS_KEY),
      SecureStore.getItemAsync(REFRESH_KEY),
      SecureStore.getItemAsync(REMEMBER_KEY),
      SecureStore.getItemAsync(USER_KEY),
      SecureStore.getItemAsync(RECEIVED_KEY),
    ]);
  } catch {
    return null;
  }
  const [access, refresh, remember, userJson, receivedJson] = stored;
  if (remember === "false" || !(access || refresh)) return null;
  let userId: string | null = null;
  try {
    const user = userJson ? (JSON.parse(userJson) as { id?: unknown }) : null;
    userId = typeof user?.id === "string" ? user.id : null;
  } catch {
    userId = null;
  }
  const receivedAt = receivedJson && Number.isFinite(Number(receivedJson)) ? Number(receivedJson) : null;
  let tokens = { accessToken: access, refreshToken: refresh, accessReceivedAt: receivedAt };
  configureAuthBridge({
    readTokens: () => ({ ...tokens, userId, generation: 0 }),
    persistSession: async (session: AuthResponse) => {
      const now = Date.now();
      tokens = { accessToken: session.access_token, refreshToken: session.refresh_token, accessReceivedAt: now };
      await Promise.all([
        SecureStore.setItemAsync(ACCESS_KEY, session.access_token),
        SecureStore.setItemAsync(REFRESH_KEY, session.refresh_token),
        SecureStore.setItemAsync(RECEIVED_KEY, String(now)),
      ]).catch(() => {});
    },
    clearSession: async () => {
      tokens = { accessToken: null, refreshToken: null, accessReceivedAt: null };
    },
  });
  return userId;
}
