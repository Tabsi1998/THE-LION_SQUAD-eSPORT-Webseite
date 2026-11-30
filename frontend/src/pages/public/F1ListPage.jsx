import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "@/lib/api";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Reveal } from "@/components/tls/Reveal";
import { PublicEmptyState } from "@/components/tls/PublicEmptyState";
import { PublicLoadingState } from "@/components/tls/PublicLoadingState";
import { LazyImg } from "@/components/tls/LazyImg";
import { useApiInvalidation } from "@/hooks/useApiInvalidation";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { PhaseBadge } from "@/components/tls/PhaseBadge";
import { Flag, Users, Clock, ChevronRight, Gamepad2 } from "lucide-react";
import { CrossplayChip, PlatformNames } from "@/components/tls/Crossplay";
import { platformsOf } from "@/lib/platforms";
import { formatDate } from "@/lib/datetime";
import { sortByNearestDate } from "@/lib/contentSort";

export default function F1ListPage() {
  useDocumentTitle(
    "F1 Fast Lap Challenges",
    "F1 und Racing Fast-Lap-Challenges von THE LION SQUAD mit Live-Ranglisten, Strecken, Zeiten und Gesamtwertung."
  );

  const [list, setList] = useState([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await api.get("/f1/challenges?compact=true&limit=80");
      setList(sortByNearestDate(Array.isArray(data) ? data : data?.items || []));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useApiInvalidation(load, ["f1"]);

  return (
    <PublicLayout>
      <div className="relative border-b border-white/10 bg-grid-dense overflow-hidden">
        <LazyImg src="https://images.unsplash.com/photo-1771440571270-e27b63085a48" priority className="absolute inset-0 w-full h-full object-cover opacity-20" alt="" sizes="100vw" />
        <div className="absolute inset-0 bg-gradient-to-b from-[#0A0A0A]/70 to-[#0A0A0A]" />
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-16">
          <span className="tls-type-label text-[#29B6E8]">Fast Lap Challenge</span>
          <h1 className="mt-2 tls-type-hero">Speed. Rhythmus. Beste Runde.</h1>
          <p className="mt-4 text-white/70 max-w-2xl">Zeitfahren mit Live-Ranglisten, mehreren Strecken und Gesamtwertung.</p>
        </div>
      </div>
      <Reveal className="tls-reveal-grid max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-12 space-y-5">
        {loading ? (
          <PublicLoadingState cards={3} />
        ) : list.length ? (
          list.map((c) => <FastLapCard key={c.id} challenge={c} />)
        ) : (
          <PublicEmptyState
            title="Noch keine Challenges sichtbar"
            description="Sobald eine Fast-Lap-Challenge aktiv oder angekündigt ist, findest du hier Strecken, Ranglisten und alles zum Mitmachen."
            primaryAction={{ to: "/tournaments", label: "Turniere ansehen" }}
            secondaryAction={{ to: "/news", label: "News lesen" }}
          />
        )}
      </Reveal>
    </PublicLayout>
  );
}

function FastLapCard({ challenge: c }) {
  return (
    <Link
      to={`/fastlap/${c.slug || c.id}`}
      data-testid={`f1-list-${c.slug}`}
      className="tls-card tls-reveal-item group block border border-white/10 rounded-sm p-5 sm:p-6 bg-[#121212]"
    >
      <div className="flex items-start gap-4 sm:gap-5 min-w-0">
        <div className="hidden sm:flex w-32 h-20 shrink-0 items-center justify-center overflow-hidden rounded-sm bg-[#0A0A0A] border border-white/10">
          {c.banner_url ? (
            <LazyImg src={c.banner_url} alt="" sizes="8rem" className="w-full h-full object-cover tls-card__media" />
          ) : (
            <Flag className="w-8 h-8 text-[#29B6E8]/35" />
          )}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center gap-2 mb-2">
            <PhaseBadge phase={c.public_phase} status={c.status} />
            {/* Crossplay (#2679): mehr als eine Plattform - ruhiges Schild neben den anderen. */}
            <CrossplayChip platforms={platformsOf(c)} testId={`f1-card-crossplay-${c.slug || c.id}`} />
            {c.is_championship && <span className="tls-type-label text-honor border border-honor/40 px-2 py-[3px] rounded-sm">Meisterschaft</span>}
            {c.block_club_member_results && <span className="tls-type-label text-honor border border-honor/40 bg-honor/10 px-2 py-[3px] rounded-sm">Externe Wertung</span>}
            {c.allow_club_reference_times !== false && c.show_club_reference_times !== false && (c.club_reference_count || 0) > 0 && (
              <span className="tls-type-label text-white/65 border border-white/15 px-2 py-[3px] rounded-sm">Referenzzeiten</span>
            )}
          </div>
          <h2 className="tls-card__title tls-type-section break-words">{c.title}</h2>
          {c.description && <p className="mt-1 tls-type-body text-white/60 line-clamp-2">{c.description}</p>}
          <div className="mt-3 flex flex-wrap gap-5 tls-type-small text-white/60">
            <span className="inline-flex items-center gap-1.5"><Flag className="w-3.5 h-3.5 text-[#29B6E8]" /> {c.track_count || 0} Strecken</span>
            <span className="inline-flex items-center gap-1.5"><Users className="w-3.5 h-3.5 text-[#29B6E8]" /> {c.participant_count || 0} Fahrer</span>
            {(c.club_reference_count || 0) > 0 && c.allow_club_reference_times !== false && c.show_club_reference_times !== false && (
              <span className="inline-flex items-center gap-1.5"><Flag className="w-3.5 h-3.5 text-honor" /> {c.club_reference_count} Referenzen</span>
            )}
            {platformsOf(c).length > 0 && (
              <span className="inline-flex min-w-0 items-center gap-1.5 break-words" data-testid={`f1-card-platform-${c.slug || c.id}`}>
                <Gamepad2 className="w-3.5 h-3.5 shrink-0 text-[#29B6E8]" /> <PlatformNames platforms={platformsOf(c)} />
              </span>
            )}
            {c.start_date && <span className="inline-flex items-center gap-1.5"><Clock className="w-3.5 h-3.5 text-[#29B6E8]" /> Start {formatDate(c.start_date)}</span>}
          </div>
        </div>
        <ChevronRight className="tls-card__arrow w-6 h-6 shrink-0 text-white/30" />
      </div>
    </Link>
  );
}
