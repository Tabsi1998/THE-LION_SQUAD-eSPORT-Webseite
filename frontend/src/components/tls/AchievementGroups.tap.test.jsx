import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AchievementGroupsView } from "./AchievementGroups";

// Vitrine und Profil (#2763): auch die Medaille im Kopf einer Gruppe (höchste erreichte Stufe) feiert beim Antippen - als
// eigener Button neben dem Aufklapp-Knopf, der Kopf klappt dabei nicht auf. Offene Gruppen bleiben still.

const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };
const PLAYS = {
  code: "matches_played", name: "Spielmacher", category: "match", art: "gamepad", icon: "swords", accent_color: "#23AAE1",
  description: "Matches spielen.", earned_count: 2, tier_count: 3,
  tiers: [
    { code: "mp_1", name: "Spielmacher I", material: "wood", rank: 1, level: 1, earned: true, earned_at: "2026-10-01T10:00:00Z", points: 5, current: 30, target: 10 },
    { code: "mp_2", name: "Spielmacher II", material: "iron", rank: 2, level: 1, earned: true, earned_at: "2026-11-01T10:00:00Z", points: 10, current: 30, target: 25 },
    { code: "mp_3", name: "Spielmacher III", material: "bronze", rank: 3, level: 1, earned: false, points: 20, current: 30, target: 50, percent: 60 },
  ],
};
const OPEN = {
  code: "wins", name: "Siege", category: "match", art: "star", icon: "trophy", accent_color: "#23AAE1", description: "Gewinnen.", earned_count: 0, tier_count: 1,
  tiers: [{ code: "wins_1", name: "Siege I", material: "wood", rank: 1, level: 1, earned: false, points: 5, current: 0, target: 1, percent: 0 }],
};

beforeEach(() => {
  window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
  window.matchMedia = (query) => ({ matches: false, media: query, addEventListener() {}, removeEventListener() {} });
});

afterEach(() => {
  window.matchMedia = original.matchMedia;
  window.Element.prototype.animate = original.animate;
  document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
});

test("die Medaille im Kopf feiert die höchste erreichte Stufe, ohne die Gruppe aufzuklappen", () => {
  render(<MemoryRouter><AchievementGroupsView groups={[PLAYS, OPEN]} /></MemoryRouter>);
  const card = screen.getByTestId("achievement-group-matches_played");
  const medal = within(card).getByRole("button", { name: "Spielmacher II feiern" });
  expect(medal).toHaveAttribute("data-testid", "achievement-group-medal-matches_played");
  fireEvent.click(medal);
  expect(document.querySelector(".tls-medal-burst[data-material='iron']")).not.toBeNull();
  expect(screen.queryByTestId("achievement-group-matches_played-tiers")).toBeNull();
  // Der Aufklapp-Knopf bleibt der erste Button im Kopf und klappt weiter auf.
  fireEvent.click(within(card).getAllByRole("button")[0]);
  expect(screen.getByTestId("achievement-group-matches_played-tiers")).toBeInTheDocument();
});

test("eine Gruppe ohne erreichte Stufe hat keine Medaille zum Feiern", () => {
  render(<MemoryRouter><AchievementGroupsView groups={[OPEN]} /></MemoryRouter>);
  expect(screen.queryByTestId("achievement-group-medal-wins")).toBeNull();
  expect(within(screen.getByTestId("achievement-group-wins")).queryByRole("button", { name: /feiern/ })).toBeNull();
});
