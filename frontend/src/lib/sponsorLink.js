import { API } from "./api";

// Klicks auf Sponsor-Logos zählen (#1955): der Link geht über die Weiterleitung der Website, die nur einen Tageszähler je
// Sponsor und Stelle erhöht (keine IP, kein Cookie) und sofort auf die hinterlegte Adresse weiterleitet.
export const SPONSOR_SOURCES = ["home", "footer", "tv", "sponsors-page", "former", "event", "banner", "app", "qr"];

export function sponsorHref(sponsor, source) {
  const link = String(sponsor?.link || "").trim();
  if (!link) return undefined;
  const id = String(sponsor?.id || "").trim();
  // Ohne Kennung (alte Daten) bleibt der direkte Link - lieber nicht zählen als den Klick verlieren.
  if (!id) return link;
  const where = SPONSOR_SOURCES.includes(source) ? source : "other";
  return `${API}/sponsors/${encodeURIComponent(id)}/besuch?quelle=${encodeURIComponent(where)}`;
}
