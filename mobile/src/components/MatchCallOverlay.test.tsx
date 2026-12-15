import { act, fireEvent, render, screen } from "@testing-library/react-native";
import React from "react";
import { MatchCallOverlay } from "./MatchCallOverlay";
import type { MatchCallCard } from "../lib/matchCallAlert";

// Aufruf-Karte der App (#1164): Station groß, Countdown-Ring, danach „Jetzt geht es los“; der Bildschirm bleibt an, solange
// die Karte steht. „Bewegung reduzieren“: der Ring steht, die Zahl zählt.

const mockKeepAwake = { on: jest.fn(async (_tag?: string) => {}), off: jest.fn(async (_tag?: string) => {}) };
jest.mock("expo-keep-awake", () => ({
  activateKeepAwakeAsync: (tag?: string) => mockKeepAwake.on(tag),
  deactivateKeepAwake: (tag?: string) => mockKeepAwake.off(tag),
}));
const mockReduce = { value: false };
jest.mock("./motion/useReduceMotion", () => ({ useReduceMotion: () => mockReduce.value }));

const T0 = Date.parse("2026-12-15T13:00:00Z");
const CARD: MatchCallCard = {
  id: "n-call", matchId: "m-1", station: "PC 3", body: "Cup: Anna gegen Ben – bitte bis 14:02 an PC 3 antreten.",
  url: "/matches/m-1", calledAt: T0, dueAt: T0 + 120_000, withdrawn: false,
};

beforeEach(() => {
  jest.useFakeTimers();
  jest.setSystemTime(T0);
  mockReduce.value = false;
  mockKeepAwake.on.mockClear();
  mockKeepAwake.off.mockClear();
});
afterEach(() => jest.useRealTimers());

function ringOffset() {
  return Number(screen.getByTestId("match-call-ring-bar").props.strokeDashoffset);
}

test("Station, Gegner und Countdown - danach „Jetzt geht es los“", async () => {
  await render(<MatchCallOverlay card={CARD} onOpen={jest.fn()} onClose={jest.fn()} />);
  expect(screen.getByTestId("match-call-overlay-station").props.children).toEqual(["Du bist dran: ", "PC 3"]);
  expect(screen.getByText(CARD.body)).toBeTruthy();
  expect(screen.getByTestId("match-call-overlay-clock").props.children).toBe("2:00");
  expect(screen.getByText("Bitte jetzt zur Station")).toBeTruthy();
  await act(async () => { jest.advanceTimersByTime(61_000); });
  expect(screen.getByTestId("match-call-overlay-clock").props.children).toBe("0:59");
  await act(async () => { jest.advanceTimersByTime(60_000); });
  expect(screen.getByText("Jetzt geht es los")).toBeTruthy();
  expect(screen.queryByTestId("match-call-overlay-clock")).toBeNull();
});

test("der Ring läuft mit der Zeit leer", async () => {
  await render(<MatchCallOverlay card={CARD} onOpen={jest.fn()} onClose={jest.fn()} />);
  const full = ringOffset();
  await act(async () => { jest.advanceTimersByTime(60_000); });
  expect(ringOffset()).toBeGreaterThan(full);
});

test("Bewegung reduzieren: der Ring steht, die Zahl zählt", async () => {
  mockReduce.value = true;
  await render(<MatchCallOverlay card={CARD} onOpen={jest.fn()} onClose={jest.fn()} />);
  const before = ringOffset();
  await act(async () => { jest.advanceTimersByTime(60_000); });
  expect(ringOffset()).toBe(before);
  expect(screen.getByTestId("match-call-overlay-clock").props.children).toBe("1:00");
});

test("der Bildschirm bleibt an, bis die Karte geht", async () => {
  const view = await render(<MatchCallOverlay card={CARD} onOpen={jest.fn()} onClose={jest.fn()} />);
  expect(mockKeepAwake.on).toHaveBeenCalledWith("match-call");
  expect(mockKeepAwake.off).not.toHaveBeenCalled();
  await view.unmount();
  expect(mockKeepAwake.off).toHaveBeenCalledWith("match-call");
});

test("„Zum Spiel“ öffnet das Spiel, „Verstanden“ schließt", async () => {
  const onOpen = jest.fn();
  const onClose = jest.fn();
  await render(<MatchCallOverlay card={CARD} onOpen={onOpen} onClose={onClose} />);
  await fireEvent.press(screen.getByText("Zum Spiel"));
  expect(onOpen).toHaveBeenCalledTimes(1);
  await fireEvent.press(screen.getByText("Verstanden"));
  expect(onClose).toHaveBeenCalledTimes(1);
});

test("ohne Frist kein Countdown, nur „Jetzt“", async () => {
  await render(<MatchCallOverlay card={{ ...CARD, dueAt: null }} onOpen={jest.fn()} onClose={jest.fn()} />);
  expect(screen.getByText("Jetzt")).toBeTruthy();
  expect(screen.queryByTestId("match-call-overlay-clock")).toBeNull();
});
