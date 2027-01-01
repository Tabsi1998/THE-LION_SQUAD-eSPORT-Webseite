// Die Reiterleiste der Community (#1270) - wie der Tab „Community“ der App (Chats · Teams · Spieler · Bestenlisten). Auf der
// Website sind Jahreswertung und Erfolge je eine ganze Seite, Server gibt es nur hier. Eine Verteilerseite gibt es nicht
// mehr: /community öffnet den ersten Reiter - mit Konto die Chats, als Gast die Teams (Chats brauchen ein Konto).

export const COMMUNITY_TABS = [
  { key: "chats", to: "/messages", label: "Chats", authOnly: true, match: (path) => path === "/messages" || path.startsWith("/messages/") },
  { key: "teams", to: "/teams", label: "Teams", match: (path) => path === "/teams" },
  { key: "players", to: "/players", label: "Spieler", match: (path) => path === "/players" },
  { key: "season", to: "/seasons/current", label: "Jahreswertung", match: (path) => path.startsWith("/seasons/") },
  { key: "achievements", to: "/achievements", label: "Erfolge", match: (path) => path === "/achievements" },
  { key: "servers", to: "/servers", label: "Server", match: (path) => path === "/servers" },
];

/** Die Reiter für diese Person - Gäste ohne Chats. */
export function communityTabs(signedIn) {
  return COMMUNITY_TABS.filter((tab) => signedIn || !tab.authOnly);
}

/** Der Reiter einer Adresse - oder `null`: dann steht dort keine Reiterleiste (etwa auf einer Teamseite). */
export function activeCommunityTab(pathname) {
  const path = String(pathname || "/").replace(/\/+$/, "") || "/";
  return COMMUNITY_TABS.find((tab) => tab.match(path))?.key || null;
}

/** Wohin /community führt: der erste Reiter. */
export function communityStart(signedIn) {
  return communityTabs(signedIn)[0].to;
}
