import React from "react";
import { Linking } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { MemberCardScreen } from "./MemberCardScreen";
import { clearOfflineCard, loadOfflineCard } from "../../lib/memberCardOffline";
import { TEST_CLOCK_REAL } from "../../testClock";

afterEach(() => {
  jest.useRealTimers();
});

// Mitgliedskarte (#346): Karte mit QR-Code aus dem Prüflink; ohne Mitgliedschaft ein Hinweis. Ohne Netz (#1256) die zuletzt
// geladene Karte mit „Stand“ und „Prüfcode braucht Netz“ - gespeichert nur für dieses Konto, ohne Prüfcode.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1" } }) }));

const navigation = { navigate: jest.fn() } as never;
const route = { key: "card", name: "MemberCard" } as never;

const card = {
  status: "valid", club_name: "THE LION SQUAD", name: "Paula", member_number: "TLS-0007", type_label: "Ordentliches Mitglied",
  member_since: "2024-03-01", valid_until: "2026-12-31", verify_url: "https://lionsquad.at/karte/pruefen/abcDEF123456xyz0",
  token_expires_at: new Date(Date.now() + 5 * 60 * 1000).toISOString(), accent_color: "#FFD700",
};

beforeEach(async () => {
  jest.clearAllMocks();
  mockGet.mockResolvedValue({ data: card });
  await clearOfflineCard();
});

test("zeigt Karte, QR-Code und holt auf Tipp einen frischen Code", async () => {
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("member-card")).toBeTruthy());
  // Die Karte wie im Web (#1335): Name, Nummer mit Jahr, Art und „gültig bis“ auf der schwarzen Karte, der Prüfcode darunter.
  expect(screen.getByTestId("member-card-art-name")).toHaveTextContent("Paula");
  expect(screen.getByText("Nr. TLS-0007 · seit 2024")).toBeTruthy();
  expect(screen.getByText("Ordentliches Mitglied · gültig bis 31.12.2026")).toBeTruthy();
  expect(screen.getByTestId("member-card-art-logo").props.style).toEqual(expect.objectContaining({ tintColor: "#FFD700" }));
  expect(screen.getByText("Gültig bis 31.12.2026")).toBeTruthy();
  expect(screen.getByTestId("member-card-qr")).toBeTruthy();
  expect(mockGet).toHaveBeenCalledTimes(1);

  await fireEvent.press(screen.getByTestId("member-card-refresh"));
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(2));
  expect(mockGet).toHaveBeenCalledWith("/account/member-card");
});

test("ohne aktive Mitgliedschaft keine Karte, sondern ein Hinweis", async () => {
  mockGet.mockResolvedValue({ data: { status: "none", club_name: "THE LION SQUAD" } });
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Keine Mitgliedskarte")).toBeTruthy());
  expect(screen.queryByTestId("member-card-qr")).toBeNull();

  mockGet.mockResolvedValue({ data: { status: "ended", club_name: "THE LION SQUAD" } });
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Mitgliedschaft beendet")).toBeTruthy());
});

test("ohne Netz: die zuletzt geladene Karte mit „Stand“, statt des Codes „Prüfcode braucht Netz“", async () => {
  // Feste Uhr (#1307): der Stand ist „heute 12:00“, ohne Jahr und ohne Raten.
  jest.useFakeTimers({ now: new Date("2026-06-15T10:00:00Z"), doNotFake: [...TEST_CLOCK_REAL] });
  const first = await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("member-card-qr")).toBeTruthy());
  await waitFor(async () => expect((await loadOfflineCard("u-1"))?.card.name).toBe("Paula"));
  await first.unmount();

  mockGet.mockRejectedValue(new Error("Keine Verbindung"));
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("member-card-offline")).toBeTruthy());
  expect(screen.getByTestId("member-card-art-name")).toHaveTextContent("Paula");
  expect(screen.getByText("Prüfcode braucht Netz")).toBeTruthy();
  expect(screen.getByTestId("member-card-offline-stand")).toHaveTextContent("Stand: heute 12:00");
  expect(screen.queryByTestId("member-card-qr")).toBeNull();

  // Wieder Netz: der Code ist zurück.
  mockGet.mockResolvedValue({ data: card });
  await fireEvent.press(screen.getByTestId("member-card-retry"));
  await waitFor(() => expect(screen.getByTestId("member-card-qr")).toBeTruthy());
});

test("ohne Netz und ohne gespeicherte Karte: der Hinweis wie bisher", async () => {
  mockGet.mockRejectedValue(new Error("Keine Verbindung"));
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByText("Karte nicht verfügbar")).toBeTruthy());
  expect(screen.queryByTestId("member-card-offline")).toBeNull();
});

test("Google Wallet (#2692): Knopf nur, wenn eingerichtet; er öffnet Googles Speichern-Seite", async () => {
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("member-card")).toBeTruthy());
  expect(screen.queryByTestId("member-card-google-wallet")).toBeNull();

  const openUrl = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  mockGet.mockResolvedValue({ data: { ...card, google_wallet: true } });
  mockPost.mockResolvedValueOnce({ data: { save_url: "https://pay.google.com/gp/v/save/jwt" } });
  await render(<MemberCardScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("member-card-google-wallet")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("member-card-google-wallet"));
  await waitFor(() => expect(openUrl).toHaveBeenCalledWith("https://pay.google.com/gp/v/save/jwt"));
  expect(mockPost).toHaveBeenCalledWith("/account/member-card/google-wallet");

  mockPost.mockRejectedValueOnce(new Error("Google Wallet ist gerade nicht erreichbar."));
  await fireEvent.press(screen.getByTestId("member-card-google-wallet"));
  await waitFor(() => expect(screen.getByTestId("member-card-google-wallet-error")).toHaveTextContent("Google Wallet ist gerade nicht erreichbar."));
  openUrl.mockRestore();
});
