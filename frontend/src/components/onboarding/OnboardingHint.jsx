import { useEffect, useState } from "react";
import { Compass, X } from "lucide-react";
import { useOptionalAuth } from "@/context/AuthContext";
import { closeOnboardingHint, loadOnboardingState, onboardingFields, startOnboarding } from "@/lib/onboarding";

/** Die Überschrift von Mein Bereich - dorthin geht der Fokus, wenn der Hinweis (und mit ihm sein Knopf) weg ist (Review N5). */
function pageHeading() {
  return document.querySelector("[data-mein-bereich-titel]");
}

/** Hat dieses Konto vom Rundgang noch gar nichts gesehen und den Hinweis nicht geschlossen? Neue Konten bekommen ihn von
 *  selbst (OnboardingHost) - für sie gibt es keinen Hinweis. */
export function hintPossible(user) {
  return Boolean(user?.id && user.onboarding_auto !== true && !user.onboarding_seen_at && !user.onboarding_completed_at && !user.onboarding_hint_closed_at);
}

// Der Hinweis „Kurzer Rundgang?“ in Mein Bereich (#2690) - nur für ältere Konten, die den Rundgang nie gesehen haben: Er
// wird ihnen nicht aufgedrängt, nur angeboten. Ob er steht, sagt der Server (GET /users/me/onboarding → `hint`). Schließen
// merkt der Server; „Rundgang starten“ startet ihn, damit gilt er als gesehen und der Hinweis verschwindet.
export function OnboardingHint() {
  const auth = useOptionalAuth();
  const user = auth?.user || null;
  const setUser = auth?.setUser;
  const possible = hintPossible(user);
  const [hint, setHint] = useState(false);

  useEffect(() => {
    if (!possible) {
      setHint(false);
      return undefined;
    }
    let alive = true;
    loadOnboardingState().then(
      (data) => { if (alive) setHint(Boolean(data?.hint)); },
      () => { if (alive) setHint(false); },
    );
    return () => { alive = false; };
  }, [possible]);

  if (!possible || !hint) return null;

  const dismiss = async () => {
    setHint(false);
    // Mit dem Hinweis geht sein Knopf - der Fokus springt auf die Überschrift statt ins Leere.
    window.requestAnimationFrame(() => pageHeading()?.focus({ preventScroll: true }));
    try {
      const data = await closeOnboardingHint();
      setUser?.((current) => (current ? { ...current, ...onboardingFields(data) } : current));
    } catch {
      // Geht das Merken schief, steht der Hinweis beim nächsten Besuch eben noch einmal da.
    }
  };

  return (
    <section aria-labelledby="onboarding-hint-title" data-testid="onboarding-hint" className="tls-mb-tour relative mb-6 flex items-start gap-3 rounded-sm border border-[#29B6E8]/30 bg-[#121212] p-4 pr-12">
      <span className="tls-mb-tour__icon inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-sm border border-[#29B6E8]/35 bg-[#29B6E8]/[0.08] text-brand" aria-hidden="true">
        <Compass className="h-5 w-5" />
      </span>
      <div className="min-w-0">
        <h2 id="onboarding-hint-title" className="tls-type-card text-white">Kurzer Rundgang?</h2>
        <p className="mt-1 tls-type-small text-white/65">In sechs Schritten zeigen wir dir, wo du Profil, Events, Turniere, Erfolge, die App und deine Benachrichtigungen findest.</p>
        <button type="button" onClick={() => startOnboarding({ returnTo: pageHeading })} data-testid="onboarding-hint-start" className="tls-btn tls-btn--secondary mt-3 inline-flex min-h-11 items-center gap-2 rounded-sm px-4 py-2 tls-type-label">
          Rundgang starten
        </button>
      </div>
      <button type="button" onClick={dismiss} aria-label="Hinweis schließen" data-testid="onboarding-hint-close" className="absolute right-2 top-2 inline-flex h-10 w-10 items-center justify-center rounded-sm text-white/45 hover:text-white">
        <X className="h-4 w-4" aria-hidden="true" />
      </button>
    </section>
  );
}
