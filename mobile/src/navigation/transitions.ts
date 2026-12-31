import type { BottomTabNavigationOptions } from "@react-navigation/bottom-tabs";
import type { NativeStackNavigationOptions } from "@react-navigation/native-stack";
import { motionEasing } from "../lib/motion";
import { motion } from "../theme";

// Flüssige Seitenübergänge in der App (#1678): dieselben Dauern und dieselbe Kurve wie im Web (theme.motion).
//
// Stapel: eine Unterseite gleitet von rechts herein, Zurück (Pfeil, Wischgeste, Taste) läuft dieselbe Bahn rückwärts -
// das macht der native Stapel selbst, auch wenn man mitten in der Geste abbricht. Tabs gleiten ein kurzes Stück
// („shift“) statt zu springen. Mit „Bewegung reduzieren“ blendet eine Unterseite nur kurz über, Tabs wechseln sofort.

type StackTransition = Pick<NativeStackNavigationOptions, "animation" | "animationDuration">;
type TabTransition = Pick<BottomTabNavigationOptions, "animation" | "transitionSpec">;

export function stackTransition(reduceMotion: boolean): StackTransition {
  if (reduceMotion) return { animation: "fade", animationDuration: motion.fast };
  return { animation: "slide_from_right", animationDuration: motion.slow };
}

export function tabTransition(reduceMotion: boolean): TabTransition {
  if (reduceMotion) return { animation: "none" };
  return { animation: "shift", transitionSpec: { animation: "timing", config: { duration: motion.mid, easing: motionEasing } } };
}
