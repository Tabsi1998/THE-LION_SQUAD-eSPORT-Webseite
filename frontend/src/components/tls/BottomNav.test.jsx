import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";

// Die Handy-Leiste (#1143, #1144): dieselben fünf Einträge wie die App - Home · Events · Community · Verein · Mein Bereich (#2580, vorher „Profil“).
// Der aktive Eintrag leuchtet auf allen seinen Seiten; ein Tipp darauf bringt auf der Übersicht ganz nach oben.

const authState = { user: null };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
const unread = { value: 0 };
vi.mock("@/hooks/useChats", () => ({ useUnreadChats: () => unread.value }));

const { BottomNav, activeSection } = await import("./BottomNav");

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <BottomNav />
    </MemoryRouter>
  );
}

beforeEach(() => {
  authState.user = null;
  unread.value = 0;
});

test("Gast: fünf Einträge, Einstellungen führt zur Anmeldung (#2753)", () => {
  renderAt("/");
  const links = ["home", "events", "community", "verein", "profile"].map((key) => screen.getByTestId(`bottom-nav-${key}`));
  expect(links.map((link) => link.textContent)).toEqual(["Start", "Events", "Community", "Verein", "Einstellungen"]);
  expect(links.map((link) => link.getAttribute("href"))).toEqual(["/", "/events", "/community", "/verein", "/login"]);
  expect(screen.getByTestId("bottom-nav-home")).toHaveAttribute("aria-current", "page");
});

test("angemeldet: Home ist das Dashboard, Einstellungen führt nach /einstellungen, an Community die Zahl der ungelesenen Chats", () => {
  authState.user = { id: "u-1", username: "neonfalke" };
  unread.value = 3;
  renderAt("/dashboard");
  expect(screen.getByTestId("bottom-nav-home")).toHaveAttribute("href", "/dashboard");
  expect(screen.getByTestId("bottom-nav-profile")).toHaveAttribute("href", "/einstellungen");
  expect(screen.getByTestId("bottom-nav-community-count")).toHaveTextContent("3");
  expect(screen.getByTestId("bottom-nav-community")).toHaveAttribute("aria-label", "Community, 3 ungelesene Chats");
});

test("der aktive Eintrag je Adresse", () => {
  const cases = {
    "/": "home",
    "/dashboard": "home",
    "/events/herbst-lan": "events",
    "/tournaments/fc26": "events",
    "/fastlap": "events",
    "/matches/m-1": "events",
    "/community": "community",
    "/messages/u-2": "community",
    "/teams/t-1": "community",
    "/seasons/current": "community",
    "/verein": "verein",
    "/galerie": "verein",
    "/news/herbst-lan": "verein",
    "/members/area": "verein",
    "/profile": "profile",
    "/account/invoices": "profile",
    "/u/me": "profile",
    "/einstellungen": "profile",
    "/einstellungen/verein/versammlungen": "profile",
  };
  for (const [path, key] of Object.entries(cases)) expect([path, activeSection(path)]).toEqual([path, key]);
  // Das eigene Profil gehört zu Profil, fremde Profile zu Community.
  expect(activeSection("/u/neonfalke", "NeonFalke")).toBe("profile");
  expect(activeSection("/u/kiwikomet", "neonfalke")).toBe("community");
});

test("Tipp auf den aktiven Eintrag: auf der Übersicht ganz nach oben statt neu laden", () => {
  const scrollTo = vi.spyOn(window, "scrollTo").mockImplementation(() => {});
  renderAt("/events");
  fireEvent.click(screen.getByTestId("bottom-nav-events"));
  expect(scrollTo).toHaveBeenCalledWith({ top: 0, behavior: "smooth" });
  scrollTo.mockClear();
  fireEvent.click(screen.getByTestId("bottom-nav-verein"));
  expect(scrollTo).not.toHaveBeenCalled();
  scrollTo.mockRestore();
});

// #989: die Jahreswertung bleibt markiert, auch wenn /seasons/current auf die konkrete Saison weiterleitet oder der
// Link gleich auf die Saison zeigt - und nur Community leuchtet.
test("Jahreswertung: Weiterleitung und direkter Link auf die Saison markieren Community", () => {
  expect(activeSection("/seasons/jahreswertung-2026")).toBe("community");
  expect(activeSection("/seasons/jahreswertung-2026/")).toBe("community");
  expect(activeSection("/seasonsx")).toBeNull();
  expect(activeSection("/admin/seasons")).toBeNull();

  const marked = () => ["home", "events", "community", "verein", "profile"].filter((key) => screen.getByTestId(`bottom-nav-${key}`).getAttribute("aria-current") === "page");
  for (const start of ["/seasons/current", "/seasons/jahreswertung-2026"]) {
    const view = render(
      <MemoryRouter initialEntries={[start]}>
        <Routes>
          <Route path="/seasons/current" element={<Navigate to="/seasons/jahreswertung-2026" replace />} />
          <Route path="/seasons/:slug" element={<SeasonProbe />} />
        </Routes>
        <BottomNav />
      </MemoryRouter>,
    );
    expect(screen.getByTestId("season-path")).toHaveTextContent("/seasons/jahreswertung-2026");
    expect(marked()).toEqual(["community"]);
    view.unmount();
  }
});

function SeasonProbe() {
  const { pathname } = useLocation();
  return <span data-testid="season-path">{pathname}</span>;
}

// Die Beschriftung (12 px, ruhiges Grau) braucht den dunklen Grund der Leiste für WCAG AA (4,5 : 1, Prüftor #1660).
// Die Leiste darf nicht durchsichtig sein, sonst steht die Schrift auf dem verschwommenen Inhalt darunter. Tailwind 4 baut jede
// ganze Deckkraft von 0 bis 100 („/96“); in Tailwind 3 fehlte sie (nur Fünferschritte), die Leiste war damals durchsichtig.
test("die Leiste hat einen Grund, den Tailwind auch baut - ganze Deckkraft von 0 bis 100", () => {
  renderAt("/");
  const nav = document.querySelector(".tls-bottom-nav");
  const background = nav.className.split(/\s+/).find((name) => name.startsWith("bg-"));
  expect(background).toBeTruthy();
  const opacity = /\/(\d+|\[[^\]]+\])$/.exec(background)?.[1];
  if (opacity && !opacity.startsWith("[")) expect(Number(opacity), `${background}: Deckkraft ${opacity} baut Tailwind nicht`).toBeLessThanOrEqual(100);
});
