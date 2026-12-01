import { Fragment } from "react";
import { breakParts } from "@/lib/breakableName";

/**
 * Ein Name mit Umbruchstellen nach `_`, `.`, `-` und `@` (#1314, lib/breakableName.js): als <wbr> zwischen den Teilen,
 * ohne unsichtbares Zeichen im Text. Neben `nameWrapClass` (lib/headName.js) für Namen und @Benutzernamen in Karten
 * und Zeilen.
 */
export function BreakableName({ children }) {
  const parts = breakParts(children);
  return parts.map((part, index) => (
    // Die Teile stehen fest in dieser Reihenfolge - der Index ist hier der Schlüssel.
    <Fragment key={index}>{index ? <wbr /> : null}{part}</Fragment>
  ));
}

export default BreakableName;
