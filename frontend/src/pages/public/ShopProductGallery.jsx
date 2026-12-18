import { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, X, ZoomIn, ZoomOut } from "lucide-react";
import { LazyImg } from "@/components/tls/LazyImg";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { galleryImages, galleryKey, imageAlt, pickActive, stepIndex, viewsOf, zoomOrigin } from "@/lib/shopGallery";
import { STUDIO } from "@/lib/shopStorefront";

// Galerie der Shop-Produktseite (#1712, Rest): freigegebene Fotos und Mockups aus dem Admin (#1710). Die Farbwahl
// wechselt die Bilder, die Ansicht bleibt dabei (vorne bleibt vorne). Ein Klick vergrößert; in der Großansicht zoomt
// ein zweiter Klick auf den Punkt unter dem Zeiger. Pfeiltasten blättern, Escape schließt. Bewegung nur über
// --tls-motion-* (mit „Bewegung reduzieren“ springt die Lupe).

const MAIN_SIZES = "(min-width: 1024px) 40rem, 92vw";
// Die Lupe gleitet - über die festen Dauern, mit „Bewegung reduzieren“ 0.01ms. Bewusst nicht in index.css: das
// Start-CSS hat ein festes Budget, die Galerie lädt mit den Shop-Seiten nach.
const ZOOM_STYLE = { transition: "transform var(--tls-motion-mid) var(--tls-ease)" };

