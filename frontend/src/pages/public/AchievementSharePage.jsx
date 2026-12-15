import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { motion } from "framer-motion";
import { ArrowLeft, Download, Lock, Share2, Trophy } from "lucide-react";
import { toast } from "sonner";
import { api, resolveMediaUrl } from "@/lib/api";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { Badge } from "@/components/achievements/Badge";
import { sceneProps } from "@/components/achievements/scenes/band";
import { MedalTap } from "@/components/achievements/MedalTap";
import { formatPercent } from "@/components/tls/AchievementGroups";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import { shareAchievement } from "@/lib/shareAchievement";
import { formatWhen } from "@/lib/datetime";

import { ROLE_COLORS } from "@/lib/categoryColors";
// Die Teilen-Seite eines Erfolgs (#619): /achievements/a/<award_id>. Zeigt die serverseitig gezeichnete
// Karte (dieselbe, die Discord als Vorschau bekommt), die Person und die Seltenheit - mit Teilen,
// Bild speichern und dem Weg zum Profil. Nur öffentliche Vergaben; sonst „nicht öffentlich“.
export default function AchievementSharePage() {
  const { awardId } = useParams();
  const [card, setCard] = useState(null);
  const [state, setState] = useState("loading");

  useEffect(() => {
    let alive = true;
    setState("loading");
    api.get(`/achievements/award/${encodeURIComponent(awardId)}`)
      .then(({ data }) => { if (alive) { setCard(data); setState("ready"); } })
      .catch((err) => { if (alive) setState(err?.response?.status === 404 ? "private" : "error"); });
    return () => { alive = false; };
  }, [awardId]);

  const imageUrl = card ? resolveMediaUrl(card.image_path) : "";
  const person = card?.user?.display_name || "Spieler";
  useDocumentTitle(
    card ? `${card.name} · ${card.material_name} · ${person}` : "Achievement",
    card ? `${person} hat ${card.name} (${card.material_name}) freigeschaltet.` : "Ein geteilter Erfolg bei THE LION SQUAD - eSPORTS.",
    card ? { image: imageUrl, type: "article", robots: "noindex, follow", canonical: `${window.location.origin}${card.path}` } : { robots: "noindex, follow" },
  );

  const share = async () => {
    const result = await shareAchievement({ awardId, name: card.name, materialName: card.material_name, personName: person, clubName: card.club_name });
    if (result.status === "copied") toast.success("Link kopiert.");
    else if (result.status === "failed") toast.error("Teilen geht in diesem Browser nicht – kopiere die Adresse aus der Leiste.");
  };

  const color = card?.material_color || ROLE_COLORS.honor;
  return (
    <PublicLayout>
      <div className="tls-container tls-section">
        <div className="max-w-4xl">
          <Link to="/achievements" className="inline-flex items-center gap-1.5 tls-type-label text-white/50 hover:text-white" data-testid="share-back">
            <ArrowLeft className="w-3 h-3" /> Alle Erfolge
          </Link>

          {state === "loading" && <div className="py-20 text-center font-display tracking-widest text-white/40" data-testid="share-loading">LADE ACHIEVEMENT …</div>}

          {(state === "private" || state === "error") && (
            <div className="mt-6 border border-dashed border-white/15 rounded-sm px-6 py-16 text-center" data-testid="share-private">
              <Lock className="w-8 h-8 mx-auto mb-3 text-white/25" />
              <h1 className="tls-type-title text-white/80">{state === "private" ? "Dieser Erfolg ist nicht öffentlich" : "Achievement gerade nicht erreichbar"}</h1>
              <p className="mt-2 tls-type-small text-white/45 max-w-md mx-auto">
                {state === "private"
                  ? "Entweder gibt es ihn nicht, oder die Person zeigt ihre Erfolge nicht öffentlich."
                  : "Bitte versuch es gleich noch einmal."}
              </p>
              <Link to="/achievements" className="tls-btn tls-btn--secondary mt-6 inline-flex items-center gap-2 px-4 py-2 tls-type-label rounded-sm">
                <Trophy className="w-3.5 h-3.5" /> Zum Schaukasten
              </Link>
            </div>
          )}

          {state === "ready" && card && (
            <motion.article
              className="mt-6 border rounded-sm bg-[#0A0A0A] overflow-hidden"
              style={{ borderColor: `${color}55`, boxShadow: `0 0 0 1px ${color}14, 0 0 48px ${color}12` }}
              initial={{ opacity: 0, y: 18 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.5 }}
              data-testid="share-card"
            >
              <img src={imageUrl} alt={`${card.name} – ${card.material_name} – ${person}`} width={1200} height={630} className="w-full h-auto block bg-[#0A0A0A]" data-testid="share-image" />
              <div className="p-5 md:p-6 grid md:grid-cols-[minmax(0,1fr)_auto] gap-5 items-start">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 tls-type-small font-bold" style={{ color }}>
                    {/* Antippen feiert die Medaille (#2763), die Fläche ist mindestens 44 px groß. */}
                    <MedalTap award={card} testId="share-medal" className="-ml-1.5">
                      <Badge material={card.material} level={card.level} rank={card.rank} art={card.art} icon={card.icon} size="md" title={card.name} {...sceneProps(card)} />
                    </MedalTap>
                    {card.group_name}
                  </div>
                  <h1 className="mt-1 tls-type-title leading-none" data-testid="share-name">{card.name}</h1>
                  <div className="mt-2 flex items-center gap-2 flex-wrap tls-type-small text-white/60">
                    <span className="tls-type-small font-bold px-1.5 py-0.5 rounded-sm border" style={{ color, borderColor: `${color}66`, backgroundColor: `${color}12` }}>{card.material_name}</span>
                    <span className="tabular-nums">+{card.points} Punkte</span>
                    {Number(card.holders || 0) > 0 && <span className="tabular-nums" data-testid="share-rarity">{formatPercent(card.percent)} haben das</span>}
                  </div>
                  {card.description && <p className="mt-3 tls-type-body text-white/65">{card.description}</p>}
                  <Link to={card.user?.username ? `/u/${encodeURIComponent(card.user.username)}` : "/players"} className="mt-4 inline-flex items-center gap-2 tls-type-small hover:text-brand" data-testid="share-person">
                    {card.user?.avatar_url ? (
                      <img src={resolveMediaUrl(card.user.avatar_url)} alt="" className="w-7 h-7 rounded-sm object-cover border border-white/15" />
                    ) : (
                      <span className="w-7 h-7 rounded-sm border border-white/15 bg-white/5 flex items-center justify-center font-bold text-white/60 tls-type-small">{person.trim().charAt(0).toUpperCase()}</span>
                    )}
                    <span className="font-semibold">{person}</span>
                    {card.earned_at && <span className="text-quiet tls-type-small">{formatWhen(card.earned_at, { time: false })}</span>}
                  </Link>
                </div>
                <div className="flex md:flex-col gap-2 shrink-0">
                  <button type="button" onClick={share} className="tls-btn tls-btn--secondary inline-flex items-center justify-center gap-2 px-4 py-2 tls-type-label rounded-sm" data-testid="share-button">
                    <Share2 className="w-3.5 h-3.5" /> Teilen
                  </button>
                  <a href={imageUrl} download={`achievement-${awardId}.png`} className="tls-btn tls-btn--quiet inline-flex items-center justify-center gap-2 px-4 py-2 tls-type-label rounded-sm" data-testid="share-download">
                    <Download className="w-3.5 h-3.5" /> Bild speichern
                  </a>
                </div>
              </div>
            </motion.article>
          )}
        </div>
      </div>
    </PublicLayout>
  );
}
