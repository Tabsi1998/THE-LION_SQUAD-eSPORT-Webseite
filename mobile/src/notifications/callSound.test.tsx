import { fireEvent, render, screen } from "@testing-library/react-native";
import * as SecureStore from "expo-secure-store";
import React from "react";
import { Platform } from "react-native";
import { CallSoundSetting } from "../components/CallSoundSetting";
import { CALL_SOUND_KEY, onCallSoundChange, readCallSound, resetCallSound, setCallSound } from "./callSound";

// Aufruf-Ton (#1164) unter Einstellungen → Benachrichtigungen: „Eigener Gong“ (Standard, Fabians Wahl A) oder „Normaler
// Ton“ - je Gerät, weil der Android-Kanal am Gerät hängt.

beforeEach(async () => {
  await SecureStore.deleteItemAsync(CALL_SOUND_KEY);
  resetCallSound();
});

test("Vorgabe: der eigene Gong", async () => {
  expect(await readCallSound()).toBe("gong");
});

test("die Wahl bleibt gespeichert und meldet sich", async () => {
  const heard: string[] = [];
  const stop = onCallSoundChange((sound) => heard.push(sound));
  await setCallSound("plain");
  expect(await SecureStore.getItemAsync(CALL_SOUND_KEY)).toBe("plain");
  resetCallSound();
  expect(await readCallSound()).toBe("plain");
  stop();
  await setCallSound("gong");
  expect(heard).toEqual(["plain"]);
});

test("ein unbekannter gespeicherter Wert gilt als Gong", async () => {
  await SecureStore.setItemAsync(CALL_SOUND_KEY, "laut");
  expect(await readCallSound()).toBe("gong");
});

function onPlatform(os: string) {
  const original = Platform.OS;
  Object.defineProperty(Platform, "OS", { configurable: true, get: () => os });
  return () => Object.defineProperty(Platform, "OS", { configurable: true, get: () => original });
}

test("der Schalter in den Einstellungen wechselt den Ton (Android)", async () => {
  const restore = onPlatform("android");
  try {
    await render(<CallSoundSetting />);
    expect(await screen.findByText("Aufruf-Ton")).toBeTruthy();
    await fireEvent.press(screen.getByText("Normaler Ton"));
    expect(await readCallSound()).toBe("plain");
    expect(await SecureStore.getItemAsync(CALL_SOUND_KEY)).toBe("plain");
  } finally {
    restore();
  }
});

test("unter iOS gibt es keine Kanäle - dort steht keine Wahl", async () => {
  const restore = onPlatform("ios");
  try {
    await render(<CallSoundSetting />);
    expect(screen.queryByText("Aufruf-Ton")).toBeNull();
  } finally {
    restore();
  }
});
