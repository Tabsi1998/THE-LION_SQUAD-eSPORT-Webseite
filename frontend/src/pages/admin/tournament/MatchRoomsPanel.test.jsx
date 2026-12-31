import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Matchräume im Discord (#1672): Vorgabe aus, Einschalten mit Kategorie speichert Schalter, IDs und ganze Zahlen; Season und
// Online-Turnier haben je ihre Adresse; Fehler und letzter Grund des Scheiterns stehen im Kasten; nur lesen ohne Recht. Erfundene IDs.

const apiMock = { get: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (value) => value }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { MatchRoomsPanel, matchRoomsEndpoint, matchRoomsPayload } = await import("./MatchRoomsPanel");

const DEFAULTS = { enabled: false, category_id: "", lead_role_id: "", lead_hours: 72, keep_hours: 24 };
const COUNTS = { open: 0, archived: 0, deleted: 0, failed: 0, given_up: 0 };

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.put.mockReset();
});

test("Adressen und Werte für den Server", () => {
  expect(matchRoomsEndpoint({ seasonId: "s1" })).toBe("/admin/leagues/seasons/s1/discord/match-rooms");
  expect(matchRoomsEndpoint({ tournamentId: "t1" })).toBe("/admin/tournaments/t1/discord/match-rooms");
  expect(matchRoomsPayload({ enabled: 1, category_id: " 123 ", lead_role_id: "", lead_hours: "", keep_hours: "12" }))
    .toEqual({ enabled: true, category_id: "123", lead_role_id: "", lead_hours: null, keep_hours: 12 });
});

test("ohne Einstellung aus; Einschalten verlangt eine Kategorie und speichert", async () => {
  apiMock.get.mockResolvedValue({ data: { settings: DEFAULTS, defaults: DEFAULTS, counts: COUNTS, problem: null } });
  apiMock.put.mockResolvedValue({ data: { settings: { ...DEFAULTS, enabled: true, category_id: "123" }, defaults: DEFAULTS, counts: COUNTS } });
  await render(<MatchRoomsPanel seasonId="s1" />);
  expect(await screen.findByTestId("match-rooms-enabled")).not.toBeChecked();
  fireEvent.click(screen.getByTestId("match-rooms-enabled"));
  expect(screen.getByTestId("match-rooms-category-missing")).toBeInTheDocument();
  fireEvent.change(screen.getByTestId("match-rooms-category"), { target: { value: "123" } });
  expect(screen.queryByTestId("match-rooms-category-missing")).toBeNull();
  fireEvent.click(screen.getByTestId("match-rooms-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/leagues/seasons/s1/discord/match-rooms",
    { enabled: true, category_id: "123", lead_role_id: "", lead_hours: 72, keep_hours: 24 }));
});

test("Online-Turnier: Zähler und letzter Grund; Fehler des Servers am Kasten", async () => {
  apiMock.get.mockResolvedValue({ data: { settings: { ...DEFAULTS, enabled: true, category_id: "123" }, defaults: DEFAULTS,
    counts: { ...COUNTS, open: 2, failed: 1 }, problem: "Der Discord-Bot ist nicht verbunden." } });
  apiMock.put.mockRejectedValue({ response: { data: { detail: "Eine Discord-ID besteht nur aus Ziffern." } } });
  await render(<MatchRoomsPanel tournamentId="t1" />);
  expect(await screen.findByTestId("match-rooms-counts")).toHaveTextContent("Offen 2");
  expect(screen.getByTestId("match-rooms-counts")).toHaveTextContent("gescheitert 1");
  expect(screen.getByTestId("match-rooms-problem")).toHaveTextContent("nicht verbunden");
  fireEvent.click(screen.getByTestId("match-rooms-save"));
  expect(await screen.findByRole("alert")).toHaveTextContent("nur aus Ziffern");
  expect(apiMock.put.mock.calls[0][0]).toBe("/admin/tournaments/t1/discord/match-rooms");
});

test("ohne Recht nur lesen", async () => {
  apiMock.get.mockResolvedValue({ data: { settings: DEFAULTS, defaults: DEFAULTS, counts: COUNTS } });
  await render(<MatchRoomsPanel seasonId="s1" canEdit={false} />);
  expect(await screen.findByTestId("match-rooms-readonly")).toBeInTheDocument();
  expect(screen.getByTestId("match-rooms-enabled")).toBeDisabled();
  expect(screen.queryByTestId("match-rooms-save")).toBeNull();
});
