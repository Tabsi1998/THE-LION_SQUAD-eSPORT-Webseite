import * as Haptics from "expo-haptics";
import * as SecureStore from "expo-secure-store";
import { useEffect, useState } from "react";

// Schalter „Vibration“ (#1168) unter Einstellungen → Darstellung, je Gerät wie die Töne der Deko: Standard an (Fabians
// Wahl). Jede Vibration der App läuft über diese drei Wege - Turnier-Momente (lib/tournamentHaptics), Zeremonien,
// Antippen (components/motion/Press), Saison-Deko und Liga-Momente. Steht der Schalter auf „Aus“, vibriert die App nie;
// ist am Handy die Vibration aus, bleibt es ohnehin still (expo-haptics folgt der System-Einstellung). Benachrichtigungen
// vibrieren nach den Einstellungen des Handys (Android-Kanäle) - die sind nicht Teil der App-Oberfläche.

export const VIBRATION_KEY = "app_vibration";

let vibrationOn: boolean | null = null;
let reading: Promise<boolean> | null = null;
const listeners = new Set<(on: boolean) => void>();

/** Ist die Vibration an? Vorgabe: an. Ohne lesbaren Speicher bleibt es bei der Vorgabe. */
export function readVibrationOn(): Promise<boolean> {
  if (vibrationOn !== null) return Promise.resolve(vibrationOn);
  if (!reading) {
    reading = (async () => {
      let value = true;
      try {
        value = (await SecureStore.getItemAsync(VIBRATION_KEY)) !== "off";
      } catch {
        value = true;
      }
      // Wer inzwischen umgeschaltet hat, gewinnt gegen den älteren Stand aus dem Speicher.
      if (vibrationOn === null) vibrationOn = value;
      reading = null;
      return vibrationOn;
    })();
  }
  return reading;
}

export async function setVibrationOn(on: boolean): Promise<void> {
  vibrationOn = on;
  listeners.forEach((listener) => listener(on));
  try {
    await SecureStore.setItemAsync(VIBRATION_KEY, on ? "on" : "off");
  } catch {
    // Dann gilt die Wahl, bis die App neu startet.
  }
}

/**
 * Darf die App gerade vibrieren? Sofort beantwortet (eine Vibration gehört in denselben Moment wie das Sichtbare): bis der
 * gespeicherte Stand gelesen ist, gilt die Vorgabe „an“ - gelesen wird gleich beim Start (siehe unten).
 */
export function vibrationAllowed(): boolean {
  if (vibrationOn === null) void readVibrationOn();
  return vibrationOn ?? true;
}

function run(start: () => unknown) {
  if (!vibrationAllowed()) return;
  try {
    // Promise.resolve: auch wenn ein Gerät (oder ein Test) kein Versprechen zurückgibt, bleibt es still.
    void Promise.resolve(start()).catch(() => {});
  } catch {
    // Haptik fehlt auf diesem Gerät
  }
}

/** Ein Stoß (leicht, mittel, schwer) - nur mit Schalter „an“. */
export function vibrateImpact(style: Haptics.ImpactFeedbackStyle = Haptics.ImpactFeedbackStyle.Light): void {
  run(() => Haptics.impactAsync(style));
}

/** Erfolg, Warnung oder Fehler - nur mit Schalter „an“. */
export function vibrateNotify(type: Haptics.NotificationFeedbackType = Haptics.NotificationFeedbackType.Success): void {
  run(() => Haptics.notificationAsync(type));
}

/** Das leise Klicken eines Rasters - nur mit Schalter „an“. */
export function vibrateSelection(): void {
  run(() => Haptics.selectionAsync());
}

/** Der Schalter für die Einstellungen: aktueller Stand und Setzen. */
export function useVibrationOn(): [boolean, (on: boolean) => void] {
  const [on, setOn] = useState(vibrationOn ?? true);
  useEffect(() => {
    let alive = true;
    void readVibrationOn().then((value) => {
      if (alive) setOn(value);
    });
    listeners.add(setOn);
    return () => {
      alive = false;
      listeners.delete(setOn);
    };
  }, []);
  return [on, (value: boolean) => { void setVibrationOn(value); }];
}

/** Nur für Tests: alles vergessen. */
export function resetVibration(): void {
  vibrationOn = null;
  reading = null;
  listeners.clear();
}

// Gleich beim Start lesen: die erste Vibration nach dem Öffnen kennt so schon die Wahl.
void readVibrationOn();
