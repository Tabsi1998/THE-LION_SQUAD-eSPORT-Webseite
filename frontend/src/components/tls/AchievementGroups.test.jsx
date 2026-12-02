import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { AchievementGroupsView, groupCountLabel, isLegendGroup, isLegendaryTier, showsAllDone, stepStart, tierMaterial } from "./AchievementGroups";
import { loadScene } from "@/components/achievements/scenes";

beforeAll(async () => { await Promise.all([loadScene("sfaa43d"), loadScene("sbee44c")]); });

// Gefundene Geheime „spackten rum“: Level 5 aus der alten Leiter machte sie rot wie Legendär, die Karte pulsierte, das
// Fragezeichen drehte sich endlos und blieb in der Liste stehen - als wäre der Erfolg noch verborgen. Dazu stand bei
// noch nicht erreichten Gruppen „Locked“ statt Deutsch.

const SNOW_KING = {
  code: "snow_king", name: "Schneekönig", category: "hidden", hidden: true, art: "snow-king", icon: "snowflake", scene_id: "sfaa43d",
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
  // Violett in der lesbaren Schrift-Fassung (#2740), nicht die dunklere Randfarbe.
  expect(chip).toHaveStyle({ color: "#C79BFF" });
  expect(card.className).not.toContain("tls-achievement-card-legendary");
  expect(card.querySelector(".tls-badge__question")).toBeNull();
  expect(card.querySelector("[data-scene='sfaa43d']")).not.toBeNull();
  expect(within(card).getByText("Schneekönig")).toBeInTheDocument();
  // Legendär bleibt Legendär.
  expect(screen.getByTestId("achievement-group-ehrenloewe").className).toContain("tls-achievement-card-legendary");
  expect(screen.getByTestId("achievement-level-ehrenloewe")).toHaveStyle({ color: "#FF7A6E" });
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

// Erfolge neu, Stufe 1 (#2739): der Pfad statt der Stufenliste.
function pathTier(code, rank, material, extra = {}) {
  const names = { wood: "Holz", iron: "Eisen", bronze: "Bronze", silver: "Silber" };
  return { code, rank, level: Math.min(4, Math.ceil(rank / 2)), level_name: names[material], name: `Spielmacher ${["I", "II", "III", "IV"][rank - 1]}`, description: "Matches gespielt.",
           points: 5 * rank, material, material_color: "#A0703C", earned: false, current: 60, target: [5, 25, 75, 200][rank - 1], percent: 0, manual_only: false, member_only: false, ...extra };
}
const PLAYMAKER = {
  code: "matches_played", name: "Spielmacher", category: "match", art: "crossed-swords", icon: "swords", accent_color: "#23AAE1", description: "Sammle Matches.",
  earned_count: 2, tier_count: 4,
  tiers: [
    pathTier("mp_1", 1, "wood", { earned: true, earned_at: "2026-01-05T10:00:00+00:00", current: 5, percent: 100 }),
    pathTier("mp_2", 2, "iron", { earned: true, earned_at: "2026-10-31T10:00:00+00:00", current: 25, percent: 100 }),
    pathTier("mp_3", 3, "bronze", { percent: 80 }),
    pathTier("mp_4", 4, "silver", { percent: 30 }),
  ],
};

function openGroup(code) {
  fireEvent.click(within(screen.getByTestId(`achievement-group-${code}`)).getAllByRole("button")[0]);
}

describe("Pfad (#2739)", () => {
  test("Stufen-Gruppen zeigen Medaillen auf einer Linie mit Material, Schwelle und Datum bzw. „offen“", () => {
    renderGroups([PLAYMAKER]);
    openGroup("matches_played");
    expect(screen.getByTestId("achievement-group-matches_played").className).toContain("md:col-span-2");
    // Eine breite Karte rechts lässt links keine halbe Zeile leer: das Raster füllt dicht auf (Review #2739).
    expect(screen.getByTestId("achievement-groups-grid").className).toContain("md:grid-flow-row-dense");
    const path = screen.getByTestId("achievement-path-matches_played");
    const wood = within(path).getByTestId("achievement-tier-mp_1");
    expect(wood).toHaveTextContent("Holz");
    expect(wood).toHaveTextContent("5");
    expect(wood).toHaveTextContent("Mo 5. Jänner");
    expect(within(path).getByTestId("achievement-tier-mp_3")).toHaveTextContent("offen");
    expect(within(path).getByTestId("achievement-tier-mp_4")).toHaveTextContent("200");
    // Die Linie füllt sich bis Eisen und 70 % des Wegs zu Bronze (60 von 25 bis 75): (1 + 0,7) / 3.
    expect(path.querySelector(".tls-path__fill")).toHaveAttribute("data-fill", "0.567");
    // Fortschrittsbogen nur an der nächsten Stufe.
    expect(screen.getByTestId("badge-mp_3").querySelector("[data-progress='70']")).not.toBeNull();
    expect(screen.getByTestId("badge-mp_4").querySelector("[data-progress]")).toBeNull();
  });

  test("darüber „Nächste Stufe … noch X“ mit Balken, darunter der Verlauf mit vollem Datum, das Neueste oben", () => {
    renderGroups([PLAYMAKER]);
    openGroup("matches_played");
    const next = screen.getByTestId("achievement-next-matches_played");
    expect(next).toHaveTextContent("Nächste Stufe: Bronze · Spielmacher III · noch 15");
    expect(next).toHaveTextContent("60 / 75 · +15 Pkt.");
    const meter = within(next).getByRole("progressbar");
    expect(meter).toHaveAttribute("aria-valuemin", "25");
    expect(meter).toHaveAttribute("aria-valuemax", "75");
    expect(meter).toHaveAttribute("aria-valuenow", "60");
    const rows = within(screen.getByTestId("achievement-history-matches_played")).getAllByRole("listitem");
    expect(rows.map((row) => row.dataset.testid)).toEqual(["achievement-history-mp_2", "achievement-history-mp_1"]);
    expect(rows[0]).toHaveTextContent("Sa 31. Oktober 2026");
    expect(rows[1]).toHaveTextContent("Mo 5. Jänner 2026");
  });

  test("die gewählte Stufe als Detailkarte - vorgewählt die höchste erreichte, mit Anheften und Teilen", () => {
    const onToggle = vi.fn();
    const onShare = vi.fn();
    render(<MemoryRouter><AchievementGroupsView groups={[PLAYMAKER]} rarity={{ tiers: { mp_2: 12.5, mp_4: 2 } }} pins={{ codes: [], max: 6, onToggle }} share={{ ids: { mp_1: "aw1", mp_2: "aw2" }, onShare }} /></MemoryRouter>);
    openGroup("matches_played");
    expect(screen.getByTestId("achievement-tier-mp_2")).toHaveAttribute("aria-current", "step");
    const detail = screen.getByTestId("achievement-detail-mp_2");
    expect(detail).toHaveTextContent("Spielmacher II");
    expect(detail).toHaveTextContent("+10 Pkt.");
    expect(screen.getByTestId("achievement-date-mp_2")).toHaveTextContent("Sa 31. Oktober 2026");
    expect(screen.getByTestId("achievement-tier-rarity-mp_2")).toHaveTextContent("12,5 % haben das");
    fireEvent.click(screen.getByTestId("achievement-pin-mp_2"));
    expect(onToggle).toHaveBeenCalledWith("mp_2");
    fireEvent.click(screen.getByTestId("achievement-share-mp_2"));
    expect(onShare).toHaveBeenCalledWith(expect.objectContaining({ awardId: "aw2" }));

    // Eine offene Stufe: kein Anheften, kein Teilen, „Noch offen“ und was noch fehlt.
    fireEvent.click(screen.getByTestId("achievement-tier-mp_4"));
    expect(screen.getByTestId("achievement-tier-mp_4")).toHaveAttribute("aria-current", "step");
    expect(screen.getByTestId("achievement-detail-mp_4")).toHaveTextContent("Noch 140.");
    expect(screen.getByTestId("achievement-date-mp_4")).toHaveTextContent("Noch offen");
    expect(screen.queryByTestId("achievement-pin-mp_4")).toBeNull();
    expect(screen.queryByTestId("achievement-share-mp_4")).toBeNull();
  });

  test("alle Stufen geschafft: kein Balken, sondern „Alle … geschafft“; im fremden Profil ohne „Nächste Stufe“", () => {
    const done = { ...PLAYMAKER, tiers: PLAYMAKER.tiers.map((tier, i) => ({ ...tier, earned: true, earned_at: `2026-11-0${i + 1}T10:00:00+00:00` })) };
    const { unmount } = renderGroups([done]);
    openGroup("matches_played");
    expect(screen.getByTestId("achievement-path-done-matches_played")).toHaveTextContent("Alle 4 Stufen geschafft – Silber.");
    expect(screen.queryByRole("progressbar")).toBeNull();
    unmount();
    render(<MemoryRouter><AchievementGroupsView groups={[PLAYMAKER]} earnedOnly /></MemoryRouter>);
    openGroup("matches_played");
    expect(screen.queryByTestId("achievement-next-matches_played")).toBeNull();
    expect(screen.getByTestId("achievement-path-matches_played")).toBeInTheDocument();
    expect(screen.queryByTestId("achievement-tier-mp_3")).toBeNull();
  });

  test("Antippen einer erreichten Medaille spielt ihre Animation über der Seite - offene Stufen nicht", () => {
    const animate = window.Element.prototype.animate;
    window.Element.prototype.animate = vi.fn(() => ({ onfinish: null }));
    try {
      renderGroups([PLAYMAKER]);
      openGroup("matches_played");
      fireEvent.click(screen.getByTestId("achievement-tier-mp_4"));
      expect(document.querySelector(".tls-medal-burst")).toBeNull();
      fireEvent.click(screen.getByTestId("achievement-tier-mp_1"));
      const layer = document.querySelector("body > .tls-medal-burst");
      expect(layer).not.toBeNull();
      expect(layer.dataset.material).toBe("wood");
      // Per Tastatur erreichbar: die Medaille sitzt in einem Knopf.
      expect(screen.getByTestId("achievement-tier-mp_1").tagName).toBe("BUTTON");
      layer.remove();
    } finally {
      window.Element.prototype.animate = animate;
    }
  });

  test("„Alle … geschafft“ nur, wenn wirklich alle Stufen da sind - nicht bei Geheim, nicht mehr erreichbar, Leitung oder Filter (Review #2739)", () => {
    const all = PLAYMAKER.tiers.map((tier) => ({ ...tier, earned: true, earned_at: "2026-11-01T10:00:00+00:00" }));
    for (const extra of [{ hidden: true }, { retired: true }, { staff_only: true }]) {
      const { unmount } = renderGroups([{ ...PLAYMAKER, ...extra, tiers: all }]);
      openGroup("matches_played");
      expect(screen.queryByTestId("achievement-path-done-matches_played"), JSON.stringify(extra)).toBeNull();
      unmount();
    }
    // Filter „Erreicht“: übrig bleiben nur die erreichten Stufen - das ist nicht „alle geschafft“.
    render(<MemoryRouter><AchievementGroupsView groups={[PLAYMAKER]} filters={{ status: "earned" }} /></MemoryRouter>);
    openGroup("matches_played");
    expect(screen.getByTestId("achievement-path-matches_played")).toBeInTheDocument();
    expect(screen.queryByTestId("achievement-path-done-matches_played")).toBeNull();
    expect(showsAllDone(PLAYMAKER, all)).toBe(true);
    expect(showsAllDone(PLAYMAKER, all, { filtered: true })).toBe(false);
  });

  test("eine manuelle oder geplante nächste Stufe bekommt keinen Fortschrittsbogen - auch keinen 1-%-Splitter (Review #2739)", () => {
    for (const extra of [{ manual_only: true }, { condition_status: "planned" }, { target: 0, current: 0 }]) {
      const tiers = PLAYMAKER.tiers.map((tier) => (tier.code === "mp_3" ? { ...tier, ...extra } : tier));
      const { unmount } = renderGroups([{ ...PLAYMAKER, tiers }]);
      openGroup("matches_played");
      expect(within(screen.getByTestId("achievement-path-matches_played")).getByTestId("badge-mp_3").querySelector("[data-progress]"), JSON.stringify(extra)).toBeNull();
      unmount();
    }
  });

  test("Stufen mit eigenem Zähler (Tage, Server): der Balken beginnt bei null, aria-valuemin liegt nie über dem Wert (Review #2739)", () => {
    const tiers = PLAYMAKER.tiers.map((tier) => (tier.code === "mp_3" ? { ...tier, current: 10 } : tier));
    renderGroups([{ ...PLAYMAKER, tiers }]);
    openGroup("matches_played");
    const meter = within(screen.getByTestId("achievement-next-matches_played")).getByRole("progressbar");
    expect(meter).toHaveAttribute("aria-valuemin", "0");
    expect(meter).toHaveAttribute("aria-valuenow", "10");
    expect(Number(meter.style.getPropertyValue("--tls-path-p"))).toBeCloseTo(10 / 75, 5);
    expect(stepStart(tiers[1], tiers[2])).toBe(0);
    expect(stepStart(PLAYMAKER.tiers[1], PLAYMAKER.tiers[2])).toBe(25);
  });

  test("das Etikett einer Stufe ohne Datum endet nicht mit einem Leerzeichen (Review #2739)", () => {
    const tiers = PLAYMAKER.tiers.map((tier) => (tier.code === "mp_1" ? { ...tier, earned_at: null } : tier));
    renderGroups([{ ...PLAYMAKER, tiers }]);
    openGroup("matches_played");
    expect(screen.getByTestId("achievement-tier-mp_1")).toHaveAttribute("aria-label", "Holz, Spielmacher I, ab 5, erreicht, Datum unbekannt");
    expect(screen.getByTestId("achievement-tier-mp_2")).toHaveAttribute("aria-label", "Eisen, Spielmacher II, ab 25, erreicht Sa 31. Oktober 2026");
    expect(screen.getByTestId("achievement-tier-mp_3").getAttribute("aria-label")).toMatch(/, offen$/);
  });

  test("die gewählte Stufe ist aria-current=step; der Live-Bereich bleibt beim Wechsel derselbe (Review #2739)", () => {
    renderGroups([PLAYMAKER]);
    openGroup("matches_played");
    const live = screen.getByTestId("achievement-detail-live-matches_played");
    expect(live).toHaveAttribute("aria-live", "polite");
    expect(screen.getByTestId("achievement-detail-mp_2")).not.toHaveAttribute("aria-live");
    expect(screen.getByTestId("achievement-tier-mp_1")).not.toHaveAttribute("aria-current");
    expect(screen.getByTestId("achievement-tier-mp_1")).not.toHaveAttribute("aria-pressed");
    fireEvent.click(screen.getByTestId("achievement-tier-mp_3"));
    expect(screen.getByTestId("achievement-tier-mp_3")).toHaveAttribute("aria-current", "step");
    expect(screen.getByTestId("achievement-tier-mp_2")).not.toHaveAttribute("aria-current");
    expect(screen.getByTestId("achievement-detail-live-matches_played")).toBe(live);
    expect(within(live).getByTestId("achievement-detail-mp_3")).toBeInTheDocument();
  });

  test("Altdaten ohne Material bekommen ihre Farbe aus dem Level - nicht Vereinsblau (Review #2739)", () => {
    const legacy = { ...PLAYMAKER, tiers: PLAYMAKER.tiers.slice(0, 2).map((tier, i) => ({ ...tier, material: undefined, material_color: undefined, level: i + 1 })) };
    renderGroups([legacy]);
    openGroup("matches_played");
    // Level 1 ist Bronze, Level 2 Silber - wie das gezeichnete Abzeichen.
    expect(within(screen.getByTestId("badge-mp_1")).getByRole("img")).toHaveAttribute("data-material", "bronze");
    const label = screen.getByTestId("achievement-tier-mp_1").querySelector(".tls-path__mat");
    expect(label).toHaveStyle({ color: "#E08A3C" });
    const fill = screen.getByTestId("achievement-path-matches_played").querySelector(".tls-path__fill");
    expect(fill.style.backgroundImage).toContain("rgb(194, 117, 49)");
    expect(fill.style.backgroundImage).not.toContain("rgb(35, 170, 225)");
    expect(tierMaterial({ level: 2 }, {})).toBe("silver");
  });

  test("der Chip im Kopf hat dieselbe Farbe wie das Material im Pfad (Review #2739)", () => {
    renderGroups([PLAYMAKER]);
    const chip = screen.getByTestId("achievement-level-matches_played");
    expect(chip).toHaveTextContent("Eisen");
    expect(chip).toHaveStyle({ color: "#B4BBC4" });
    openGroup("matches_played");
    expect(screen.getByTestId("achievement-tier-mp_2").querySelector(".tls-path__mat")).toHaveStyle({ color: "#B4BBC4" });
  });

  test("eine Stufe und Geheim / Fun bleiben kompakt - ohne Pfad", () => {
    const fun = { code: "rage_quit", name: "Wutausbruch", category: "negative", is_negative: true, accent_color: "#FF3B30", description: "Geheim.", earned_count: 2, tier_count: 2,
      tiers: [pathTier("rq_1", 1, "hidden", { earned: true, earned_at: "2026-11-01T10:00:00+00:00", level: 5, level_name: "Geheim" }), pathTier("rq_2", 2, "hidden", { earned: true, earned_at: "2026-11-02T10:00:00+00:00", level: 5, level_name: "Geheim" })] };
    renderGroups([MEMBER_CARD, fun]);
    openGroup("member_card");
    expect(screen.queryByTestId("achievement-path-member_card")).toBeNull();
    expect(screen.getByTestId("achievement-tier-member_card_1")).toHaveTextContent("Mitgliedskarte I");
    expect(screen.getByTestId("achievement-group-member_card").className).not.toContain("md:col-span-2");
    openGroup("rage_quit");
    expect(screen.queryByTestId("achievement-path-rage_quit")).toBeNull();
    expect(screen.getByTestId("achievement-tier-rq_1")).toHaveTextContent("Geheim");
    expect(screen.getByTestId("achievement-tier-rq_2")).toBeInTheDocument();
  });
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

  test("der Pfad steht gleich gefüllt da und keine Medaille bewegt sich (#2739)", () => {
    prefer(true);
    renderGroups([PLAYMAKER]);
    openGroup("matches_played");
    const fill = screen.getByTestId("achievement-path-matches_played").querySelector(".tls-path__fill");
    expect(Number(fill.style.getPropertyValue("--tls-path-f"))).toBeCloseTo(1.7 / 3, 5);
    for (const svg of screen.getByTestId("achievement-path-matches_played").querySelectorAll("svg.tls-badge")) {
      expect(svg.classList.contains("tls-badge--animate")).toBe(false);
    }
  });

  test("ohne Einstellung pulsiert die ?-Karte wie bisher", () => {
    prefer(false);
    render(<MemoryRouter><AchievementGroupsView groups={[]} hidden={{ total: 14, earned: 0 }} /></MemoryRouter>);
    expect(screen.getByTestId("achievement-hidden-summary")).toHaveAttribute("data-pulse", "on");
  });
});

// ---------------------------------------------------------------------------------------------------------------
// Stufe 3 (#2741): Legendär als Banner-Karte, Siegel für Ungefundene.

const CREST = { ...EHRENLOEWE, scene_id: "sbee44c", tiers: [{ ...EHRENLOEWE.tiers[0], scene_id: "sbee44c", earned_at: "2026-10-19T18:00:00+00:00" }] };

test("eine erreichte legendäre Gruppe mit Wappen steht als Banner-Karte da - große Medaille, Rand in Wappenfarbe, Glut", () => {
  expect(isLegendGroup(CREST)).toBe(true);
  expect(isLegendGroup(EHRENLOEWE)).toBe(false);
  expect(isLegendGroup({ ...CREST, tiers: [{ ...CREST.tiers[0], earned: false }] })).toBe(false);
  render(<MemoryRouter><AchievementGroupsView groups={[CREST]} rarity={{ groups: { ehrenloewe: { holders: 3 } } }} /></MemoryRouter>);
  const card = screen.getByTestId("achievement-legend-ehrenloewe");
  expect(card).toHaveAttribute("data-scene", "sbee44c");
  expect(card.style.getPropertyValue("--lg")).toMatch(/^#/);
  expect(card.querySelector(".tls-legend__spin")).not.toBeNull();
  expect(card.querySelector("[data-crest-emblem]")).not.toBeNull();
  expect(card.querySelectorAll(".tls-legend__embers i").length).toBeGreaterThan(4);
  const medal = card.querySelector("svg.tls-badge");
  expect(medal).toHaveAttribute("data-scene", "sbee44c");
  expect(Number(medal.getAttribute("width"))).toBeGreaterThanOrEqual(120);
  expect(within(card).getByRole("heading", { name: "Ehrenlöwe" })).toHaveClass("tls-legend__title");
  expect(card).toHaveTextContent("3 Personen tragen ihn");
  expect(card).toHaveTextContent("+250 Pkt.");
  expect(screen.queryByTestId("achievement-group-ehrenloewe")).toBeNull();
});

test("Siegel: „???“, Tipp und Anteil - bei 0 % „Noch niemand hat ihn gefunden“", () => {
  const hidden = { total: 15, earned: 1, sealed: [{ hint: "Schau genau hin.", found_percent: 4.2 }, { hint: "Warte auf die Nacht.", found_percent: 0 }] };
  render(<MemoryRouter><AchievementGroupsView groups={[SNOW_KING]} hidden={hidden} /></MemoryRouter>);
  const seals = screen.getAllByTestId("achievement-seal");
  expect(seals).toHaveLength(2);
  expect(seals[0]).toHaveTextContent("Schau genau hin.");
  expect(seals[0]).toHaveTextContent("4,2 % haben ihn gefunden");
  expect(seals[1]).toHaveTextContent("Noch niemand hat ihn gefunden");
  expect(seals[1]).not.toHaveTextContent("0 %");
  // Still, bis man es antippt - dann kreisen die Runen ein paar Sekunden.
  const badge = seals[0].querySelector("svg.tls-badge");
  expect(badge.classList.contains("tls-badge--seal")).toBe(true);
  expect(badge.classList.contains("is-awake")).toBe(false);
  fireEvent.click(within(seals[0]).getByTestId("achievement-seal-wake"));
  expect(seals[0].querySelector("svg.tls-badge").classList.contains("is-awake")).toBe(true);
});
