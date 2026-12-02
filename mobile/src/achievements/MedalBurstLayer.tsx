import React, { useSyncExternalStore } from "react";
import { StyleSheet, View, useWindowDimensions } from "react-native";
import { CeremonyParticles } from "./ceremony/particles";

// Erfolge neu, Stufe 4 (#2742): die Ebene für die Teilchen beim Antippen - wie die Ebene unter <body> im Web, damit nichts
// am Rand einer Karte oder eines scrollenden Pfads abgeschnitten wird. Sie liegt einmal über der ganzen App
// (AppNavigator), fängt keine Finger und ist leer, solange niemand eine Medaille antippt. Jeder Ausbruch räumt sich
// nach seiner Lebenszeit selbst ab.

export type Burst = { id: number; x: number; y: number; kind: string; count: number; reach: number; lifetime: number };

let nextId = 1;

/** Eine Ebene für Ausbrüche - die App hat eine über allem; die Verleihung (eigenes Fenster) hat ihre eigene. */
export function createBurstStore() {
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
      bursts = [...bursts, { ...burst, id }];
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
  const { width, height } = useWindowDimensions();
  if (!list.length) return null;
  return (
    <View pointerEvents="none" style={StyleSheet.absoluteFill} testID="medal-burst-layer">
      {list.map((burst) => (
        <CeremonyParticles key={burst.id} kind={burst.kind} count={burst.count} width={width} height={height} origin={{ x: burst.x, y: burst.y }} burst={burst.reach} testID={`medal-burst-${burst.id}`} />
      ))}
    </View>
  );
}
