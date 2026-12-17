import { act, fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { PinnedPanel, movePinned } from "./AchievementPanels";

// Panel „Angeheftet“ im eigenen Profil (#2763): dieselbe Karte wie im öffentlichen Profil, die Medaille feiert beim
// Antippen, Ziehen zum Sortieren löst nichts aus, Lösen geht weiter.

vi.mock("@/lib/api", () => ({ api: { get: vi.fn(), post: vi.fn() }, formatRequestError: (e, f) => f }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };
const PINNED = [
  { code: "matches_played_5", name: "Spielmacher V", group_code: "matches_played", material: "gold", material_name: "Gold", rank: 5, earned_at: "2026-09-20T10:00:00Z" },
  { code: "club_founder", name: "Gründungsmitglied", group_code: "club_founder", material: "legendary", material_name: "Legendär", rank: 8, earned_at: "2026-03-01T10:00:00Z" },
];

function prefer(reduce) {
  window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} });
}

function renderPanel(onChange = vi.fn()) {
  render(<MemoryRouter><PinnedPanel pinned={PINNED} codes={PINNED.map((a) => a.code)} onChange={onChange} /></MemoryRouter>);
  return onChange;
}

beforeEach(() => {
  window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
  prefer(false);
});

afterEach(() => {
  window.matchMedia = original.matchMedia;
  window.Element.prototype.animate = original.animate;
  document.querySelectorAll(".tls-medal-burst").forEach((layer) => layer.remove());
});

test("die Karte zeigt Stufe, Name und Datum; Legendär hebt sich ab", () => {
  renderPanel();
  const gold = screen.getByTestId("pinned-award-matches_played_5");
  expect(within(gold).getByTestId("pinned-award-matches_played_5-stage")).toHaveTextContent(/^Gold$/);
  expect(within(gold).getByTestId("pinned-award-matches_played_5-date")).toHaveTextContent("2026");
  const legend = screen.getByTestId("pinned-award-club_founder");
  expect(legend).toHaveClass("tls-pinned--legendary");
  // Kein Schriftzug „Legendär“ (Fabian, 02.12.2026); der Name trennt nicht mitten im Wort.
  expect(legend).not.toHaveTextContent("Legendär");
  const name = within(legend).getByText("Gründungsmitglied");
  expect(name).toHaveClass("tls-pinned__name--legendary");
  expect(name).not.toHaveClass("tls-wrap");
});

test("Antippen der Medaille feiert sie, per Maus und per Tastatur", async () => {
  const user = userEvent.setup();
  renderPanel();
  await user.click(screen.getByRole("button", { name: "Spielmacher V feiern" }));
  expect(document.querySelectorAll(".tls-medal-burst")).toHaveLength(1);
  screen.getByRole("button", { name: "Gründungsmitglied feiern" }).focus();
  await user.keyboard("{Enter}");
  expect(document.querySelector(".tls-medal-burst[data-material='legendary']")).not.toBeNull();
});

test("Ziehen zum Sortieren löst keine Animation aus", () => {
  renderPanel();
  const medal = screen.getByTestId("pinned-award-matches_played_5-medal");
  fireEvent.pointerDown(medal, { clientX: 40, clientY: 40 });
  fireEvent.pointerMove(medal, { clientX: 40, clientY: 120 });
  fireEvent.click(medal, { clientX: 40, clientY: 120, detail: 1 });
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
});

test("bei „Bewegung reduzieren“ nur ein Aufleuchten; Lösen geht weiter", () => {
  prefer(true);
  const onChange = renderPanel();
  fireEvent.click(screen.getByTestId("pinned-award-matches_played_5-medal"));
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
  expect(window.Element.prototype.animate).toHaveBeenCalled();
  fireEvent.click(screen.getByTestId("pinned-remove-matches_played_5"));
  expect(onChange).toHaveBeenCalledWith(["club_founder"]);
});

// Sortieren per Tastatur (#2767): Pfeil am Griff oder Alt+Pfeil in der Karte, Ansage über aria-live, gespeichert wird
// gesammelt wie beim Ziehen.
test("movePinned verschiebt um einen Platz und bleibt am Rand stehen", () => {
  expect(movePinned(["a", "b", "c"], "c", -1)).toEqual(["a", "c", "b"]);
  expect(movePinned(["a", "b", "c"], "a", 1)).toEqual(["b", "a", "c"]);
  const codes = ["a", "b"];
  expect(movePinned(codes, "a", -1)).toBe(codes);
  expect(movePinned(codes, "b", 1)).toBe(codes);
  expect(movePinned(codes, "x", 1)).toBe(codes);
});

test("Pfeil am Griff sortiert, sagt den Platz an und speichert gesammelt", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const onChange = renderPanel();
    const grip = screen.getByRole("button", { name: "Gründungsmitglied verschieben" });
    grip.focus();
    await user.keyboard("{ArrowUp}");
    expect(screen.getByTestId("achievement-pinned-live")).toHaveTextContent("Gründungsmitglied auf Platz 1 von 2");
    expect(screen.getByTestId("achievement-pinned-live")).toHaveAttribute("aria-live", "polite");
    expect(document.activeElement).toBe(screen.getByTestId("pinned-move-club_founder"));
    const cards = screen.getAllByTestId(/^pinned-award-[a-z_0-9]+$/).map((el) => el.dataset.testid);
    expect(cards).toEqual(["pinned-award-club_founder", "pinned-award-matches_played_5"]);
    // Am Rand bleibt es, wie es ist - die Ansage sagt das.
    await user.keyboard("{ArrowUp}");
    expect(screen.getByTestId("achievement-pinned-live")).toHaveTextContent("Gründungsmitglied ist schon auf Platz 1 von 2");
    expect(onChange).not.toHaveBeenCalled();
    await act(async () => { vi.advanceTimersByTime(700); });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(["club_founder", "matches_played_5"]);
  } finally {
    vi.useRealTimers();
  }
});

test("Alt+Pfeil verschiebt aus der ganzen Karte, genau einen Platz - auch am Griff", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    const onChange = renderPanel();
    screen.getByRole("button", { name: "Spielmacher V lösen" }).focus();
    await user.keyboard("{Alt>}{ArrowDown}{/Alt}");
    expect(screen.getByTestId("achievement-pinned-live")).toHaveTextContent("Spielmacher V auf Platz 2 von 2");
    screen.getByTestId("pinned-move-matches_played_5").focus();
    await user.keyboard("{Alt>}{ArrowUp}{/Alt}");
    expect(screen.getByTestId("achievement-pinned-live")).toHaveTextContent("Spielmacher V auf Platz 1 von 2");
    // Ohne Alt tut ein Pfeil auf der Medaille nichts.
    screen.getByRole("button", { name: "Spielmacher V feiern" }).focus();
    await user.keyboard("{ArrowDown}");
    expect(screen.getByTestId("achievement-pinned-live")).toHaveTextContent("Spielmacher V auf Platz 1 von 2");
    await act(async () => { vi.advanceTimersByTime(700); });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(onChange).toHaveBeenCalledWith(["matches_played_5", "club_founder"]);
  } finally {
    vi.useRealTimers();
  }
});
