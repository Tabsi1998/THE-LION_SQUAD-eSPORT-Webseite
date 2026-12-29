import { API_URL } from "../config";

// Sponsorenstufen wie auf lionsquad.at/sponsors: Hauptsponsor volle Breite,
// Platin und Gold zu zweit, Silber zu dritt, Bronze zu viert (#244). Farben
// und Namen sind dieselben wie im Web (frontend/src/pages/public/SponsorsPage.jsx).

export type SponsorTierKey = "main" | "platinum" | "gold" | "silver" | "bronze";

// bannerHeight (#880): Banner aus dem Vereinsmodul oben in der Kachel - mit Banner rückt das Logo kleiner darunter.
export type SponsorTier = { key: SponsorTierKey; label: string; color: string; perRow: number; logoHeight: number; bannerHeight: number };

export const SPONSOR_TIERS: SponsorTier[] = [
  { key: "main", label: "Hauptsponsor", color: "#23AAE1", perRow: 1, logoHeight: 96, bannerHeight: 120 },
  { key: "platinum", label: "Platin", color: "#E5E4E2", perRow: 2, logoHeight: 72, bannerHeight: 72 },
  { key: "gold", label: "Gold", color: "#FFD700", perRow: 2, logoHeight: 72, bannerHeight: 72 },
  { key: "silver", label: "Silber", color: "#C0C0C0", perRow: 3, logoHeight: 56, bannerHeight: 52 },
  { key: "bronze", label: "Bronze", color: "#CD7F32", perRow: 4, logoHeight: 44, bannerHeight: 40 },
];

export function normalizeSponsorTier(value?: string | null): SponsorTierKey {
  const key = String(value || "").toLowerCase();
  return SPONSOR_TIERS.some((tier) => tier.key === key) ? (key as SponsorTierKey) : "bronze";
}

export function groupSponsorsByTier<T extends { tier?: string | null }>(items: T[]) {
  return SPONSOR_TIERS
    .map((tier) => ({ tier, items: items.filter((item) => normalizeSponsorTier(item.tier) === tier.key) }))
    .filter((group) => group.items.length > 0);
}

/**
 * Link einer Sponsor-Kachel (#1955): über die zählende Weiterleitung der Website mit Quelle „app“. Sie erhöht nur einen
 * Tageszähler je Sponsor und Quelle (keine IP, keine Kennung) und leitet sofort auf die Website des Sponsors. Ohne
 * Kennung, ohne http(s) oder ohne `link` (die Weiterleitung kennt nur `link`) bleibt der direkte Link - lieber nicht
 * zählen als den Klick verlieren.
 */
export function sponsorHref(sponsor?: { id?: string | null; url?: string | null; link?: string | null } | null): string {
  const link = String(sponsor?.link || "").trim();
  const raw = link || String(sponsor?.url || "").trim();
  if (!raw) return "";
  const id = String(sponsor?.id || "").trim();
  if (id && /^https?:\/\//i.test(link)) return `${API_URL}/sponsors/${encodeURIComponent(id)}/besuch?quelle=app`;
  return /^https?:\/\//i.test(raw) ? raw : `https://${raw}`;
}
