import * as SecureStore from "expo-secure-store";
import { restoreStoredSessionInBackground } from "./backgroundSession";
import { ACCESS_KEY, RECEIVED_KEY, REFRESH_KEY, REMEMBER_KEY, USER_KEY } from "./sessionKeys";

// Check-in bei geschlossener App (#1165): die gemerkte Sitzung kommt aus dem sicheren Speicher.

type Bridge = {
  readTokens: () => { accessToken: string | null; refreshToken: string | null; userId: string | null };
  persistSession: (session: { access_token: string; refresh_token: string; user: { id: string } }) => Promise<void>;
  clearSession: () => Promise<void>;
};
const mockBridge: { current: Bridge | null } = { current: null };
jest.mock("../lib/api", () => ({
  configureAuthBridge: (bridge: Bridge) => {
    mockBridge.current = bridge;
  },
}));

beforeEach(async () => {
  mockBridge.current = null;
  for (const key of [ACCESS_KEY, REFRESH_KEY, REMEMBER_KEY, USER_KEY, RECEIVED_KEY]) await SecureStore.deleteItemAsync(key);
});

test("bindet die gemerkte Sitzung an und legt ein erneuertes Token wieder ab", async () => {
  await SecureStore.setItemAsync(ACCESS_KEY, "alt");
  await SecureStore.setItemAsync(REFRESH_KEY, "r-alt");
  await SecureStore.setItemAsync(USER_KEY, JSON.stringify({ id: "u-1" }));
  expect(await restoreStoredSessionInBackground()).toBe("u-1");
  expect(mockBridge.current?.readTokens()).toMatchObject({ accessToken: "alt", refreshToken: "r-alt", userId: "u-1" });
  await mockBridge.current?.persistSession({ access_token: "neu", refresh_token: "r-neu", user: { id: "u-1" } });
  expect(await SecureStore.getItemAsync(ACCESS_KEY)).toBe("neu");
  expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("r-neu");
  // Abgelehnt: nur im Speicher vergessen - löschen tut der Hintergrund nichts.
  await mockBridge.current?.clearSession();
  expect(mockBridge.current?.readTokens().accessToken).toBeNull();
  expect(await SecureStore.getItemAsync(REFRESH_KEY)).toBe("r-neu");
});

test("ohne gemerkte Sitzung bleibt es beim Gast", async () => {
  expect(await restoreStoredSessionInBackground()).toBeNull();
  await SecureStore.setItemAsync(ACCESS_KEY, "alt");
  await SecureStore.setItemAsync(REMEMBER_KEY, "false");
  expect(await restoreStoredSessionInBackground()).toBeNull();
  expect(mockBridge.current).toBeNull();
});
