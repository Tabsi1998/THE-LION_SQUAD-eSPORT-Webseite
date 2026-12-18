import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import { Link, Outlet, useLocation } from "react-router-dom";
import { motionAllowed } from "@/lib/motion";
import { bleibAmZiel, warteAufElement } from "@/lib/warteAufElement";
import { Crown } from "lucide-react";
import { resolveMediaUrl } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PublicLayout } from "@/components/tls/PublicLayout";
import { LazyImg } from "@/components/tls/LazyImg";
import { SkeletonDetailHeader } from "@/components/tls/Skeleton";
import { useZuTunDaten } from "@/hooks/useZuTunDaten";
import { isAnyAdmin } from "@/lib/permissions";
import { BEREICH, gruppeZuPfad, gruppenFuer } from "@/lib/meinBereich";
import { BereichSeitenleiste } from "./BereichNav";
import "./meinBereich.css";

// „Mein Bereich“ (#2059): ein Rahmen für alle acht Gruppen. Am PC links die Seitenleiste (steht still, nur der Inhalt
// wechselt), am Handy ist /einstellungen die Liste und jede Gruppe eine eigene kurze Seite mit „Zurück“. „Zu tun“ lädt
// einmal hier - die Übersicht zeigt die Knöpfe, die Seitenleiste die Zahl an der Gruppe.

/** Wie ProtectedRoute requireMember: Mitglieder und die Verwaltung sehen „Verein“. */
export function siehtVerein(user) {
  return Boolean(user?.is_club_member) || isAnyAdmin(user);
}

function Identitaet({ user }) {
  const [failed, setFailed] = useState(false);
  const name = user?.display_name || user?.username || "";
  const url = user?.avatar_url && !failed ? resolveMediaUrl(user.avatar_url) : "";
  return (
    <div className="flex items-center gap-3 min-w-0" data-testid="mein-bereich-identity">
      <span className="w-11 h-11 shrink-0 rounded-sm border border-white/15 bg-[#121212] overflow-hidden inline-flex items-center justify-center tls-type-small font-black text-brand">
        {url ? <LazyImg src={url} widths={[160]} sizes="44px" alt="" className="w-full h-full object-cover" onError={() => setFailed(true)} /> : (name || "TL").slice(0, 2).toUpperCase()}
      </span>
      <span className="min-w-0">
        <span className="tls-wrap block font-bold text-white" data-testid="mein-bereich-name">{name}</span>
        <span className="tls-wrap block tls-type-small text-white/50">
          @{user?.username}
          {user?.is_club_member ? <span className="ml-2 inline-flex items-center gap-1 text-honor"><Crown className="w-3 h-3" aria-hidden="true" /> Mitglied</span> : null}
        </span>
      </span>
    </div>
  );
}

export default function MeinBereichLayout() {
  const { user, adminNeedsSecondFactor } = useAuth();
  const { pathname, hash, key } = useLocation();
  const mitglied = siehtVerein(user);
  const gruppen = useMemo(() => gruppenFuer({ mitglied }), [mitglied]);
  const aktiv = gruppeZuPfad(pathname);
  const todo = useZuTunDaten(user, mitglied, Boolean(adminNeedsSecondFactor));
  // Die Zahl an der Gruppe zählt wie die Seite selbst (Sprungleiste „Versammlung · 3 offen“), nicht die Knöpfe.
  const offen = useMemo(() => todo.items.reduce((acc, item) => ({ ...acc, [item.gruppe]: (acc[item.gruppe] || 0) + (item.anzahl || 1) }), {}), [todo.items]);

  // Nach einem Wechsel innerhalb von „Mein Bereich“: mit Anker (#nummer, #meine-daten, #passwort) zum Ziel, sonst der
  // Fokus auf die Überschrift der neuen Gruppe. Beides wartet, bis das Ziel da ist - Karten und Gruppen laden nach, und
  // im Produktions-Build ist die Gruppe nicht vor dem Rahmen fertig. Ohne Abhängigkeit von der Reihenfolge der Effekte.
  // Ein Reiterwechsel (?tab=) ist kein Gruppenwechsel - der Fokus bleibt dann auf dem Reiter.
  const letzterPfad = useRef(null);
  useEffect(() => {
    const neueGruppe = letzterPfad.current !== null && letzterPfad.current !== pathname;
    letzterPfad.current = pathname;
    const anker = hash ? decodeURIComponent(hash.slice(1)) : "";
    if (anker) {
      let halten = () => {};
      const warten = warteAufElement(() => document.getElementById(anker), (ziel) => {
        ziel.scrollIntoView({ block: "start", inline: "nearest", behavior: motionAllowed() ? "smooth" : "auto" });
        // Karten darüber laden nach und werden höher - das Ziel bleibt trotzdem oben.
        halten = bleibAmZiel(ziel, { motion: motionAllowed() });
      });
      return () => {
        warten();
        halten();
      };
    }
    if (!neueGruppe) return undefined;
    return warteAufElement(() => document.querySelector("[data-testid='mein-bereich-inhalt'] [data-mein-bereich-titel]"), (titel) => {
      titel.focus({ preventScroll: true });
    });
  }, [pathname, hash, key]);

  const context = useMemo(() => ({ todo, offen, gruppen, mitglied, user }), [todo, offen, gruppen, mitglied, user]);
  if (!user) return null;
  return (
    <PublicLayout>
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 md:py-12 lg:grid lg:grid-cols-[15rem_minmax(0,1fr)] lg:gap-10 lg:items-start" data-testid="mein-bereich" data-gruppe={aktiv || ""}>
        <aside className="hidden lg:block lg:sticky lg:top-24 space-y-5" data-testid="mein-bereich-aside">
          <Link to={BEREICH} data-route-plain="" className="block rounded-sm focus-visible:outline-solid focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-brand">
            <span className="sr-only">Einstellungen: </span>
            <Identitaet user={user} />
          </Link>
          {/* Die Seitenleiste zeigt nur die Gruppen - eine eigene Übersicht gibt es seit #2753 nicht mehr. */}
          <BereichSeitenleiste gruppen={gruppen.filter((item) => item.key !== "start")} aktiv={aktiv} offen={offen} />
        </aside>
        <div className="min-w-0" data-testid="mein-bereich-inhalt">
          <Suspense fallback={<div className="py-4"><SkeletonDetailHeader label="Lade Einstellungen" /></div>}>
            <div key={pathname} className="tls-mb-panel">
              <Outlet context={context} />
            </div>
          </Suspense>
        </div>
      </div>
    </PublicLayout>
  );
}

export { Identitaet };
