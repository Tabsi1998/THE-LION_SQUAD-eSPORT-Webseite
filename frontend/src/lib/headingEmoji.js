// Emoji am Anfang eines Zwischentitels (#1346, Lesetext #1308): „## 🚀 Noch mehr Highlights“ → „## Noch mehr Highlights“.
// Gilt beim Anzeigen überall, wo Text aus der Verwaltung als Lesetext steht (RichContent, Beschreibungen von Event,
// Turnier und Fast Lap, Regeln von Turnier und Saison) - gespeichert bleibt der Text, wie die Redaktion ihn geschrieben
// hat; der Editor zeigt einen Hinweis (MarkdownEditor). Emojis im Fließtext und mitten im Titel bleiben stehen.
// Ziffern und „#“ zählen in Unicode auch als Emoji-Bausteine - deshalb nur Bildzeichen, Hautton, Verbinder und Flaggen.
// ©, ® und ™ sind in Unicode auch Bildzeichen, im Text aber Zeichen („## © 2025 Lion Squad“) - sie zählen nur als Emoji,
// wenn die Emoji-Darstellung (U+FE0F) folgt. Flaggen von England, Schottland und Wales bestehen aus der schwarzen Fahne
// und unsichtbaren Tag-Zeichen (U+E0020 bis U+E007F) - die fallen mit weg.
// Ein Titel nur aus Emojis bleibt, wie er ist - sonst stünde eine leere Überschrift da.
const PICTO = String.raw`(?:(?![\u00a9\u00ae\u2122])\p{Extended_Pictographic}|[\u00a9\u00ae\u2122]\ufe0f)`;
const EMOJI = String.raw`(?:${PICTO}|\p{Regional_Indicator})`;
const JOINER = String.raw`(?:\p{Emoji_Modifier}|\u200d|\ufe0f|\u20e3|[\u{E0020}-\u{E007F}])`;
const EMOJI_RUN = String.raw`${EMOJI}(?:${EMOJI}|${JOINER}|[ \t])*`;
// Danach muss echter Text folgen (kein weiteres Emoji, kein Baustein, kein Leerraum).
const TEXT_AFTER = String.raw`(?!\s|${EMOJI}|${JOINER})(?=.)`;
const HEADING_EMOJI = new RegExp(String.raw`^(#{1,6}[ \t]+)${EMOJI_RUN}${TEXT_AFTER}`, "gmu");
const HEADING_EMOJI_TEST = new RegExp(String.raw`^#{1,6}[ \t]+${EMOJI_RUN}${TEXT_AFTER}`, "mu");

export function stripHeadingEmoji(markdown) {
  return String(markdown || "").replace(HEADING_EMOJI, (_match, hashes) => hashes);
}

/** Beginnt ein Zwischentitel mit einem Emoji? Dann zeigt der Editor den Hinweis, dass es auf der Seite wegfällt. */
export function hasHeadingEmoji(markdown) {
  return HEADING_EMOJI_TEST.test(String(markdown || ""));
}
