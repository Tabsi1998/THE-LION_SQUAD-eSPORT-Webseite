import { describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Turnierbaum-Seite (#1561): nach einer Neuverbindung holt der nächste Stand Verpasstes nach - ohne Bewegung.
const live = { connected: true, load: null, options: null };
const fixture = { format: "single_elimination" };
const groupTable = [{ group: { id: "g1", group_key: "A", name: "Gruppe A" }, standings: [] }];

vi.mock("@/lib/api", () => ({
  resolveMediaUrl: (value) => value,
  api: { get: vi.fn(async (url) => (url.endsWith("/bracket")
    ? { data: { tournament: { id: "t1", slug: "cup", title: "Cup", status: "live" }, matches_v2: [{ id: "m1", slots: [] }], registrations: [], stages: [] } }
    : url.endsWith("/standings") ? { data: groupTable }
      : { data: { id: "t1", slug: "cup", title: "Cup", format: fixture.format } })) },
}));
vi.mock("@/hooks/useLiveRefresh", () => ({
  useLiveRefresh: (load, resources, options) => { live.load = load; live.options = options; return live.connected; },
}));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/BracketTree", () => ({
  BracketTree: (props) => { return <div data-testid="tree" data-quiet={props.quietUpdate ? "1" : "0"} data-group-tables={props.groupTables ? props.groupTables.length : "none"} />; },
}));

const { default: TournamentBracketPage } = await import("./TournamentBracketPage");

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/tournaments/cup/bracket"]}>
      <Routes><Route path="/tournaments/:slug/bracket" element={<TournamentBracketPage />} /></Routes>
    </MemoryRouter>,
  );
}

describe("TournamentBracketPage", () => {
  it("lädt nach einer Neuverbindung einmal ruhig nach, danach wieder mit Bewegung", async () => {
    const view = renderPage();
    expect(await screen.findByTestId("tree")).toHaveAttribute("data-quiet", "0");
    live.connected = false;
    view.rerender(
      <MemoryRouter initialEntries={["/tournaments/cup/bracket"]}>
        <Routes><Route path="/tournaments/:slug/bracket" element={<TournamentBracketPage />} /></Routes>
      </MemoryRouter>,
    );
    live.connected = true;
    view.rerender(
      <MemoryRouter initialEntries={["/tournaments/cup/bracket"]}>
        <Routes><Route path="/tournaments/:slug/bracket" element={<TournamentBracketPage />} /></Routes>
      </MemoryRouter>,
    );
    await act(async () => { await live.load(); });
    expect(screen.getByTestId("tree")).toHaveAttribute("data-quiet", "1");
    await act(async () => { await live.load(); });
    expect(screen.getByTestId("tree")).toHaveAttribute("data-quiet", "0");
  });

  // #1801: nur Änderungen dieses Turniers laden nach - bis es geladen ist, jede.
  it("hört nach dem Laden nur noch auf das eigene Turnier", async () => {
    renderPage();
    expect(live.options?.tournamentId).toBeFalsy();
    await screen.findByTestId("tree");
    await waitFor(() => expect(live.options?.tournamentId).toBe("t1"));
  });
});

// Gruppenphase vor dem Baum (#1778): die Seite lädt die Gruppentabellen mit, damit der Einzug dort starten kann.
describe("TournamentBracketPage mit Gruppenphase", () => {
  it("lädt die Tabellen je Gruppe nur bei Gruppenturnieren", async () => {
    const { api } = await import("@/lib/api");
    api.get.mockClear();
    const first = renderPage();
    expect(await screen.findByTestId("tree")).toHaveAttribute("data-group-tables", "none");
    expect(api.get.mock.calls.map(([url]) => url)).not.toContain("/tournaments/t1/standings");
    first.unmount();
    fixture.format = "groups";
    try {
      renderPage();
      await waitFor(() => expect(screen.getByTestId("tree")).toHaveAttribute("data-group-tables", "1"));
      expect(api.get.mock.calls.map(([url]) => url)).toContain("/tournaments/t1/standings");
    } finally {
      fixture.format = "single_elimination";
    }
  });
});

// Umbenannt (#2709): die alte Adresse tauscht auf die neue - Unterseite bleibt, geladen wird nicht noch einmal.
describe("TournamentBracketPage nach dem Umbenennen", () => {
  it("tauscht /tournaments/<alt>/bracket gegen die neue Adresse ohne zweites Laden", async () => {
    const { api } = await import("@/lib/api");
    const { useLocation } = await import("react-router-dom");
    function Where() {
      const location = useLocation();
      return <div data-testid="where">{location.pathname}</div>;
    }
    api.get.mockClear();
    render(
      <MemoryRouter initialEntries={["/tournaments/cup-vorjahr/bracket"]}>
        <Where />
        <Routes><Route path="/tournaments/:slug/bracket" element={<TournamentBracketPage />} /></Routes>
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent("/tournaments/cup/bracket"));
    await act(async () => {});
    const calls = api.get.mock.calls.map(([url]) => url);
    expect(calls.filter((url) => url === "/tournaments/cup-vorjahr")).toHaveLength(1);
    expect(calls).not.toContain("/tournaments/cup");
  });
});
