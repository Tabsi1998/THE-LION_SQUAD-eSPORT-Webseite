import { usePageLoadingMark } from "@/lib/pageLoading";

// Skelett-Ladezustände (#226): Platzhalter in der Form des späteren Inhalts statt „Lade …“.
// Ein weicher Schimmer läuft darüber (#1324); mit „Bewegung reduzieren“ stehen sie still (index.css). Jedes Skelett
// meldet „Seite lädt“ - der Kopf zeigt solange die dünne Linie (RouteProgress).

const bone = "tls-skeleton rounded-sm bg-white/[0.07]";

function Bone({ className = "" }) {
  return <div className={`${bone} ${className}`} aria-hidden="true" />;
}

function Busy({ label, className = "", children, testId = "skeleton" }) {
  usePageLoadingMark();
  return (
    <div className={className} role="status" aria-busy="true" aria-label={label} data-testid={testId}>
      {children}
    </div>
  );
}

/** Ein paar Textzeilen - für Absätze, Hinweise, kurze Listen. */
export function SkeletonLines({ lines = 3, className = "", label = "Lade Inhalte", testId = "skeleton" }) {
  const widths = ["w-3/4", "w-full", "w-5/6", "w-2/3", "w-1/2"];
  return (
    <Busy label={label} className={`space-y-2.5 ${className}`} testId={testId}>
      {Array.from({ length: lines }).map((_, index) => <Bone key={index} className={`h-3.5 ${widths[index % widths.length]}`} />)}
    </Busy>
  );
}

/**
 * Karten in der Form der echten Karten (#1324): Bild oben, darunter Datums-Kachel, Kennzeile und Titel, unten ein
 * Schild - News, Events, Turniere.
 */
export function SkeletonCards({ count = 3, columns = 3, image = true, className = "", label = "Lade Einträge" }) {
  const grid = columns === 1 ? "grid-cols-1" : columns === 2 ? "grid-cols-1 md:grid-cols-2" : columns === 4 ? "grid-cols-1 md:grid-cols-2 lg:grid-cols-4" : "grid-cols-1 md:grid-cols-2 lg:grid-cols-3";
  return (
    <Busy label={label} className={`grid gap-5 ${grid} ${className}`}>
      {Array.from({ length: count }).map((_, index) => (
        <div key={index} className="overflow-hidden rounded-sm border border-white/10 bg-[#121212]" data-skeleton="card">
          {image && <Bone className="aspect-video rounded-none" />}
          <div className="flex gap-4 p-5">
            <div className="w-12 shrink-0 overflow-hidden rounded-sm border border-white/10" data-skeleton="date">
              <Bone className="h-3.5 w-full rounded-none bg-white/[0.12]" />
              <Bone className="mx-auto my-2 h-5 w-7" />
            </div>
            <div className="min-w-0 flex-1 space-y-3">
              <Bone className="h-3 w-1/3" />
              <Bone className="h-5 w-4/5" />
              <Bone className="h-6 w-24" />
            </div>
          </div>
        </div>
      ))}
    </Busy>
  );
}

/** Zeilen mit Symbol links und zwei Textzeilen - Mitglieder, Dokumente, Spieler. */
export function SkeletonList({ rows = 5, className = "", label = "Lade Liste" }) {
  return (
    <Busy label={label} className={`space-y-2 ${className}`}>
      {Array.from({ length: rows }).map((_, index) => (
        <div key={index} className="flex items-center gap-3 rounded-sm border border-white/10 bg-[#121212] p-3">
          <Bone className="h-10 w-10 shrink-0" />
          <div className="flex-1 space-y-2">
            <Bone className="h-3.5 w-1/2" />
            <Bone className="h-3 w-1/3" />
          </div>
        </div>
      ))}
    </Busy>
  );
}

/** Tabelle mit Kopfzeile und Zeilen - Ranglisten, Rechnungen, Strafen. */
export function SkeletonTable({ rows = 6, columns = 4, className = "", label = "Lade Tabelle" }) {
  return (
    <Busy label={label} className={`overflow-hidden rounded-sm border border-white/10 bg-[#121212] ${className}`}>
      <div className="flex gap-4 bg-[#0A0A0A] px-4 py-3">
        {Array.from({ length: columns }).map((_, index) => <Bone key={index} className={`h-3 ${index === 1 ? "flex-[2]" : "flex-1"}`} />)}
      </div>
      {Array.from({ length: rows }).map((_, row) => (
        <div key={row} className="flex gap-4 border-t border-white/5 px-4 py-3">
          {Array.from({ length: columns }).map((_, index) => <Bone key={index} className={`h-4 ${index === 1 ? "flex-[2]" : "flex-1"}`} />)}
        </div>
      ))}
    </Busy>
  );
}

