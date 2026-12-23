import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Reiter „Achievements“ (#619): Kopf mit Level und Titel, „Als Nächstes“ mit Link, Angeheftete mit Lösen,
// Vitrinen je Kategorie als Filter, Status- und Material-Filter, Anheften an der Stufe (bis sechs).

const apiMock = { get: vi.fn(), put: vi.fn(), post: vi.fn(), patch: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (e, f) => f, resolveMediaUrl: (v) => v || "" }));
vi.mock("sonner", () => ({ toast: toastMock }));

class FakeIntersectionObserver {
  constructor(callback) { this.callback = callback; }
  observe(target) { this.callback([{ isIntersecting: true, target }], this); }
  unobserve() {}
  disconnect() {}
}
globalThis.IntersectionObserver = FakeIntersectionObserver;

const { AchievementsTab } = await import("./AchievementsTab");
const { ConfirmDialogProvider } = await import("@/components/tls/ConfirmDialog");
const { achievementInsights } = await import("./form");
const { categoryProgress } = await import("./AchievementPanels");

function tier(code, rank, name, extra = {}) {
  return { code, rank, level: Math.min(4, Math.ceil(rank / 2)), name, description: `${name}.`, points: 5 * rank, material: "wood", material_name: "Holz", material_color: "#A0703C",
           earned: false, current: 0, target: 10, percent: 0, manual_only: false, member_only: false, icon: "swords", ...extra };
}

const GROUPS = [
  { code: "matches_played", name: "Spielmacher", category: "match", icon: "swords", accent_color: "#23AAE1", description: "Sammle Matches.", public: true, tier_count: 3, earned_count: 2,
    tiers: [
      tier("matches_played_1", 1, "Spielmacher I", { earned: true, earned_at: "2026-09-20T10:00:00Z", current: 10, target: 10, percent: 100 }),
      tier("matches_played_2", 2, "Spielmacher II", { earned: true, earned_at: "2026-09-25T10:00:00Z", material: "iron", material_name: "Eisen", current: 25, target: 25, percent: 100 }),
      tier("matches_played_3", 3, "Spielmacher III", { material: "bronze", material_name: "Bronze", current: 60, target: 75, percent: 80 }),
    ] },
  { code: "lap_hunter", name: "Rundenjäger", category: "fastlap", icon: "flag", accent_color: "#A855F7", description: "Fahr Runden.", public: true, tier_count: 1, earned_count: 0,
    tiers: [tier("lap_hunter_1", 1, "Rundenjäger I")] },
];
const AWARDS = [
  { code: "matches_played_1", award_id: "aw1", name: "Spielmacher I", group_name: "Spielmacher", group_category: "match", material: "wood", material_name: "Holz", material_color: "#A0703C", level_name: "Holz", level_color: "#A0703C", points: 5, icon: "swords", earned_at: "2026-09-20T10:00:00Z" },
  { code: "matches_played_2", award_id: "aw2", name: "Spielmacher II", group_name: "Spielmacher", group_category: "match", material: "iron", material_name: "Eisen", material_color: "#9AA0A6", level_name: "Eisen", level_color: "#9AA0A6", points: 10, icon: "swords", earned_at: "2026-09-25T10:00:00Z" },
];
const DATA = {
  groups: GROUPS, awards: AWARDS,
  next_up: [{ code: "matches_played_3", name: "Spielmacher III", group_code: "matches_played", group_name: "Spielmacher", group_accent: "#23AAE1", category: "match", icon: "swords", material: "bronze", material_name: "Bronze", material_color: "#CD7F32", points: 20, percent: 80, current: 60, target: 75, missing: 15, how_to: "Spiel Matches in Turnieren.", link: "/tournaments", member_only: false }],
  hidden: { total: 13, earned: 1 },
  pinned: [AWARDS[1]], pinned_codes: ["matches_played_2"],
  privacy_achievements_public: true,
  level: { level: 7, xp: 1234, next_level_xp: 1500, progress: 40, title: "Fährte", next_title_at: 10, prestige: 1, points: 1234, next_level_points: 1500 },
  // Stand je Kategorie vom Server (#2339, Review N2).
  progress: { member: true, category_progress: { match: { earned: 2, total: 3, complete: false }, fastlap: { earned: 0, total: 1, complete: false } } },
};

