import { forwardRef } from "react";

// Drei Kartenarten (#1310): höchstens eine Ebene Rahmen. Aussehen in styles/system.css (Kartenarten), Bewegung des
// Rahmens in index.css (.tls-card, #1071). Innen trennen Linien (`divide-y divide-white/10`) oder Abstand - nie eine
// zweite Fläche mit Rahmen. Die Bühne gibt es höchstens einmal je Bildschirm (e2e/kasten-im-kasten.spec.js zählt mit).

const join = (...parts) => parts.filter(Boolean).join(" ");

/** Grundklassen des Rahmens - für Stellen, die (noch) kein `FrameCard` nutzen können. */
export const FRAME_CLASSES = "tls-card rounded-sm border border-white/10 bg-surface-1";

/**
 * Fläche ohne Rahmen für Listen und Inhalte. Hebt sich nicht und trägt deshalb nie `tls-card` - die Karten-Deko der
 * Saisons bleibt an Karten, die sich heben (seasons/cardLift.js).
 * @param {import("react").ElementType} [as]  Element, Standard `div` (auch `section`, `ul`)
 * @param {boolean} [stage]  Bühne: Verlauf für das Wichtigste, höchstens eine je Bildschirm
 */
export const Surface = forwardRef(function Surface({ as: Tag = "div", stage = false, className = "", ...rest }, ref) {
  return <Tag ref={ref} className={join("tls-surface", stage && "tls-surface--stage", className)} {...rest} />;
});

/**
 * Rahmen für alles, was man anklicken kann: 1 px Rahmen, hebt sich unter der Maus (tls-card). Für Links `as={Link}`
 * mit `to`, für Knöpfe lieber `tls-btn` - eine Karte ist eine Fläche zum Öffnen, kein Schalter.
 * @param {import("react").ElementType} [as]  Element, Standard `div`
 * @param {"gold"|"purple"} [accent]  Akzent beim Anheben (sonst Vereinsblau)
 * @param {boolean} [stage]  Bühne: Verlauf für das Wichtigste, höchstens eine je Bildschirm
 */
export const FrameCard = forwardRef(function FrameCard({ as: Tag = "div", accent, stage = false, className = "", ...rest }, ref) {
  return (
    <Tag
      ref={ref}
      className={join(FRAME_CLASSES, accent && `tls-card--${accent}`, stage && "tls-card--stage", className)}
      {...rest}
    />
  );
});
