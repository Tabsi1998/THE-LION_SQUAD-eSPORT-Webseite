import * as SecureStore from "expo-secure-store";
import { useEffect, useState } from "react";

// Aufruf-Ton (#1164) unter Einstellungen → Benachrichtigungen: „Eigener Gong“ (Standard, Fabians Wahl A) oder „Normaler
// Ton“. Android ändert den Ton eines Kanals nie mehr - „Normaler Ton“ ist deshalb ein zweiter Aufruf-Kanal
// (channels.ts → lion_calls_plain). Welcher Kanal kommt, entscheidet der Server; die App meldet die Wahl beim Anmelden
// des Geräts mit (call_sound). Gespeichert je Gerät wie die Vibration - der Kanal hängt ja am Gerät.

export type CallSound = "gong" | "plain";
export const CALL_SOUND_KEY = "app_call_sound";
export const DEFAULT_CALL_SOUND: CallSound = "gong";

let current: CallSound | null = null;
let reading: Promise<CallSound> | null = null;
const listeners = new Set<(sound: CallSound) => void>();

/** Der gewählte Ton; ohne Wahl (oder ohne lesbaren Speicher) der eigene Gong. */
export function readCallSound(): Promise<CallSound> {
  if (current !== null) return Promise.resolve(current);
  if (!reading) {
    reading = (async () => {
      let value: CallSound = DEFAULT_CALL_SOUND;
      try {
        value = (await SecureStore.getItemAsync(CALL_SOUND_KEY)) === "plain" ? "plain" : "gong";
      } catch {
        value = DEFAULT_CALL_SOUND;
      }
      // Wer inzwischen umgeschaltet hat, gewinnt gegen den älteren Stand aus dem Speicher.
      if (current === null) current = value;
      reading = null;
      return current;
    })();
  }
  return reading;
}

export async function setCallSound(sound: CallSound): Promise<void> {
  current = sound;
  listeners.forEach((listener) => listener(sound));
  try {
    await SecureStore.setItemAsync(CALL_SOUND_KEY, sound);
  } catch {
    // Dann gilt die Wahl, bis die App neu startet.
  }
}

export function onCallSoundChange(listener: (sound: CallSound) => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Der Ton für Einstellungen und die Anmeldung des Geräts - null, solange der gespeicherte Stand noch gelesen wird. */
export function useCallSound(): [CallSound | null, (sound: CallSound) => void] {
  const [sound, setSound] = useState<CallSound | null>(current);
  useEffect(() => {
    let alive = true;
    void readCallSound().then((value) => {
      if (alive) setSound(value);
    });
    const stop = onCallSoundChange(setSound);
    return () => {
      alive = false;
      stop();
    };
  }, []);
  return [sound, (value: CallSound) => { void setCallSound(value); }];
}

/** Nur für Tests: alles vergessen. */
export function resetCallSound(): void {
  current = null;
  reading = null;
  listeners.clear();
}