function renderTab(overrides = {}, props = {}) {
  const data = { ...DATA, ...overrides };
  const onAchDataChange = vi.fn();
  const utils = render(
    <MemoryRouter>
      <ConfirmDialogProvider>
        <AchievementsTab achData={data} achInsights={achievementInsights(data)} completeness={{ score: 55 }} evaluateAchievements={() => {}} evaluatingAchievements={false} onAchDataChange={onAchDataChange} {...props} />
      </ConfirmDialogProvider>
    </MemoryRouter>,
  );
  return { ...utils, onAchDataChange };
}

beforeEach(() => {
  apiMock.put.mockReset();
  apiMock.post.mockReset();
  apiMock.patch.mockReset();
  apiMock.get.mockReset();
  toastMock.error.mockReset();
  toastMock.success.mockReset();
});

describe("AchievementsTab (#619)", () => {
  it("zeigt Kopf mit Level, Titel und Prestige, die Zahlen und „Als Nächstes“ mit Link", () => {
    renderTab();
    const header = screen.getByTestId("achievement-level-header");
    expect(within(header).getByTestId("achievement-level-title")).toHaveTextContent("Level 7 · Fährte");
    expect(within(header).getByTestId("achievement-prestige")).toBeInTheDocument();
    expect(header).toHaveTextContent("Nächster Titel ab Level 10");
    expect(within(header).getByTestId("account-level-progress")).toHaveTextContent("/ 1500 XP");
    expect(within(header).getByTestId("account-level-title")).toHaveTextContent("Bis Level 8");
    expect(screen.getByTestId("achievement-stat-hidden")).toHaveTextContent("1/13");
    const next = screen.getByTestId("next-achievement-matches_played_3");
    expect(next).toHaveTextContent("Spielmacher III");
    expect(next).toHaveTextContent("Spiel Matches in Turnieren. Noch 15.");
    expect(next).toHaveTextContent("60/75");
    expect(within(next).getByTestId("next-achievement-link-matches_played_3")).toHaveAttribute("href", "/tournaments");
    expect(screen.getByTestId("achievement-visibility-note")).toHaveTextContent("öffentlich");
  });

  it("Prestige ab Level 60: erst nach Bestätigung, dann ersetzt der neue Stand den alten", async () => {
    const after = { level: 1, prestige: 1, title: "Jungtier", prestige_available: false, prestige_undo_until: "2099-01-01T12:00:00+00:00", xp: 0, next_level_xp: 125, progress: 0 };
    apiMock.post.mockResolvedValueOnce({ data: after });
    const { onAchDataChange } = renderTab({ level: { ...DATA.level, level: 60, title: "Löwenkönig", prestige: 0, prestige_available: true } });
    expect(screen.getByTestId("achievement-prestige-panel")).toHaveTextContent("Level 60 erreicht");
    fireEvent.click(screen.getByTestId("achievement-prestige-start"));
    expect(await screen.findByTestId("confirm-dialog")).toHaveTextContent("1. Prestige-Stern?");
    expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("Alle Erfolge und Punkte bleiben");
    fireEvent.click(screen.getByTestId("confirm-dialog-cancel"));
    expect(apiMock.post).not.toHaveBeenCalled();

    fireEvent.click(screen.getByTestId("achievement-prestige-start"));
    fireEvent.click(await screen.findByTestId("confirm-dialog-confirm"));
    await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/users/me/prestige"));
    await waitFor(() => expect(onAchDataChange).toHaveBeenCalled());
    const update = onAchDataChange.mock.calls.at(-1)[0];
    expect(update({ groups: [], level: {} }).level).toEqual(after);
  });

  it("zeigt die Rücknahme, solange die Frist läuft - danach keinen Knopf mehr", async () => {
    apiMock.post.mockResolvedValueOnce({ data: { level: 60, prestige: 0, prestige_available: true, prestige_undo_until: null } });
    const { unmount } = renderTab({ level: { ...DATA.level, level: 1, prestige: 1, prestige_available: false, prestige_undo_until: "2099-01-01T12:00:00+00:00" } });
    expect(screen.getByTestId("achievement-prestige-panel")).toHaveTextContent("1. Prestige-Stern – bis");
    fireEvent.click(screen.getByTestId("achievement-prestige-undo"));
    fireEvent.click(await screen.findByTestId("confirm-dialog-confirm"));
    await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/users/me/prestige/undo"));
    await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Prestige zurückgenommen."));
    unmount();

    renderTab({ level: { ...DATA.level, prestige_undo_until: "2000-01-01T00:00:00+00:00" } });
    expect(screen.queryByTestId("achievement-prestige-panel")).toBeNull();
  });

  it("zeigt Angeheftete, löst eines und heftet über die Stufe ein weiteres an", async () => {
    apiMock.put.mockImplementation(async (url, body) => ({ data: { pinned_codes: body.tier_codes, pinned: AWARDS.filter((a) => body.tier_codes.includes(a.code)) } }));
    const { onAchDataChange } = renderTab();
    expect(screen.getByTestId("achievement-pinned-count")).toHaveTextContent("1 von 6");
    expect(screen.getByTestId("pinned-award-matches_played_2")).toHaveTextContent("Spielmacher II");
    expect(screen.getByTestId("achievement-pinned-hint")).toHaveTextContent("Noch 5 Plätze frei");

    fireEvent.click(screen.getByTestId("pinned-remove-matches_played_2"));
    await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/achievements/me/pins", { tier_codes: [] }));
    await waitFor(() => expect(onAchDataChange).toHaveBeenCalled());

    // Anheften über die Stufe im Katalog: die Gruppe aufklappen, im Pfad die Stufe wählen, dann der Knopf in der Detailkarte.
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    fireEvent.click(await screen.findByTestId("achievement-tier-matches_played_1"));
    const pinButton = await screen.findByTestId("achievement-pin-matches_played_1");
    expect(pinButton).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByTestId("achievement-pin-matches_played_3")).toBeNull();
    fireEvent.click(pinButton);
    await waitFor(() => expect(apiMock.put).toHaveBeenLastCalledWith("/achievements/me/pins", { tier_codes: ["matches_played_2", "matches_played_1"] }));
  });

  it("lehnt das siebte Anheften ab, ohne die API zu rufen", async () => {
    const codes = ["a", "b", "c", "d", "e", "f"];
    renderTab({ pinned_codes: codes, pinned: [] });
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    fireEvent.click(await screen.findByTestId("achievement-tier-matches_played_1"));
    const pinButton = await screen.findByTestId("achievement-pin-matches_played_1");
    expect(pinButton).toBeDisabled();
    expect(apiMock.put).not.toHaveBeenCalled();
  });

  it("filtert über Vitrine, Status und Material", async () => {
    renderTab();
    expect(screen.getByTestId("achievement-showcase-match")).toHaveTextContent("2 von 3");
    expect(screen.getByTestId("achievement-showcase-fastlap")).toHaveTextContent("0 von 1");
    fireEvent.click(screen.getByTestId("achievement-showcase-fastlap"));
    expect(screen.queryByTestId("achievement-group-matches_played")).toBeNull();
    expect(screen.getByTestId("achievement-group-lap_hunter")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("achievement-showcase-clear"));
    expect(screen.getByTestId("achievement-group-matches_played")).toBeInTheDocument();

    // Abzeichen (E8): erreichte Stufen im Material, offene als Silhouette mit Fortschrittsring und Hinweis.
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    // Die Kopfzeile zeigt die höchste erreichte Stufe (Eisen), der Pfad jede Stufe.
    expect(within(within(screen.getByTestId("achievement-path-matches_played")).getByTestId("badge-matches_played_2")).getByRole("img")).toHaveAttribute("data-material", "iron");
    const locked = screen.getByTestId("badge-matches_played_3");
    expect(within(locked).getByRole("img")).toHaveAttribute("data-locked", "true");
    // Der Bogen zählt wie der Pfad ab der letzten Schwelle: 60 von 25 bis 75 sind 70 %.
    expect(locked.querySelector("[data-progress='70']")).not.toBeNull();
    expect(locked).toHaveAttribute("title", expect.stringContaining("So schaffst du es"));
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    fireEvent.click(screen.getByTestId("achievement-filter-status-earned"));
    expect(screen.getByTestId("achievement-filter-count")).toHaveTextContent("1 Gruppe");
    expect(screen.getByTestId("achievement-filter-count")).not.toHaveTextContent("1 Gruppen");
    expect(screen.queryByTestId("achievement-group-lap_hunter")).toBeNull();
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    expect(await screen.findByTestId("achievement-tier-matches_played_1")).toBeInTheDocument();
    expect(screen.queryByTestId("achievement-tier-matches_played_3")).toBeNull();

    fireEvent.click(screen.getByTestId("achievement-filter-status-progress"));
    expect(await screen.findByTestId("achievement-tier-matches_played_3")).toBeInTheDocument();
    expect(screen.queryByTestId("achievement-tier-matches_played_1")).toBeNull();

    fireEvent.change(screen.getByTestId("achievement-filter-material"), { target: { value: "gold" } });
    expect(screen.getByTestId("achievements-empty")).toHaveTextContent("Nichts passt zu diesem Filter.");
    fireEvent.click(screen.getByTestId("achievement-filter-reset"));
    expect(screen.getByTestId("achievement-group-lap_hunter")).toBeInTheDocument();
  });

  it("weist auf private Erfolge hin", () => {
    renderTab({ privacy_achievements_public: false });
    expect(screen.getByTestId("achievement-visibility-note")).toHaveTextContent("privat");
  });
});

