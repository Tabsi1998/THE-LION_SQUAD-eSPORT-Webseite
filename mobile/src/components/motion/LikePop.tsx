import React from "react";
import { type StyleProp, type ViewStyle } from "react-native";
import Animated, { Easing, cancelAnimation, useAnimatedStyle, useSharedValue, withSequence, withTiming } from "react-native-reanimated";
import { motion } from "../../theme";
import { tapFeedback } from "./Press";
import { useReduceMotion } from "./useReduceMotion";
import { useReplay } from "./useReplay";

// Baustein „Like springt“ (#1680, wie LikePop im Web): legt sich um Herz, Daumen oder Zähler und federt einmal (118 %,
// 420 ms), wenn `active` auf an springt - beim Zurücknehmen nicht, beim Laden nicht. `haptic` gibt einen leichten Stoß
// dazu - liegt der Like in einem `Press` mit eigenem `haptic`, nur eines von beiden einschalten, sonst vibriert es doppelt. Die Farbe des Zustands setzt der Inhalt selbst; „Bewegung reduzieren“: nur dieser Farbwechsel, kein Sprung.

export const LIKE_POP_SCALE = 1.18;
const ease = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);
const UP_MS = Math.round(motion.slow * 0.4);

export function LikePop({ active = false, haptic = false, style, testID, children }: {
  active?: boolean;
  haptic?: boolean;
  style?: StyleProp<ViewStyle>;
  testID?: string;
  children?: React.ReactNode;
}) {
  const reduce = useReduceMotion();
  const scale = useSharedValue(1);
  useReplay(active, () => {
    if (haptic) tapFeedback();
    if (reduce) return undefined;
    scale.value = withSequence(
      withTiming(LIKE_POP_SCALE, { duration: UP_MS, easing: ease }),
      withTiming(1, { duration: motion.slow - UP_MS, easing: ease }),
    );
    return () => {
      cancelAnimation(scale);
      scale.value = 1;
    };
  });
  const animated = useAnimatedStyle(() => ({ transform: [{ scale: scale.value }] }));
  return <Animated.View testID={testID} style={[style, animated]}>{children}</Animated.View>;
}
