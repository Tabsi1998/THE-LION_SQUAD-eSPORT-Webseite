import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Der Host (E8): zeigt die laufende Zeremonie aus der Warteschlange, nie zwei, still im Adminbereich,
// „dezent“ aus dem Profil schaltet auf reduzierte Bewegung.

const authState = { user: { id: "u1", ceremony_mode: "full" } };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/hooks/useLiveChanges", () => ({ useReducedMotion: () => false }));
vi.mock("./sounds", async (importOriginal) => ({ ...(await importOriginal()), playCeremonySound: vi.fn(() => true) }));

const { CeremonyHost, isQuietPath } = await import("./CeremonyHost");
const { createCeremonyQueue } = await import("./queue");

const tier = (code) => ({ code, name: code, material: "gold", rank: 5, category: "match", points: 10 });

function renderHost(queue, path = "/") {
  return render(<MemoryRouter initialEntries={[path]}><CeremonyHost queue={queue} /></MemoryRouter>);
}

describe("CeremonyHost", () => {
  it("zeigt die aktuelle Zeremonie und danach die nächste", async () => {
    const queue = createCeremonyQueue({ now: () => 1 });
    renderHost(queue);
    expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
    act(() => { queue.enqueue({ id: "one", tiers: [tier("a")] }); });
    expect(screen.getByTestId("achievement-unlock-overlay")).toBeInTheDocument();
    expect(screen.getAllByTestId("achievement-unlock-overlay")).toHaveLength(1);
    act(() => { queue.advance(); });
    // AnimatePresence lässt das Overlay bis zum Ende der Ausblendung stehen.
    await waitFor(() => expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull());
  });

  it("zwei Erfolge kommen als Sammel-Verleihung; „Alle überspringen“ beendet das Paket, danach kommt das nächste (#2740)", async () => {
    const queue = createCeremonyQueue({ now: () => 1 });
    const onDone = vi.fn();
    renderHost(queue);
    act(() => { queue.enqueue({ id: "paket", tiers: [tier("a"), tier("b")], onDone }); });
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-mode", "overview");
    act(() => { queue.enqueue({ id: "danach", tiers: [{ ...tier("c"), name: "Danach" }] }); });
    act(() => { screen.getByTestId("ceremony-one-by-one").click(); });
    expect(screen.getByTestId("ceremony-counter")).toHaveTextContent("1 von 2");
    act(() => { screen.getByTestId("achievement-unlock-close").click(); });
    expect(onDone).toHaveBeenCalledTimes(1);
    await waitFor(() => expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Danach"));
    expect(screen.getAllByTestId("achievement-unlock-overlay")).toHaveLength(1);
  });

  it("Doppelklick oder Escape beim Ausblenden überspringt nie das nächste Paket - es gilt nicht als gesehen (#2740)", async () => {
    const queue = createCeremonyQueue({ now: () => 1 });
    const firstDone = vi.fn();
    const nextDone = vi.fn();
    renderHost(queue);
    act(() => { queue.enqueue({ id: "erstes", tiers: [tier("a")], onDone: firstDone }); });
    act(() => { queue.enqueue({ id: "zweites", tiers: [{ ...tier("b"), name: "Zweites" }], onDone: nextDone }); });
    const skip = screen.getByTestId("achievement-unlock-close");
    // Zwei schnelle Klicks auf dieselbe Bühne - der zweite landet auf der, die gerade ausblendet.
    act(() => { skip.click(); });
    act(() => { skip.click(); });
    expect(firstDone).toHaveBeenCalledTimes(1);
    expect(nextDone).not.toHaveBeenCalled();
    expect(queue.getCurrent()?.id).toBe("zweites");
    await waitFor(() => expect(screen.getAllByTestId("achievement-unlock-overlay")).toHaveLength(1));
    expect(screen.getByTestId("ceremony-heading")).toHaveTextContent("Zweites");
  });

  it("eine ausblendende Bühne schließt nur sich selbst - nach der Zurück-Taste nicht das nächste Paket (#2740)", () => {
    const queue = createCeremonyQueue({ now: () => 1 });
    const nextDone = vi.fn();
    renderHost(queue);
    act(() => { queue.enqueue({ id: "erstes", tiers: [tier("a")] }); });
    act(() => { queue.enqueue({ id: "zweites", tiers: [tier("b")], onDone: nextDone }); });
    const oldSkip = screen.getByTestId("achievement-unlock-close");
    act(() => { window.dispatchEvent(new window.PopStateEvent("popstate")); });
    expect(queue.getCurrent()?.id).toBe("zweites");
    act(() => { oldSkip.click(); });
    expect(nextDone).not.toHaveBeenCalled();
    expect(queue.getCurrent()?.id).toBe("zweites");
  });

  it("bleibt im Adminbereich still und nutzt „dezent“ aus dem Profil", () => {
    const queue = createCeremonyQueue({ now: () => 1 });
    queue.enqueue({ id: "one", tiers: [tier("a")] });
    const { unmount } = renderHost(queue, "/admin/achievements");
    expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
    unmount();
    authState.user = { id: "u1", ceremony_mode: "subtle" };
    renderHost(queue, "/profile");
    expect(screen.getByTestId("achievement-unlock-overlay")).toHaveAttribute("data-reduced", "true");
  });

  it("hält den Level-Aufstieg in der Turnierleitung zurück und zeigt ihn auf der nächsten Seite (#2905)", () => {
    authState.user = { id: "u1", ceremony_mode: "full" };
    const queue = createCeremonyQueue({ now: () => 1 });
    queue.enqueue({ id: "lvl", tiers: [], levelUp: { level: 6, previous: 5, title: "", titleChanged: false, prestige: 0, prestigeGained: false } });
    const { unmount } = renderHost(queue, "/tournaments/winter-cup/leitung");
    expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
    unmount();
    expect(queue.getCurrent()?.id).toBe("lvl");
    renderHost(queue, "/tournaments/winter-cup");
    expect(screen.getByTestId("achievement-unlock-overlay")).toBeInTheDocument();
  });

  it("kennt die Arbeitsseiten außerhalb von /admin (#2905)", () => {
    for (const path of ["/tournaments/winter-cup/leitung", "/events/lan-2026/leitung", "/events/lan-2026/leitung/", "/events/lan-2026/dienst", "/events/lan-2026/dienst/geleistet", "/admin/tournaments"]) {
      expect(isQuietPath(path)).toBe(true);
    }
    for (const path of ["/", "/tournaments/winter-cup", "/tournaments/leitung", "/tournaments/winter-cup/bracket", "/events/lan-2026", "/events/leitungsteam"]) {
      expect(isQuietPath(path)).toBe(false);
    }
  });

  it("wartet, solange der Rundgang läuft (#2690), und kommt danach", async () => {
    const { TOUR_OVERLAY, claimOverlay, releaseOverlay } = await import("@/lib/overlayGate");
    const queue = createCeremonyQueue({ now: () => 1 });
    claimOverlay(TOUR_OVERLAY);
    renderHost(queue);
    act(() => { queue.enqueue({ id: "tour", tiers: [tier("tutorial_1")] }); });
    expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
    act(() => releaseOverlay(TOUR_OVERLAY));
    expect(screen.getByTestId("achievement-unlock-overlay")).toBeInTheDocument();
  });
});

// Sieger-Moment (#1180): der Turnier-Platz läuft über denselben Host - eigene Karte, Teilen und Turnierbaum.
describe("CeremonyHost: Turnier-Platz", () => {
  const placement = {
    key: "t1:r1", rank: 1, metal: "gold", title: "Champion", label: "Platz 1", name: "NeonFalke", team: false,
    tournamentId: "t1", tournamentTitle: "Lions Smash Finale", tournamentPath: "/tournaments/smash-finale",
  };

  it("zeigt die Karte mit Platz, Name und Turnier; Schließen geht zum Nächsten", async () => {
    authState.user = { id: "u1", ceremony_mode: "full" };
    const user = (await import("@testing-library/user-event")).default.setup();
    const queue = createCeremonyQueue({ now: () => 1 });
    renderHost(queue);
    act(() => { queue.enqueue({ id: "platz", placement }); queue.enqueue({ id: "erfolg", tiers: [tier("a")] }); });
    const card = screen.getByTestId("placement-moment");
    expect(card).toHaveAttribute("data-metal", "gold");
    expect(card).toHaveTextContent("Champion");
    expect(card).toHaveTextContent("NeonFalke");
    expect(card).toHaveTextContent("Lions Smash Finale");
    expect(screen.getByRole("link", { name: /Turnierbaum/ })).toHaveAttribute("href", "/tournaments/smash-finale/bracket");
    expect(screen.queryByTestId("achievement-unlock-overlay")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Schließen" }));
    await waitFor(() => expect(screen.queryByTestId("placement-moment")).toBeNull());
    expect(screen.getByTestId("achievement-unlock-overlay")).toBeInTheDocument();
  });

  it("„dezent“ bzw. Bewegung reduzieren: dieselbe Karte, ohne Bewegung", () => {
    authState.user = { id: "u1", ceremony_mode: "subtle" };
    const queue = createCeremonyQueue({ now: () => 1 });
    queue.enqueue({ id: "platz", placement: { ...placement, rank: 3, metal: "bronze", title: "Dritter Platz", team: true } });
    renderHost(queue);
    const card = screen.getByTestId("placement-moment");
    expect(card).toHaveAttribute("data-reduced", "true");
    expect(card).toHaveAttribute("data-metal", "bronze");
    expect(card).toHaveTextContent("Dritter Platz");
    expect(card).toHaveTextContent("mit deinem Team");
  });
});
