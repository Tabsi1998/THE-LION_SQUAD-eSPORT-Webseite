import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";

// Reiterleiste der Community (#1270): /community öffnet den ersten Reiter (mit Konto Chats, als Gast Teams), dieselbe
// Leiste steht auf allen sechs Seiten, der Reiter der Adresse ist markiert - und die Handy-Leiste markiert „Community“.

const authState = { user: null };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/hooks/useChats", () => ({ useUnreadChats: () => 0 }));

const { CommunityStart, CommunityTabs } = await import("./CommunityTabs");
const { BottomNav, BOTTOM_SECTIONS, activeSection } = await import("./BottomNav");
const { QUIET_SELECTOR } = await import("@/seasons/quiet");
const { COMMUNITY_TABS, activeCommunityTab, communityStart } = await import("@/lib/communityTabs");

function Where() {
  const location = useLocation();
  return <p data-testid="where">{`${location.pathname}${location.search}`}</p>;
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/community" element={<CommunityStart />} />
        <Route path="*" element={<><CommunityTabs /><Where /><BottomNav /></>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  authState.user = null;
});

test("/community: als Gast die Teams, mit Konto die Chats - die Suche geht mit", () => {
  const guest = renderAt("/community?x=1");
  expect(screen.getByTestId("where")).toHaveTextContent("/teams?x=1");
  guest.unmount();
  authState.user = { id: "u-1", username: "kiwi" };
  renderAt("/community");
  expect(screen.getByTestId("where")).toHaveTextContent("/messages");
});

test("/community wartet, solange die Anmeldung lädt", () => {
  authState.user = undefined;
  renderAt("/community");
  expect(screen.queryByTestId("where")).toBeNull();
  expect(communityStart(false)).toBe("/teams");
  expect(communityStart(true)).toBe("/messages");
});

test("aktiver Reiter je Adresse - Detailseiten ohne Leiste", () => {
  expect(Object.fromEntries(["/messages", "/messages/u-2", "/teams", "/teams/", "/players", "/seasons/current", "/seasons/jahreswertung-2026", "/achievements", "/servers"]
    .map((path) => [path, activeCommunityTab(path)]))).toEqual({
    "/messages": "chats", "/messages/u-2": "chats", "/teams": "teams", "/teams/": "teams", "/players": "players",
    "/seasons/current": "season", "/seasons/jahreswertung-2026": "season", "/achievements": "achievements", "/servers": "servers",
  });
  for (const path of ["/community", "/teams/t-1", "/achievements/a/x", "/seasonsx", "/admin/seasons", "/members", "/references", "/"]) {
    expect([path, activeCommunityTab(path)]).toEqual([path, null]);
  }
});

test("dieselbe Leiste auf allen sechs Seiten, die Handy-Leiste markiert Community", () => {
  authState.user = { id: "u-1", username: "kiwi" };
  for (const tab of COMMUNITY_TABS) {
    const path = tab.key === "season" ? "/seasons/jahreswertung-2026" : tab.to;
    const view = renderAt(path);
    const links = screen.getByTestId("community-tabs").querySelectorAll("a");
    expect([...links].map((link) => link.textContent)).toEqual(["Chats", "Teams", "Spieler", "Jahreswertung", "Erfolge", "Server"]);
    expect([...links].filter((link) => link.getAttribute("aria-current") === "page").map((link) => link.dataset.testid)).toEqual([`community-tab-${tab.key}`]);
    expect(screen.getByTestId("bottom-nav-community")).toHaveAttribute("aria-current", "page");
    view.unmount();
  }
});

test("Gäste sehen keine Chats; auf anderen Seiten keine Leiste", () => {
  const view = renderAt("/players");
  expect(screen.queryByTestId("community-tab-chats")).toBeNull();
  expect(screen.getByTestId("community-tab-teams")).toHaveAttribute("href", "/teams");
  fireEvent.click(screen.getByTestId("community-tab-servers"));
  expect(screen.getByTestId("where")).toHaveTextContent("/servers");
  view.unmount();
  renderAt("/teams/t-1");
  expect(screen.queryByTestId("community-tabs")).toBeNull();
});

test("die Leiste ist eine Ruhezone der Saison-Deko - nichts hängt unter der Kopfzeile über den Reitern", () => {
  renderAt("/teams");
  const bar = screen.getByTestId("community-tabs");
  expect(bar.matches(QUIET_SELECTOR)).toBe(true);
});

test("BOTTOM_SECTIONS: jeder Reiter gehört zu Community", () => {
  for (const tab of COMMUNITY_TABS) {
    expect(BOTTOM_SECTIONS.community.some((prefix) => tab.to === prefix || tab.to.startsWith(`${prefix}/`))).toBe(true);
    expect(activeSection(tab.to)).toBe("community");
  }
  expect(activeSection("/community")).toBe("community");
});

test("Tipp auf Community im ersten Reiter: nach oben statt neu laden", () => {
  authState.user = { id: "u-1", username: "kiwi" };
  const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  renderAt("/messages");
  fireEvent.click(screen.getByTestId("bottom-nav-community"));
  expect(scrollTo).toHaveBeenCalledWith({ top: 0, behavior: "smooth" });
  scrollTo.mockRestore();
});
