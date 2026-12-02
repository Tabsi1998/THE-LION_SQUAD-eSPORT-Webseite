import { NavigationContext } from "@react-navigation/native";
import { type RefObject, useContext, useEffect, useState, useSyncExternalStore } from "react";
import { AccessibilityInfo, AppState, Dimensions } from "react-native";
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

// ---------------------------------------------------------------- Sichtbarkeit und Obergrenze (Review #2742)

/** So oft sieht eine bewegte Medaille nach, ob sie noch im Fenster steht (ms) - nur solange sie sich bewegen will. */
export const ON_SCREEN_CHECK_MS = 1000;
/** Höchstens so viele Medaillen bewegen sich gleichzeitig dauerhaft; die Verleihung (`featured`) zählt nicht mit. */
export const MAX_MOVING_MEDALS = 4;

export type Rect = { x: number; y: number; width: number; height: number };

/** Steht das Rechteck wenigstens teilweise im Fenster? Ohne Größe (noch nicht gemessen) gilt es als sichtbar. */
export function onScreen(rect: Rect, window: { width: number; height: number }): boolean {
  if (!(rect.width > 0 && rect.height > 0)) return true;
  return rect.x + rect.width > 0 && rect.y + rect.height > 0 && rect.x < window.width && rect.y < window.height;
}

type Measurable = { measureInWindow?: (callback: (x: number, y: number, width: number, height: number) => void) => void } | null;

/**
 * Steht die Ansicht im Fenster? Die App hat keinen IntersectionObserver - solange `enabled`, misst sie einmal je Sekunde
 * gegen das Fenster (gescrollt, Reiter gewechselt). Ohne Messung (Tests) gilt sie als sichtbar.
 */
export function useOnScreen(ref: RefObject<Measurable> | undefined, enabled: boolean): boolean {
  const [visible, setVisible] = useState(true);
  useEffect(() => {
    if (!enabled || !ref) return undefined;
    let alive = true;
    const check = () => {
      const node = ref.current;
      if (!node || typeof node.measureInWindow !== "function") return;
      node.measureInWindow((x, y, width, height) => {
        if (alive) setVisible(onScreen({ x, y, width, height }, Dimensions.get("window")));
      });
    };
    check();
    const timer = setInterval(check, ON_SCREEN_CHECK_MS);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, [enabled, ref]);
  return visible;
}

/** Die Plätze für bewegte Medaillen: wer zuerst kommt, bewegt sich; wird ein Platz frei, rückt die nächste nach. */
const queue: symbol[] = [];
const slotListeners = new Set<() => void>();
let slotVersion = 0;
const slotEmit = () => {
  slotVersion += 1;
  slotListeners.forEach((listener) => listener());
};
export const motionSlots = {
  subscribe(listener: () => void) {
    slotListeners.add(listener);
    return () => {
      slotListeners.delete(listener);
    };
  },
  version: () => slotVersion,
  request(key: symbol) {
    if (!queue.includes(key)) {
      queue.push(key);
      slotEmit();
    }
  },
  release(key: symbol) {
    const at = queue.indexOf(key);
    if (at >= 0) {
      queue.splice(at, 1);
      slotEmit();
    }
  },
  holds: (key: symbol) => {
    const at = queue.indexOf(key);
    return at >= 0 && at < MAX_MOVING_MEDALS;
  },
  /** Wie viele sich gerade bewegen dürfen (Tests). */
  moving: () => Math.min(queue.length, MAX_MOVING_MEDALS),
};

function useMotionSlot(want: boolean): boolean {
  const [key] = useState(() => Symbol("medal"));
  useSyncExternalStore(motionSlots.subscribe, motionSlots.version, motionSlots.version);
  useEffect(() => {
    if (!want) return undefined;
    motionSlots.request(key);
    return () => motionSlots.release(key);
  }, [want, key]);
  return want && motionSlots.holds(key);
}

/**
 * Darf diese Medaille sich jetzt bewegen? Nur wenn sie es will (`wanted`), die App vorne ist, ihr Bildschirm den Fokus
 * hat, „Bewegung reduzieren“ aus ist, sie im Fenster steht (`ref`) und einer der vier Plätze frei ist. `featured` (die
 * Medaille der Verleihung) braucht weder Messung noch Platz.
 */
export function useMedalMotion(wanted: boolean, { ref, featured = false }: { ref?: RefObject<Measurable>; featured?: boolean } = {}): boolean {
  const reduced = useMedalReducedMotion();
  const active = useSyncExternalStore(wanted ? appActiveStore.subscribe : noop, appActiveStore.get, appActiveStore.get);
  const focused = useScreenFocused(wanted);
  const ready = wanted && !reduced && active && focused;
  const visible = useOnScreen(ref, ready && !featured);
  const slot = useMotionSlot(ready && visible && !featured);
  return ready && (featured || (visible && slot));
}
