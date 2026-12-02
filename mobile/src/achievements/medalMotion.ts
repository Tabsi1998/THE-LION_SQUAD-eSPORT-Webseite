import { NavigationContext } from "@react-navigation/native";
import { useContext, useEffect, useState, useSyncExternalStore } from "react";
import { AccessibilityInfo, AppState } from "react-native";
import { useReducedMotion } from "react-native-reanimated";

// Erfolge neu, Stufe 4 (#2742): wann sich Medaillen bewegen dürfen - wie im Web nur, solange man sie sieht, und nie bei
// „Bewegung reduzieren“. Die App hat keinen IntersectionObserver; „zu sehen“ heißt hier: die App ist vorne und der
// Bildschirm, auf dem die Medaille steht, hat den Fokus (ein Bildschirm unter einem anderen ruht). Dauerbewegung gibt es
// ohnehin nur, wo der Aufrufer `animate` setzt (Pfad, Angeheftet, Verleihung, Erfolg der Woche) - Listenköpfe stehen still.
// „Bewegung reduzieren“ und der App-Zustand werden einmal für alle Medaillen gelesen, nicht je Medaille.

type Listener = () => void;

// Eine Quelle hört ab der ersten Medaille einmal zu und bleibt dabei - ein Zuhörer für die ganze App, nie ein veralteter
// Wert, weil zwischendurch niemand zugehört hat.
function createStore<T>(initial: T, attach: (set: (value: T) => void, get: () => T) => void) {
  let value = initial;
  const listeners = new Set<Listener>();
  let attached = false;
  const set = (next: T) => {
    if (next === value) return;
    value = next;
    listeners.forEach((listener) => listener());
  };
  return {
    get: () => value,
    subscribe(listener: Listener) {
      listeners.add(listener);
      if (!attached) {
        attached = true;
        attach(set, () => value);
      }
      return () => {
        listeners.delete(listener);
      };
    },
    /** Nur für Tests. */
    set,
  };
}

const inactive = (status: string | null | undefined) => status === "background" || status === "inactive";

export const appActiveStore = createStore<boolean>(!inactive(AppState.currentState), (set) => {
  AppState.addEventListener?.("change", (status) => set(!inactive(status)));
});

// null: das Handy hat noch nicht geantwortet - bis dahin gilt der Startwert, den Reanimated synchron kennt.
export const reduceMotionStore = createStore<boolean | null>(null, (set, get) => {
  // Die erste Antwort zählt nur, solange noch nichts bekannt ist - eine Änderung kommt über das Ereignis.
  Promise.resolve(AccessibilityInfo.isReduceMotionEnabled?.())
    .then((value) => { if (typeof value === "boolean" && get() === null) set(value); })
    .catch(() => {});
  AccessibilityInfo.addEventListener?.("reduceMotionChanged", (value) => set(Boolean(value)));
});

const noop = () => () => {};

/** „Bewegung reduzieren“ am Gerät - eine Quelle für alle Medaillen. */
export function useMedalReducedMotion(): boolean {
  const atStart = useReducedMotion();
  const stored = useSyncExternalStore(reduceMotionStore.subscribe, reduceMotionStore.get, reduceMotionStore.get);
  return stored ?? Boolean(atStart);
}

/** Hat der Bildschirm der Medaille den Fokus? Außerhalb einer Navigation (Verleihung, Tests) gilt er als vorne. */
function useScreenFocused(enabled: boolean): boolean {
  const navigation = useContext(NavigationContext);
  const [focused, setFocused] = useState(() => (navigation?.isFocused ? navigation.isFocused() : true));
  useEffect(() => {
    if (!enabled || !navigation?.addListener) return undefined;
    setFocused(navigation.isFocused ? navigation.isFocused() : true);
    const offFocus = navigation.addListener("focus", () => setFocused(true));
    const offBlur = navigation.addListener("blur", () => setFocused(false));
    return () => {
      offFocus?.();
      offBlur?.();
    };
  }, [enabled, navigation]);
  return focused;
}

/**
 * Darf diese Medaille sich jetzt bewegen? Nur wenn sie es will (`wanted`), die App vorne ist, ihr Bildschirm den Fokus
 * hat und „Bewegung reduzieren“ aus ist.
 */
export function useMedalMotion(wanted: boolean): boolean {
  const reduced = useMedalReducedMotion();
  const active = useSyncExternalStore(wanted ? appActiveStore.subscribe : noop, appActiveStore.get, appActiveStore.get);
  const focused = useScreenFocused(wanted);
  return wanted && !reduced && active && focused;
}
