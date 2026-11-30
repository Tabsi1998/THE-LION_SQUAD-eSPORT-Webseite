import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Captain und Vertreter je Co-Team (#1649): die Karte sagt, wer handelt; im Formular wählt die Teamleitung beide aus
// dem Kader, und wer eine Rolle hat, lässt sich erst nach der Neuvergabe abwählen. Erfundene Namen.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_err, fallback) => fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
const { TeamsPanel } = await import("./TeamsPanel");

const MEMBERS = [
  { id: "u1", display_name: "Mila" },
  { id: "u2", display_name: "Tom" },
  { id: "u3", display_name: "Ida" },
  { id: "u4", display_name: "Ben" },
];
const TEAM = { id: "t1", name: "Loewen", tag: "LOE", my_role: "leader", can_manage: true, members: MEMBERS, member_ids: MEMBERS.map((m) => m.id), squad_count: 2 };
const SQUADS = [
  { id: "s-a", team_id: "t1", name: "Rudel A", status: "active", member_ids: ["u1", "u2", "u3"], captain_id: "u1", vice_captain_id: "u2", members: MEMBERS.slice(0, 3) },
  { id: "s-b", team_id: "t1", name: "Rudel B", status: "active", member_ids: ["u3", "u4"], members: MEMBERS.slice(2) },
];

function respond(url) {
  if (url === "/teams/my") return Promise.resolve({ data: [TEAM] });
  if (url === "/teams/t1/squads") return Promise.resolve({ data: SQUADS });
  return Promise.resolve({ data: [] });
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.patch.mockReset();
  apiMock.get.mockImplementation(respond);
  apiMock.patch.mockResolvedValue({ data: {} });
});

async function renderPanel() {
  render(<MemoryRouter><TeamsPanel /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("team-squad-roles-s-a")).toBeInTheDocument());
}

test("die Karte nennt Captain und Vertreter - ohne beide den Hinweis auf die Teamleitung", async () => {
  await renderPanel();
  expect(screen.getByTestId("team-squad-roles-s-a")).toHaveTextContent("Captain: Mila · Vertreter: Tom");
  expect(screen.getByTestId("team-squad-roles-s-b")).toHaveTextContent("Ohne Captain – im Liga-Spiel handelt die Teamleitung.");
  expect(screen.getByTitle("Captain")).toBeInTheDocument();
  expect(screen.getByTitle("Vertreter")).toBeInTheDocument();
});

test("Captain und Vertreter kommen aus dem Kader, Rollen sperren das Abwählen bis zur Neuvergabe", async () => {
  await renderPanel();
  const card = screen.getByTestId("team-squad-roles-s-a").parentElement;
  fireEvent.click(within(card).getAllByRole("button")[0]);

  const captain = screen.getByTestId("team-squad-captain_id");
  const vice = screen.getByTestId("team-squad-vice_captain_id");
  expect(captain).toHaveValue("u1");
  expect(vice).toHaveValue("u2");
  // Kein Doppel: wer Vertreter ist, steht nicht zur Wahl als Captain - und wer nicht im Kader ist, auch nicht.
  expect([...captain.options].map((option) => option.value)).toEqual(["", "u1", "u3"]);
  expect(screen.getByTestId("team-squad-member-u1")).toBeDisabled();
  expect(screen.getByTestId("team-squad-member-u3")).not.toBeDisabled();

  // Neu vergeben, dann lässt sich Mila abwählen.
  fireEvent.change(captain, { target: { value: "u3" } });
  expect(screen.getByTestId("team-squad-member-u1")).not.toBeDisabled();
  fireEvent.click(screen.getByTestId("team-squad-member-u1"));
  fireEvent.click(screen.getByText("Speichern"));

  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  const [url, payload] = apiMock.patch.mock.calls[0];
  expect(url).toBe("/teams/t1/squads/s-a");
  expect(payload.member_ids).toEqual(["u2", "u3"]);
  expect(payload.captain_id).toBe("u3");
  expect(payload).not.toHaveProperty("vice_captain_id"); // unverändert - nicht mitschicken
  expect(payload).not.toHaveProperty("members");
});

