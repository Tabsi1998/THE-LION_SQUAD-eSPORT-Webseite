import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Dashboard-Kachel „Deine Erfolge“ (#619): Level mit Titel und Sternen, „Als Nächstes“, letzte Freischaltung.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));

const { AchievementsTile } = await import("./AchievementsTile");

const SUMMARY = {
  level: { level: 12, xp: 4000, next_level_xp: 4600, progress: 30, title: "Rudel", prestige: 2 },
  next_up: { code: "matches_played_3", name: "Spielmacher III", current: 60, target: 75, group_accent: "#23AAE1" },
  last_award: { code: "matches_played_2", name: "Spielmacher II", material_name: "Eisen", material_color: "#9AA0A6", icon: "swords" },
  count: 2, points: 15, hidden: { total: 13, earned: 0 },
};

describe("AchievementsTile", () => {
  it("zeigt Level, Sterne, Als Nächstes und die letzte Freischaltung", async () => {
    apiMock.get.mockResolvedValue({ data: SUMMARY });
    render(<MemoryRouter><AchievementsTile /></MemoryRouter>);
    expect(await screen.findByTestId("dashboard-achievements-level")).toHaveTextContent("Level 12");
    const tile = screen.getByTestId("dashboard-achievements");
    // Die ganze Kachel führt über den überspannenden Link zu den Erfolgen (#2763: die Medaille liegt als Button darüber).
    expect(screen.getByTestId("dashboard-achievements-open")).toHaveAttribute("href", "/u/me?tab=achievements");
    expect(tile.querySelector("a button, a [role='button']")).toBeNull();
    expect(tile).toHaveTextContent("Rudel");
    // Der XP-Balken fängt keine Klicks ab - auch dort führt die Kachel weiter (Review #2763).
    expect(screen.getByTestId("dashboard-achievements-xp")).toHaveClass("pointer-events-none");
    expect(screen.getByTestId("dashboard-achievements-prestige").querySelectorAll("svg")).toHaveLength(2);
    expect(screen.getByTestId("dashboard-achievements-count")).toHaveTextContent("2 Erfolge · 15 Pkt.");
    expect(screen.getByTestId("dashboard-achievements-next")).toHaveTextContent("Spielmacher III");
    expect(screen.getByTestId("dashboard-achievements-next")).toHaveTextContent("60/75");
    expect(screen.getByTestId("dashboard-achievements-last")).toHaveTextContent("Spielmacher II");
    expect(screen.getByTestId("dashboard-achievements-last")).toHaveTextContent("Eisen");
    expect(apiMock.get).toHaveBeenCalledWith("/achievements/me/summary");
  });

  it("hilft Zählen nicht mehr (App-Nutzer III ohne Push), steht der Hinweis statt der Zahl", async () => {
    apiMock.get.mockResolvedValueOnce({ data: { ...SUMMARY, next_up: { code: "app_user_3", name: "App-Nutzer III", current: 29, target: 30, hint: "Push einschalten" } } });
    render(<MemoryRouter><AchievementsTile /></MemoryRouter>);
    expect(await screen.findByTestId("dashboard-achievements-next-progress")).toHaveTextContent("Push einschalten");
    expect(screen.getByTestId("dashboard-achievements-next")).not.toHaveTextContent("29/30");
  });

  describe("die letzte Medaille antippen (#2763)", () => {
    const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };
    const prefer = (reduce) => {
      window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} });
    };
    const LAST = { ...SUMMARY, last_award: { code: "matches_played_5", name: "Spielmacher V", material: "gold", material_name: "Gold", rank: 5, icon: "swords" } };
    beforeEach(() => {
      window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
      prefer(false);
    });
    afterEach(() => {
      window.matchMedia = original.matchMedia;
      window.Element.prototype.animate = original.animate;
      document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
    });

    it("Antippen feiert die Medaille statt die Seite zu wechseln; die Stufe heißt „Gold“ (ohne Zahl)", async () => {
      apiMock.get.mockResolvedValue({ data: LAST });
      render(<MemoryRouter><AchievementsTile /></MemoryRouter>);
      const medal = await screen.findByRole("button", { name: "Spielmacher V feiern" });
      expect(screen.getByTestId("dashboard-achievements-last-stage")).toHaveTextContent(/^Gold$/);
      expect(medal.closest("a")).toBeNull();
      fireEvent.click(medal);
      expect(document.querySelector(".tls-medal-burst[data-material='gold']")).not.toBeNull();
    });

    it("per Tastatur erreichbar; bei „Bewegung reduzieren“ nur ein Aufleuchten", async () => {
      const user = userEvent.setup();
      apiMock.get.mockResolvedValue({ data: LAST });
      prefer(true);
      render(<MemoryRouter><AchievementsTile /></MemoryRouter>);
      await screen.findByTestId("dashboard-achievements-last-medal");
      await user.tab();
      expect(screen.getByTestId("dashboard-achievements-open")).toHaveFocus();
      await user.tab();
      expect(screen.getByTestId("dashboard-achievements-last-medal")).toHaveFocus();
      await user.keyboard("{Enter}");
      expect(document.querySelector(".tls-medal-burst")).toBeNull();
      expect(window.Element.prototype.animate).toHaveBeenCalledTimes(1);
    });
  });

  it("bleibt ohne Freischaltung freundlich und ohne Antwort ein Link", async () => {
    apiMock.get.mockResolvedValueOnce({ data: { ...SUMMARY, next_up: null, last_award: null, count: 0, points: 0 } });
    render(<MemoryRouter><AchievementsTile /></MemoryRouter>);
    expect(await screen.findByTestId("dashboard-achievements-empty")).toHaveTextContent("Noch keine Freischaltung");
    expect(screen.queryByTestId("dashboard-achievements-next")).toBeNull();

    apiMock.get.mockRejectedValueOnce(new Error("offline"));
    render(<MemoryRouter><AchievementsTile /></MemoryRouter>);
    await waitFor(() => expect(screen.getAllByTestId("dashboard-achievements")).toHaveLength(2));
    await waitFor(() => expect(screen.getAllByTestId("dashboard-achievements")[1]).toHaveTextContent("Erfolge"));
  });
});
