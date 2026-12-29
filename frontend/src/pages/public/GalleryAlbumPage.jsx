import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { MOTION, motionAllowed } from "@/lib/motion";
import { flyTransform, inViewport } from "@/lib/galleryFly";
import { useModalBehavior } from "@/hooks/useModalBehavior";
import { Link, useParams } from "react-router-dom";
import { api, resolveMediaUrl } from "@/lib/api";
import { LazyImg } from "@/components/tls/LazyImg";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Breadcrumbs } from "@/components/tls/Breadcrumbs";
import { PublicLoadingState } from "@/components/tls/PublicLoadingState";
import { ExternalMediaNotice } from "@/components/tls/ExternalMediaNotice";
import { useCookieConsent } from "@/components/tls/CookieConsent";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useCanonicalSlugRedirect, useRequestSlug } from "@/hooks/useCanonicalSlugRedirect";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { seoTextPreview } from "@/lib/textPreview";
import { GALLERY_ALBUM_GRID_SIZES } from "@/lib/gallerySizes";
import {
  galleryEmbedSrc,
  galleryMediaUrl,
  galleryPosterUrl,
  isExternalGalleryMedia,
  isVideoLike,
  mediaTypeFromItem,
  providerLabel,
} from "@/lib/galleryMedia";
import { ArrowLeft, X, ChevronLeft, ChevronRight, Calendar, Play, Film, ExternalLink, Layers, Download } from "lucide-react";
import { formatWhen } from "@/lib/datetime";
import { ShareButton } from "@/components/tls/ShareButton";
import { PhotoSubmitPanel } from "@/components/tls/PhotoSubmitPanel";
import { photoCredit } from "@/lib/photoSubmission";

function dimensionKey(item) {
  return item?.id || galleryMediaUrl(item) || item?.image_url || "";
}

function itemRatio(item, dimensions) {
  const known = dimensions?.[dimensionKey(item)];
  // Prefer the runtime-measured dimensions (always truthful) over stored metadata.
  const width = Number(known?.width || item?.width || 0);
  const height = Number(known?.height || item?.height || 0);
  return width > 0 && height > 0 ? width / height : 0;
}

// Masonry: every tile keeps its natural aspect ratio (clamped for extremes),
// so images are never brutally cropped and the column flow leaves no holes.
function tileAspect(item, dimensions) {
  const ratio = itemRatio(item, dimensions);
  if (ratio > 0) return Math.min(2.35, Math.max(0.55, ratio));
  return isVideoLike(item) ? 16 / 9 : 4 / 3;
}

function sortSections(sections) {
  return [...(sections || [])].sort((a, b) => (a.order_index || 0) - (b.order_index || 0) || String(a.title || "").localeCompare(String(b.title || "")));
}

function sectionAnchor(section) {
  return `abschnitt-${section?.slug || section?.id || "ohne"}`;
}

function buildSectionGroups(items, sections) {
  const orderedSections = sortSections(sections);
  if (!orderedSections.length) {
    return [{ id: "__all", title: "", description: "", items: items.map((item, index) => ({ item, index })), section: null }];
  }
  const groups = orderedSections
    .map((section) => ({
      id: section.id,
      title: section.title,
      description: section.description || "",
      section,
      items: items.map((item, index) => ({ item, index })).filter(({ item }) => item.section_id === section.id),
    }))
    .filter((group) => group.items.length > 0);
  const unsectioned = items.map((item, index) => ({ item, index }))
    .filter(({ item }) => !orderedSections.some((section) => section.id === item.section_id));
  if (unsectioned.length) {
    groups.push({ id: "__none", title: "Weitere Medien", description: "", items: unsectioned, section: null });
  }
  return groups.length ? groups : [{ id: "__all", title: "", description: "", items: items.map((item, index) => ({ item, index })), section: null }];
}

