import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// Konten einmal sauber (#527): ein Kasten, zwei Gruppen (Socials, Spielkonten), jedes Konto genau einmal.
// Ein bestätigtes Konto ersetzt den getippten Namen derselben Plattform; Haken, Farbe und Link je Zeile.

vi.mock("@/lib/api", () => ({ api: { get: vi.fn(), post: vi.fn() }, formatRequestError: (e, f) => f, resolveMediaUrl: (v) => v || "" }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: null }) }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/CookieConsent", () => ({ useCookieConsent: () => ({ consent: {}, allow: () => {} }) }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { AccountsCard, GameRanksCard, accountGroups, psnProfileUrl } = await import("./PublicProfilePage");

const PROFILE = {
  discord_name: "paula#0001", youtube_handle: "@paula", psn_id: "paula_psn", nintendo_fc: "SW-1234-5678-9012", steam_id: "76561198000000001", website: "https://paula.example/",
  verified_platforms: ["discord", "steam"],
  linked_accounts: [
    { platform: "discord", label: "Discord", handle: "paula", display_name: "Paula B.", linked_at: "2026-09-22T20:00:00Z", url: "https://discord.com/users/123" },
    { platform: "steam", label: "Steam", handle: "76561198000000001", display_name: "76561198000000001", linked_at: "2026-09-23T20:00:00Z", url: "https://steamcommunity.com/profiles/76561198000000001" },
  ],
  mastodon_handle: "paula@mastodon.example",
};

test("accountGroups: verknüpft schlägt getippt, Socials und Spielkonten getrennt, Zähler nur für bestätigte", () => {
  const groups = accountGroups(PROFILE);
  // Mastodon ist seit Welle 3 (#547) eine bekannte Plattform; Einträge außerhalb der Profilfelder gibt es nicht mehr (#2113).
  expect(groups.socials.map((e) => e.key)).toEqual(["discord", "youtube", "mastodon", "website"]);
  expect(groups.socials[0]).toMatchObject({ title: "Paula B.", detail: "Discord · paula · seit Di 22. September", verified: true, url: "https://discord.com/users/123" });
  expect(groups.socials[1]).toMatchObject({ title: "paula", detail: "YouTube", verified: false, url: "https://www.youtube.com/@paula" });
  expect(groups.socials[2]).toMatchObject({ label: "Mastodon", url: "https://mastodon.example/@paula" });
  expect(groups.socials[3]).toMatchObject({ title: "paula.example", url: "https://paula.example/" });
  expect(accountGroups({ socials: [{ platform: "kick", value: "alt" }] }).socials).toEqual([]);
  expect(groups.games.map((e) => e.key)).toEqual(["steam", "psn", "nintendo"]);
  expect(groups.games[0]).toMatchObject({ title: "Steam-Profil", detail: "Steam · 76561198000000001 · seit Mi 23. September", verified: true });
  // #891: getippt, aber verlinkt; Nintendo hat keine Profilseite im Netz und bleibt zum Kopieren.
  expect(groups.games[1]).toMatchObject({ title: "paula_psn", label: "PlayStation", url: "https://profile.playstation.com/paula_psn", verified: false });
  expect(groups.games[2]).toMatchObject({ key: "nintendo", url: "", verified: false });
  expect(groups.verifiedCount).toBe(2);
  expect(accountGroups(null)).toEqual({ socials: [], games: [], verifiedCount: 0 });
});

test("Konten-Kasten: eine Zeile je Konto mit Farbe, Haken, Link oder Kopieren", () => {
  render(<MemoryRouter><AccountsCard groups={accountGroups(PROFILE)} /></MemoryRouter>);
  const box = screen.getByTestId("public-profile-accounts");
  expect(box).toHaveTextContent("Konten");
  expect(screen.getByTestId("public-profile-socials")).toHaveTextContent("Socials");
  expect(screen.getByTestId("public-profile-gaming-ids")).toHaveTextContent("Spielkonten");
  const discord = screen.getByTestId("profile-account-discord");
  expect(discord).toHaveAttribute("href", "https://discord.com/users/123");
  expect(discord).toHaveTextContent("Paula B.");
  expect(discord).toHaveTextContent("Discord · paula · seit Di 22. September");
  expect(discord.style.getPropertyValue("--social-color")).toBe("#5865F2");
  expect(screen.getByTestId("profile-account-discord-verified")).toBeInTheDocument();
  expect(box).not.toHaveTextContent("paula#0001"); // der getippte Discord-Name weicht dem bestätigten Konto
  const steam = screen.getByTestId("profile-account-steam");
  expect(steam).toHaveTextContent("Steam-Profil");
  expect(steam).not.toHaveTextContent("76561198000000001 · 76561198000000001");
  expect(steam.style.getPropertyValue("--social-color")).toBe("#66C0F4");
  const psn = screen.getByTestId("profile-account-psn");
  expect(psn.tagName).toBe("A");
  expect(psn).toHaveAttribute("href", "https://profile.playstation.com/paula_psn");
  expect(screen.getByTestId("profile-account-nintendo").tagName).toBe("BUTTON");
  expect(psn).toHaveTextContent("paula_psn");
  expect(screen.queryByTestId("profile-account-psn-verified")).toBeNull();
});

test("PSN-ID: gültige Online-ID und eingefügte Profil-Adresse werden verlinkt, alles andere nicht (#891)", () => {
  expect(psnProfileUrl("Tabsi98")).toBe("https://profile.playstation.com/Tabsi98");
  expect(psnProfileUrl(" paula_psn ")).toBe("https://profile.playstation.com/paula_psn");
  expect(psnProfileUrl("https://profile.playstation.com/Tabsi-98?share=1")).toBe("https://profile.playstation.com/Tabsi-98");
  for (const bad of ["", "ab", "1abc", "zu_lang_fuer_psn_x", "Tabsi 98", "Täbsi", "<script>", "https://evil.example/Tabsi98"]) {
    expect(psnProfileUrl(bad)).toBe("");
  }
});

test("Spiel-Ränge (#2243): Emblem vom Server, ohne Emoji ein Ersatz, ohne Ränge kein Kasten", () => {
  const { unmount } = render(<GameRanksCard ranks={[
    { code: "V", game: "Valorant", rank: "Radiant", top: true, emblem_url: "https://cdn.discordapp.com/emojis/802.gif?size=128" },
    { code: "LoL", game: "League of Legends", rank: "Gold", top: false, emblem_url: "" },
  ]} />);
  expect(screen.getByTestId("public-profile-game-ranks")).toHaveTextContent("Spiel-Ränge");
  expect(screen.getByTestId("profile-game-rank-V")).toHaveTextContent("ValorantRadiant");
  const emblem = screen.getByTestId("profile-game-rank-V-emblem");
  expect(emblem).toHaveAttribute("src", "https://cdn.discordapp.com/emojis/802.gif?size=128");
  expect(emblem).toHaveAttribute("width", "32");
  expect(screen.getByTestId("profile-game-rank-LoL")).toHaveTextContent("League of LegendsGold");
  expect(screen.queryByTestId("profile-game-rank-LoL-emblem")).toBeNull();
  unmount();
  render(<GameRanksCard ranks={[]} />);
  expect(screen.queryByTestId("public-profile-game-ranks")).toBeNull();
});
