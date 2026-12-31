import { useState } from "react";
import { motionAllowed } from "@/lib/motion";

// Anstoß für die Mikro-Rückmeldung (#1680): zählt die Runden eines Bausteins hoch, sobald sich `trigger` ändert - nie
// beim ersten Zeichnen, nie für einen leeren Wert (undefined, null, false, "": Fehler weg, Haken aus). Mit „Bewegung
// reduzieren“ bleibt es bei 0. Aus der Rundenzahl wird `data-…="on"` bzw. `"again"`: der Wechsel startet die
// CSS-Animation neu, auch wenn derselbe Fehler zweimal kommt (dann wechselt der Aufrufer `trigger`, etwa einen Zähler).
// `enabled` aus (etwa der Haken ist gerade nicht zu sehen): keine Runde, und die Zahl fällt auf 0 - so spielt nichts nach,
// wenn der Baustein später ohne neuen Anstoß wieder erscheint (wie in der App).
export function useReplay(trigger, enabled = true) {
  const [seen, setSeen] = useState(trigger);
  const [round, setRound] = useState(0);
  if (!Object.is(trigger, seen)) {
    setSeen(trigger);
    if (enabled && trigger !== undefined && trigger !== null && trigger !== false && trigger !== "" && motionAllowed()) setRound((count) => count + 1);
  }
  if (!enabled && round !== 0) setRound(0);
  return round;
}

/** Runde → Wert für das data-Attribut: nichts, "on", "again", "on" … */
export function replayState(round) {
  if (!round) return undefined;
  return round % 2 ? "on" : "again";
}
