// Mikro-Bewegung der App (#1969) - dieselben Bausteine wie im Web (frontend/src/components/tls/motion), mit Reanimated.
// Mikro-Rückmeldung (#1680): SavedCheck, LikePop, Shake, dazu Vibration leicht/Erfolg/Fehler (tap-, success-, errorFeedback).
// Werte: theme.micro bzw. lib/motion.ts MICRO. „Bewegung reduzieren“ gilt sofort (useReduceMotion).
export { CountUp } from "./CountUp";
export { Glow, glowSequence, type GlowTone } from "./Glow";
export { LIKE_POP_SCALE, LikePop } from "./LikePop";
export { errorFeedback, Press, selectFeedback, successFeedback, switchFeedback, tapFeedback } from "./Press";
export { Pulse, type PulseTone } from "./Pulse";
export { SavedCheck } from "./SavedCheck";
export { SHAKE_PX, Shake } from "./Shake";
export { StaggerIn, staggerInDelay } from "./StaggerIn";
export { useReduceMotion } from "./useReduceMotion";
