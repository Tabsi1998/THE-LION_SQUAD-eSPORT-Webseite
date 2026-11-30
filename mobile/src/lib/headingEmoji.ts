// Emoji am Anfang eines Zwischentitels (#1346, Lesetext #1308) - dieselbe Regel wie im Web (frontend/src/lib/headingEmoji.js):
// „## 🚀 Noch mehr Highlights“ → „## Noch mehr Highlights“. Gilt beim Anzeigen von Lesetext (RichText, Beschreibungen) -
// gespeichert bleibt der Text, wie die Redaktion ihn geschrieben hat. Emojis im Fließtext und mitten im Titel bleiben.
// Ziffern und „#“ zählen in Unicode auch als Emoji-Bausteine - deshalb nur Bildzeichen, Hautton, Verbinder und Flaggen.
// ©, ® und ™ sind in Unicode auch Bildzeichen, im Text aber Zeichen („## © 2025 Lion Squad“) - sie zählen nur als Emoji,
// wenn die Emoji-Darstellung (U+FE0F) folgt. Flaggen von England, Schottland und Wales bestehen aus der schwarzen Fahne
// und unsichtbaren Tag-Zeichen (U+E0020 bis U+E007F) - die fallen mit weg. Ein Titel nur aus Emojis bleibt, wie er ist.
// Unsichtbare Zeichen stehen hier nur als Escapes, nie als Zeichen in der Quelle.
const PICTO = String.raw`(?:(?![\u00a9\u00ae\u2122])\p{Extended_Pictographic}|[\u00a9\u00ae\u2122]\ufe0f)`;
const EMOJI = String.raw`(?:${PICTO}|\p{Regional_Indicator})`;
const JOINER = String.raw`(?:\p{Emoji_Modifier}|\u200d|\ufe0f|\u20e3|[\u{E0020}-\u{E007F}])`;
const EMOJI_RUN = String.raw`${EMOJI}(?:${EMOJI}|${JOINER}|[ \t])*`;
// Danach muss echter Text folgen (kein weiteres Emoji, kein Baustein, kein Leerraum).
const TEXT_AFTER = String.raw`(?!\s|${EMOJI}|${JOINER})(?=.)`;
const HEADING_EMOJI = new RegExp(String.raw`^(#{1,6}[ \t]+)${EMOJI_RUN}${TEXT_AFTER}`, "gmu");

export function stripHeadingEmoji(markdown?: string | null): string {
  return String(markdown || "").replace(HEADING_EMOJI, (_match, hashes: string) => hashes);
}
