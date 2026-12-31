import { motion } from "../theme";
import { stackTransition, tabTransition } from "./transitions";

// Flüssige Seitenübergänge (#1678): Dauern aus den gemeinsamen Tokens, „Bewegung reduzieren“ schlicht.

test("Stapel: Unterseite gleitet herein, mit reduzierter Bewegung nur kurzes Überblenden", () => {
  expect(stackTransition(false)).toEqual({ animation: "slide_from_right", animationDuration: motion.slow });
  expect(stackTransition(true)).toEqual({ animation: "fade", animationDuration: motion.fast });
});

test("Tabs: gleiten mit der gemeinsamen Dauer, mit reduzierter Bewegung sofort", () => {
  const glide = tabTransition(false);
  expect(glide.animation).toBe("shift");
  expect(glide.transitionSpec).toMatchObject({ animation: "timing", config: { duration: motion.mid } });
  expect(typeof (glide.transitionSpec as { config: { easing?: unknown } }).config.easing).toBe("function");
  expect(tabTransition(true)).toEqual({ animation: "none" });
});
