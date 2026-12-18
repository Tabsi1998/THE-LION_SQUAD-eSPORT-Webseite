// Methoden des Router-Navigators (`push`, `replace`) überlagern (#3188), wie es ViewTransitions und navigationGuard tun.
// `wrappers` bekommt je Name die bisherige Methode und liefert die neue. Zurück kommt eine Funktion, die jede Methode
// wieder auf die alte setzt - aber nur, wenn inzwischen niemand eine weitere darübergelegt hat.
// Außerhalb der Komponente, weil der React-Compiler das Ändern eines Werts aus dem Kontext im Hook verbietet.
export function wrapNavigator(navigator, wrappers) {
  const restores = Object.entries(wrappers).map(([name, wrap]) => {
    const original = navigator[name];
    const wrapped = wrap(original);
    navigator[name] = wrapped;
    return () => {
      if (navigator[name] === wrapped) navigator[name] = original;
    };
  });
  return () => restores.forEach((restore) => restore());
}
