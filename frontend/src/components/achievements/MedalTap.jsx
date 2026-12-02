import { useRef } from "react";
import { canPlayTap, playAchievementTap, tapLabel } from "./tap";
import "./medal-tap.css";

// Antipp-Fläche um eine Medaille (#2763): ein echter Button (Tab, Enter, Leertaste), mindestens 44 px, „<Name> feiern“ (Plaketten: „antippen“).
// Offene Stufen und ungefundene Geheime bleiben ein stilles <span>. Wer die Medaille beim Antippen um mehr als SLOP px
// verschiebt (Ziehen zum Sortieren im Panel „Angeheftet“), feiert nicht - Antippen und Ziehen bleiben getrennt.
// `suppress()` lässt den Aufrufer zusätzlich sperren, etwa solange eine Karte gezogen wird.

export const SLOP = 8;

export function MedalTap({ award, children, className = "", testId, suppress = null, label }) {
  const start = useRef(null);
  if (!canPlayTap(award)) {
    return <span className={`tls-medal-tap ${className}`} data-testid={testId} data-still="true">{children}</span>;
  }
  const name = award?.name || "Medaille";
  return (
    <button
      type="button"
      className={`tls-medal-tap ${className}`}
      aria-label={label || tapLabel(award, name)}
      data-testid={testId}
      onPointerDown={(event) => { start.current = { x: event.clientX, y: event.clientY }; }}
      // Bricht der Browser den Zeiger ab (Scrollen am Handy), zählt dieser Start nicht mehr.
      onPointerCancel={() => { start.current = null; }}
      onClick={(event) => {
        const from = start.current;
        start.current = null;
        // Tastatur (detail 0) feiert immer; mit Zeiger nur, wenn er dabei nicht gezogen hat.
        const moved = event.detail !== 0 && from && Math.hypot(event.clientX - from.x, event.clientY - from.y) > SLOP;
        if (moved || suppress?.()) return;
        playAchievementTap(event.currentTarget, award);
      }}
    >
      {children}
    </button>
  );
}
