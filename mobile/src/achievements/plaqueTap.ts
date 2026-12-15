import { createContext, useContext } from "react";
import type { SharedValue } from "react-native-reanimated";

// Erfolge neu, Stufe 4 Teil B3 (#2742): wann eine Blechplakette angetippt wurde - wie data-tapped im Web. MedalTap
// (useMedalTap) hält die Zeit seit dem Antippen in ms (-1: nicht angetippt) und reicht sie an die Plakette darin weiter;
// deren Teile spielen dann ihren Moment (TAP_MOTIONS). Ohne MedalTap drumherum ruht die Plakette.
export const PlaqueTapContext = createContext<SharedValue<number> | null>(null);

export function usePlaqueTap(): SharedValue<number> | null {
  return useContext(PlaqueTapContext);
}
