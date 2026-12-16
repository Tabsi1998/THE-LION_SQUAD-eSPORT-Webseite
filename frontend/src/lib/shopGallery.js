// Galerie der Shop-Produktseite (#1712, Rest): welche Bilder zur gewählten Farbe gehören, welches gerade groß steht
// und wohin die Lupe zeigt. Die Bilder liefert der Server (GET /api/shop/products/<slug> → `images`): nur freigegebene,
// nur für Leute, die das Produkt sehen dürfen, Titelbild zuerst, dann in der Reihenfolge aus dem Admin.

const VIEW_ORDER = ["front", "back"];

/**
 * Die Bilder für eine Farbe: die der Farbe und die ohne Farbe (etwa ein Foto mit allen Farben), in der Reihenfolge des
 * Servers. Hat die Farbe keine eigenen und es gibt keine neutralen, stehen alle Bilder da - mit `otherColor`, damit
 * die Seite „Abbildung in anderer Farbe“ sagen kann, statt gar nichts zu zeigen.
 */
export function galleryImages(images, color) {
  const all = (images || []).filter((image) => image && image.src);
  if (!color) return { images: all, otherColor: false };
  const matching = all.filter((image) => !image.color || image.color === color);
  if (matching.length) return { images: matching, otherColor: false };
  return { images: all, otherColor: all.length > 0 };
}

/** Welches Bild groß steht: dasselbe wie bisher, sonst dieselbe Ansicht (vorne bleibt vorne beim Farbwechsel), sonst das erste. */
export function pickActive(images, wanted = {}) {
  const list = images || [];
  if (!list.length) return null;
  return list.find((image) => wanted.id && image.id === wanted.id)
    || list.find((image) => wanted.view && image.view === wanted.view)
    || list[0];
}

/** Die Ansichten der Bilder, je einmal: vorne, hinten, dann der Rest in der Reihenfolge der Bilder. */
export function viewsOf(images) {
  const out = [];
  for (const image of images || []) {
    if (!image.view || out.some((entry) => entry.view === image.view)) continue;
    out.push({ view: image.view, label: image.view_label || image.view });
  }
  const rank = (view) => (VIEW_ORDER.includes(view) ? VIEW_ORDER.indexOf(view) : VIEW_ORDER.length);
  return out.map((entry, index) => ({ ...entry, index })).sort((a, b) => rank(a.view) - rank(b.view) || a.index - b.index)
    .map(({ view, label }) => ({ view, label }));
}

/** Weiterblättern mit Umlauf; leer bleibt -1. */
export function stepIndex(index, delta, length) {
  if (!length) return -1;
  return (((index + delta) % length) + length) % length;
}

/** Was eine Taste in der Galerie tut - Pfeile blättern, Pos1/Ende springen, alles andere gehört dem Browser. */
export function galleryKey(key) {
  return { ArrowLeft: "prev", ArrowRight: "next", Home: "first", End: "last" }[key] || null;
}

/**
 * Wohin die Lupe zeigt: der Punkt unter dem Zeiger in Prozent der Bildfläche (für `transform-origin`), begrenzt auf
 * 0 bis 100. Ohne Fläche (Tastatur) die Mitte.
 */
export function zoomOrigin(rect, x, y) {
  if (!rect || !rect.width || !rect.height || !Number.isFinite(x) || !Number.isFinite(y)) return { x: 50, y: 50 };
  const clamp = (value) => Math.max(0, Math.min(100, Math.round(value * 10) / 10));
  return { x: clamp(((x - rect.left) / rect.width) * 100), y: clamp(((y - rect.top) / rect.height) * 100) };
}

/** Der Alt-Text eines Bildes - der aus dem Admin, sonst Titel, Farbe und Ansicht (nie leer). */
export function imageAlt(image, title) {
  if (image?.alt && image.alt.trim()) return image.alt.trim();
  return [title || "Produkt", image?.color_label, image?.view_label].filter(Boolean).join(", ");
}
