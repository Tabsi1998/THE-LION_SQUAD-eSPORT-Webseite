import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Solo-Liga (#1629, P3, S8): Jede Seite ist eine Person - melden, bestätigen und einchecken ohne Aufstellung oder Liste. Der Server
// trägt die Person ein und prüft sie wie jeden Spieler. Team-Staffeln bleiben, wie sie sind (Gegenproben). Erfundene Namen.

const apiMock = { post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { LeagueReportForm } = await import("./LeagueReportForm");
const { LineupAmendForm, StaffLineupAmend } = await import("./LeagueGamesView");
const { CheckinPanel } = await import("./CheckinPanel");
const { autoLineup, gamesProblem, participantsProblem } = await import("./leagueGames");
const { rulesSentences, stateText } = await import("@/lib/leagueCheckin");

const POOL = {
  id: "pool",
  modes: [
    { mode: "stellung", label: "Stellung", maps: [{ map_id: "hafen", name: "Hafen" }] },
    { mode: "suchen", label: "Suchen", maps: [{ map_id: "turm", name: "Turm" }] },
  ],
};
const SOLO = {
  best_of: 3, needed: 2, team_size: 1, mode_order: ["stellung", "suchen"], pool: POOL, auto_lineup: true, lineup_mode: "series",
  lineup_min_players: 1, sides: [{ registration_id: "a", name: "Duellant A" }, { registration_id: "b", name: "Duellant B" }],
  own_registration_id: "a", roster: [{ id: "u1", name: "Duellant A" }], own_lineup: [], games: [], lineups_missing: [], own_games: [],
  proposal_games: [], can_amend_lineup: true,
};

beforeEach(() => {
  apiMock.post.mockReset();
  apiMock.post.mockResolvedValue({ data: { ready: false } });
});

test("die Helfer übergehen die Aufstellung nur in der Solo-Liga", () => {
  expect(autoLineup(SOLO)).toBe(true);
  expect(autoLineup({ ...SOLO, auto_lineup: undefined })).toBe(false);
  expect(participantsProblem([], SOLO)).toBeNull();
  expect(participantsProblem([], { lineup_min_players: 3 })).toBe("Bitte mindestens 3 Personen ankreuzen, die gespielt haben.");
  const game = { position: 1, mode: "stellung", map_id: "hafen", winner: "a", lineup: [] };
  expect(gamesProblem([game], { ...SOLO, lineup_mode: "per_map", needed: 1 })).toBeNull();
  expect(gamesProblem([game], { ...SOLO, lineup_mode: "per_map", needed: 1, auto_lineup: false })).toBe("Map 1: bitte genau 1 Spieler aufstellen.");
});

test("melden ohne Liste: das Formular sagt, dass die Person automatisch aufgestellt ist", async () => {
  const onReport = vi.fn().mockResolvedValue(true);
  render(<LeagueReportForm league={SOLO} state={{ status: "open" }} onReport={onReport} />);

  expect(screen.getByTestId("league-solo-lineup")).toHaveTextContent("Aufgestellt bist du selbst");
  expect(screen.queryByTestId("league-participants")).not.toBeInTheDocument();
  fireEvent.click(screen.getByTestId("league-game-1-map-hafen"));
  fireEvent.click(screen.getByTestId("league-game-1-winner-a"));
  fireEvent.click(screen.getByTestId("league-game-2-map-turm"));
  fireEvent.click(screen.getByTestId("league-game-2-winner-a"));
  fireEvent.click(screen.getByTestId("match-report-submit"));

  await waitFor(() => expect(onReport).toHaveBeenCalled());
  expect(onReport.mock.calls[0][0].lineup).toEqual([]);
});

test("per Map ebenso: keine Aufstellung je Map", () => {
  render(<LeagueReportForm league={{ ...SOLO, lineup_mode: "per_map" }} state={{ status: "open" }} onReport={vi.fn()} />);
  expect(screen.queryByTestId("league-game-1-lineup")).not.toBeInTheDocument();
});

test("bestätigen mit einem Tipp, ohne Liste", async () => {
  const onReport = vi.fn().mockResolvedValue(true);
  const league = { ...SOLO, proposal_games: [
    { position: 1, mode: "stellung", map_id: "hafen", map_name: "Hafen", winner_registration_id: "b", lineups: {} },
    { position: 2, mode: "suchen", map_id: "turm", map_name: "Turm", winner_registration_id: "b", lineups: {} },
  ] };
  render(<LeagueReportForm league={league} state={{ status: "confirm" }} onReport={onReport} />);

  expect(screen.queryByTestId("league-confirm-participants")).not.toBeInTheDocument();
  fireEvent.click(screen.getByTestId("match-report-confirm"));
  await waitFor(() => expect(onReport).toHaveBeenCalled());
});

test("nachtragen gibt es in der Solo-Liga nicht", () => {
  const { container } = render(
    <>
      <LineupAmendForm league={{ ...SOLO, games: [{ position: 1 }] }} onSave={vi.fn()} />
      <StaffLineupAmend league={{ ...SOLO, games: [{ position: 1 }], rosters: {} }} onSave={vi.fn()} />
    </>,
  );
  expect(container).toBeEmptyDOMElement();
});

const WINDOW = { opens_at: new Date(Date.now() - 5 * 60 * 1000).toISOString(), closes_at: new Date(Date.now() + 10 * 60 * 1000).toISOString() };
const OWN = { registration_id: "a", name: "Duellant A", own: true, checked_in: false, present: [], present_count: 0, consent_open: false };
const OTHER = { registration_id: "b", name: "Duellant B", own: false, checked_in: false, present: [], present_count: 0, consent_open: false };
const BLOCK = {
  rules: { opens_minutes_before: 15, closes_minutes_after: 15, min_present: 1, remind_minutes_before_close: 5 }, state: "open",
  scheduled_at: WINDOW.closes_at, window: WINDOW, sides: [OWN, OTHER], own_registration_id: "a", can_checkin: true, checkin_hint: null,
  roster: [{ id: "u1", name: "Duellant A", blocked: null }], min_present: 1, auto_present: true, can_start: false, start_hint: null,
  proposal: null, lead: null,
};

function renderPanel(block) {
  return render(
    <MemoryRouter>
      <CheckinPanel block={block} matchId="m1" busy={false} run={async (task) => { await task(); return true; }} onChanged={async () => {}} />
    </MemoryRouter>,
  );
}

test("einchecken mit einem Tipp, ohne Liste", async () => {
  renderPanel(BLOCK);
  expect(screen.queryByTestId("checkin-roster")).not.toBeInTheDocument();
  expect(screen.getByTestId("checkin-solo-note")).toHaveTextContent("Du spielst für dich selbst");
  expect(screen.getByTestId("checkin-text")).toHaveTextContent("Tipp auf „Einchecken“");
  fireEvent.click(screen.getByTestId("checkin-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/matches/m1/checkin", { present: [] }));
});

test("eingecheckt: kein zweiter Knopf, der Satz spricht die Person an", () => {
  renderPanel({ ...BLOCK, sides: [{ ...OWN, checked_in: true, present: [{ id: "u1", name: "Duellant A" }], present_count: 1 }, OTHER] });
  expect(screen.queryByTestId("checkin-submit")).not.toBeInTheDocument();
  expect(screen.getByTestId("checkin-text")).toHaveTextContent("Du bist eingecheckt – jetzt fehlt noch Duellant B.");
});

test("die Sätze zum Check-in sprechen von Personen statt vom Kader", () => {
  expect(rulesSentences(BLOCK.rules, { solo: true }).join(" ")).toContain("Jede Person checkt sich selbst ein");
  expect(rulesSentences(BLOCK.rules).join(" ")).toContain("Mindestens 1 Spieler aus dem Kader");
  expect(stateText({ ...BLOCK, auto_present: false })).toContain("Hakt an, wer da ist");
});
