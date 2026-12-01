// Umbruchstellen in Namen (#1314, Review Stufe 2): Benutzer- und Spielernamen wie „xX_Nebelwolf_Xx.Rudel“ oder
// „@aleksandra_wisniewska_kowalczyk“ sind keine Wörter aus dem Wörterbuch - der Browser trennt sie nicht und bräche sie in
// einer schmalen Spalte mitten im Teil („…Xx.Rud / el“). Erlaubt ist ein Umbruch direkt nach `_`, `.`, `-` und `@`;
// die Stellen setzt <BreakableName> als <wbr> - kein unsichtbares Zeichen im Text, Kopieren und Suchen bleiben sauber.
// Wie bei den Ranglisten-Namen (StandingsTable nameParts) bleibt ein Kürzel beisammen („e.V.“, „@a“): getrennt wird
// erst nach mindestens zwei Zeichen, nie am Ende und nie neben einem Leerzeichen.

export const NAME_BREAKS = Object.freeze(["_", ".", "-", "@"]);

/** Die Teile eines Namens, nach denen umgebrochen werden darf - zusammengesetzt ergeben sie genau den Namen. */
export function breakParts(name) {
  const text = String(name ?? "");
  const parts = [];
  let start = 0;
  let run = 0;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (char === " ") {
      run = 0;
      continue;
    }
    if (NAME_BREAKS.includes(char) && run >= 2 && index < text.length - 1 && text[index + 1] !== " ") {
      parts.push(text.slice(start, index + 1));
      start = index + 1;
      run = 0;
      continue;
    }
    run += 1;
  }
  parts.push(text.slice(start));
  return parts;
}
