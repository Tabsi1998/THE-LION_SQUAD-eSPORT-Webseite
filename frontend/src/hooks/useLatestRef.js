import { useInsertionEffect, useRef } from "react";

// Ref, der immer den Wert des letzten Renderns trägt - für Rückrufe und Werte, die ein Effekt, ein Zeitgeber oder ein
// Handler liest, ohne dass sie ihn neu starten sollen. React-Compiler-Regel `refs` (#3188): `ref.current = wert` darf
// nicht beim Rendern stehen. Der Insertion-Effekt läuft nach dem Commit vor allen Layout- und normalen Effekten,
// also sehen diese wie vorher schon den neuen Wert.
export function useLatestRef(value) {
  const ref = useRef(value);
  useInsertionEffect(() => {
    ref.current = value;
  });
  return ref;
}
