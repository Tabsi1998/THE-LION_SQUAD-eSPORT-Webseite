import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Plattform-Feld (#2281): im Profil ist das am Spiel gekennzeichnete Feld als Plattform erkennbar - mit dem Satz, was ohne
// Pflicht gilt.

vi.mock("./LeagueEligibilityNotice", () => ({ LeagueEligibilityNotice: () => null }));
vi.mock("./LeagueIdNotice", () => ({ LeagueIdNotice: () => null }));
vi.mock("@/components/tls/HelpLink", () => ({ HelpLink: () => null }));

const { GamingTab } = await import("./GamingTab");

const FORM = { favorite_games: "", main_platforms: [], input_devices: [], gaming_subscriptions: [], preferred_role: "", game_ids: {}, followed_game_ids: [] };

function renderWith(fields) {
  const groups = [{ slug: "cod", title: "Call of Duty", games: ["Call of Duty"], fields }];
  return render(<MemoryRouter><GamingTab form={FORM} set={() => {}} setGameId={() => {}} gameIdGroups={groups} /></MemoryRouter>);
}

test("das Plattform-Feld trägt den Hinweis, andere Felder nicht", () => {
  renderWith([
    { key: "activision_id", label: "Activision ID", required: true },
    { key: "plattform", label: "Plattform", required: false, options: ["PC", "PS5"], platform: true },
  ]);
  expect(screen.getByTestId("profile-game-id-platform-cod-plattform")).toHaveTextContent("Deine Plattform");
  expect(screen.getByTestId("profile-game-id-platform-cod-plattform")).toHaveTextContent("es zählt der aktuelle Wert");
  expect(screen.queryByTestId("profile-game-id-platform-cod-activision_id")).toBeNull();
});

test("als Pflichtfeld ohne den Satz zum Umstellen", () => {
  renderWith([{ key: "plattform", label: "Plattform", required: true, options: ["PC"], platform: true }]);
  expect(screen.getByTestId("profile-game-id-platform-cod-plattform")).not.toHaveTextContent("jederzeit ändern");
});

// Neue Turniere (#3298): „Benachrichtige mich bei neuen Turnieren für …“ aus dem Spielekatalog - speichert sofort.
const GAMES = [
  { id: "fc", name: "EA FC 26" },
  { id: "kart", name: "Mario Kart World" },
  { id: "alt", name: "Altes Spiel", status: "archived" },
];

test("die Spiele für neue Turniere: Tipp wählt und speichert sofort", () => {
  const setNow = vi.fn();
  render(<MemoryRouter><GamingTab form={FORM} set={() => {}} setNow={setNow} setGameId={() => {}} gameIdGroups={[]} games={GAMES} /></MemoryRouter>);
  expect(screen.getByText("Benachrichtige mich bei neuen Turnieren für …")).toBeInTheDocument();
  expect(screen.queryByTestId("profile-followed-games-alt")).toBeNull();
  expect(screen.getByTestId("profile-followed-games-hint")).toHaveTextContent("Wähl deine Spiele");
  fireEvent.click(screen.getByTestId("profile-followed-games-fc"));
  expect(setNow).toHaveBeenCalledWith("followed_game_ids", ["fc"]);
});

test("gewählte Spiele lassen sich abwählen, der Hinweis nennt die Einstellungen", () => {
  const setNow = vi.fn();
  const form = { ...FORM, followed_game_ids: ["fc", "alt"] };
  render(<MemoryRouter><GamingTab form={form} set={() => {}} setNow={setNow} setGameId={() => {}} gameIdGroups={[]} games={GAMES} /></MemoryRouter>);
  expect(screen.getByTestId("profile-followed-games-alt")).toHaveTextContent("Altes Spiel – archiviert");
  expect(screen.getByTestId("profile-followed-games-hint")).toHaveTextContent("Benachrichtigungen → Neue Turniere");
  fireEvent.click(screen.getByTestId("profile-followed-games-alt"));
  expect(setNow).toHaveBeenCalledWith("followed_game_ids", ["fc"]);
});

test("ohne Spielekatalog keine Auswahl", () => {
  renderWith([{ key: "plattform", label: "Plattform", required: true, options: ["PC"], platform: true }]);
  expect(screen.queryByTestId("profile-followed-games")).toBeNull();
});
