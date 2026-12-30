import React from "react";
import { type StyleProp, type ViewStyle } from "react-native";
import Animated, { Easing, cancelAnimation, useAnimatedStyle, useSharedValue, withSequence, withTiming } from "react-native-reanimated";
import { motion } from "../../theme";
import { errorFeedback } from "./Press";
import { useReduceMotion } from "./useReduceMotion";
import { useReplay } from "./useReplay";

// Baustein „Fehler schüttelt“ (#1680, wie Shake im Web): legt sich um ein Feld oder eine Zeile und schüttelt sie kurz
// (±4 px, 420 ms), sobald `trigger` einen neuen Fehler meldet (Meldungstext, Fehlerzähler). Fällt der Fehler weg, passiert
// nichts. `haptic` gibt die Fehler-Vibration dazu. Die rote Umrandung setzt das Feld selbst - mit „Bewegung reduzieren“
// bleibt nur sie (und die Vibration), ohne Schütteln.

export const SHAKE_PX = 4;
const ease = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);
const STEP_MS = Math.round(motion.slow / 5);

export function Shake({ trigger, haptic = false, style, testID, children }: {
  trigger?: unknown;
  haptic?: boolean;
  style?: StyleProp<ViewStyle>;
  testID?: string;
  children?: React.ReactNode;
}) {
  const reduce = useReduceMotion();
  const offset = useSharedValue(0);
  // Wie im Web: ein leerer Anstoß (auch ein Fehlerzähler, der auf 0 zurückfällt) zählt als „kein Fehler“.
  useReplay(trigger || null, () => {
    if (haptic) errorFeedback();
    if (reduce) return undefined;
    const step = (to: number) => withTiming(to, { duration: STEP_MS, easing: ease });
    offset.value = withSequence(step(-SHAKE_PX), step(SHAKE_PX), step(-SHAKE_PX), step(SHAKE_PX), step(0));
    return () => {
      // Fehler weg mitten im Schütteln: das Feld steht sofort wieder an seinem Platz.
      cancelAnimation(offset);
      offset.value = 0;
    };
  });
  const animated = useAnimatedStyle(() => ({ transform: [{ translateX: offset.value }] }));
  return <Animated.View testID={testID} style={[style, animated]}>{children}</Animated.View>;
}
