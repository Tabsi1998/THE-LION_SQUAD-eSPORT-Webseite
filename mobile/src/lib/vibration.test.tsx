import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import * as Haptics from "expo-haptics";
import * as SecureStore from "expo-secure-store";
import React from "react";
import { playAscentHaptics, playHaptics } from "../achievements/ceremony/haptics";
import { VibrationSetting } from "../components/VibrationSetting";
import { selectFeedback, tapFeedback } from "../components/motion/Press";
import { playMoment } from "./tournamentHaptics";
import {
  VIBRATION_KEY, readVibrationOn, resetVibration, setVibrationOn, vibrateImpact, vibrateNotify, vibrateSelection, vibrationAllowed,
} from "./vibration";

// Schalter „Vibration“ (#1168): Standard an, je Gerät gespeichert; „Aus“ macht jede Vibration der App still -
// Turnier-Momente, Zeremonien, Antippen und Deko gehen alle über lib/vibration.

const total = () => (Haptics.impactAsync as jest.Mock).mock.calls.length
  + (Haptics.notificationAsync as jest.Mock).mock.calls.length
  + (Haptics.selectionAsync as jest.Mock).mock.calls.length;

beforeEach(async () => {
  jest.clearAllMocks();
  await SecureStore.deleteItemAsync(VIBRATION_KEY);
  resetVibration();
});
afterEach(() => jest.useRealTimers());

test("Vorgabe: an - ohne gespeicherte Wahl vibriert die App", async () => {
  expect(await readVibrationOn()).toBe(true);
  expect(vibrationAllowed()).toBe(true);
  vibrateImpact(Haptics.ImpactFeedbackStyle.Medium);
  vibrateNotify(Haptics.NotificationFeedbackType.Success);
  vibrateSelection();
  expect(Haptics.impactAsync).toHaveBeenCalledWith("medium");
  expect(Haptics.notificationAsync).toHaveBeenCalledWith("success");
  expect(Haptics.selectionAsync).toHaveBeenCalledTimes(1);
});

test("aus: Turnier-Momente, Antippen, Raster und Zeremonien bleiben still", async () => {
  jest.useFakeTimers();
  await setVibrationOn(false);
  playMoment("call");
  playMoment("win");
  tapFeedback();
  selectFeedback();
  await playHaptics({ key: "legendary", rank: 9 });
  playAscentHaptics("rank");
  jest.advanceTimersByTime(2000);
  expect(total()).toBe(0);
});

test("aus mitten im Muster: die restlichen Stöße bleiben weg", async () => {
  jest.useFakeTimers();
  playMoment("call");
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(1);
  await setVibrationOn(false);
  jest.advanceTimersByTime(500);
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(1);
});

test("die Wahl bleibt gespeichert - auch nach einem Neustart der App", async () => {
  await setVibrationOn(false);
  expect(await SecureStore.getItemAsync(VIBRATION_KEY)).toBe("off");
  resetVibration();
  expect(await readVibrationOn()).toBe(false);
  vibrateImpact();
  expect(total()).toBe(0);
  await setVibrationOn(true);
  resetVibration();
  expect(await readVibrationOn()).toBe(true);
});

test("ohne lesbaren Speicher gilt die Vorgabe „an“", async () => {
  (SecureStore.getItemAsync as jest.Mock).mockRejectedValueOnce(new Error("gesperrt"));
  expect(await readVibrationOn()).toBe(true);
});

test("ohne Motor bleibt es still und wirft nicht", () => {
  (Haptics.impactAsync as jest.Mock).mockImplementationOnce(() => { throw new Error("kein Motor"); });
  (Haptics.notificationAsync as jest.Mock).mockImplementationOnce(() => Promise.reject(new Error("kein Motor")));
  expect(() => { vibrateImpact(); vibrateNotify(); }).not.toThrow();
});

test("Einstellungen → Darstellung: Schalter „Vibration“ schaltet aus und wieder an", async () => {
  await render(<VibrationSetting />);
  const tabs = within(screen.getByTestId("vibration-setting-switch"));
  await waitFor(() => expect(tabs.getByRole("tab", { name: "An" }).props.accessibilityState).toEqual({ selected: true }));
  await fireEvent.press(tabs.getByRole("tab", { name: "Aus" }));
  await waitFor(() => expect(tabs.getByRole("tab", { name: "Aus" }).props.accessibilityState).toEqual({ selected: true }));
  expect(vibrationAllowed()).toBe(false);
  expect(Haptics.selectionAsync).not.toHaveBeenCalled();
  await waitFor(async () => expect(await SecureStore.getItemAsync(VIBRATION_KEY)).toBe("off"));
  // Wieder an: einmal spürbar, im selben Moment.
  await fireEvent.press(tabs.getByRole("tab", { name: "An" }));
  expect(vibrationAllowed()).toBe(true);
  expect(Haptics.selectionAsync).toHaveBeenCalledTimes(1);
});
