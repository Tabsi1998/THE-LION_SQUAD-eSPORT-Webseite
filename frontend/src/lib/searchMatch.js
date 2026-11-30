// Suche (#1237): Treffer-Wörter fett und tolerant bei Umlauten - „Gebühr“, „Gebuehr“ und „Gebuhr“ zählen gleich.
// Zwei Schreibweisen wie im Server (backend/services/site_pages.py): Umlaute ausgeschrieben („ae“) und ohne Punkte („a“),
// beide klein und ohne Akzente. Jede Stelle der gefalteten Schreibweise kennt ihr Zeichen im Original - so wird genau
// das Original fett, auch wenn „ü“ in der Suche „ue“ hieß.

const UMLAUTE = { "ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss" };
const AKZENTE = /[̀-ͯ]/g;
export const SCHREIBWEISEN = ["aus", "ohne"];

function faltZeichen(zeichen, schreibweise) {
  const klein = zeichen.toLowerCase();
  if (klein === "ß") return "ss";
  if (schreibweise === "aus" && UMLAUTE[klein]) return UMLAUTE[klein];
  return klein.normalize("NFD").replace(AKZENTE, "");
}

/** Text gefaltet, dazu je gefaltete Stelle die Stelle im (NFC-)Original. */
export function falten(text, schreibweise = "aus") {
  const original = String(text ?? "").normalize("NFC");
  let gefaltet = "";
  const stellen = [];
  for (let index = 0; index < original.length; index += 1) {
    const teil = faltZeichen(original[index], schreibweise);
    gefaltet += teil;
    for (let i = 0; i < teil.length; i += 1) stellen.push(index);
  }
  return { original, gefaltet, stellen };
}

/** Wörter (Buchstaben und Ziffern) eines Texts in einer Schreibweise. */
export function woerter(text, schreibweise = "aus") {
  return falten(text, schreibweise).gefaltet.split(/[^a-z0-9]+/).filter(Boolean);
}

/** Suchwörter ab zwei Zeichen, je Schreibweise. */
export function suchWoerter(anfrage) {
  return Object.fromEntries(SCHREIBWEISEN.map((art) => [art, woerter(anfrage, art).filter((wort) => wort.length >= 2)]));
}

/**
 * Text in Stücke zerlegt: `{ text, treffer }`. Fett wird jede Stelle, an der ein Suchwort steht (in einer der beiden
 * Schreibweisen). Ohne Treffer ein einziges Stück.
 * `wortanfang`: nur dort, wo ein Wort beginnt - für Seiten und Antworten, die der Server bzw. die Website nach
 * Wortanfängen findet. Treffer des Servers (Suche auch mitten im Wort) lassen es weg.
 */
export function hervorheben(text, anfrage, { wortanfang = false } = {}) {
  const suche = suchWoerter(anfrage);
  const original = String(text ?? "").normalize("NFC");
  if (!original || !SCHREIBWEISEN.some((art) => suche[art].length)) return [{ text: original, treffer: false }];
  const fett = new Array(original.length).fill(false);
  for (const art of SCHREIBWEISEN) {
    const { gefaltet, stellen } = falten(original, art);
    for (const wort of suche[art]) {
      let von = gefaltet.indexOf(wort);
      while (von !== -1) {
        const bis = von + wort.length - 1;
        const amAnfang = von === 0 || !/[a-z0-9]/.test(gefaltet[von - 1]);
        if (!wortanfang || amAnfang) for (let i = stellen[von]; i <= stellen[bis]; i += 1) fett[i] = true;
        von = gefaltet.indexOf(wort, von + 1);
      }
    }
  }
  const stuecke = [];
  for (let i = 0; i < original.length; i += 1) {
    const letztes = stuecke[stuecke.length - 1];
    if (letztes && letztes.treffer === fett[i]) letztes.text += original[i];
    else stuecke.push({ text: original[i], treffer: fett[i] });
  }
  return stuecke;
}

function wortPunkte(nadel, titel, rest) {
  let beste = 0;
  for (const art of SCHREIBWEISEN) {
    const wort = nadel[art];
    if (!wort) continue;
    for (const [liste, ganz, anfang] of [[titel[art], 6, 4], [rest[art], 3, 2]]) {
      for (const kandidat of liste) {
        if (kandidat === wort) beste = Math.max(beste, ganz);
        else if (kandidat.startsWith(wort)) beste = Math.max(beste, anfang);
      }
    }
  }
  return beste;
}

/**
 * Punkte wie im Server (site_pages.score): jedes Suchwort muss ein Wortanfang in Titel oder Rest sein, Titel zählt mehr.
 * 0 heißt kein Treffer.
 */
export function punkte(anfrage, titel, rest = "") {
  const aus = woerter(anfrage, "aus");
  const ohne = woerter(anfrage, "ohne");
  const nadeln = aus.map((wort, i) => ({ aus: wort, ohne: ohne[i] })).filter((nadel) => nadel.aus.length >= 2);
  if (!nadeln.length) return 0;
  const titelWoerter = { aus: woerter(titel, "aus"), ohne: woerter(titel, "ohne") };
  const restWoerter = { aus: woerter(rest, "aus"), ohne: woerter(rest, "ohne") };
  let summe = 0;
  for (const nadel of nadeln) {
    const wert = wortPunkte(nadel, titelWoerter, restWoerter);
    if (!wert) return 0;
    summe += wert;
  }
  if (aus.join(" ") === titelWoerter.aus.join(" ")) summe += 10;
  return summe;
}
