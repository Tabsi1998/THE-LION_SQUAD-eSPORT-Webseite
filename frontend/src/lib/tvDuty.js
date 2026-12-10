// TV „Wer ist gerade wo“ (#2635, Stufe 4, Teil 5): die Tafel zeigt je Bereich, wer gerade Dienst hat, wer Pause macht und wer
// als Nächstes kommt (pages/display/EventDutyTVPage.jsx). Bereiche stehen als Karten, höchstens sechs je Bild - mehr blättern
// ruhig. Je Liste höchstens vier Namen, der Rest als „+ 4 weitere“. Passt eine Karte trotzdem nicht (lange Namen, kleiner
// Bildschirm), misst die Seite nach und nimmt die nächste Stufe aus DUTY_FITS: weniger Namen je Liste, dann weniger Bereiche je
// Bild. Gekürzt wird nie.

export const DUTY_PER_PAGE = 6;
export const DUTY_SHOWN = 4;
export const DUTY_PAGE_MS = 12000;
export const DUTY_POLL_MS = 30000;

/** Die Stufen, von voll zu knapp: Bereiche je Bild und Namen je Liste. */
export const DUTY_FITS = Object.freeze([
  { perPage: 6, shown: 4 }, { perPage: 6, shown: 3 }, { perPage: 6, shown: 2 },
  { perPage: 4, shown: 3 }, { perPage: 4, shown: 2 }, { perPage: 3, shown: 2 },
  { perPage: 2, shown: 2 }, { perPage: 2, shown: 1 }, { perPage: 1, shown: 1 },
]);

/** Die Stufe mit dieser Nummer - außerhalb der Liste die nächste gültige. */
export function dutyFit(index) {
  return DUTY_FITS[Math.min(Math.max(0, index | 0), DUTY_FITS.length - 1)];
}

/** Die Bereiche auf Bilder verteilt - gleichmäßig, jeder genau einmal, in der Reihenfolge des Plans. */
export function dutyPages(areas, perPage = DUTY_PER_PAGE) {
  const list = Array.isArray(areas) ? areas : [];
  if (!list.length) return [];
  const count = Math.ceil(list.length / Math.max(1, perPage));
  const base = Math.floor(list.length / count);
  const extra = list.length % count;
  const pages = [];
  let start = 0;
  for (let page = 0; page < count; page += 1) {
    const size = base + (page < extra ? 1 : 0);
    pages.push(list.slice(start, start + size));
    start += size;
  }
  return pages;
}

/** Spalten für so viele Karten: bis vier nebeneinander, fünf und sechs in zwei Reihen zu drei. */
export function dutyColumns(count) {
  if (count <= 4) return Math.max(1, count);
  return Math.ceil(count / 2);
}

/** Die ersten Namen einer Liste und wie viele danach nicht mehr stehen. */
export function shownPeople(people, limit = DUTY_SHOWN) {
  const list = Array.isArray(people) ? people : [];
  return { shown: list.slice(0, limit), more: Math.max(0, list.length - limit) };
}

/** Ob eine Karte zu voll ist: Sie selbst ragt über ihren Platz, oder die Namensliste läuft über ihren Teil hinaus - dann läge
 * sie unter der Zeile „Ansprechperson“ (TAB-353). */
export function dutyCardTight(card) {
  if (!card) return false;
  if (card.scrollHeight > card.clientHeight + 1) return true;
  const body = card.querySelector?.(".tv-duty__body");
  return Boolean(body && body.scrollHeight > body.clientHeight + 1);
}

/** Wann die Tafel wieder lädt: eine Sekunde nach der nächsten Änderung (Beginn oder Ende eines Blocks), spätestens nach 30 s. */
export function dutyReloadDelay(nextChangeAt, now = Date.now()) {
  const at = Date.parse(nextChangeAt || "");
  if (!Number.isFinite(at)) return DUTY_POLL_MS;
  return Math.min(DUTY_POLL_MS, Math.max(1000, at - now + 1000));
}
