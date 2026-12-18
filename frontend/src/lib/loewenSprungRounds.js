// Löwen-Sprung, Teil 2 (#3018): Das Spiel im Rahmen der 404-Seite meldet Rundenstart und Rundenende per postMessage. Für
// angemeldete Mitglieder holt die Seite zum Start ein Startzeichen vom Server und schickt am Ende Punkte, Münzen und
// Spieldauer zurück - der Server prüft und vergibt „Verirrt, aber flink“. Unter der Schwelle geht keine Anfrage hinaus.

export const MESSAGE_TYPE = "loewen-sprung";
export const START_PATH = "/spiel/loewen-sprung/start";
export const END_PATH = "/spiel/loewen-sprung/ende";

/** Nur Nachrichten aus dem eigenen Rahmen und von der eigenen Herkunft zählen. */
export function isRoundMessage(event, frameWindow, origin) {
  return Boolean(
    event && frameWindow && event.source === frameWindow && event.origin === origin
    && event.data && typeof event.data === "object" && event.data.type === MESSAGE_TYPE,
  );
}

function number(value) {
  const parsed = Number(value);
  return Number.isFinite(parsed) && parsed >= 0 ? parsed : null;
}

/**
 * Hält die laufende Runde. `post(path, body)` liefert `{ data }` (wie `api.post`), `onAwarded(count)` feiert neue Stufen.
 * Fehler (Netz, Rate-Limit, abgelehnte Runde) bleiben still - das Spiel läuft einfach weiter.
 */
export function createRoundReporter({ post, onAwarded }) {
  let start = null;
  return async function handle(message) {
    if (message?.event === "start") {
      // Bewusst still: siehe oben - das Spiel läuft ohne Wertung weiter.
      start = post(START_PATH, {}).then((response) => response?.data || null).catch(() => null);
      return null;
    }
    if (message?.event !== "ende" || !start) return null;
    const pending = start;
    start = null;
    const round = await pending;
    const score = number(message.score);
    const coins = number(message.coins);
    const seconds = number(message.seconds);
    if (!round?.token || score === null || coins === null || seconds === null) return null;
    if (score < (Number(round.threshold) || 0)) return null;
    try {
      const { data } = await post(END_PATH, { token: round.token, score: Math.floor(score), coins: Math.floor(coins), seconds });
      const awarded = Number(data?.newly_awarded) || 0;
      if (awarded > 0) onAwarded?.(awarded);
      return data || null;
    } catch {
      return null;
    }
  };
}