describe("AchievementsTab – Erfolgsnamen (Frage nach der weiblichen Form)", () => {
  it("fragt nur, wenn der Server die Frage schickt", () => {
    renderTab();
    expect(screen.queryByTestId("achievement-name-form-hint")).toBeNull();
  });

  it("„Ja, gerne“ speichert die weibliche Form und lädt die Erfolge mit den neuen Namen", async () => {
    apiMock.patch.mockResolvedValueOnce({ data: {} });
    apiMock.get.mockImplementation(async (url) => ({ data: url === "/achievements/me" ? { ...DATA, name_form_hint: false } : {} }));
    const { onAchDataChange } = renderTab({ name_form_hint: true });
    expect(screen.getByTestId("achievement-name-form-hint")).toHaveTextContent("Möchtest du die weibliche Form deiner Erfolge (z. B. Siegerin)?");
    fireEvent.click(screen.getByTestId("achievement-name-form-yes"));
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/users/me", { achievement_name_form: "female" }));
    await waitFor(() => expect(onAchDataChange).toHaveBeenCalled());
    expect(onAchDataChange.mock.calls.at(-1)[0]({}).name_form_hint).toBe(false);
  });

  it("„Nein danke“ merkt die Wahl (heutige Form)", async () => {
    apiMock.patch.mockResolvedValueOnce({ data: {} });
    apiMock.get.mockImplementation(async (url) => ({ data: url === "/achievements/me" ? { ...DATA, name_form_hint: false } : {} }));
    renderTab({ name_form_hint: true });
    fireEvent.click(screen.getByTestId("achievement-name-form-no"));
    await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/users/me", { achievement_name_form: "male" }));
  });
});