export default function GalleryAlbumPage() {
  const { slug: routeSlug } = useParams();
  // Umbenannt (#2709): nach dem Tausch der Adresse lädt die Seite weiter mit dem angefragten Slug - kein zweites Laden.
  const slug = useRequestSlug(routeSlug);
  const [loadedFor, setLoadedFor] = useState(null);
  const [a, setA] = useState(null);
  const [error, setError] = useState(null);
  const [active, setActive] = useState(null);
  // Galerie (#1079): die Kacheln merken sich ihr Element, damit das große Bild aus seiner Kachel wachsen kann.
  const tileRefs = useRef(new Map());
  const returnFocus = useRef(null);
  const [dimensions, setDimensions] = useState({});
  const items = a?.photos || [];
  const sectionGroups = buildSectionGroups(items, a?.sections || []);
  const hasSections = sectionGroups.some((group) => group.section);
  const firstPreview = items.find((item) => galleryPosterUrl(item) || item.image_url);
  const seoDescription = seoTextPreview(a?.description, "Fotos, Videos und Eindrücke von THE LION SQUAD - eSPORTS: Turniere, LAN-Partys, Events und Gaming Community.");
  useDocumentTitle(a?.title || "Galerie", seoDescription, {
    image: a?.cover_url || galleryPosterUrl(firstPreview) || firstPreview?.image_url,
    canonical: a?.slug ? `${window.location.origin}/galerie/${a.slug}` : undefined,
  });
  useCanonicalSlugRedirect(routeSlug, a?.slug, "/galerie", "", { loadedFor, id: a?.id });

  const load = useCallback(() => {
    api.get(`/gallery/${slug}`).then(({ data }) => {
      setA(data);
      setLoadedFor(slug);
      setError(null);
    }).catch((e) => {
      setError(e.response?.status === 403 ? "Album nicht öffentlich zugänglich." : "Album nicht gefunden.");
    });
  }, [slug]);

  useEffect(() => {
    load();
  }, [load]);

  // Nach dem Schließen liegt der Fokus auf der Kachel des zuletzt gezeigten Bildes (#1079) - erst nach dem Abbau der
  // Ansicht, die beim Abbau den Fokus an die Kachel zurückgibt, mit der sie geöffnet wurde.
  useEffect(() => {
    if (active !== null || !returnFocus.current) return;
    returnFocus.current.focus({ preventScroll: true });
    returnFocus.current = null;
  }, [active]);

  useApiInvalidation(load, ["gallery"]);

  const rememberDimensions = useCallback((item, width, height) => {
    if (!item || !width || !height) return;
    const key = dimensionKey(item);
    if (!key) return;
    setDimensions((current) => {
      const known = current[key];
      if (known?.width === width && known?.height === height) return current;
      return { ...current, [key]: { width, height } };
    });
  }, []);

  if (error) return (
    <PublicLayout>
      <div className="max-w-2xl mx-auto px-6 py-20 text-center">
        <h1 className="tls-type-title">{error}</h1>
        <Link to="/galerie" className="mt-6 inline-flex items-center gap-2 text-brand"><ArrowLeft className="w-4 h-4" /> Zurück</Link>
      </div>
    </PublicLayout>
  );
  if (!a) return <PublicLayout><PublicLoadingState label="Lade Album" /></PublicLayout>;

  return (
    <PublicLayout>
      <section className="max-w-7xl min-[1920px]:max-w-[2400px] mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <Breadcrumbs
          items={[
            { label: "Start", to: "/" },
            { label: "Galerie", to: "/galerie" },
            { label: a.title },
          ]}
          className="mb-3"
        />
        <div className="flex items-center justify-between gap-3">
          <Link to="/galerie" data-testid="album-back" className="inline-flex items-center gap-2 tls-type-label text-white/50 hover:text-brand">
            <ArrowLeft className="w-3.5 h-3.5" /> Alle Alben
          </Link>
          {/* Teilen (#1154): Mitglieder-Alben öffnen sich nur für Mitglieder. */}
          <ShareButton kind="album" id={a.slug || a.id} title={a.title} detail="Galerie" />
        </div>
        <h1 className="mt-6 tls-type-title">{a.title}</h1>
        <div className="mt-3 flex flex-wrap items-center gap-4 tls-type-small text-white/60">
          {a.taken_at && <span className="inline-flex items-center gap-1.5"><Calendar className="w-3.5 h-3.5" /> {formatWhen(a.taken_at, { time: false })}</span>}
          {/* Fotos gehören zum Event (#1185): das Album nennt sein Event und führt zurück. */}
          {a.event && <Link to={`/events/${a.event.slug || a.event.id}`} className="text-[#9F7AEA] hover:underline" data-testid="album-event-link">Vom Event: {a.event.name} →</Link>}
          {items.length > 0 && <span>{items.length} Medien</span>}
          {hasSections && <span className="inline-flex items-center gap-1.5"><Layers className="w-3.5 h-3.5" /> {sectionGroups.filter((group) => group.section).length} Abschnitte</span>}
        </div>
        {a.description && <p className="mt-3 text-white/70 max-w-2xl">{a.description}</p>}
        <PhotoSubmitPanel album={a} info={a.photo_submission} onSent={load} />
        {hasSections && (
          <div className="mt-6 flex flex-wrap gap-2">
            {sectionGroups.map((group) => (
              <a key={group.id} href={`#${sectionAnchor(group.section || { id: group.id })}`} className="tls-btn tls-btn--quiet inline-flex items-center gap-2 rounded-sm px-3 py-2 tls-type-label">
                {group.title || "Medien"} <span className="text-quiet">{group.items.length}</span>
              </a>
            ))}
          </div>
        )}

        {items.length === 0 ? (
          // Leeres Album (#1224): ein direkter Link zeigt einen freundlichen Satz statt „0 Medien“.
          <div className="mt-10 border border-dashed border-white/15 rounded-sm p-12 text-center text-white/60" data-testid="album-empty">Hier kommen bald Fotos.</div>
        ) : (
          <div className="mt-10 space-y-14">
            {sectionGroups.map((group) => (
              <div key={group.id} id={sectionAnchor(group.section || { id: group.id })} className="scroll-mt-24" style={{ contentVisibility: "auto", containIntrinsicSize: "900px" }}>
                {hasSections && (
                  <div className="mb-4 flex items-end justify-between gap-3 border-b border-white/10 pb-3">
                    <div>
                      <h2 className="tls-type-section">{group.title}</h2>
                      {group.description && <p className="mt-1 tls-type-body text-white/55 max-w-2xl">{group.description}</p>}
                    </div>
                    <span className="tls-type-label text-quiet">{group.items.length} Medien</span>
                  </div>
                )}
                <div className="columns-2 sm:columns-3 xl:columns-4 2xl:columns-5 min-[1920px]:columns-6 gap-3">
                  {group.items.map(({ item, index }) => (
                    <button
                      key={item.id}
                      onClick={() => setActive(index)}
                      data-testid={`gallery-photo-${index}`}
                      ref={(node) => { if (node) tileRefs.current.set(index, node); else tileRefs.current.delete(index); }}
                      className="tls-gallery-tile mb-3 block w-full break-inside-avoid overflow-hidden bg-[#0A0A0A] border border-white/5 group relative rounded-sm shadow-sm shadow-black/30"
                      style={{ aspectRatio: tileAspect(item, dimensions) }}
                      aria-label={isVideoLike(item) ? "Video öffnen" : "Bild öffnen"}
                    >
                      <GalleryTile item={item} onDimensions={rememberDimensions} />
                      {item.caption ? <span className="tls-gallery-tile__caption" aria-hidden="true">{item.caption}</span> : null}
                    </button>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {active !== null && items[active] && (
        <Lightbox item={items[active]} tileOf={() => tileRefs.current.get(active) || null}
          onClose={() => { returnFocus.current = tileRefs.current.get(active) || null; setActive(null); }}
          onPrev={() => setActive((i) => (i - 1 + items.length) % items.length)}
          onNext={() => setActive((i) => (i + 1) % items.length)}
        />
      )}
    </PublicLayout>
  );
}

// Was eine Kachel tatsaechlich breit ist. Ohne diese Angabe nimmt der Browser
// die volle Fensterbreite an und laedt eine groessere Fassung als noetig.
// Die Werte passen zum Raster oben (#936), siehe lib/gallerySizes.js.
const GRID_SIZES = GALLERY_ALBUM_GRID_SIZES;


function GalleryTile({ item, onDimensions }) {
  const type = mediaTypeFromItem(item);
  const poster = galleryPosterUrl(item);
  const url = galleryMediaUrl(item);
  if (type === "image") {
    return (
      <LazyImg
        src={poster || url}
        alt={item.caption || ""}
        className="tls-gallery-tile__media w-full h-full object-cover"
        sizes={GRID_SIZES}
        onLoad={(event) => onDimensions?.(item, event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)}
      />
    );
  }
  return (
    <>
      {poster ? (
        <LazyImg
          src={poster}
          alt={item.caption || ""}
          className="tls-gallery-tile__media w-full h-full object-cover"
          sizes={GRID_SIZES}
          onLoad={(event) => onDimensions?.(item, event.currentTarget.naturalWidth, event.currentTarget.naturalHeight)}
        />
      ) : (
        <div className="w-full h-full flex flex-col items-center justify-center gap-2 text-quiet">
          <Film className="w-9 h-9" />
          <span className="tls-type-label">Video</span>
        </div>
      )}
      <div className="absolute inset-0 bg-gradient-to-t from-black/65 via-transparent to-transparent" />
      <span className="absolute left-2 bottom-2 inline-flex items-center gap-1 rounded-sm bg-black/70 px-2 py-1 tls-type-label text-white">
        <Play className="w-3 h-3 fill-current" /> {item.embed_provider ? providerLabel(item.embed_provider) : "Video"}
      </span>
    </>
  );
}

// Galerie (#1079): das große Bild wächst aus seiner Kachel und fliegt beim Schließen dorthin zurück. Weiterblättern
// wechselt nur den Inhalt; zurück geht es zur Kachel des Bildes, das gerade offen ist. Liegt sie außerhalb des
// Fensters, wird sie vorher hergeholt (unsichtbar, die Ansicht deckt die Seite ab). Mit „Bewegung reduzieren“, ohne
// Kachel oder ohne Web-Animationen geht alles sofort.
const FLY_EASE = `cubic-bezier(${MOTION.ease.join(", ")})`;

function mediaRectOf(node) {
  const media = node.querySelector("img, video, iframe");
  return media ? media.getBoundingClientRect() : undefined;
}

function flyBetween(node, tile) {
  if (!node || !tile || typeof node.animate !== "function" || typeof tile.getBoundingClientRect !== "function") return null;
  if (!motionAllowed()) return null;
  const fly = flyTransform(node.getBoundingClientRect(), tile.getBoundingClientRect(), mediaRectOf(node));
  return fly ? `translate(${fly.dx}px, ${fly.dy}px) scale(${fly.scale})` : null;
}

function useGrowFrom(originOf) {
  const stage = useRef(null);
  // Nur beim Öffnen, aus der Kachel, mit der geöffnet wurde - beim Weiterblättern bleibt die Bühne, wo sie ist. Die Kachel
  // wird erst im Effekt gelesen, nicht beim Rendern (React-Compiler-Regel `refs`, #3188).
  const openedFrom = useRef(originOf);
  // Vor dem ersten Bild (Layout-Effekt): sonst stünde die Bühne einen Moment groß da und spränge dann auf die Kachel.
  useLayoutEffect(() => {
    const node = stage.current;
    const from = flyBetween(node, openedFrom.current?.() || null);
    if (!from) return undefined;
    const animation = node.animate([{ transform: from, opacity: 0.6 }, { transform: "none", opacity: 1 }], { duration: MOTION.slow, easing: FLY_EASE });
    return () => animation.cancel();
  }, []);
  return stage;
}

function Lightbox({ item, onClose, onPrev, onNext, tileOf }) {
  const type = mediaTypeFromItem(item);
  const stage = useGrowFrom(tileOf);
  const [leaving, setLeaving] = useState(false);
  const leavingRef = useRef(false);
  const flight = useRef(null);
  useEffect(() => () => flight.current?.cancel(), []);

  const close = () => {
    if (leavingRef.current) return;
    leavingRef.current = true;
    const node = stage.current;
    const tile = tileOf?.() || null;
    if (tile && typeof tile.scrollIntoView === "function" && !inViewport(tile.getBoundingClientRect(), window.innerWidth, window.innerHeight)) {
      tile.scrollIntoView({ block: "center" });
    }
    // Läuft das Öffnen noch, startet der Rückflug dort, wo die Bühne gerade ist.
    const now = node ? window.getComputedStyle(node) : null;
    const start = { transform: now?.transform || "none", opacity: Number.parseFloat(now?.opacity) || 1 };
    if (node && typeof node.getAnimations === "function") node.getAnimations().forEach((animation) => animation.cancel());
    const to = flyBetween(node, tile);
    if (!to) {
      onClose();
      return;
    }
    setLeaving(true);
    flight.current = node.animate([start, { transform: to, opacity: 0.6 }], { duration: MOTION.slow, easing: FLY_EASE, fill: "forwards" });
    flight.current.finished.then(() => onClose(), () => {});
  };

  // Escape schließt, Tab bleibt in der Ansicht; der Fokus geht beim Öffnen auf „Schließen“.
  const container = useModalBehavior(true, close);
  useEffect(() => {
    const handler = (event) => {
      if (leavingRef.current) return;
      if (event.key === "ArrowLeft") onPrev();
      if (event.key === "ArrowRight") onNext();
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  });

  return (
    <div ref={container} role="dialog" aria-modal="true" aria-label={item.caption || "Bildansicht"} className={`tls-lightbox fixed inset-0 z-50 bg-black/95 flex items-center justify-center${leaving ? " is-leaving" : ""}`} data-testid="gallery-lightbox">
      {/* Klick neben das Bild schließt - eine eigene Ebene hinter Bild und Knöpfen (der Dialog selbst hört nicht auf Klicks). */}
      <div className="absolute inset-0" onClick={close} aria-hidden="true" data-testid="gallery-lightbox-backdrop" />
      <button onClick={(e) => { e.stopPropagation(); close(); }} className="absolute top-4 right-4 p-2 text-white/70 hover:text-white z-10" aria-label="Schließen" data-testid="gallery-lightbox-close"><X className="w-6 h-6" /></button>
      <button onClick={(e) => { e.stopPropagation(); onPrev(); }} className="absolute left-4 p-3 text-white/70 hover:text-white z-10" aria-label="Vorheriges"><ChevronLeft className="w-6 h-6" /></button>
      <div ref={stage} className="tls-lightbox__stage relative max-w-[92vw] max-h-[86vh] w-full flex items-center justify-center" data-testid="gallery-lightbox-stage">
        {type === "image" ? <LightboxImage item={item} /> : <LightboxVideo item={item} />}
      </div>
      <button onClick={(e) => { e.stopPropagation(); onNext(); }} className="absolute right-4 p-3 text-white/70 hover:text-white z-10" aria-label="Nächstes"><ChevronRight className="w-6 h-6" /></button>
      {(item.caption || photoCredit(item)) && (
        <div className="absolute bottom-4 left-1/2 -translate-x-1/2 max-w-[80vw] text-center tls-type-small text-white/85 bg-black/60 px-4 py-2 rounded-sm">
          {item.caption}
          {/* Eingesandt (#1186): „Foto: Name“, wenn die Person das wollte. */}
          {photoCredit(item) ? <span className={item.caption ? "block tls-type-small text-white/60" : ""} data-testid="gallery-lightbox-credit">{photoCredit(item)}</span> : null}
        </div>
      )}
    </div>
  );
}

function LightboxImage({ item }) {
  const originalUrl = item.original_url ? resolveMediaUrl(item.original_url) : "";
  return (
    <div className="flex max-h-[85vh] flex-col items-center gap-3">
      <LazyImg
        src={item.image_url}
        alt={item.caption || ""}
        priority
        sizes="90vw"
        className="max-w-[90vw] max-h-[78vh] object-contain"
      />
      {originalUrl && (
        <a href={originalUrl} download={item.original_filename || undefined} className="tls-btn tls-btn--quiet inline-flex items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
          <Download className="w-3.5 h-3.5" /> Original herunterladen
        </a>
      )}
    </div>
  );
}

function LightboxVideo({ item }) {
  const { hasConsent } = useCookieConsent();
  const url = galleryMediaUrl(item);
  const embedSrc = mediaTypeFromItem(item) === "embed" ? galleryEmbedSrc(item) : "";
  const external = isExternalGalleryMedia(item);
  if (embedSrc) {
    if (!hasConsent("external_media")) {
      return (
        <div className="w-full max-w-4xl">
          <ExternalMediaNotice
            service={`${providerLabel(item.embed_provider)} Video`}
            reason="Der externe Videoplayer wird erst nach Zustimmung zu externen Medien geladen."
            url={url}
            accent="#9F7AEA"
            testId="gallery-video-consent"
          />
        </div>
      );
    }
    return (
      <div className="w-full max-w-5xl aspect-video bg-black border border-white/10">
        <iframe src={embedSrc} className="w-full h-full border-0" title={item.caption || "Galerie-Video"} allow="autoplay; fullscreen; picture-in-picture" allowFullScreen />
      </div>
    );
  }
  if (external && !hasConsent("external_media")) {
    return (
      <div className="w-full max-w-4xl">
        <ExternalMediaNotice
          service="Externes Video"
          reason="Das externe Video wird erst nach Zustimmung zu externen Medien geladen."
          url={url}
          accent="#9F7AEA"
          testId="gallery-direct-video-consent"
        />
      </div>
    );
  }
  if (mediaTypeFromItem(item) === "video" && url) {
    const src = resolveMediaUrl(url);
    return (
      <div className="flex max-h-[85vh] flex-col items-center gap-3">
        {/* Hochgeladene Galerie-Videos haben keine Untertiteldatei; eine leere Spur täuschte Vorleseprogrammen Untertitel
            vor, die es nicht gibt. Die Bildunterschrift steht darunter und benennt die Ansicht (#937). */}
        {/* eslint-disable-next-line jsx-a11y/media-has-caption -- siehe oben: keine Untertiteldatei vorhanden */}
        <video
          src={src}
          poster={galleryPosterUrl(item) ? resolveMediaUrl(galleryPosterUrl(item)) : undefined}
          controls
          autoPlay
          playsInline
          preload="metadata"
          className="max-w-[90vw] max-h-[78vh] bg-black"
        />
        <a href={src} download className="tls-btn tls-btn--quiet inline-flex items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
          <Download className="w-3.5 h-3.5" /> Video herunterladen
        </a>
      </div>
    );
  }
  return (
    <a href={url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-2 rounded-sm border border-white/15 px-5 py-3 text-white/80 hover:text-white">
      <ExternalLink className="w-4 h-4" /> Video öffnen
    </a>
  );
}
