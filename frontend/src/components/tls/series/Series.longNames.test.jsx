import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Nichts abschneiden, Stufe 3 (#2719): Auf der Serienseite stehen Namen ganz – in der Rangliste je Kennzahl der
// Statistik, in der Lobby-Ansicht der Turniertage und im Kopf des Original-Vollbilds. Sie brechen um (tls-wrap,
// lib/headName.js), nichts trägt eine Kürzung mit „…“. Nur erfundene Namen.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler", resolveMediaUrl: (value) => value || "" }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));

const { SeasonStatistics } = await import("./SeasonStatistics");
const { TournamentDays } = await import("./TournamentDays");
const { OriginalsButton } = await import("./OriginalViewer");

const LONG_NAME = "Anna-Lena Maier-Hofstetter von Brandenstein-Zeppelin";
const LONG_WORD = "xX_Weltmeisterschaftsqualifikant_Xx.Rudel";
const LONG_TEAM = "Probe Löwen Langstrecken-Rennteam Ostösterreich";
const LONG_TITLE = "R12 · Großer Preis von Probehausen auf dem Langstrecken-Rundkurs mit Schikane";

function expectNoCut(root) {
  expect(root.querySelector(".truncate, [class*='line-clamp'], .text-ellipsis")).toBeNull();
}

test("Statistik: die Spitze je Kennzahl zeigt Fahrer und Teams ganz", async () => {
  const STATS = {
    metrics: { drivers: ["wins"], teams: ["wins"] },
    drivers: [
      { key: "a", name: LONG_NAME, wins: 3, club_member: true },
      { key: "b", name: LONG_WORD, wins: 2 },
    ],
    teams: [{ key: LONG_TEAM, team: LONG_TEAM, wins: 5, own: true }],
  };
  apiMock.get.mockResolvedValue({ data: STATS });
  await render(<MemoryRouter><SeasonStatistics lineageSlug="probe" seasonSlug="2026" /></MemoryRouter>);
  const leaders = await screen.findByTestId("season-stats-leaders");
  expect(leaders).toHaveTextContent(LONG_NAME);
  expect(within(leaders).getByText(LONG_NAME).className).toContain("tls-wrap--name");
  // Ein Wort ab 13 Zeichen darf getrennt werden; die Teile nach „_“ und „.“ sind eigene Umbruchstellen.
  const word = within(leaders).getByText((_, node) => node?.tagName === "SPAN" && node.textContent === LONG_WORD);
  expect(word.className).toContain("tls-wrap");
  expect(word.className).not.toContain("tls-wrap--name");
  expect(word.querySelectorAll("wbr").length).toBeGreaterThan(0);
  expectNoCut(screen.getByTestId("season-stats"));

  await fireEvent.click(screen.getByTestId("season-stats-teams"));
  expect(screen.getByTestId("season-stats-leaders")).toHaveTextContent(LONG_TEAM);
  expectNoCut(screen.getByTestId("season-stats"));
});

test("Turniertage: die Lobby-Ansicht zeigt jeden Namen ganz", async () => {
  const person = (key, name, extra = {}) => ({ key, name, name_hidden: false, club_member: false, profile_slug: null, ...extra });
  const rows = [
    { ...person("a", LONG_NAME), rank: 1, points: 35, results: [{ round_id: "t1", place: 1, points: 35, day_points: 8, day_rounds: [{ points: 8, lobby: "A" }], counted: true }] },
    { ...person("b", LONG_WORD), rank: 2, points: 30, results: [{ round_id: "t1", place: 2, points: 30, day_points: 7, day_rounds: [{ points: 7, lobby: "A" }], counted: true }] },
    { ...person("c", null, { name_hidden: true }), rank: 3, points: 26, results: [{ round_id: "t1", place: 3, points: 26, day_points: 6, day_rounds: [{ points: 6, lobby: "B" }], counted: true }] },
  ];
  const rounds = [{ id: "t1", position: 1, code: "T1", club_day: "2026-10-04", state: "scored", kind: "regular", counts: true }];
  const rules = { day_rounds: { count: 1, points_by_place: [8, 7, 6] } };
  await render(<TournamentDays standings={{ round_id: "t1", rows }} rounds={rounds} rules={rules} />);
  await fireEvent.click(screen.getByTestId("series-day-view-lobbies"));
  const lobbies = screen.getByTestId("series-lobbies");
  expect(lobbies).toHaveTextContent(LONG_NAME);
  expect(lobbies).toHaveTextContent(LONG_WORD);
  expect(within(lobbies).getByRole("button", { name: LONG_NAME }).className).toContain("tls-wrap--name");
  expect(within(lobbies).getByRole("button", { name: LONG_WORD }).querySelectorAll("wbr").length).toBeGreaterThan(0);
  expectNoCut(lobbies);
});

test("Original-Vollbild: Titel und Bildname stehen im Kopf ganz", async () => {
  const items = [{ id: "a", kind: "race", label: `Rennen – ${LONG_NAME}`, url: "/api/probe/a", width: 1920, height: 1080 }];
  await render(<OriginalsButton items={items} title={LONG_TITLE} />);
  await fireEvent.click(screen.getByTestId("originals-open"));
  const dialog = screen.getByTestId("original-viewer");
  expect(dialog.querySelector("header")).toHaveTextContent(LONG_TITLE);
  expect(screen.getByTestId("original-viewer-label")).toHaveTextContent(`Rennen – ${LONG_NAME}`);
  expect(screen.getByTestId("original-viewer-label").className).toContain("tls-wrap");
  expectNoCut(dialog.querySelector("header"));
});
