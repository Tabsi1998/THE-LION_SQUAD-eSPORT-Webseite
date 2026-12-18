import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";

// Kontrast-Wächter (#2412, F18 aus dem Audit vom 06.10.): Weiß mit wenig Deckkraft liegt auf unserem Grund (#0A0A0A bis
// #1F1F24) unter WCAG AA - white/40 hat 3,8 : 1, white/25 nur 2,1 : 1, nötig sind 4,5 : 1 für Text und 3 : 1 für
// Bedienelemente. Leiser Text nimmt die Rolle text-quiet (6,1 : 1) oder text-muted-text (9,6 : 1). Die Liste wächst mit
// jeder Fläche, die umgestellt ist.
const CHECKED = [
  // Die Verleihung (#2740): Hinweistexte nicht dunkler als text-white/60 - besser die Rollen.
  "components/achievements/ceremony/Ceremony.jsx",
  "components/achievements/ceremony/stages.jsx",
  // Medaillen antippen (#2763): angeheftete Karte, Antipp-Fläche und die Dashboard-Kachel.
  "components/achievements/MedalTap.jsx",
  "components/achievements/PinnedMedalCard.jsx",
  "components/tls/AchievementsTile.jsx",
  "components/tls/AdminLayout.jsx",
  "components/tls/BottomNav.jsx",
  "components/tls/NotificationRow.jsx",
  // Die häufigsten Admin-Seiten (#2484): Turniere, Events, Mitglieder, Benutzer, News, Übersicht.
  "pages/admin/AdminDashboardPage.jsx",
  "pages/admin/AdminEventEditPage.jsx",
  "pages/admin/AdminEventsPage.jsx",
  "pages/admin/AdminMembersPage.jsx",
  "pages/admin/AdminMembershipApplicationsPage.jsx",
  "pages/admin/AdminNewsEditPage.jsx",
  "pages/admin/AdminNewsPage.jsx",
  "pages/admin/AdminTournamentEditPage.jsx",
  "pages/admin/AdminTournamentFromTemplatePage.jsx",
  "pages/admin/AdminTournamentGuidePage.jsx",
  "pages/admin/AdminTournamentNewPage.jsx",
  "pages/admin/AdminTournamentsPage.jsx",
  "pages/admin/AdminUsersPage.jsx",
];

// Ganze Ordner (#2484): jede Datei darin, auch neue - die öffentliche Seite zuerst.
// Alle Unterordner der Verwaltung (#2484, Teil 4).
const CHECKED_DIRS = [
  "pages/public",
  "pages/admin/achievements",
  "pages/admin/advent",
  "pages/admin/dolibarr",
  "pages/admin/duty",
  "pages/admin/event",
  "pages/admin/f1",
  "pages/admin/feedback",
  "pages/admin/finance",
  "pages/admin/gallery",
  "pages/admin/gameServers",
  "pages/admin/games",
  "pages/admin/league",
  "pages/admin/maps",
  "pages/admin/media",
  "pages/admin/members",
  "pages/admin/membership",
  "pages/admin/moderation",
  "pages/admin/ops",
  "pages/admin/prizes",
  "pages/admin/referenceSeries",
  "pages/admin/settings",
  "pages/admin/sponsors",
  "pages/admin/tournament",
];

function sourceFiles(rel) {
  const full = path.join(process.cwd(), "src", rel);
  return readdirSync(full).flatMap((name) => {
    const child = `${rel}/${name}`;
    if (statSync(path.join(full, name)).isDirectory()) return sourceFiles(child);
    return /\.[jt]sx?$/.test(name) && !/\.(test|spec)\.[jt]sx?$/.test(name) ? [child] : [];
  });
}

const FILES = [...CHECKED, ...CHECKED_DIRS.flatMap(sourceFiles)];

// text-white/5 … text-white/44 (auch hinter hover:, placeholder: usw.) - ab 45 % reicht es auf dem dunkelsten Grund knapp.
const TOO_FAINT = /(?:^|[\s"'`:])(?:placeholder:)?text-white\/(?:[1-9]|[1-3]\d|4[0-4])(?![\d])/g;

test("die Ordner-Liste findet Dateien (sonst prüft der Wächter nichts)", () => {
  expect(FILES.length).toBeGreaterThan(CHECKED.length + 30);
});

test.each(FILES)("%s: kein Text unter WCAG AA (white/5 bis white/44)", (file) => {
  const text = readFileSync(path.join(process.cwd(), "src", file), "utf8");
  const found = (text.match(TOO_FAINT) || []).map((hit) => hit.trim());
  expect(found).toEqual([]);
});
