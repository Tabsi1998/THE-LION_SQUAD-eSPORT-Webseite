import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Sparkles } from "lucide-react";
import { api } from "@/lib/api";
import { LazyImg } from "@/components/tls/LazyImg";
import { markUpdateSeen, paragraphs, seenUpdateId, shouldShowUpdate } from "@/lib/memberUpdates";

// „Was ist neu“ für Mitglieder (#3056) auf dem Dashboard: die neueste freigegebene Update-Notiz, einmal, bis „Gelesen“.
// Ohne freigegebene Notiz, ohne Browser-Speicher oder nach 30 Tagen steht hier nichts.
export function MemberUpdateCard() {
  const [update, setUpdate] = useState(null);
  useEffect(() => {
    let alive = true;
    api.get("/member-updates/latest")
      .then(({ data }) => {
        const latest = data?.update || null;
        if (alive && shouldShowUpdate(latest, seenUpdateId())) setUpdate(latest);
      })
      .catch(() => {}); // Bewusst still: ein Hinweis - scheitert die Abfrage, fehlt die Karte einfach; das Dashboard geht ohne sie.
    return () => { alive = false; };
  }, []);
  if (!update) return null;

  const dismiss = () => {
    markUpdateSeen(update);
    setUpdate(null);
  };

  return (
    <section className="mb-8 border border-brand/40 rounded-sm bg-[#08090B] overflow-hidden" aria-labelledby="member-update-title" data-testid="member-update-card">
      {update.image_url ? (
        <LazyImg src={update.image_url} alt="" sizes="(min-width: 1024px) 896px, 100vw" className="w-full max-h-56 object-cover" />
      ) : null}
      <div className="p-5 flex flex-wrap items-start gap-4">
        <span className="w-11 h-11 rounded-sm border border-brand/40 bg-brand/10 text-brand inline-flex items-center justify-center shrink-0"><Sparkles className="w-5 h-5" aria-hidden="true" /></span>
        <div className="flex-1 min-w-[200px]">
          <div className="tls-type-label text-brand">Was ist neu{update.version ? ` · Version ${update.version}` : ""}</div>
          <h2 id="member-update-title" className="tls-type-section mt-0.5 wrap-break-word">{update.title}</h2>
          {paragraphs(update.text).map((part, index) => (
            <p key={index} className="tls-type-body text-white/75 mt-2 whitespace-pre-line wrap-break-word">{part}</p>
          ))}
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button type="button" onClick={dismiss} className="tls-btn tls-btn--secondary min-h-11 px-4 tls-type-label rounded-sm" data-testid="member-update-dismiss">
              Gelesen
            </button>
            <Link to="/neu" className="tls-btn tls-btn--quiet min-h-11 px-4 inline-flex items-center gap-2 tls-type-label rounded-sm" data-testid="member-update-more">
              Alle Neuerungen <ArrowRight className="w-3.5 h-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </div>
    </section>
  );
}

export default MemberUpdateCard;
