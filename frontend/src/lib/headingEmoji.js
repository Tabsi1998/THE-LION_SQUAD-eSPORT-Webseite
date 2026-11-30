// Emoji am Anfang eines Zwischentitels (#1346, Lesetext #1308): „## 🚀 Noch mehr Highlights“ → „## Noch mehr Highlights“.
// Gilt beim Anzeigen überall, wo Text aus der Verwaltung als Lesetext steht (RichContent, Beschreibungen von Event,
// Turnier und Fast Lap) - gespeichert bleibt der Text, wie die Redaktion ihn geschrieben hat; der Editor zeigt einen
// Hinweis (MarkdownEditor). Emojis im Fließtext und mitten im Titel bleiben stehen.
// Ziffern und „#“ zählen in Unicode auch als Emoji-Bausteine - deshalb nur Bildzeichen, Hautton, Verbinder und Flaggen.
// Ein Titel nur aus Emojis bleibt, wie er ist - sonst stünde eine leere Überschrift da.
const EMOJI = String.raw`(?:\p{Extended_Pictographic}|\p{Regional_Indicator})`;
const EMOJI_RUN = String.raw`${EMOJI}(?:\p{Extended_Pictographic}|\p{Emoji_Modifier}|‍|️|⃣|\p{Regional_Indicator}|[ \t])*`;
// Danach muss echter Text folgen (kein weiteres Emoji, kein Leerraum).
const TEXT_AFTER = String.raw`(?!\s|\p{Extended_Pictographic}|\p{Emoji_Modifier}|\p{Regional_Indicator}|‍|️|⃣)(?=.)`;
const HEADING_EMOJI = new RegExp(String.raw`^(#{1,6}[ \t]+)${EMOJI_RUN}${TEXT_AFTER}`, "gmu");
const HEADING_EMOJI_TEST = new RegExp(String.raw`^#{1,6}[ \t]+${EMOJI_RUN}${TEXT_AFTER}`, "mu");

export function stripHeadingEmoji(markdown) {
  return String(markdown || "").replace(HEADING_EMOJI, (_match, hashes) => hashes);
}

/** Beginnt ein Zwischentitel mit einem Emoji? Dann zeigt der Editor den Hinweis, dass es auf der Seite wegfällt. */
export function hasHeadingEmoji(markdown) {
  return HEADING_EMOJI_TEST.test(String(markdown || ""));
}
