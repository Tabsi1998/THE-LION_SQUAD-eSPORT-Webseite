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

/** Link für einen QR-Code des Sponsors (#1955) - Flyer, Banner vor Ort, TV: ein Scan zählt unter „QR-Code“. Immer eine
 * volle Adresse, damit sie in jedem QR-Werkzeug funktioniert; ohne Kennung oder Website gibt es keinen. Archivierte
 * Sponsoren bekommen keinen: die Weiterleitung antwortet für sie mit 404, ein gedruckter Code liefe ins Leere. */
export function sponsorQrLink(sponsor, origin = typeof window !== "undefined" ? window.location.origin : "") {
  if (!String(sponsor?.id || "").trim() || sponsor?.is_active === false) return undefined;
  const href = sponsorHref(sponsor, "qr");
  if (!href) return undefined;
  return href.startsWith("/") ? `${String(origin || "").replace(/\/+$/, "")}${href}` : href;
}
