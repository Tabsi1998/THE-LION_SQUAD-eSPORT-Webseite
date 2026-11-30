import React from "react";
import { Platform, Share } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { EventCompanionList, absoluteLink } from "./EventCompanionList";
import { EventCompanionsField } from "./EventCompanionsField";
import { WEB_BASE_URL } from "../lib/siteUrls";

// Begleitpersonen (#2615): der Link zum Weitergeben ist immer ganz, das Teilen nennt ihn nur einmal, und der
// Bildschirmleser sagt, dass der Name Pflicht ist.

const mockPost = jest.fn();
jest.mock("../lib/api", () => ({
  api: { post: (...args: unknown[]) => mockPost(...args), delete: jest.fn() },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("expo-clipboard", () => ({ setStringAsync: jest.fn() }));

const OWN = { id: "r1", companions: [{ id: "c1", name: "Gast Anna", email: null, has_link: false, account_linked: false }] };

test("Link zum Weitergeben: der ganze vom Server, sonst die Website vor dem Pfad", () => {
  expect(absoluteLink({ absolute_url: "https://lionsquad.at/events/x?access=t", url: "/events/x?access=t" })).toBe("https://lionsquad.at/events/x?access=t");
  expect(absoluteLink({ url: "/events/x?access=t" })).toBe(`${WEB_BASE_URL}/events/x?access=t`);
  expect(absoluteLink({ url: "events/x?access=t" })).toBe(`${WEB_BASE_URL}/events/x?access=t`);
  expect(absoluteLink({})).toBe("");
});

async function linkReady() {
  mockPost.mockResolvedValue({ data: { url: "/events/silvester-test?access=Zugang_Test-123" } });
  await render(<EventCompanionList eventId="e1" own={OWN} />);
  await fireEvent.press(screen.getByTestId("event-companion-c1-link"));
  await waitFor(() => expect(screen.getByTestId("event-companion-c1-url")).toHaveTextContent(`${WEB_BASE_URL}/events/silvester-test?access=Zugang_Test-123`));
}

test("Teilen auf iOS: nur die Adresse (iOS hängt sie selbst an) - kein doppelter Link", async () => {
  const share = jest.spyOn(Share, "share").mockResolvedValue({ action: "sharedAction" } as never);
  const os = Platform.OS;
  Object.defineProperty(Platform, "OS", { configurable: true, get: () => "ios" });
  await linkReady();
  await fireEvent.press(screen.getByTestId("event-companion-c1-share"));
  expect(share).toHaveBeenCalledWith({ url: `${WEB_BASE_URL}/events/silvester-test?access=Zugang_Test-123` });
  Object.defineProperty(Platform, "OS", { configurable: true, get: () => os });
  share.mockRestore();
});

test("Teilen auf Android: nur der Text mit dem Link", async () => {
  const share = jest.spyOn(Share, "share").mockResolvedValue({ action: "sharedAction" } as never);
  const os = Platform.OS;
  Object.defineProperty(Platform, "OS", { configurable: true, get: () => "android" });
  await linkReady();
  await fireEvent.press(screen.getByTestId("event-companion-c1-share"));
  expect(share).toHaveBeenCalledWith({ message: `${WEB_BASE_URL}/events/silvester-test?access=Zugang_Test-123` });
  Object.defineProperty(Platform, "OS", { configurable: true, get: () => os });
  share.mockRestore();
});

test("Bildschirmleser: der Name ist ein Pflichtfeld, die Mail nicht", async () => {
  await render(<EventCompanionsField rows={[{ key: "k", id: "", name: "", email: "" }]} max={2} onChange={jest.fn()} />);
  expect(screen.getByLabelText("Begleitperson 1: Name, Pflichtfeld")).toBeTruthy();
  expect(screen.getByTestId("event-companions-name-0").props.accessibilityHint).toBe("Bitte den Namen der Begleitperson eintragen.");
  expect(screen.getByLabelText("Begleitperson 1: E-Mail optional")).toBeTruthy();
});
