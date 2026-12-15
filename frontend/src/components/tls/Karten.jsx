import { forwardRef } from "react";

// Drei Kartenarten (#1310): höchstens eine Ebene Rahmen. Innen trennen Linien (`divide-y divide-white/10`,
// `border-t border-white/10`) oder Abstand - nie eine zweite Fläche mit Rahmen.
//   Fläche  tls-surface   ohne Rahmen, Fläche 2, hebt sich nicht - Listen, Inhalte
//   Rahmen  tls-card      1 px Rahmen, hebt sich unter der Maus (#1071, index.css) - alles zum Anklicken
//   Bühne   --stage       Verlauf aus dem Vereinsblau, höchstens eine je Seite (e2e/kasten-im-kasten.spec.js zählt mit)
// Das Aussehen kommt nur aus Tailwind-Klassen, die es im Start-CSS schon gibt: Das Start-CSS liegt an seiner Grenze
// (frontend/PERFORMANCE_BUDGETS.md). `tls-surface`, `tls-surface--stage` und `tls-card--stage` sind Kennzeichen ohne
// eigene Regeln - für den Wächter und die Saison-Deko. Farben nur über die Flächen-Stufen (`bg-surface-*`), damit die
// Markenlinie (#2784) sie an einer Stelle umstellt.

const join = (...parts) => parts.filter(Boolean).join(" ");

/** Grundklassen des Rahmens - für Stellen, die (noch) kein `FrameCard` nutzen können. */
export const FRAME_CLASSES = "tls-card rounded-sm border border-white/10 bg-surface-1";
/** Grundklassen der Fläche. */
export const SURFACE_CLASSES = "tls-surface rounded-sm bg-surface-2";
/** Verlauf der Bühne - liegt über der Flächenfarbe. */
export const STAGE_CLASSES = "bg-gradient-to-br from-brand/15 to-transparent";

/**
 * Fläche ohne Rahmen für Listen und Inhalte. Hebt sich nicht und trägt deshalb nie `tls-card` - die Karten-Deko der
 * Saisons bleibt an Karten, die sich heben (seasons/cardLift.js).
 * @param {import("react").ElementType} [as]  Element, Standard `div` (auch `section`, `ul`)
 * @param {boolean} [stage]  Bühne: Verlauf für das Wichtigste, höchstens eine je Seite
 */
export const Surface = forwardRef(function Surface({ as: Tag = "div", stage = false, className = "", ...rest }, ref) {
  return <Tag ref={ref} className={join(SURFACE_CLASSES, stage && `tls-surface--stage ${STAGE_CLASSES}`, className)} {...rest} />;
});

/**
 * Rahmen für alles, was man anklicken kann: 1 px Rahmen, hebt sich unter der Maus (tls-card). Für Links `as={Link}`
 * mit `to`, für Knöpfe lieber `tls-btn` - eine Karte ist eine Fläche zum Öffnen, kein Schalter.
 * @param {import("react").ElementType} [as]  Element, Standard `div`
 * @param {"gold"|"purple"} [accent]  Akzent beim Anheben (sonst Vereinsblau)
 * @param {boolean} [stage]  Bühne: Verlauf für das Wichtigste, höchstens eine je Seite
 */
export const FrameCard = forwardRef(function FrameCard({ as: Tag = "div", accent, stage = false, className = "", ...rest }, ref) {
  return (
    <Tag
      ref={ref}
      className={join(FRAME_CLASSES, accent && `tls-card--${accent}`, stage && `tls-card--stage ${STAGE_CLASSES}`, className)}
      {...rest}
    />
  );
});
