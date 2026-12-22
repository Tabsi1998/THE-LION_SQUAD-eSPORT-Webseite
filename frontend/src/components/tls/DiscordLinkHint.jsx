import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { CheckCircle2, Link2, X } from "lucide-react";
import { api } from "@/lib/api";
import { reiterPfad } from "@/lib/meinBereichSeiten";

// „Discord verknüpfen“ im Start über „Zu tun“ (#2240): nur solange das Konto kein Discord verknüpft hat und die Website Discord
// anbietet - das sagt der Server (`/me/discord-link-hint`). Der Knopf startet den bestehenden Weg Profil → Socials gleich mit
// Discord. Wegklicken merkt der Server für 30 Tage, in Web und App gleich. Eben verknüpft, kommt statt der Karte einmal die
// Bestätigung (`confirm`), was jetzt im Discord passiert - weggeklickt ist sie weg.
export const DISCORD_LINK_PATH = reiterPfad("profil", "socials", "link=discord");

export function DiscordLinkHint() {
  const [mode, setMode] = useState("");

  useEffect(() => {
    let alive = true;
    // Bewusst still: eine Werbekarte - scheitert die Abfrage, fehlt sie einfach; Mein Bereich geht ohne sie.
    api.get("/me/discord-link-hint")
      .then(({ data }) => { if (alive) setMode(data?.confirm ? "confirm" : data?.show ? "hint" : ""); })
      .catch(() => {});
    return () => { alive = false; };
  }, []);

  if (!mode) return null;

  const dismiss = async () => {
    setMode("");
    try {
      await api.post("/me/discord-link-hint/close");
    } catch {
      // Geht das Merken schief, steht die Karte beim nächsten Besuch eben noch einmal da.
    }
  };

  if (mode === "confirm") {
    return (
      <section aria-labelledby="discord-link-confirm-title" data-testid="discord-link-confirm" className="relative flex items-start gap-3 rounded-sm border border-ok/35 bg-[#121212] p-4 pr-12">
        <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-ok/35 bg-ok/[0.08] text-ok" aria-hidden="true">
          <CheckCircle2 className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <h2 id="discord-link-confirm-title" className="tls-type-card text-white">Discord ist verknüpft</h2>
          <p className="mt-1 tls-type-small text-white/65">
            Vergibt der Server Rang-Rollen, bekommst du deine in den nächsten Minuten. Ab jetzt zählen deine Nachrichten für Erfolge und XP, und
            zu Turnieren und Events meldest du dich direkt im Discord an.
          </p>
        </div>
        <button type="button" onClick={dismiss} aria-label="Ausblenden" title="Ausblenden" data-testid="discord-link-confirm-close" className="absolute right-2 top-2 inline-flex h-10 w-10 items-center justify-center rounded-sm text-white/45 hover:text-white">
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </section>
    );
  }

  return (
    <section aria-labelledby="discord-link-hint-title" data-testid="discord-link-hint" className="relative flex items-start gap-3 rounded-sm border border-brand/30 bg-[#121212] p-4 pr-12">
      <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-brand/35 bg-brand/[0.08] text-brand" aria-hidden="true">
        <Link2 className="h-5 w-5" />
      </span>
      <div className="min-w-0">
        <h2 id="discord-link-hint-title" className="tls-type-card text-white">Discord verknüpfen</h2>
        <p className="mt-1 tls-type-small text-white/65">
          Ein Klick, und unser Discord kennt dich: deine Rang-Rolle am Server, Erfolge fürs Mitmachen und die Anmeldung zu
          Turnieren und Events direkt im Discord.
        </p>
        <Link to={DISCORD_LINK_PATH} data-testid="discord-link-hint-link" className="tls-btn tls-btn--secondary mt-3 inline-flex min-h-11 items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
          Discord verknüpfen
        </Link>
      </div>
      <button type="button" onClick={dismiss} aria-label="Für 30 Tage ausblenden" title="Für 30 Tage ausblenden" data-testid="discord-link-hint-close" className="absolute right-2 top-2 inline-flex h-10 w-10 items-center justify-center rounded-sm text-white/45 hover:text-white">
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </section>
  );
}
