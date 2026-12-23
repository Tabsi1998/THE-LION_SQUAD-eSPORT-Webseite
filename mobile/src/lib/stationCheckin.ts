// Selbst-Check-in an der Station per QR (#1654) - wie frontend/src/lib/stationCheckin.js. Den Stand rechnet der Server
// (POST/GET /tournaments/{id}/station-checkin/{station}); hier nur die Worte und wann weiter nachgefragt wird.

export const STATION_CHECKIN_POLL_MS = 4000;

export type CheckinRow = { registration_id: string; name: string; appeared: boolean; own?: boolean };
export type CheckinView = {
  state: "idle" | "called" | "running";
  mine: boolean;
  station_text?: string;
  match_id?: string | null;
  tournament?: { id: string; slug?: string | null; title?: string | null };
  lineup?: CheckinRow[];
  started?: boolean;
};

export function checkinHeadline(view?: CheckinView | null): string {
  if (!view) return "";
  if (view.state === "running") return "Das Spiel läuft – viel Erfolg!";
  if (view.state !== "called" || !view.mine) return "An dieser Station ist gerade nicht dein Spiel aufgerufen.";
  const waiting = (view.lineup || []).filter((row) => !row.appeared).length;
  if (!waiting) return "Alle sind da – es geht los.";
  return waiting === 1 ? "Du bist angetreten. Es fehlt noch 1." : `Du bist angetreten. Es fehlen noch ${waiting}.`;
}

export function keepPolling(view?: CheckinView | null): boolean {
  return Boolean(view && view.state === "called" && view.mine);
}