// Co-Team-Formular (#2128, TM3): Spiel als Auswahl, „Turnier“ und „Jahreswertung“ sind weg; Altfelder gehen nicht mit.
test("Spiel kommt aus der Liste, die Altfelder stehen nicht mehr im Formular und gehen nicht mit", async () => {
  apiMock.get.mockImplementation((url) => {
    if (url === "/games") return Promise.resolve({ data: [{ id: "g1", name: "Probe Rush" }] });
    if (url === "/teams/t1/squads") return Promise.resolve({ data: [{ ...SQUADS[0], tournament_id: "alt", season_id: "alt", game_id: "Freitext" }] });
    return respond(url);
  });
  await renderPanel();
  expect(screen.getByTestId("team-squad-game-s-a")).toHaveTextContent("Spiel: Freitext");
  const card = screen.getByTestId("team-squad-roles-s-a").parentElement;
  fireEvent.click(within(card).getAllByRole("button")[0]);

  const select = await screen.findByTestId("team-squad-game");
  await waitFor(() => expect([...select.options].map((option) => option.value)).toEqual(["", "Freitext", "g1"]));
  expect(select).toHaveValue("Freitext");
  expect(screen.getByTestId("team-squad-game-hint")).toHaveTextContent("Hauptspiel oder Version");
  expect(screen.queryByText("Turnier")).not.toBeInTheDocument();
  expect(screen.queryByText("Jahreswertung / Circuit")).not.toBeInTheDocument();

  fireEvent.change(select, { target: { value: "g1" } });
  fireEvent.click(screen.getByText("Speichern"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  const [, payload] = apiMock.patch.mock.calls[0];
  expect(payload.game_id).toBe("g1");
  expect(payload).not.toHaveProperty("tournament_id");
  expect(payload).not.toHaveProperty("season_id");
});

test("der Stand eines Co-Teams steht in Worten, nie als Rohwert", async () => {
  await renderPanel();
  expect(screen.getAllByText("Aktiv").length).toBeGreaterThan(0);
  expect(screen.queryByText("active")).not.toBeInTheDocument();
});

// Aufgelöste Teams (#2128, TM8): die frühere Teamleitung holt sie hier zurück.
test("aufgelöstes Team steht mit Frist da und lässt sich wiederherstellen", async () => {
  apiMock.post.mockReset();
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  apiMock.get.mockImplementation((url) => {
    if (url === "/teams/dissolved/mine") return Promise.resolve({ data: [{ id: "t9", name: "Altes Rudel", tag: "ALT", member_count: 4, days_left: 12 }] });
    return respond(url);
  });
  await renderPanel();
  const row = await screen.findByTestId("dissolved-team-t9");
  expect(row).toHaveTextContent("Altes Rudel");
  expect(row).toHaveTextContent("noch 12 Tage");
  fireEvent.click(screen.getByTestId("dissolved-team-restore-t9"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t9/restore", {}));
});

test("„Niemand“ nimmt eine Rolle weg", async () => {
  await renderPanel();
  const card = screen.getByTestId("team-squad-roles-s-a").parentElement;
  fireEvent.click(within(card).getAllByRole("button")[0]);
  fireEvent.change(screen.getByTestId("team-squad-vice_captain_id"), { target: { value: "" } });
  fireEvent.click(screen.getByText("Speichern"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  expect(apiMock.patch.mock.calls[0][1].vice_captain_id).toBeNull();
});


// ---------------------------------------------------------------- Solo-Liga (#1629, P4, S9): „Als Spieler“

test("Solo-Liga: Block „Als Spieler“ mit Herkunft, Startrecht und Abmelden - auch ohne Team", async () => {
  const solo = { id: "a1", status: "accepted", kind: "solo", squad_id: null, season_id: "s2", title: "Duell-Liga Season 2", url: null, can_withdraw: true,
    carry_over: { from_season_name: "Season 1", from_label: "Liga 2", movement: "up", division_label: "Liga 1", withdraw_until: null,
      start_right: { state: "offered", accept_until: "2026-12-10T22:59:00+00:00", can_accept: true, can_decline: false } } };
  apiMock.get.mockImplementation((url) => {
    if (url === "/me/league-applications") return Promise.resolve({ data: { items: [solo], start_rights: [] } });
    return Promise.resolve({ data: [] });
  });
  render(<MemoryRouter><TeamsPanel /></MemoryRouter>);
  const block = await screen.findByTestId("profile-solo-leagues");
  expect(block).toHaveTextContent("Als Spieler");
  expect(block).toHaveTextContent("Übernommen aus Season 1: Liga 1 (Aufstieg aus Liga 2).");
  expect(within(block).getByRole("button", { name: "Startrecht annehmen" })).toBeInTheDocument();
  expect(within(block).getByRole("button", { name: "Abmelden" })).toBeInTheDocument();
  expect(screen.getByText("Noch kein Team")).toBeInTheDocument();
});

test("Gegenprobe: ohne Anträge als Spieler kein Block „Als Spieler“", async () => {
  await renderPanel();
  expect(screen.queryByTestId("profile-solo-leagues")).toBeNull();
});