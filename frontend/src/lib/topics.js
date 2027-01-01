// Jedes Thema an genau einem Ort (#1150) - die Website hält dieselbe Zuordnung wie die App (mobile/src/navigation/topics.ts).
// Elf Dinge waren an zwei oder drei Stellen erreichbar; jedes hat jetzt einen Ort, alte Adressen leiten weiter. Der
// Wächter-Test (topics.test.js) prüft das Hauptmenü, das Benutzermenü und die Handy-Leiste gegen diese Liste.

export const WEB_TOPICS = [
  { topic: "Rechnungen", place: "Einstellungen → Rechnungen & Unterlagen", path: "/einstellungen/rechnungen", menu: null },
  // #1255: die eigenen Schreiben aus der Vereinsakte - nicht mehr zwischen den Vereinsdokumenten.
  { topic: "Persönliche Unterlagen", place: "Einstellungen → Rechnungen & Unterlagen → Unterlagen", path: "/einstellungen/rechnungen?tab=unterlagen", menu: null },
  { topic: "Nachrichten", place: "Community → Chats", path: "/messages", menu: "Community" },
  { topic: "Benachrichtigungen", place: "die Glocke", path: "/notifications", menu: null },
  { topic: "Meine Mitgliedschaft", place: "Einstellungen → Mitgliedschaft", path: "/einstellungen/mitgliedschaft", menu: null },
  { topic: "Öffentliches Profil", place: "Einstellungen → Profil → „So sehen andere mich“", path: null, menu: null },
  { topic: "Erfolge", place: "deine im Profil, die Bestenliste unter Community", path: "/achievements", menu: "Community" },
  { topic: "Galerie", place: "Verein", path: "/galerie", menu: "Verein" },
  { topic: "Saison-Deko und Einstellungen", place: "Einstellungen → Konto & Sicherheit → Darstellung (Gäste: am Handy im Menü, am PC in der Fußzeile)", path: "/einstellungen/konto?tab=appearance", menu: null },
  { topic: "Fast Laps", place: "eSports → Fast Lap", path: "/fastlap", menu: "eSports" },
  { topic: "Mitgliedervorteile", place: "Einstellungen → Verein → Vorteile", path: "/einstellungen/verein/vorteile", menu: null },
  { topic: "Interne Termine", place: "Events, gold markiert", path: null, menu: null },
  // Dazu aus #1150 (Web): „Teams entdecken“ nur noch unter Community.
  { topic: "Teams", place: "Community → Teams", path: "/teams", menu: "Community" },
  // #1270: keine Verteilerseite mehr - die Community-Seiten tragen eine gemeinsame Reiterleiste, /community öffnet den
  // ersten Reiter. Deshalb steht /community nicht mehr im Menü.
  { topic: "Community-Bereich", place: "die Reiterleiste Chats · Teams · Spieler · Jahreswertung · Erfolge · Server", path: "/community", menu: null },
];
