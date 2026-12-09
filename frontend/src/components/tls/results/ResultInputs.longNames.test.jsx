import { render, screen } from "@testing-library/react";

// Nichts abschneiden, Stufe 3 (#2719): wer ein Ergebnis einträgt, sieht jeden Namen ganz - in jeder Eingabeart. Namen
// brechen um (tls-wrap, lib/headName.js), keiner trägt eine Kürzung mit „…“.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (value) => value }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), warning: vi.fn() } }));

const { ResultWindow } = await import("./ResultWindow");

const LONG_A = "Johanna-Theresa Oberhollenzer-Pfeifhofer";
const LONG_B = "xX_Weltmeisterschaftsqualifikant_Xx.Rudel";
const LONG_STAGE = "Gewinnerrunde Viertelfinale der großen Herbst-LAN in Großweikersdorf";

const DUEL = {
  id: "m1", kind: "duel", best_of: 1, ranking_mode: "higher_score", allows_draw: false, label: LONG_STAGE, station_text: "Station Switch 3 im großen Saal hinten links",
  participants: [{ registration_id: "a", name: LONG_A }, { registration_id: "b", name: LONG_B }],
  advance: {}, has_result: false, result: [],
};
const HEAT = { ...DUEL, kind: "heat", participants: [...DUEL.participants, { registration_id: "c", name: "Anna-Lena Maier-Hofstetter" }] };

function expectWholeNames(root) {
  for (const name of [LONG_A, LONG_B]) {
    expect(root).toHaveTextContent(name);
  }
  expect(root.querySelector(".truncate, [class*='line-clamp']")).toBeNull();
}

test.each([
  ["1 gegen 1", DUEL],
  ["Best-of", { ...DUEL, best_of: 3 }],
])("%s: lange Namen stehen ganz und brechen um", async (_, entry) => {
  await render(<ResultWindow entry={entry} onClose={() => {}} onSaved={() => {}} />);
  const root = screen.getByTestId("result-window");
  expectWholeNames(root);
  expect(screen.getByTestId("result-window-meta")).toHaveClass("tls-wrap");
  expect(screen.getByTestId("result-window-meta")).toHaveTextContent(LONG_STAGE);
});

test("Zieleinlauf: lange Namen in der Reihenfolge stehen ganz", async () => {
  await render(<ResultWindow entry={HEAT} onClose={() => {}} onSaved={() => {}} />);
  const button = screen.getByTestId("result-order-b");
  expect(button).toHaveTextContent(LONG_B);
  // Ein Wort ab 13 Zeichen darf getrennt werden, sonst nur an Leerzeichen und Bindestrich.
  expect(button.querySelector(".tls-wrap")).not.toBeNull();
  expect(screen.getByTestId("result-order-c").querySelector(".tls-wrap--name")).not.toBeNull();
  expect(screen.getByTestId("result-order-c")).toHaveTextContent("Anna-Lena Maier-Hofstetter");
  expectWholeNames(screen.getByTestId("result-window"));
});
