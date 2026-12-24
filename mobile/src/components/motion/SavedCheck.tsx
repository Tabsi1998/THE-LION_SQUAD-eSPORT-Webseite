import React from "react";
import { View } from "react-native";
import Animated, { Easing, cancelAnimation, useAnimatedProps, useAnimatedStyle, useSharedValue, withDelay, withTiming } from "react-native-reanimated";
import Svg, { Circle, Path } from "react-native-svg";
import { colors, motion } from "../../theme";
import { successFeedback } from "./Press";
import { useReduceMotion } from "./useReduceMotion";
import { useReplay } from "./useReplay";

// Baustein „Gespeichert“ (#1680, wie SavedCheck im Web): nach dem Speichern blendet ein grüner Kreis ein und rastet ein
// (240 ms), der Haken zeichnet sich danach (240 ms, 150 ms versetzt). `saved` zeigt den Haken; jede Änderung von
// `trigger` (etwa die Uhrzeit des letzten Speicherns) spielt ihn neu ab, ohne `trigger` das Einschalten von `saved`.
// `haptic` gibt dazu die Erfolgs-Vibration (Schalter „Vibration“, lib/vibration). „Bewegung reduzieren“: der Haken
// steht sofort da, die Vibration bleibt (sie ist keine Bewegung auf dem Bildschirm).

const AnimatedPath = Animated.createAnimatedComponent(Path);
const ease = Easing.bezier(motion.ease[0], motion.ease[1], motion.ease[2], motion.ease[3]);
const MARK_LENGTH = 15;

export function SavedCheck({ saved = true, trigger, haptic = false, label = "Gespeichert", size = 18, color = colors.success, testID }: {
  saved?: boolean;
  trigger?: unknown;
  haptic?: boolean;
  label?: string;
  size?: number;
  color?: string;
  testID?: string;
}) {
  const reduce = useReduceMotion();
  const ring = useSharedValue(1);
  const mark = useSharedValue(1);

  useReplay(trigger === undefined ? saved : trigger, () => {
    // Ohne sichtbaren Haken keine Erfolgs-Vibration (etwa `trigger` wechselt, während `saved` aus ist).
    if (!saved) return undefined;
    if (haptic) successFeedback();
    if (reduce) return undefined;
    ring.value = 0;
    mark.value = 0;
    ring.value = withTiming(1, { duration: motion.mid, easing: ease });
    mark.value = withDelay(motion.fast, withTiming(1, { duration: motion.mid, easing: ease }));
    return () => {
      // Abgebrochen (nächster Anstoß, Baustein weg): der Haken steht ganz da, nicht halb gezeichnet.
      cancelAnimation(ring);
      cancelAnimation(mark);
      ring.value = 1;
      mark.value = 1;
    };
  });

  const ringStyle = useAnimatedStyle(() => ({ opacity: ring.value, transform: [{ scale: 0.6 + 0.4 * ring.value }] }));
  const markProps = useAnimatedProps(() => ({ strokeDashoffset: MARK_LENGTH * (1 - mark.value) }));
  // Die Live-Region steht immer (auch ohne Haken): Android sagt eine Region, die erst mit dem Haken entsteht, oft
  // nicht an - so wird „Gespeichert“ verlässlich vorgelesen, sobald der Haken erscheint.
  return (
    <View accessibilityLiveRegion="polite">
      {saved ? (
        <View accessible accessibilityRole="text" accessibilityLabel={label} testID={testID}>
          <Animated.View style={ringStyle}>
            <Svg width={size} height={size} viewBox="0 0 24 24" fill="none">
              <Circle cx={12} cy={12} r={10} stroke={color} strokeWidth={1.5} opacity={0.45} />
              <AnimatedPath d="M7.5 12.5l3 3 6-6.5" stroke={color} strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" strokeDasharray={MARK_LENGTH} animatedProps={markProps} />
            </Svg>
          </Animated.View>
        </View>
      ) : null}
    </View>
  );
}
