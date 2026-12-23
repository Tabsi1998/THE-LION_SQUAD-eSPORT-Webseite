import { useReplay, replayState } from "./useReplay";

// Baustein „Like springt“ (#1680): legt sich um Herz, Daumen oder Zähler und federt einmal (118 %), wenn `active` auf
// an springt - beim Zurücknehmen nicht. Die Farbe des Zustands setzt der Inhalt selbst; „Bewegung reduzieren“: nur
// dieser Farbwechsel, kein Sprung.

export function LikePop({ as: Tag = "span", active = false, className = "", children, ...rest }) {
  const round = useReplay(active);
  return (
    <Tag className={`tls-like-pop ${className}`.trim()} data-pop={active ? replayState(round) : undefined} {...rest}>
      {children}
    </Tag>
  );
}