function Zoom({ images, index, title, onIndex, onClose }) {
  const image = images[index];
  const [zoom, setZoom] = useState({ on: false, x: 50, y: 50 });
  const container = useModalBehavior(true, onClose);
  const go = (delta) => { setZoom({ on: false, x: 50, y: 50 }); onIndex(stepIndex(index, delta, images.length)); };
  // Pfeile blättern, solange die Großansicht offen ist - wie in der Foto-Galerie am Fenster, nicht am Dialog.
  useEffect(() => {
    const handler = (event) => {
      const action = galleryKey(event.key);
      if (!action || images.length < 2) return;
      event.preventDefault();
      setZoom({ on: false, x: 50, y: 50 });
      if (action === "first") onIndex(0);
      else if (action === "last") onIndex(images.length - 1);
      else onIndex(stepIndex(index, action === "next" ? 1 : -1, images.length));
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, [images.length, index, onIndex]);
  const toggle = (event) => {
    const point = event?.clientX !== undefined && event.detail > 0
      ? zoomOrigin(event.currentTarget.getBoundingClientRect(), event.clientX, event.clientY) : { x: 50, y: 50 };
    setZoom((prev) => ({ on: !prev.on, ...point }));
  };
  const follow = (event) => {
    if (!zoom.on) return;
    setZoom({ on: true, ...zoomOrigin(event.currentTarget.getBoundingClientRect(), event.clientX, event.clientY) });
  };
  return (
    <div ref={container} role="dialog" aria-modal="true" aria-label={`${title} – Großansicht`}
      className="tls-lightbox fixed inset-0 z-50 flex items-center justify-center bg-black/95" data-testid="shop-gallery-zoom">
      <div className="absolute inset-0" onClick={onClose} aria-hidden="true" />
      <button type="button" onClick={onClose} aria-label="Schließen" data-testid="shop-gallery-close"
        className="tls-btn tls-btn--quiet absolute right-4 top-4 z-10 p-2"><X className="h-6 w-6" aria-hidden="true" /></button>
      {images.length > 1 ? (
        <>
          <button type="button" onClick={() => go(-1)} aria-label="Vorheriges Bild" className="tls-btn tls-btn--quiet absolute left-2 z-10 p-3"><ChevronLeft className="h-6 w-6" aria-hidden="true" /></button>
          <button type="button" onClick={() => go(1)} aria-label="Nächstes Bild" className="tls-btn tls-btn--quiet absolute right-2 z-10 p-3"><ChevronRight className="h-6 w-6" aria-hidden="true" /></button>
        </>
      ) : null}
      <button type="button" onClick={toggle} onMouseMove={follow} aria-pressed={zoom.on} data-testid="shop-gallery-zoom-toggle"
        aria-label={zoom.on ? "Verkleinern" : "Vergrößern"}
        className={`relative z-0 max-h-[86vh] max-w-[92vw] overflow-hidden ${zoom.on ? "cursor-zoom-out" : "cursor-zoom-in"}`}>
        <LazyImg key={image.id} src={image.src} srcSet={image.srcset} sizes="92vw" alt={imageAlt(image, title)} priority
          width={image.width || undefined} height={image.height || undefined} data-testid="shop-gallery-zoom-image"
          className={`tls-shop-zoom max-h-[86vh] max-w-[92vw] object-contain${zoom.on ? " is-zoomed" : ""}`}
          style={{ ...ZOOM_STYLE, transformOrigin: `${zoom.x}% ${zoom.y}%`, transform: zoom.on ? "scale(2.2)" : "none" }} />
      </button>
      <p className="absolute bottom-4 left-1/2 z-10 -translate-x-1/2 rounded-sm bg-black/60 px-4 py-2 tls-type-small text-white/85" aria-live="polite">
        {zoom.on ? <ZoomOut className="mr-2 inline h-4 w-4" aria-hidden="true" /> : <ZoomIn className="mr-2 inline h-4 w-4" aria-hidden="true" />}
        {[image.view_label, image.color_label].filter(Boolean).join(" · ") || "Bild"} · {index + 1} von {images.length}
      </p>
    </div>
  );
}

// Die Bilder aller Farben vorab laden (#3100), sobald der Browser Zeit hat - ein Farbwechsel tauscht dann sofort.
function preload(images) {
  const run = () => images.forEach((row) => {
    if (!row.src) return;
    const img = new Image();
    if (row.srcset) { img.sizes = MAIN_SIZES; img.srcset = row.srcset; }
    img.src = row.src;
  });
  if (typeof window.requestIdleCallback === "function") {
    const id = window.requestIdleCallback(run, { timeout: 2000 });
    return () => window.cancelIdleCallback?.(id);
  }
  const timer = window.setTimeout(run, 600);
  return () => window.clearTimeout(timer);
}

export function ShopProductGallery({ images, color, title }) {
  const [wanted, setWanted] = useState({ id: null, view: null });
  const [zoomIndex, setZoomIndex] = useState(-1);
  const thumbs = useRef(null);
  useEffect(() => (images?.length > 1 ? preload(images) : undefined), [images]);
  const { images: shown, otherColor } = galleryImages(images, color);
  const active = pickActive(shown, wanted);
  if (!active) return null;
  const index = shown.indexOf(active);
  const views = viewsOf(shown);
  const choose = (image) => setWanted({ id: image.id, view: image.view || null });

  const onThumbKey = (event) => {
    const action = galleryKey(event.key);
    if (!action || shown.length < 2) return;
    event.preventDefault();
    const next = action === "first" ? 0 : action === "last" ? shown.length - 1 : stepIndex(index, action === "next" ? 1 : -1, shown.length);
    choose(shown[next]);
    thumbs.current?.querySelectorAll("button")[next]?.focus();
  };

  return (
    // Aussehen nach dem Entwurf (#3100): Bild 4:5 auf hellem Studio-Grund, am PC die Vorschaubilder links daneben.
    <div className="flex flex-col-reverse gap-3 lg:flex-row lg:items-start" data-testid="shop-gallery">
      {shown.length > 1 ? (
        <div ref={thumbs} role="group" aria-label="Ansichten" className="flex flex-wrap gap-2 lg:grid lg:grid-cols-1" data-testid="shop-gallery-thumbs">
          {shown.map((image, position) => (
            <button key={image.id} type="button" onClick={() => choose(image)} onKeyDown={onThumbKey} aria-pressed={position === index}
              tabIndex={position === index ? 0 : -1} data-testid={`shop-gallery-thumb-${image.view || position}`}
              aria-label={[image.view_label || `Bild ${position + 1}`, image.color_label].filter(Boolean).join(", ")}
              className="tls-shop-gallery__thumb flex w-20 flex-col items-center gap-1 rounded-sm border border-white/15 p-1 tls-type-small text-white/70 aria-pressed:border-brand aria-pressed:text-brand focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-brand">
              <span className="block w-full overflow-hidden rounded-sm" style={{ background: STUDIO }}>
                <LazyImg src={image.src} srcSet={image.srcset} sizes="96px" width={72} height={90} alt=""
                  className="w-full object-contain" style={{ aspectRatio: "4 / 5" }} />
              </span>
              <span aria-hidden="true" className="tls-wrap max-w-full text-center">{image.view_label || `Bild ${position + 1}`}</span>
            </button>
          ))}
        </div>
      ) : null}
      <div className="min-w-0 flex-1 space-y-3">
      <button type="button" onClick={() => setZoomIndex(index)} data-testid="shop-gallery-main"
        aria-label={`Vergrößern: ${imageAlt(active, title)}`}
        className="tls-shop-gallery__main group relative block w-full cursor-zoom-in overflow-hidden rounded-sm" style={{ background: STUDIO, aspectRatio: "4 / 5" }}>
        <LazyImg key={active.id} src={active.src} srcSet={active.srcset} sizes={MAIN_SIZES} alt={imageAlt(active, title)} priority
          width={active.width || undefined} height={active.height || undefined} data-testid="shop-gallery-image"
          className="h-full w-full object-contain" />
        <span aria-hidden="true" className="absolute bottom-3 right-3 inline-flex h-10 items-center gap-2 rounded-full bg-black/80 pl-3 pr-4 tls-type-small font-semibold text-white">
          <ZoomIn className="h-4 w-4" /> Zoom
        </span>
      </button>
      {otherColor ? <p className="tls-type-small text-white/60" data-testid="shop-gallery-other-color">Abbildung in anderer Farbe.</p> : null}
      {views.length > 1 ? (
        <p className="sr-only" aria-live="polite">{[active.view_label, active.color_label].filter(Boolean).join(", ")}</p>
      ) : null}
      </div>
      {zoomIndex >= 0 && shown[zoomIndex] ? (
        <Zoom images={shown} index={zoomIndex} title={title} onClose={() => setZoomIndex(-1)}
          onIndex={(next) => { setZoomIndex(next); choose(shown[next]); }} />
      ) : null}
    </div>
  );
}