/** Kopf einer Detailseite: Kennzeile, großer Titel, zwei Zeilen darunter. */
export function SkeletonDetailHeader({ className = "", label = "Lade Seite" }) {
  return (
    <Busy label={label} className={`space-y-4 ${className}`}>
      <Bone className="h-3 w-32" />
      <Bone className="h-10 w-2/3 max-w-xl" />
      <Bone className="h-4 w-1/2 max-w-md" />
      <Bone className="h-4 w-1/3 max-w-sm" />
    </Busy>
  );
}

/** Ganze Seite: Kopf plus Karten - für Seiten, die sonst nur „Lade …“ zeigten. */
export function SkeletonPage({ cards = 3, className = "", label = "Lade Seite" }) {
  return (
    <div className={`space-y-8 ${className}`}>
      <SkeletonDetailHeader label={label} />
      <SkeletonCards count={cards} label={label} />
    </div>
  );
}

/**
 * Detailseite in ihrer Form (#1231): Kennzeile, großer Titel, zwei Zeilen, Schilder, drei Kacheln und eine Liste -
 * so steht beim Laden schon ungefähr da, was kommt, und nichts springt. `bare` lässt den Status weg, wenn der Rahmen
 * darum ihn schon trägt (PublicLoadingState).
 */
export function SkeletonDetailPage({ className = "", label = "Lade Seite", bare = false }) {
  const body = (
    <>
      <div className="space-y-4">
        <Bone className="h-3 w-32" />
        <Bone className="h-10 w-4/5 max-w-2xl" />
        <Bone className="h-4 w-1/2 max-w-md" />
        <div className="flex flex-wrap gap-2 pt-1">
          <Bone className="h-7 w-28" />
          <Bone className="h-7 w-24" />
          <Bone className="h-7 w-32" />
        </div>
      </div>
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        {[0, 1, 2].map((index) => (
          <div key={index} className="space-y-3 rounded-sm border border-white/10 bg-[#121212] p-4">
            <Bone className="h-3 w-1/3" />
            <Bone className="h-6 w-2/3" />
          </div>
        ))}
      </div>
      <div className="space-y-2">
        {[0, 1, 2, 3].map((index) => (
          <div key={index} className="flex items-center gap-3 rounded-sm border border-white/10 bg-[#121212] p-3">
            <Bone className="h-10 w-10 shrink-0" />
            <div className="flex-1 space-y-2">
              <Bone className="h-3.5 w-1/2" />
              <Bone className="h-3 w-1/3" />
            </div>
          </div>
        ))}
      </div>
    </>
  );
  if (bare) return <div className={`space-y-8 ${className}`} aria-hidden="true">{body}</div>;
  return <Busy label={label} className={`space-y-8 ${className}`} testId="skeleton-detail">{body}</Busy>;
}

const ratios = { video: "aspect-video", square: "aspect-square", wide: "aspect-[21/9]", portrait: "aspect-[3/4]" };

/**
 * Bild-Platzhalter (#1679): hält die Fläche des späteren Bildes über das Seitenverhältnis frei - kommt das Bild, springt
 * nichts. `ratio`: video (16:9), square, wide (21:9) oder portrait (3:4).
 */
export function SkeletonImage({ ratio = "video", className = "", label = "Lade Bild" }) {
  return (
    <Busy label={label} className={className} testId="skeleton-image">
      <Bone className={`w-full ${ratios[ratio] || ratios.video}`} />
    </Busy>
  );
}

/**
 * Weicher Wechsel vom Skelett zum Inhalt (#1679): solange `loading`, steht das Skelett (`fallback`); danach blendet der
 * Inhalt nur über die Deckkraft ein (`tls-content-enter`, mit „Bewegung reduzieren“ sofort). Fehler und Leerzustand
 * gehören nicht hierher - die zeigt die Seite selbst (LoadState), damit Laden nie wie „nichts da“ aussieht. Ohne
 * `loading` blendet er nur ein - für Seiten, die ihr Skelett schon vorher selbst zurückgeben (PublicProfilePage).
 */
export function SkeletonReveal({ loading = false, fallback = null, children, className = "", testId = "skeleton-reveal" }) {
  if (loading) return fallback;
  return <div className={`tls-content-enter ${className}`.trim()} data-testid={testId}>{children}</div>;
}
