// Fortlaufende Nummer über Gruppen hinweg (#3188): für jede Gruppe die Nummer ihres ersten Eintrags. So zählt die
// Oberfläche über mehrere Listen weiter, ohne beim Rendern eine Variable hochzuzählen (React-Compiler-Regel
// `react-hooks/immutability`).
export function groupStarts(lengths, first = 0) {
  const starts = [];
  let next = first;
  for (const length of lengths) {
    starts.push(next);
    next += length;
  }
  return starts;
}
