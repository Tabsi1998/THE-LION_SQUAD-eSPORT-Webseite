import React, { useSyncExternalStore } from "react";
import { StyleSheet, View, useWindowDimensions } from "react-native";
import { CeremonyParticles } from "./ceremony/particles";
import type { SceneFx } from "./sceneArt.generated";
import { type BurstPart, FxImage } from "./sceneBurst";

// Erfolge neu, Stufe 4 (#2742): die Ebene für die Teilchen beim Antippen - wie die Ebene unter <body> im Web, damit nichts
// am Rand einer Karte oder eines scrollenden Pfads abgeschnitten wird. Sie liegt einmal über der ganzen App
// (AppNavigator), fängt keine Finger und ist leer, solange niemand eine Medaille antippt. Jeder Ausbruch räumt sich
// nach seiner Lebenszeit selbst ab. Teil B3b: eine Szene bringt eigene Teilchen (je Art mit ihren Farben) und eigene
// kleine Bilder mit (sceneBurst.tsx).

export type Burst = {
  id: number; x: number; y: number; kind: string; count: number; reach: number; lifetime: number;
  /** Szene (Teil B3b): Teilchen je Art statt einer Art; `count` ist dann ihre Summe. */
  parts?: BurstPart[];
  /** Szene (Teil B3b): die eigenen Bilder und wie groß sie sind (Legendär 2). */
  fx?: SceneFx[];
  scale?: number;
};

let nextId = 1;

/** Höchstens so viele Ausbrüche zugleich über der App (Review #2742) - der älteste macht dem neuesten Platz. */
export const MAX_BURSTS = 3;
/** Höchstens so viele Teilchen zugleich in einer Ebene. */
export const BURST_PARTICLE_CAP = 120;

/**
 * Eine Ebene für Ausbrüche - die App hat eine über allem; die Verleihung (eigenes Fenster) hat ihre eigene. `max` und
 * `particleCap` begrenzen, was gleichzeitig läuft: ein neuer Ausbruch verdrängt die ältesten und bekommt höchstens die
 * Teilchen, die unter der Grenze noch frei sind.
 */
export function createBurstStore({ max = MAX_BURSTS, particleCap = BURST_PARTICLE_CAP }: { max?: number; particleCap?: number } = {}) {
  let bursts: Burst[] = [];
  const listeners = new Set<() => void>();
  const emit = () => listeners.forEach((listener) => listener());
  return {
    get: () => bursts,
    subscribe(listener: () => void) {
      listeners.add(listener);
      return () => {
        listeners.delete(listener);
      };
    },
    /** Einen Ausbruch an (x, y) im Fenster starten; gibt seine Kennung zurück. */
    start(burst: Omit<Burst, "id">): number {
      const id = nextId;
      nextId += 1;
      const count = Math.min(burst.count, particleCap);
      let kept = bursts;
      while (kept.length && (kept.length >= max || kept.reduce((sum, item) => sum + item.count, 0) + count > particleCap)) kept = kept.slice(1);
      bursts = [...kept, { ...burst, count, id }];
      emit();
      setTimeout(() => {
        bursts = bursts.filter((item) => item.id !== id);
        emit();
      }, burst.lifetime);
      return id;
    },
    /** Nur für Tests. */
    reset() {
      bursts = [];
      emit();
    },
  };
}

export type BurstStore = ReturnType<typeof createBurstStore>;

export const burstStore = createBurstStore();

export function MedalBurstLayer({ store = burstStore }: { store?: BurstStore }) {
  const list = useSyncExternalStore(store.subscribe, store.get, store.get);
  // Hinweis: ein verdrängter Ausbruch verschwindet sofort - lieber das als Ruckeln bei vielen Teilchen.
  const { width, height } = useWindowDimensions();
  if (!list.length) return null;
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill} testID="medal-burst-layer">
      {list.map((burst) => (
        <React.Fragment key={burst.id}>
          {burst.parts ? (
            burst.parts.map((part, index) => (
              <CeremonyParticles key={index} kind={part.kind} count={part.count} colors={part.colors} width={width} height={height} origin={{ x: burst.x, y: burst.y }} burst={burst.reach} testID={`medal-burst-${burst.id}-${index}`} />
            ))
          ) : (
            <CeremonyParticles kind={burst.kind} count={burst.count} width={width} height={height} origin={{ x: burst.x, y: burst.y }} burst={burst.reach} testID={`medal-burst-${burst.id}`} />
          )}
          {(burst.fx || []).map((item, index) => <FxImage key={`fx-${index}`} item={item} x={burst.x} y={burst.y} scale={burst.scale || 1} />)}
        </React.Fragment>
      ))}
    </View>
  );
}
