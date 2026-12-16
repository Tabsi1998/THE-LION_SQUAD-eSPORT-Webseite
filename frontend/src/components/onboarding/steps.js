import { Bell, CalendarDays, Smartphone, Trophy, UserRound, Medal } from "lucide-react";

// Die Schritte des Rundgangs (#2690) - dieselben Schlüssel wie am Server (backend/services/onboarding.py, STEPS): fertig
// ist er erst, wenn jeder gezeigt wurde. Je Schritt ein kurzer Text, der Weg dorthin und - wo es ihn auf dem Bildschirm
// gibt - der Bereich, der hervorgehoben wird. `targets` sind Kandidaten in Reihenfolge; der erste sichtbare gilt (am PC die
// Kopfzeile, am Handy die Leiste unten). Ohne sichtbares Ziel steht nur die Karte mit dem Weg.
// Die Texte gibt Fabian frei (#2690).
export const TOUR_STEPS = [
  {
    key: "profile",
    icon: UserRound,
    title: "Dein Profil",
    text: "Mit Bild und Namen erkennen dich andere – in Teams, Turnieren und Ranglisten.",
    path: ["Einstellungen", "Profil", "Grunddaten"],
    targets: ['[data-testid="nav-user"]', '[data-testid="bottom-nav-profile"]'],
  },
  {
    key: "events",
    icon: CalendarDays,
    title: "Events",
    text: "Vereinsabende, Turniertage und mehr: Hier meldest du dich an und siehst, wer dabei ist.",
    path: ["Events"],
    targets: ['[data-testid="site-header"] nav a[href="/events"]', '[data-testid="bottom-nav-events"]'],
  },
  {
    key: "tournaments",
    icon: Trophy,
    title: "Turniere",
    text: "Online und vor Ort, allein oder im Team: anmelden, einchecken, Ergebnisse eintragen.",
    path: ["eSports", "Turniere"],
    targets: ['[data-testid="nav-esports"]', '[data-testid="site-header"] nav a[href="/tournaments"]', '[data-testid="nav-mobile-toggle"]'],
  },
  {
    key: "achievements",
    icon: Medal,
    title: "Erfolge",
    text: "Für vieles, was du hier tust, gibt es Erfolge – auch für diesen Rundgang, wenn du ihn bis zum Ende gehst. Deine stehen in deinem Profil.",
    path: ["Community", "Erfolge"],
    targets: ['[data-testid="nav-community"]', '[data-testid="bottom-nav-community"]'],
  },
  {
    key: "app",
    icon: Smartphone,
    title: "Die LionsAPP",
    text: "Termine, Turniere, Chats und dein Profil am Handy – mit demselben Konto wie hier.",
    path: ["Einstellungen", "Konto & Sicherheit", "App & Rechtliches"],
    targets: [],
  },
  {
    key: "notifications",
    icon: Bell,
    title: "Benachrichtigungen",
    text: "Die Glocke zeigt, was neu ist. Was wie zu dir kommt – Glocke, Push oder Mail –, stellst du selbst ein.",
    path: ["Einstellungen", "Benachrichtigungen"],
    targets: ['[data-testid="notification-bell"]'],
  },
];

export const TOUR_KEYS = TOUR_STEPS.map((step) => step.key);

/** Das erste sichtbare Ziel eines Schritts - oder null. Sichtbar heißt: hat eine Fläche und liegt im Fenster. */
export function findTarget(step, doc = typeof document === "undefined" ? null : document) {
  if (!doc || !step?.targets?.length) return null;
  const view = doc.defaultView;
  const width = view?.innerWidth || 0;
  const height = view?.innerHeight || 0;
  for (const selector of step.targets) {
    let candidates = [];
    try {
      candidates = Array.from(doc.querySelectorAll(selector));
    } catch {
      candidates = [];
    }
    for (const element of candidates) {
      const rect = element.getBoundingClientRect();
      if (rect.width < 1 || rect.height < 1) continue;
      if (rect.bottom <= 0 || rect.right <= 0 || (height && rect.top >= height) || (width && rect.left >= width)) continue;
      return element;
    }
  }
  return null;
}
