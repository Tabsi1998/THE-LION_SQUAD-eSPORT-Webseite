import { Suspense, useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { useOptionalAuth } from "@/context/AuthContext";
import { lazyPage } from "@/lib/chunkReload";
import { ONBOARDING_START_EVENT, onboardingDue, onboardingQuiet } from "@/lib/onboarding";

// Lädt der Rundgang nicht (veraltet nach einem Deploy, Netz weg), gilt er als geschlossen - nichts wartet auf ihn. Gemerkt
// ist dann nichts: Von selbst kommt er beim nächsten Besuch wieder.
function Gone({ onClose }) {
  useEffect(() => { onClose?.(); }, [onClose]);
  return null;
}

// Der Rundgang selbst lädt erst, wenn er kommt (#2650: der Start bleibt klein).
const OnboardingTour = lazyPage(
  () => import("@/components/onboarding/OnboardingTour").then((module) => ({ default: module.OnboardingTour })),
  { optional: true, fallback: Gone },
);

// Wann der Rundgang kommt (#2690): von selbst einmal für neue Konten (lib/onboarding, onboardingDue) - nie auf Seiten der
// Verwaltung, der Anmeldung oder der Einwilligung; sonst, wenn jemand „Rundgang wiederholen“ oder den Hinweis in Mein
// Bereich wählt. Ein anderes Konto (oder Abmelden) beendet einen offenen Rundgang.
export function OnboardingHost() {
  const auth = useOptionalAuth();
  const user = auth?.user || null;
  const { pathname } = useLocation();
  const [run, setRun] = useState(null);
  const userId = user?.id || null;
  const due = onboardingDue(user);
  const quiet = onboardingQuiet(pathname);

  useEffect(() => {
    setRun(null);
  }, [userId]);

  useEffect(() => {
    if (due && !quiet) setRun((current) => current || { mode: "auto" });
  }, [due, quiet]);

  useEffect(() => {
    // Der Start darf sagen, wohin der Fokus danach geht (`returnTo`) - falls sein Knopf dann weg ist (Review N5).
    const start = (event) => setRun({ mode: "manual", at: Date.now(), returnTo: typeof event?.detail?.returnTo === "function" ? event.detail.returnTo : null });
    window.addEventListener(ONBOARDING_START_EVENT, start);
    return () => window.removeEventListener(ONBOARDING_START_EVENT, start);
  }, []);

  if (!run || !userId || quiet) return null;
  return (
    <Suspense fallback={null}>
      <OnboardingTour key={run.at || run.mode} returnTo={run.returnTo || null} onClose={() => setRun(null)} />
    </Suspense>
  );
}
