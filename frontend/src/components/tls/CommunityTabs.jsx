import { useEffect, useRef } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { activeCommunityTab, communityStart, communityTabs } from "@/lib/communityTabs";

// Reiterleiste der Community (#1270): oben auf Chats, Teams, Spieler, Jahreswertung, Erfolge und Server - wie der Tab
// „Community“ der App. Am Handy einzeilig zum Wischen (tls-swipe), der aktive Reiter rückt ins Bild. Es sind Links zu
// eigenen Seiten, deshalb eine Navigation mit `aria-current` und keine Reiter-Rolle. Im Chat-Vollbild am Handy fällt die
// Leiste weg wie der Kopf (data-chat-chrome). Sie liegt direkt unter der Kopfzeile und ist eine Ruhezone der Saison-Deko
// (data-season-quiet): Fledermäuse unter der Kopfzeile hingen sonst über den Reitern.
export function CommunityTabs() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const active = activeCommunityTab(pathname);
  const ref = useRef(null);
  useEffect(() => {
    const bar = ref.current;
    const node = bar?.querySelector('[aria-current="page"]');
    if (!bar || !node) return;
    // Nur die Leiste seitlich schieben, nie die Seite.
    const left = node.offsetLeft - bar.offsetLeft;
    if (left < bar.scrollLeft || left + node.offsetWidth > bar.scrollLeft + bar.clientWidth) bar.scrollLeft = Math.max(0, left - 16);
  }, [active]);
  if (!active) return null;
  return (
    <nav aria-label="Community" className="tls-container w-full min-w-0 pt-3 sm:pt-4" data-testid="community-tabs" data-chat-chrome="" data-season-quiet="">
      <div ref={ref} className="flex gap-1 border-b border-white/10 tls-swipe pb-0">
        {communityTabs(Boolean(user)).map((tab) => {
          const current = tab.key === active;
          return (
            <Link key={tab.key} to={tab.to} aria-current={current ? "page" : undefined} data-testid={`community-tab-${tab.key}`}
              className={`inline-flex min-h-[44px] shrink-0 items-center whitespace-nowrap border-b-2 px-2.5 sm:px-3 tls-type-label focus-visible:outline focus-visible:outline-1 focus-visible:outline-brand rounded-t-sm ${current ? "border-brand text-white" : "border-transparent text-white/60 hover:text-white"}`}>
              {tab.label}
            </Link>
          );
        })}
      </div>
    </nav>
  );
}

/** /community (#1270): keine eigene Seite mehr, sondern der erste Reiter - mit Konto die Chats, als Gast die Teams. Solange
 * die Anmeldung noch lädt, wartet die Weiterleitung, damit niemand mit Konto bei den Teams landet. */
export function CommunityStart() {
  const { user } = useAuth();
  const { search, hash } = useLocation();
  if (user === undefined) return null;
  return <Navigate to={`${communityStart(Boolean(user))}${search}${hash}`} replace />;
}
