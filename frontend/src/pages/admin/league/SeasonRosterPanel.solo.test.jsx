import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

// Kaderübersicht der Solo-Liga (#1629, P3, S8): je Staffel die Personen mit Spiel-ID und Spielberechtigung - ohne Stichtag, Transfers
// und „Kader bearbeiten“. Erfundene Namen.

const get = vi.fn();
const post = vi.fn();
const put = vi.fn();
vi.mock("@/lib/api", () => ({
  api: { get: (...args) => get(...args), post: (...args) => post(...args), put: (...args) => put(...args) },
  formatApiError: (value) => value || "Fehler",
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("./SquadKaderSheet", () => ({ SquadKaderSheet: () => null }));

const { SeasonRosterPanel, soloGroups } = await import("./SeasonRosterPanel");

const person = (id, name, extra = {}) => ({
  id, name, state: "locked", ok: true, text: `${name}#1`, profile_text: `${name}#1`, changed: false, approvals: [],
  eligibility: { state: "locked", ok: true, reason: null, until: null, age: "met" }, ...extra,
});
const row = (registration, staffel, player) => ({
  registration_id: registration, tournament_id: `t-${staffel}`, staffel_label: staffel, display_name: player.name, players: [player],
  squad_id: null, member_count: 1, min_squad_size: 1, short: false,
});
const SOLO = {
  kind: "solo",
  season: { id: "s1", roster_deadline: null },
  rules: { participant_kind: "solo", min_squad_size: null, max_squad_size: null, one_team_per_season: false, min_age: 16, new_player_wait_days: 0,
    roster_deadline: null, transfer_windows: [], transfer_open: false, unique_game_ids: true, lineup_mode: "auto" },
  fields: [{ key: "id", label: "Activision-ID" }],
  counts: { missing: 0, late: 0, banned: 0, changed: 1, short: 0, waiting: 0, age: 1 },
  squads: [
    row("r1", "Liga 1 · Staffel A", person("u1", "Duellant A")),
    row("r2", "Liga 1 · Staffel A", person("u2", "Duellant B", { eligibility: { state: "age_missing", ok: false, reason: "Geburtsdatum fehlt.", age: "missing" } })),
    row("r3", "Liga 2 · Staffel A", person("u3", "Duellant C", { changed: true, profile_text: "Neu#2" })),
  ],
};

beforeEach(() => {
  get.mockReset();
  post.mockReset();
  put.mockReset();
  get.mockResolvedValue({ data: SOLO });
  post.mockResolvedValue({ data: {} });
});

test("gruppiert die Personen je Staffel in der Reihenfolge des Servers", () => {
  const groups = soloGroups(SOLO.squads);
  expect(groups.map((group) => group.label)).toEqual(["Liga 1 · Staffel A", "Liga 2 · Staffel A"]);
  expect(groups[0].people.map((player) => player.id)).toEqual(["u1", "u2"]);
  expect(soloGroups([])).toEqual([]);
});

test("zeigt Spieler statt Co-Teams, ohne Stichtag, Transfers und Kader bearbeiten", async () => {
  render(<SeasonRosterPanel seasonId="s1" />);

  expect(await screen.findByText("Spieler und Spiel-IDs")).toBeTruthy();
  expect(screen.getAllByTestId("roster-solo-staffel")).toHaveLength(2);
  expect(screen.getByTestId("roster-player-u1")).toBeTruthy();
  expect(screen.getByTestId("roster-eligibility-u2").textContent).toContain("Geburtsdatum fehlt");
  expect(screen.queryByTestId("season-roster-deadline")).toBeNull();
  expect(screen.queryByTestId("season-transfers")).toBeNull();
  expect(screen.queryByTestId("roster-edit-r1")).toBeNull();
  expect(screen.queryByTestId("season-roster-short")).toBeNull();
  const rules = screen.getByTestId("season-roster-rules").textContent;
  expect(rules).toContain("Mindestalter: 16");
  expect(rules).not.toContain("Kader:");
  expect(rules).not.toContain("Transfer");
  expect(get).toHaveBeenCalledTimes(1);
  expect(get.mock.calls[0][0]).toBe("/admin/leagues/seasons/s1/roster");
});

test("eine neue ID gibt die Leitung auch in der Solo-Liga mit Grund frei", async () => {
  render(<SeasonRosterPanel seasonId="s1" />);

  fireEvent.click(await screen.findByTestId("roster-approve-u3"));
  fireEvent.change(screen.getByTestId("roster-approve-reason-u3"), { target: { value: "Konto gewechselt" } });
  fireEvent.click(screen.getByTestId("roster-approve-save-u3"));

  await waitFor(() => expect(post).toHaveBeenCalledWith("/admin/leagues/seasons/s1/roster/u3/approve", { reason: "Konto gewechselt" }));
});

test("ohne Spieler sagt die Übersicht das in einem Satz", async () => {
  get.mockResolvedValue({ data: { ...SOLO, squads: [] } });
  render(<SeasonRosterPanel seasonId="s1" />);

  expect((await screen.findByTestId("season-roster-empty")).textContent).toBe("Noch kein Spieler zugeteilt.");
});
