import { useState } from "react";

const sameKey = (a, b) => (Array.isArray(a) && Array.isArray(b)
  ? a.length === b.length && a.every((value, index) => Object.is(value, b[index]))
  : Object.is(a, b));

// Hält einen Wert fest, solange `key` gleich bleibt (ein Wert oder eine Liste wie bei useMemo); ein neuer Schlüssel
// rechnet ihn mit `compute` neu. Anders als useMemo darf `compute` dabei Werte lesen, die nicht im Schlüssel stehen - sie
// gelten mit dem Stand beim Neurechnen. Ersetzt das Muster „Ref beim Rendern lesen und überschreiben“, das die
// React-Compiler-Regel `refs` verbietet (#3188): Der Wert steht im State und wird beim Rendern nachgezogen
// (https://react.dev/reference/react/useState#storing-information-from-previous-renders).
export function useHeld(key, compute) {
  const [held, setHeld] = useState(() => ({ key, value: compute() }));
  if (sameKey(held.key, key)) return held.value;
  const next = { key, value: compute() };
  setHeld(next);
  return next.value;
}
