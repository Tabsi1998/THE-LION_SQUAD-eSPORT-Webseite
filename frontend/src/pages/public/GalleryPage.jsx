import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { problemKind } from "@/lib/loadProblem";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Reveal } from "@/components/tls/Reveal";
import { PublicEmptyState, PublicErrorState } from "@/components/tls/PublicEmptyState";
import { PublicLoadingState } from "@/components/tls/PublicLoadingState";
import { LazyImg } from "@/components/tls/LazyImg";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { Image as ImageIcon, Crown, Film, Layers } from "lucide-react";
import { formatWhen } from "@/lib/datetime";
import { GALLERY_LIST_GRID_SIZES } from "@/lib/gallerySizes";
import { ShortCaps } from "@/components/tls/ShortCaps";

export default function GalleryPage() {
  useDocumentTitle(
    "Galerie",
    "Fotos und Eindrücke von THE LION SQUAD - eSPORTS: Turniere, LAN-Partys, Events und Gaming Community in Tirol."
  );

  const [albums, setAlbums] = useState([]);
  const [loading, setLoading] = useState(true);
  // Ladefehler (#2412): ohne Liste steht der Fehler mit „Nochmal versuchen“ da, nicht „noch nichts da“.
  const [problem, setProblem] = useState(null);

  const load = useCallback(() => {
    setLoading(true);
    api.get("/gallery?compact=true&limit=80").then(({ data }) => { setAlbums(data); setProblem(null); }).catch((error) => setProblem(problemKind(error))).finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useApiInvalidation(load, ["gallery"]);

  return (
    <PublicLayout>
      <section className="max-w-7xl min-[1920px]:max-w-[2400px] mx-auto px-4 sm:px-6 lg:px-8 py-12">
        <span className="tls-type-label text-brand">RUDEL-IMPRESSIONEN</span>
        <h1 className="mt-2 tls-type-title"><ShortCaps>Galerie</ShortCaps></h1>
        <p className="mt-3 text-white/60 max-w-2xl">
          Eindrücke aus Turnieren, LAN-Partys, Events und allem dazwischen.
        </p>

        {loading ? (
          <PublicLoadingState cards={4} className="mt-10 lg:grid-cols-4" />
        ) : problem && albums.length === 0 ? (
          <PublicErrorState kind={problem} onRetry={load} className="mt-10" />
        ) : albums.length === 0 ? (
          <PublicEmptyState
            title="Noch keine Alben sichtbar"
            description="Fotos von Events, Turnieren und Vereinsmomenten erscheinen hier automatisch, sobald ein Album veröffentlicht ist."
            primaryAction={{ to: "/events", label: "Events ansehen" }}
            secondaryAction={{ to: "/news", label: "News lesen" }}
            className="mt-10"
          />
        ) : (
          <Reveal className="tls-reveal-grid mt-10 grid sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 2xl:grid-cols-5 min-[1920px]:grid-cols-6 gap-5">
            {albums.map((a) => <AlbumCard key={a.id} a={a} />)}
          </Reveal>
        )}
      </section>
    </PublicLayout>
  );
}

/** „48 Fotos · 3 Videos“, „1 Foto“ - leer „0 Fotos“. */
export function albumMediaLabel(album) {
  const photos = Number(album?.photo_count ?? album?.media_count ?? 0) || 0;
  const videos = Number(album?.video_count || 0) || 0;
  const parts = [];
  if (photos || !videos) parts.push(`${photos} ${photos === 1 ? "Foto" : "Fotos"}`);
  if (videos) parts.push(`${videos} ${videos === 1 ? "Video" : "Videos"}`);
  return parts.join(" · ");
}

function AlbumCard({ a }) {
  return (
    <Link
      to={`/galerie/${a.slug}`}
      data-testid={`album-card-${a.slug}`}
      className="tls-card tls-reveal-item group border border-white/10 rounded-sm bg-[#121212] overflow-hidden block"
    >
      <div className="aspect-video bg-[#0A0A0A] overflow-hidden relative">
        {a.cover_url ? (
          <LazyImg src={a.cover_url} alt={a.title} sizes={GALLERY_LIST_GRID_SIZES} className="w-full h-full object-cover tls-card__media" />
        ) : (
          <div className="w-full h-full flex items-center justify-center"><ImageIcon className="w-10 h-10 text-quiet" /></div>
        )}
        {a.visibility === "members" && (
          <span className="absolute top-2 left-2 inline-flex items-center gap-1 tls-type-label text-honor bg-black/60 px-2 py-1 rounded-sm">
            <Crown className="w-3 h-3" /> Mitglieder
          </span>
        )}
        <span className="absolute bottom-2 right-2 tls-type-label text-white bg-black/60 px-2 py-1 rounded-sm" data-testid={`album-count-${a.slug}`}>
          {albumMediaLabel(a)}
        </span>
        {!!a.video_count && (
          <span className="absolute top-2 right-2 inline-flex items-center gap-1 tls-type-label text-white bg-[#9F7AEA]/80 px-2 py-1 rounded-sm">
            <Film className="w-3 h-3" /> {a.video_count}
          </span>
        )}
        {!!a.section_count && (
          <span className="absolute bottom-2 left-2 inline-flex items-center gap-1 tls-type-label text-white bg-black/60 px-2 py-1 rounded-sm">
            <Layers className="w-3 h-3" /> {a.section_count}
          </span>
        )}
      </div>
      <div className="p-4">
        <div className="tls-card__title tls-wrap tls-type-card">{a.title}</div>
        {/* Leere Alben (#1224) sieht nur, wer Inhalte pflegt - mit diesem Hinweis. */}
        {a.is_empty && <div className="mt-1 tls-type-label text-quiet" data-testid={`album-empty-${a.slug}`}>leer – für Besucher unsichtbar</div>}
        {a.taken_at && <div className="tls-type-small text-white/45 mt-1">{formatWhen(a.taken_at, { time: false })}</div>}
        {a.description && <p className="tls-type-small text-white/55 mt-2 line-clamp-2">{a.description}</p>}
      </div>
    </Link>
  );
}
