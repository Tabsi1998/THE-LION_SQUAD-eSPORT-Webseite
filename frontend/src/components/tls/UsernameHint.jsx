import { useState } from "react";
import { Link } from "react-router-dom";
import { AtSign, X } from "lucide-react";
import { api } from "@/lib/api";
import { useOptionalAuth } from "@/context/AuthContext";

// „Benutzername wählen?“ in Mein Bereich (#2700): nur für ältere Konten, deren Benutzername bei der Google-Anmeldung
// automatisch aus dem Namen gebildet wurde. Der Server sagt es (`username_hint` aus /auth/me). Bis zur Wahl stehen sie in
// öffentlichen Listen als „Spieler“; einmal angeboten, schließbar - Schließen merkt der Server.
export function UsernameHint() {
  const auth = useOptionalAuth();
  const user = auth?.user || null;
  const setUser = auth?.setUser;
  const [closed, setClosed] = useState(false);
  if (!user?.username_hint || closed) return null;

  const dismiss = async () => {
    setClosed(true);
    window.requestAnimationFrame(() => document.querySelector("[data-mein-bereich-titel]")?.focus({ preventScroll: true }));
    try {
      const { data } = await api.post("/users/me/username/hint/close");
      setUser?.((current) => (current ? { ...current, ...data } : current));
    } catch {
      // Geht das Merken schief, steht der Hinweis beim nächsten Besuch eben noch einmal da.
    }
  };

  return (
    <section aria-labelledby="username-hint-title" data-testid="username-hint" className="relative mb-6 flex items-start gap-3 rounded-sm border border-[#29B6E8]/30 bg-[#121212] p-4 pr-12">
      <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-[#29B6E8]/35 bg-[#29B6E8]/[0.08] text-brand" aria-hidden="true">
        <AtSign className="h-5 w-5" />
      </span>
      <div className="min-w-0">
        <h2 id="username-hint-title" className="tls-type-card text-white">Benutzername wählen?</h2>
        <p className="mt-1 tls-type-small text-white/65">
          Dein Benutzername <span className="font-bold text-white [overflow-wrap:anywhere]">{user.username}</span> wurde bei der Anmeldung mit Google
          automatisch vergeben. Wähle einen eigenen oder bestätige ihn – bis dahin stehst du in öffentlichen Listen als „Spieler“.
        </p>
        <Link to="/benutzername?next=%2Fmein-bereich" data-testid="username-hint-choose" className="tls-btn tls-btn--secondary mt-3 inline-flex min-h-11 items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
          Benutzername wählen
        </Link>
      </div>
      <button type="button" onClick={dismiss} aria-label="Hinweis schließen" data-testid="username-hint-close" className="absolute right-2 top-2 inline-flex h-10 w-10 items-center justify-center rounded-sm text-white/45 hover:text-white">
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </section>
  );
}