describe("AchievementsTab – Teilen (#619)", () => {
  it("bietet Teilen an erreichten Stufen und kopiert ohne Web Share den Link", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    renderTab();
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    const shareButton = await screen.findByTestId("achievement-share-matches_played_2");
    expect(screen.queryByTestId("achievement-share-matches_played_3")).toBeNull();
    fireEvent.click(shareButton);
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/achievements/a/aw2`));
  });

  it("teilt nichts, solange die Erfolge privat sind", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    renderTab({ privacy_achievements_public: false });
    fireEvent.click(within(screen.getByTestId("achievement-group-matches_played")).getAllByRole("button")[0]);
    fireEvent.click(await screen.findByTestId("achievement-tier-matches_played_1"));
    fireEvent.click(await screen.findByTestId("achievement-share-matches_played_1"));
    await waitFor(() => expect(toastMock.error).toHaveBeenCalled());
    expect(writeText).not.toHaveBeenCalled();
  });
});

describe("AchievementsTab – nicht mehr erreichbar (#2339)", () => {
  const retiredGroup = {
    code: "founding_member", name: "Gründungsmitglied", category: "club", icon: "flag", accent_color: "#FFD700", description: "Von Anfang an dabei.", public: true, member_only: true,
    retired: true, retired_reason: "Nur seit dem Gründungsjahr.", tier_count: 1, earned_count: 1,
    tiers: [tier("founding_member_1", 1, "Gründungsmitglied I", { earned: true, earned_at: "2026-01-02T10:00:00Z", member_only: true, retired: true, retired_reason: "Nur seit dem Gründungsjahr." })],
  };
  const withRetired = { groups: [...GROUPS, retiredGroup], awards: [...AWARDS, { ...AWARDS[0], code: "founding_member_1", award_id: "aw3", name: "Gründungsmitglied I", retired: true }] };

  it("zeigt die erhaltene Stufe mit Hinweis, zählt sie aber in keinem x von y", async () => {
    renderTab(withRetired);
    // Die Vitrinen zählen nicht selbst (Review N2) - der Server lässt Nicht-mehr-Erreichbares weg.
    expect(screen.queryByTestId("achievement-showcase-club")).toBeNull();
    expect(screen.getByTestId("achievement-stats-row")).toHaveTextContent("2/4");
    const card = screen.getByTestId("achievement-group-founding_member");
    expect(within(card).getByTestId("achievement-retired-founding_member")).toHaveAttribute("title", expect.stringContaining("Nur seit dem Gründungsjahr."));
    // Review N4: der Grund steht sichtbar in der aufgeklappten Karte und hängt am Hinweis.
    const chip = within(card).getByTestId("achievement-retired-founding_member");
    expect(document.getElementById(chip.getAttribute("aria-describedby"))).toHaveTextContent("Nur seit dem Gründungsjahr.");
    fireEvent.click(within(card).getAllByRole("button")[0]);
    expect(await screen.findByTestId("achievement-tier-retired-reason-founding_member_1")).toHaveTextContent("Nicht mehr erreichbar: Nur seit dem Gründungsjahr.");
    // Gegenprobe: ohne Kennzeichen zählt sie mit.
    const plain = achievementInsights({ groups: [...GROUPS, { ...retiredGroup, retired: false, tiers: retiredGroup.tiers.map((t) => ({ ...t, retired: false })) }] });
    expect(`${plain.earned.length}/${plain.total}`).toBe("3/5");
  });
});

describe("AchievementsTab – Vitrinen vom Server (#2339, Review N2/N3)", () => {
  it("zeigt den Stand je Kategorie wie die Erfolge-Seite: abgeschlossen, x von y, Verein nur für Mitglieder", () => {
    const progress = { member: false, category_progress: {
      match: { earned: 104, total: 104, complete: true }, fastlap: { earned: 3, total: 48, complete: false }, club: { earned: 0, total: 51, complete: false }, special: { earned: 0, total: 0, complete: false },
    } };
    renderTab({ progress });
    expect(screen.getByTestId("achievement-showcase-match")).toHaveTextContent("Abgeschlossen");
    // Die Gruppen der Liste (3 Stufen in Spielen) zählen nicht - die Zahl kommt vom Server.
    expect(screen.getByTestId("achievement-showcase-fastlap")).toHaveTextContent("3 von 48");
    expect(screen.getByTestId("achievement-showcase-club")).toHaveTextContent("Nur für Mitglieder");
    expect(screen.queryByTestId("achievement-showcase-special")).toBeNull();
    // Gegenprobe: Mitglieder sehen beim Verein „x von y“.
    expect(categoryProgress({ ...progress, member: true }).find((row) => row.key === "club").membersOnly).toBe(false);
  });
});

describe("AchievementsTab – Wochen-Aufgaben (#1669)", () => {
  it("nach einem frischen Abschluss lädt der Rang nach und übernimmt die neuen XP", async () => {
    const weekly = { week: "2026-W52", starts: "2026-12-21", ends: "2026-12-27", bonus_earned: 80,
      tasks: [{ id: "wt-runde", title: "Eine Zeit einreichen", source: "lap_valid", target: 1, progress: 1, done: true, bonus: 80, awarded: true, awarded_xp: 80, just_awarded: true }] };
    apiMock.get.mockImplementation(async (url) => {
      if (url === "/me/weekly-tasks") return { data: weekly };
      if (url === "/achievements/me") return { data: { ...DATA, level: { ...DATA.level, xp: 1314, points: 1314 } } };
      return { data: {} };
    });
    const { onAchDataChange } = renderTab();
    expect(await screen.findByTestId("weekly-tasks")).toBeInTheDocument();
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/achievements/me"));
    await waitFor(() => expect(onAchDataChange).toHaveBeenCalled());
    expect(onAchDataChange.mock.calls.at(-1)[0]({}).level.xp).toBe(1314);
  });
});
