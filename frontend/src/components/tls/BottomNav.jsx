/**
 * Die untere Leiste am Handy (#1143) - dieselben fünf Einträge wie die App: Start · Events · Community · Verein · Mein Bereich
 * (in der App heißt der erste noch „Home“, #2122; „Mein Bereich“ hieß bis #2580 „Profil“). Für alle gleich, damit Hilfe am Telefon funktioniert („tipp unten auf
 * Verein“). Angemeldet führt Start zum Dashboard
 * und Mein Bereich nach /einstellungen (#2059); Gäste kommen darüber zur Anmeldung. Die Zahl an Community zählt ungelesene Chats.
 * Ein Tipp auf den aktiven Eintrag (#1144) bringt zur Übersicht - steht man schon dort, ganz nach oben. „Community“ öffnet
 * seit #1270 den ersten Reiter der Community-Reiterleiste (angemeldet Chats, als Gast Teams).
 */
import { Link, useLocation } from "react-router-dom";
import { Calendar, Home, LayoutDashboard, MessageSquare, Shield, User } from "lucide-react";
import { useAuth } from "@/context/AuthContext";
import { useUnreadChats } from "@/hooks/useChats";
import { badgeText } from "@/lib/chats";
import { communityStart } from "@/lib/communityTabs";

/** Welche Adressen zu welchem Eintrag gehören - der Eintrag leuchtet auf allen seinen Seiten. */
export const BOTTOM_SECTIONS = {
  home: ["/", "/dashboard"],
  events: ["/events", "/tournaments", "/fastlap", "/f1", "/esports", "/matches", "/hub/matches", "/calendar", "/advent", "/ostern"],
  community: ["/community", "/messages", "/teams", "/players", "/achievements", "/seasons", "/servers"],
  verein: ["/verein", "/about", "/board", "/values", "/partners", "/sponsors", "/members", "/membership", "/galerie", "/references", "/news", "/contact"],
  profile: ["/einstellungen", "/u/me", "/profile", "/account", "/my/", "/notifications", "/privacy-account", "/mitgliederbereich"],
};

export function bottomNavItems(user) {
  return [
    { key: "home", to: user ? "/dashboard" : "/", label: "Start", icon: user ? LayoutDashboard : Home },
    { key: "events", to: "/events", label: "Events", icon: Calendar },
    { key: "community", to: "/community", label: "Community", icon: MessageSquare },
    { key: "verein", to: "/verein", label: "Verein", icon: Shield },
    { key: "profile", to: user ? "/einstellungen" : "/login", label: "Einstellungen", icon: User },
  ];
}

/** Der Eintrag zu einer Adresse - genau einer oder keiner. Das eigene Profil gehört zu „Mein Bereich“, fremde zu „Community“. */
export function activeSection(pathname, username = "") {
  const path = pathname || "/";
  if (path === "/" || path === "/dashboard") return "home";
  if (path.startsWith("/u/")) return username && path.split("/")[2]?.toLowerCase() === encodeURIComponent(username).toLowerCase() ? "profile" : path === "/u/me" ? "profile" : "community";
  for (const [key, prefixes] of Object.entries(BOTTOM_SECTIONS)) {
    if (key === "home") continue;
    if (prefixes.some((prefix) => (prefix.endsWith("/") ? path.startsWith(prefix) : path === prefix || path.startsWith(`${prefix}/`)))) return key;
  }
  return null;
}

const HIDDEN_PREFIXES = [
  "/login",
  "/register",
  "/forgot-password",
  "/reset-password",
  "/setup",
  "/display/",
  "/print/",
  "/admin",
];

export function BottomNav() {
  const { user } = useAuth();
  const location = useLocation();
  const unread = useUnreadChats(user?.id);

  if (HIDDEN_PREFIXES.some((p) => location.pathname.startsWith(p))) return null;

  const items = bottomNavItems(user);
  const current = activeSection(location.pathname, user?.username);

  const onPress = (event, item) => {
    if (current !== item.key) return;
    // Schon auf der Übersicht: nicht neu laden, sondern ganz nach oben (#1144). Bei Community ist das der erste Reiter,
    // auf den /community weiterleitet (#1270).
    const overview = item.key === "community" ? communityStart(Boolean(user)) : item.to;
    const onOverview = location.pathname === overview;
    if (onOverview) {
      event.preventDefault();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  };

  // Chat am Handy als Vollbild (#1243): data-chat-chrome blendet die Leiste bei offener Unterhaltung aus (index.css).
  // Ruhezone (seasons/quiet.js): unter der Leiste sitzt keine Saison-Deko - auch dann nicht, wenn eine kurze Seite
  // (etwa der Löwe bei leeren Listen, #1325) die obere Ecke der Fußzeile genau hinter die Leiste schiebt.
  return (
    <nav
      className="tls-bottom-nav lg:hidden fixed bottom-0 left-0 right-0 z-40 bg-[#0A0A0A]/[0.96] backdrop-blur-xl border-t border-white/10"
      style={{ paddingBottom: "env(safe-area-inset-bottom, 0px)" }}
      aria-label="Mobile Navigation"
      data-testid="bottom-nav"
      data-season-quiet=""
      data-chat-chrome=""
    >
      <div className="flex items-stretch justify-around h-16">
        {items.map((item) => {
          const active = current === item.key;
          const count = item.key === "community" ? unread : 0;
          return (
            <Link
              key={item.key}
              to={item.to}
              onClick={(event) => onPress(event, item)}
              aria-label={count ? `${item.label}, ${count} ungelesene Chats` : item.label}
              aria-current={active ? "page" : undefined}
              data-testid={`bottom-nav-${item.key}`}
              className={`relative flex flex-col items-center justify-start pt-3 flex-1 gap-1 min-h-[44px] transition-colors ${
                active ? "text-brand" : "text-quiet hover:text-white/80"
              }`}
            >
              {/* Aktiv-Indikator oben */}
              {active && (
                <span className="absolute top-0 left-1/2 -translate-x-1/2 w-8 h-0.5 bg-brand rounded-b-sm" />
              )}
              <span className="relative">
                <item.icon
                  className={`w-5 h-5 transition-transform ${active ? "scale-110" : ""}`}
                  strokeWidth={active ? 2.5 : 1.5}
                />
                {count ? (
                  <span className="absolute -top-1.5 -right-2.5 min-w-[16px] h-4 px-1 rounded-full bg-brand text-[#0A0A0A] text-[9px] font-bold leading-4 text-center" data-testid="bottom-nav-community-count">
                    {badgeText(count)}
                  </span>
                ) : null}
              </span>
              {/* „Mein Bereich“ bricht am Handy in zwei Zeilen um (#2580) - die Symbole stehen darum oben bündig, nicht mittig. */}
              <span
                className={`tls-type-label leading-none text-center tracking-[0.06em] ${
                  active ? "text-brand" : ""
                }`}
              >
                {item.label}
              </span>
            </Link>
          );
        })}
      </div>
    </nav>
  );
}
