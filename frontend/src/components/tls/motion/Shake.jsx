import { useReplay, replayState } from "./useReplay";

// Baustein „Fehler schüttelt“ (#1680): legt sich um ein Feld oder eine Zeile und schüttelt sie kurz (±4 px, 420 ms),
// sobald `trigger` einen neuen Fehler meldet (Meldungstext, Fehlerzähler). Fällt der Fehler weg (leer), passiert
// nichts. Die rote Umrandung setzt das Feld selbst - mit „Bewegung reduzieren“ bleibt nur sie, ohne Schütteln.

export function Shake({ as: Tag = "div", trigger, className = "", children, ...rest }) {
  const round = useReplay(trigger || null);
  return (
    <Tag className={`tls-shake ${className}`.trim()} data-shake={trigger ? replayState(round) : undefined} {...rest}>
      {children}
    </Tag>
  );
}
