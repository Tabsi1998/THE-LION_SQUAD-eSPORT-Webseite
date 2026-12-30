import { NavigationContext } from "@react-navigation/native";
import React from "react";
import { Linking } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { DiscordLinkHint } from "./DiscordLinkHint";

// „Discord verknüpfen“ (#2240), wie im Web: nur, wenn der Server `show` meldet; der Knopf öffnet die Verknüpfung auf der
// Website, Ausblenden merkt der Server für 30 Tage.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../lib/api", () => ({ api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) } }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const navigation = { navigate: jest.fn(), addListener: jest.fn(() => () => {}), isFocused: () => true } as never;

async function renderHint() {
  return render(<NavigationContext.Provider value={navigation}><DiscordLinkHint /></NavigationContext.Provider>);
}

beforeEach(() => {
  mockGet.mockReset();
  mockPost.mockReset();
  mockPost.mockResolvedValue({ data: { show: false } });
});

test("fehlt, solange der Server nichts meldet oder die Abfrage scheitert", async () => {
  mockGet.mockResolvedValue({ data: { show: false } });
  const view = await renderHint();
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/me/discord-link-hint"));
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
  await view.unmount();
  mockGet.mockRejectedValue(new Error("offline"));
  await renderHint();
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(2));
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
});

test("zeigt den Nutzen und öffnet die Verknüpfung auf der Website", async () => {
  mockGet.mockResolvedValue({ data: { show: true } });
  const open = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  await renderHint();
  expect(await screen.findByTestId("discord-link-hint")).toBeTruthy();
  expect(screen.getByText(/Rang-Rolle/)).toBeTruthy();
  expect(screen.getByText(/Erfolge/)).toBeTruthy();
  await fireEvent.press(screen.getByTestId("discord-link-hint-link"));
  expect(open).toHaveBeenCalledWith(expect.stringMatching(/\/mein-bereich\/profil\?tab=socials&link=discord$/));
  open.mockRestore();
});

test("Ausblenden merkt der Server und nimmt die Karte weg", async () => {
  mockGet.mockResolvedValue({ data: { show: true } });
  await renderHint();
  await fireEvent.press(await screen.findByTestId("discord-link-hint-close"));
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
  expect(mockPost).toHaveBeenCalledWith("/me/discord-link-hint/close");
});

test("eben verknüpft: einmal die Bestätigung, was jetzt im Discord passiert", async () => {
  mockGet.mockResolvedValue({ data: { show: false, confirm: true } });
  await renderHint();
  expect(await screen.findByTestId("discord-link-confirm")).toBeTruthy();
  expect(screen.getByText("Discord ist verknüpft")).toBeTruthy();
  expect(screen.getByText(/Rang-Rolle/)).toBeTruthy();
  expect(screen.queryByTestId("discord-link-hint")).toBeNull();
  await fireEvent.press(screen.getByTestId("discord-link-confirm-close"));
  expect(screen.queryByTestId("discord-link-confirm")).toBeNull();
  expect(mockPost).toHaveBeenCalledWith("/me/discord-link-hint/close");
});
