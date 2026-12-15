import { isSvgUpload } from "@/lib/svgLogo";

// Logo und Banner der Partner aus dem Vereinsmodul (#880): die Verwaltung zeigt, was die Website zeigt - auf dunklem
// Grund die dunkle Fassung aus Dolibarr, sonst die helle, sonst das hier hochgeladene Logo. Ein hier hochgeladenes
// SVG-Logo geht vor (#1952, wie services/sponsor_images.pick).

export function shownLogo(entry) {
  if (isSvgUpload(entry?.logo_url)) return entry.logo_url;
  const logo = entry?.dolibarr_images?.logo || {};
  return logo.dark?.url || logo.light?.url || entry?.logo_url || "";
}

const VARIANT_LABELS = { dark: "dunkel", light: "hell" };

function variants(list) {
  return (list || []).map((variant) => VARIANT_LABELS[variant] || variant).join(" und ");
}

// „Logo aus Dolibarr (dunkel und hell) · Banner aus Dolibarr (dunkel)“ - leer, wenn Dolibarr nichts liefert.
export function imageSourceText(summary) {
  const parts = [];
  if (summary?.logo?.variants?.length) parts.push(`Logo aus Dolibarr (${variants(summary.logo.variants)})`);
  // Gleiche Datei wie das Logo (TAB-548): der Server zeigt sie nicht als Banner, sonst stünde das Logo doppelt da.
  if (summary?.banner?.variants?.length) {
    const unused = summary.banner.shown === null ? " – gleich dem Logo, nicht gezeigt" : "";
    parts.push(`Banner aus Dolibarr (${variants(summary.banner.variants)})${unused}`);
  }
  return parts.join(" · ");
}

// Banner und Logo beide da (TAB-745): eine Sponsoren-Karte zeigt nur ein Bild - mit Banner nur das Banner. Die
// Verwaltung sagt das dazu, sonst sucht man das Logo auf der Website vergeblich.
export function bannerReplacesLogo(entry) {
  return Boolean(entry?.dolibarr_image_summary?.banner?.shown && shownLogo(entry));
}
