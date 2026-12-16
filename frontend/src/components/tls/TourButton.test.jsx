import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { TOUREN_GESEHEN_KEY } from "@/hilfe/touren";
import { cardPlace, ringBox } from "@/hilfe/TourOverlay";
import { GUIDE_OVERLAY, overlayHeld, resetOverlays } from "@/lib/overlayGate";
import { TourButton } from "./TourButton";

// „Zeig mir wie“ (#2296): Knopf startet die Tour, sie führt Schritt für Schritt, lässt sich jederzeit beenden und merkt
// sich danach „schon gesehen“.

function renderPage() {
  return render(
    <MemoryRouter>
      <div>
        <TourButton id="team-erstellen" />
        <button type="button" data-testid="team-create-open">Team erstellen</button>
      </div>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  window.localStorage.clear();
  resetOverlays();
  // jsdom kennt kein Layout: Der Knopf gilt als sichtbar und hat eine Größe.
  window.HTMLElement.prototype.scrollIntoView = vi.fn();
  vi.spyOn(window.HTMLElement.prototype, "getClientRects").mockReturnValue([{}]);
  vi.spyOn(window.HTMLElement.prototype, "getBoundingClientRect").mockReturnValue({ top: 100, left: 40, width: 160, height: 40, right: 200, bottom: 140 });
});

afterEach(() => vi.restoreAllMocks());

test("ohne Tour unter dieser Id kein Knopf", () => {
  render(<MemoryRouter><TourButton id="gibt-es-nicht" /></MemoryRouter>);
  expect(screen.queryByText("Zeig mir wie")).toBeNull();
});

test("führt Schritt für Schritt mit den FAQ-Texten und merkt sich danach „gesehen“", async () => {
  renderPage();
  const start = screen.getByTestId("tour-start-team-erstellen");
  expect(start).toHaveAttribute("data-seen", "false");
  expect(screen.getByTestId("tour-new-team-erstellen")).toBeInTheDocument();
  fireEvent.click(start);

  await screen.findByTestId("tour-card");
  expect(screen.getByTestId("tour-count")).toHaveTextContent("Team erstellen · 1 von 2");
  // Solange die Tour offen ist, warten die anderen Erst-Hinweise.
  expect(overlayHeld(GUIDE_OVERLAY)).toBe(true);
  expect(screen.getByRole("heading", { name: "Team erstellen öffnen" })).toBeInTheDocument();
  // Der echte Knopf auf der Seite ist hervorgehoben und in den Blick gescrollt.
  expect(screen.getByTestId("tour-highlight")).toBeInTheDocument();
  expect(window.HTMLElement.prototype.scrollIntoView).toHaveBeenCalled();
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("tour-next")));

  fireEvent.click(screen.getByTestId("tour-next"));
  expect(screen.getByRole("heading", { name: "Name und Kürzel" })).toBeInTheDocument();
  // Dieser Schritt hat kein Ziel auf der Seite: Karte ohne Rahmen.
  expect(screen.queryByTestId("tour-highlight")).toBeNull();
  fireEvent.click(screen.getByTestId("tour-back"));
  expect(screen.getByRole("heading", { name: "Team erstellen öffnen" })).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("tour-next"));
  fireEvent.click(screen.getByTestId("tour-done"));

  expect(screen.queryByTestId("tour-overlay")).toBeNull();
  expect(overlayHeld(GUIDE_OVERLAY)).toBe(false);
  expect(start).toHaveAttribute("data-seen", "true");
  expect(screen.queryByTestId("tour-new-team-erstellen")).toBeNull();
  expect(JSON.parse(window.localStorage.getItem(TOUREN_GESEHEN_KEY))).toEqual(["team-erstellen"]);
  expect(document.activeElement).toBe(start);
});

test("Escape und das X beenden die Tour jederzeit - auch das zählt als gesehen", async () => {
  renderPage();
  fireEvent.click(screen.getByTestId("tour-start-team-erstellen"));
  await screen.findByTestId("tour-card");
  fireEvent.keyDown(document, { key: "Escape" });
  expect(screen.queryByTestId("tour-overlay")).toBeNull();
  expect(screen.getByTestId("tour-start-team-erstellen")).toHaveAttribute("data-seen", "true");

  fireEvent.click(screen.getByTestId("tour-start-team-erstellen"));
  fireEvent.click(await screen.findByTestId("tour-close"));
  expect(screen.queryByTestId("tour-overlay")).toBeNull();
});

test("Pfeiltasten blättern, solange der Fokus in der Karte steht", async () => {
  renderPage();
  fireEvent.click(screen.getByTestId("tour-start-team-erstellen"));
  await waitFor(() => expect(document.activeElement).toBe(screen.getByTestId("tour-next")));
  fireEvent.keyDown(document, { key: "ArrowRight" });
  expect(screen.getByRole("heading", { name: "Name und Kürzel" })).toBeInTheDocument();
  fireEvent.keyDown(document, { key: "ArrowLeft" });
  expect(screen.getByRole("heading", { name: "Team erstellen öffnen" })).toBeInTheDocument();
});

test("Karte: am Handy unten (CSS), am PC unter oder über der Stelle, ohne Stelle mittig; der Ring bleibt im Fenster", () => {
  const pc = { width: 1440, height: 900 };
  const card = { width: 380, height: 240 };
  const rect = (top, left, width = 160, height = 40) => ({ top, left, width, height, right: left + width, bottom: top + height });
  expect(cardPlace(rect(100, 40), { width: 390, height: 800 }, card)).toBeNull();
  expect(cardPlace(null, pc, card)).toEqual({ x: 530, y: 330 });
  expect(cardPlace(rect(100, 40), pc, card)).toEqual({ x: 16, y: 160 });
  expect(cardPlace(rect(700, 600), pc, card)).toEqual({ x: 490, y: 440 });
  expect(cardPlace(rect(100, 1400, 30, 30), pc, card).x).toBe(1440 - 380 - 16);
  expect(ringBox(rect(0, 0, 100, 30), pc)).toEqual({ x: 2, y: 2, w: 104, h: 34 });
});
