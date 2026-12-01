import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AchievementGroupsView, groupCountLabel, isLegendaryTier } from "./AchievementGroups";

// Gefundene Geheime „spackten rum“: Level 5 aus der alten Leiter machte sie rot wie Legendär, die Karte pulsierte, das
// Fragezeichen drehte sich endlos und blieb in der Liste stehen - als wäre der Erfolg noch verborgen. Dazu stand bei
// noch nicht erreichten Gruppen „Locked“ statt Deutsch.

const SNOW_KING = {
  code: "snow_king", name: "Schneekönig", category: "hidden", hidden: true, art: "snow-king", icon: "snowflake",
  accent_color: "#A855F7", description: "Fünfzig Schneeflocken gefangen.", earned_count: 1, tier_count: 1,
  tiers: [{ code: "snow_king_1", name: "Schneekönig I", material: "hidden", material_color: "#A855F7", level: 5, level_name: "Geheim",
    rank: 9, earned: true, earned_at: "2026-11-20T10:00:00+00:00", points: 40, description: "Gefunden.", art: "snow-king", current: 50, target: 50, percent: 100 }],
};
const EHRENLOEWE = {
  code: "ehrenloewe", name: "Ehrenlöwe", category: "special", art: "honor-lion", icon: "crown", accent_color: "#FF3B30",
  description: "Die höchste Ehrung des Vereins.", earned_count: 1, tier_count: 1,
  tiers: [{ code: "ehrenloewe_1", name: "Ehrenlöwe I", material: "legendary", material_color: "#FF3B30", level: 5, level_name: "Legendär",
    rank: 8, earned: true, points: 250, description: "Ehrenlöwe des Vereins.", art: "honor-lion", current: 0, target: 0, percent: 100, manual_only: true }],
};
const MEMBER_CARD = {
  code: "member_card", name: "Mitgliedskarte", category: "club", member_only: true, art: "member-card", icon: "id-card", accent_color: "#FFD700",
  description: "Hol dir deine Mitgliedskarte aufs Handy.", earned_count: 0, tier_count: 1,
  tiers: [{ code: "member_card_1", name: "Mitgliedskarte I", material: "bronze", material_color: "#CD7F32", level: 1, level_name: "Bronze",
    rank: 3, earned: false, points: 20, description: "Mitgliedskarte geöffnet.", current: 0, target: 1, percent: 0, member_only: true, condition_status: "live" }],
};

function renderGroups(groups) {
  return render(<MemoryRouter><AchievementGroupsView groups={groups} /></MemoryRouter>);
}

test("ein gefundener Geheimer: Geheim in Violett, kein Legendär-Schein, kein Fragezeichen", () => {
  renderGroups([SNOW_KING, EHRENLOEWE]);
  const card = screen.getByTestId("achievement-group-snow_king");
  const chip = screen.getByTestId("achievement-level-snow_king");
  expect(chip).toHaveTextContent("Geheim");
  expect(chip).toHaveStyle({ color: "#A855F7" });
  expect(card.className).not.toContain("tls-achievement-card-legendary");
  expect(card.querySelector(".tls-badge__question")).toBeNull();
  expect(card.querySelector("[data-motif='snow-king']")).not.toBeNull();
  expect(within(card).getByText("Schneekönig")).toBeInTheDocument();
  // Legendär bleibt Legendär.
  expect(screen.getByTestId("achievement-group-ehrenloewe").className).toContain("tls-achievement-card-legendary");
  expect(screen.getByTestId("achievement-level-ehrenloewe")).toHaveStyle({ color: "#FF3B30" });
});

test("noch nicht erreicht heißt „Gesperrt“, nicht „Locked“", () => {
  renderGroups([MEMBER_CARD]);
  expect(screen.getByTestId("achievement-locked-member_card")).toHaveTextContent("Gesperrt");
  expect(screen.queryByText("Locked")).toBeNull();
  expect(screen.getByTestId("achievement-group-member_card")).toHaveTextContent("0/1");
});

test("eine Gruppe heißt „1 Gruppe“, nicht „1 Gruppen“ (#2739)", () => {
  renderGroups([MEMBER_CARD]);
  const section = screen.getByTestId("achievement-category-club");
  expect(section).toHaveTextContent("1 Gruppe");
  expect(section).not.toHaveTextContent("1 Gruppen");
  expect(groupCountLabel(0)).toBe("0 Gruppen");
  expect(groupCountLabel(2)).toBe("2 Gruppen");
});

test("Legendär nur mit dem Material Legendär - Geheim und alte Stufen ohne Material richtig", () => {
  expect(isLegendaryTier({ material: "legendary", level: 5 })).toBe(true);
  expect(isLegendaryTier({ material: "hidden", level: 5 })).toBe(false);
  expect(isLegendaryTier({ level: 5 })).toBe(true);
  expect(isLegendaryTier({ material: "diamond", level: 4 })).toBe(false);
  expect(isLegendaryTier(null)).toBe(false);
});

describe("reduzierte Bewegung", () => {
  const original = window.matchMedia;
  afterEach(() => { window.matchMedia = original; });

  function prefer(reduce) {
    window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
  }

  test("die ?-Karte und hohe Ränge pulsieren nicht, wenn jemand reduzierte Bewegung eingestellt hat", () => {
    prefer(true);
    const diamond = { ...EHRENLOEWE, code: "diamant", tiers: [{ ...EHRENLOEWE.tiers[0], code: "diamant_7", material: "diamond", level: 4, rank: 7 }] };
    render(<MemoryRouter><AchievementGroupsView groups={[diamond]} hidden={{ total: 14, earned: 0 }} /></MemoryRouter>);
    expect(screen.getByTestId("achievement-hidden-summary")).toHaveAttribute("data-pulse", "off");
    expect(screen.getByTestId("achievement-group-diamant")).toHaveAttribute("data-pulse", "off");
  });

  test("ohne Einstellung pulsiert die ?-Karte wie bisher", () => {
    prefer(false);
    render(<MemoryRouter><AchievementGroupsView groups={[]} hidden={{ total: 14, earned: 0 }} /></MemoryRouter>);
    expect(screen.getByTestId("achievement-hidden-summary")).toHaveAttribute("data-pulse", "on");
  });
});