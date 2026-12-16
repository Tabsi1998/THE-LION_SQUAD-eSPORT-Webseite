// „Was ist neu“ für Mitglieder (#3056): die neueste freigegebene Update-Notiz aus der Verwaltung. Angemeldete sehen
// sie einmal als Karte auf dem Dashboard, bis sie „Gelesen“ tippen; gemerkt wird das im Browser je Notiz. Lädt die
// Seite eine neue Version selbst (#3024), erscheint die Karte danach - sie hängt an der Notiz, nicht am Neuladen.

export const MEMBER_UPDATE_SEEN_KEY = "tls-member-update-seen";
// Eine alte Notiz soll niemanden mehr überraschen, der lange nicht da war.
export const MEMBER_UPDATE_MAX_AGE_DAYS = 30;
export const SENTENCES_MIN = 2;
export const SENTENCES_MAX = 5;
export const TEXT_MAX = 700;

function storage(win) {
  try {
    return win?.localStorage || null;
  } catch {
    return null;
  }
}

export function seenUpdateId(win = typeof window === "undefined" ? null : window) {
  const store = storage(win);
  if (!store) return undefined;
  try {
    return store.getItem(MEMBER_UPDATE_SEEN_KEY);
  } catch {
    return undefined;
  }
}

export function markUpdateSeen(update, win = typeof window === "undefined" ? null : window) {
  const store = storage(win);
  if (!store || !update?.id) return;
  try {
    store.setItem(MEMBER_UPDATE_SEEN_KEY, String(update.id));
  } catch {
    // ohne Speicher verschwindet die Karte nur für diesen Besuch
  }
}

/** Karte zeigen? Nur eine freigegebene, nicht zu alte Notiz, die dieser Browser noch nicht als gelesen kennt. */
export function shouldShowUpdate(update, seenId, now = new Date()) {
  if (!update?.id || !String(update.text || "").trim()) return false;
  if (seenId === undefined) return false; // ohne Browser-Speicher käme sie bei jedem Besuch wieder
  if (seenId === String(update.id)) return false;
  const published = Date.parse(update.published_at || "");
  if (!Number.isFinite(published)) return false;
  return now.getTime() - published <= MEMBER_UPDATE_MAX_AGE_DAYS * 24 * 60 * 60 * 1000;
}

/** Sätze grob zählen - für den Hinweis „2–5 Sätze“ beim Schreiben. Abkürzungen wie „z. B.“ zählen nicht als Satzende. */
export function sentenceCount(text) {
  const clean = String(text || "")
    .replace(/\b(z|u|d|bzw|ca|usw|etc|inkl|Nr|v)\.(\s?[a-zäöü]\.)?/gi, "$1")
    .replace(/(\d)\.(\d)/g, "$1$2")
    .trim();
  if (!clean) return 0;
  return clean.split(/[.!?…]+(?:\s+|$)/).filter((part) => part.trim()).length;
}

/** Der Hinweis unter dem Textfeld: wie viele Sätze, und ob das passt. */
export function sentenceHint(text) {
  const count = sentenceCount(text);
  const length = String(text || "").trim().length;
  const words = `${count} ${count === 1 ? "Satz" : "Sätze"} · ${length}/${TEXT_MAX} Zeichen`;
  if (length > TEXT_MAX) return { ok: false, text: `${words} – bitte kürzen.` };
  if (count < SENTENCES_MIN) return { ok: false, text: `${words} – mindestens ${SENTENCES_MIN} Sätze.` };
  if (count > SENTENCES_MAX) return { ok: false, text: `${words} – höchstens ${SENTENCES_MAX} Sätze.` };
  return { ok: true, text: words };
}

/** Absätze aus dem Text - Leerzeilen trennen sie. */
export function paragraphs(text) {
  return String(text || "").split(/\n\s*\n/).map((part) => part.trim()).filter(Boolean);
}
