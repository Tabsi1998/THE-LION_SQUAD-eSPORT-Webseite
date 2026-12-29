import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Übungsmodus für Helfer (#1685): Die Seite zeigt das eigene Übungsturnier, die Tour hebt den gemeinten Knopf hervor,
// jeder Schritt schickt den Stand (version) mit, „Auf Anfang“ setzt zurück. Alle Namen sind erfunden.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "" }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const { default: PracticeDrillPage } = await import("./PracticeDrillPage");

const players = [["p1", "Testspieler Adler"], ["p2", "Testspieler Biber"], ["p3", "Testspieler Dachs"], ["p4", "Testspieler Elch"],
  ["p5", "Testspieler Fuchs"], ["p6", "Testspieler Igel"], ["p7", "Testspieler Luchs"], ["p8", "Testspieler Otter"]]
  .map(([id, name]) => ({ id, name }));

function view(overrides = {}) {
  return {
    version: 0, practice: true, drawn: false, draw_ready: false, pot: [], finished: false, laps: [], fastlap_board: [],
    players,
    stations: [{ id: "s1", name: "Station 1" }, { id: "s2", name: "Station 2" }],
    drivers: [{ id: "d1", name: "Testfahrerin Mira" }, { id: "d2", name: "Testfahrer Nico" }],
    matches: [
      { id: "m1", round: 1, players: ["p1", "p2"], station_id: "s1", status: "done", winner_id: "p1" },
      { id: "m2", round: 1, players: ["p3", "p4"], station_id: "s2", status: "done", winner_id: "p4" },
      { id: "m3", round: 1, players: ["p5", "p6"], station_id: "s1", status: "next", winner_id: null },
      { id: "m4", round: 1, players: ["p7", "p8"], station_id: "s2", status: "next", winner_id: null },
    ],
    ...overrides,
  };
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  apiMock.get.mockResolvedValue({ data: view() });
});

const renderPage = () => render(<MemoryRouter><PracticeDrillPage /></MemoryRouter>);

test("die Tour beginnt mit dem Hinweis, dass nichts echt ist, und hebt beim Aufrufen den ersten Knopf hervor", async () => {
  renderPage();
  const tour = await screen.findByTestId("practice-tour");
  expect(tour).toHaveAttribute("data-step", "intro");
  expect(tour).toHaveTextContent("keine Meldungen, keine Wertung, nichts im TV");
  await fireEvent.click(screen.getByTestId("practice-tour-next"));
  expect(screen.getByTestId("practice-tour")).toHaveAttribute("data-step", "call");
  expect(screen.getByTestId("practice-call-m3").className).toContain("ring-brand");
  expect(screen.getByTestId("practice-call-m4").className).not.toContain("ring-brand");
  // Der Schritt ist noch nicht geschafft: „Überspringen“ statt „Weiter“.
  expect(screen.getByTestId("practice-tour-next")).toHaveTextContent("Überspringen");
});

test("Aufrufen schickt den Stand mit; danach ist der Schritt geschafft", async () => {
  const called = view({ version: 1, matches: view().matches.map((m) => (m.id === "m3" ? { ...m, status: "called" } : m)) });
  apiMock.post.mockResolvedValue({ data: called });
  renderPage();
  await fireEvent.click(await screen.findByTestId("practice-tour-next"));
  await fireEvent.click(screen.getByTestId("practice-call-m3"));
  expect(apiMock.post).toHaveBeenCalledWith("/practice/matches/m3/call", { version: 0 });
  expect(await screen.findByTestId("practice-start-m3")).toBeInTheDocument();
  expect(screen.getByTestId("practice-tour")).toHaveTextContent("geschafft");
  expect(screen.getByTestId("practice-tour-next")).toHaveTextContent("Weiter");
});

test("laufendes Spiel: Sieger antippen; Auslosung bereit zeigt den Topf und „Jetzt auslosen“", async () => {
  const matches = view().matches.map((m) => (m.id === "m3" ? { ...m, status: "running" } : m));
  apiMock.get.mockResolvedValue({ data: view({ matches }) });
  apiMock.post.mockResolvedValue({ data: view({ version: 1, draw_ready: true, pot: ["p1", "p4", "p5", "p7"],
    matches: matches.map((m) => ({ ...m, status: "done", winner_id: m.winner_id || m.players[0] })) }) });
  renderPage();
  await fireEvent.click(await screen.findByTestId("practice-winner-m3-p5"));
  expect(apiMock.post).toHaveBeenCalledWith("/practice/matches/m3/result", { version: 0, winner_id: "p5" });
  const draw = await screen.findByTestId("practice-draw");
  await waitFor(() => expect(draw).toHaveTextContent("Auslosung bereit · 4 Namen"));
  expect(within(draw).getByTestId("practice-draw-now")).toBeEnabled();
});

test("Fast Lap: Zeit eintragen, Bestzeit erscheint; „Auf Anfang“ setzt zurück und startet die Tour neu", async () => {
  apiMock.post.mockImplementation(async (url) => {
    if (url === "/practice/fastlap") {
      return { data: view({ version: 1, laps: [{ driver_id: "d1", time_ms: 84587, attempt: 1 }],
        fastlap_board: [{ driver_id: "d1", best_ms: 84587, attempts: 1 }] }) };
    }
    return { data: view({ version: 2 }) };
  });
  renderPage();
  await fireEvent.change(await screen.findByTestId("practice-lap-time"), { target: { value: "1:24,587" } });
  await fireEvent.click(screen.getByTestId("practice-lap-submit"));
  expect(apiMock.post).toHaveBeenCalledWith("/practice/fastlap", { version: 0, driver_id: "d1", time: "1:24,587" });
  expect(await screen.findByTestId("practice-lap-board")).toHaveTextContent("1:24,587");
  expect(screen.getByTestId("practice-lap-time")).toHaveValue("");
  // „Eintragen & nächster Fahrer“: danach ist der nächste Testfahrer gewählt.
  expect(screen.getByTestId("practice-driver")).toHaveValue("d2");

  await fireEvent.click(screen.getByTestId("practice-tour-close"));
  expect(screen.queryByTestId("practice-tour")).not.toBeInTheDocument();
  await fireEvent.click(screen.getByTestId("practice-reset"));
  expect(apiMock.post).toHaveBeenLastCalledWith("/practice/reset");
  expect(await screen.findByTestId("practice-tour")).toHaveAttribute("data-step", "intro");
});
