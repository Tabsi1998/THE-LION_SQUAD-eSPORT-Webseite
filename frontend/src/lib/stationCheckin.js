// Selbst-Check-in an der Station per QR (#1654): was die Seite hinter dem QR-Code sagt. Den Stand rechnet der Server
// (POST/GET /tournaments/{id}/station-checkin/{station}) - hier nur die Worte und wann leise vibriert wird.

export const STATION_CHECKIN_POLL_MS = 4000;

export function stationCheckinPath(slug, stationId) {
  return `/tournaments/${encodeURIComponent(slug)}/station-checkin/${encodeURIComponent(stationId)}`;
}

export function checkinHeadline(view) {
  if (!view) return "";
  if (view.state === "running") return "Das Spiel läuft – viel Erfolg!";
  if (view.state !== "called" || !view.mine) return "An dieser Station ist gerade nicht dein Spiel aufgerufen.";
  const waiting = (view.lineup || []).filter((row) => !row.appeared).length;
  if (!waiting) return "Alle sind da – es geht los.";
  return waiting === 1 ? "Du bist angetreten. Es fehlt noch 1." : `Du bist angetreten. Es fehlen noch ${waiting}.`;
}

// Weiter nachfragen, solange der Aufruf läuft - danach steht der Stand fest.
export function keepPolling(view) {
  return Boolean(view && view.state === "called" && view.mine);
}

// Leichte Vibration beim Haken und beim Start - nur mit Bewegung und nur, wo das Gerät es kann.
export function softBuzz(nav = typeof navigator === "undefined" ? null : navigator, allowed = true, pattern = 30) {
  if (!allowed || !nav || typeof nav.vibrate !== "function") return false;
  try {
    return nav.vibrate(pattern) !== false;
  } catch {
    return false;
  }
}
