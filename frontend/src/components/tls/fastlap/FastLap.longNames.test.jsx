import { fireEvent, render, screen } from "@testing-library/react";

// Nichts abschneiden, Stufe 3 (#2719): In der Fast-Lap-Verwaltung steht jeder Fahrer, jede Strecke und jede Station ganz.
// Namen brechen um (tls-wrap, lib/headName.js), nichts trägt eine Kürzung mit „…“.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback, resolveMediaUrl: (v) => v || "" }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => vi.fn(async () => true), usePrompt: () => vi.fn() }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() } }));
vi.mock("@/components/tls/PersonPicker", () => ({ PersonPicker: ({ testId }) => <div data-testid={`${testId}-picker`} /> }));

const { FastLapQuickEntry } = await import("./FastLapQuickEntry");
const { FastLapQueuePanel } = await import("./FastLapQueuePanel");
const { FastLapGuestsPanel } = await import("./FastLapGuestsPanel");
const { FastLapGuestLinkDialog } = await import("./FastLapGuestLinkDialog");

const LONG_GUEST = "Anna-Lena Maier-Hofstetter von Brandenstein-Zeppelin";
const LONG_WORD = "xX_Weltmeisterschaftsqualifikant_Xx.Rudel";
const LONG_TRACK = "Circuit de Spa-Francorchamps Endurance-Layout mit Bus-Stop-Schikane";
const LONG_STATION = "Simulator 3 im großen Saal hinten links neben der Bühne";

const CHALLENGE = { id: "c-1", attempt_limit: 3 };
const TRACK = { id: "t-1", name: LONG_TRACK };
const GUESTS = [
  { id: "g-1", display_name: LONG_GUEST, participant_id: "guest-g-1" },
  { id: "g-2", display_name: LONG_WORD, participant_id: "guest-g-2" },
];
const ROW = { id: "q-1", track_id: "t-1", display_name: LONG_GUEST, station: LONG_STATION, attempts_used: 1, is_guest: true, guest_id: "g-1" };

// Zwei am Start, sonst ist der eine gleich gewählt und die Knöpfe fehlen.
const SECOND = { ...ROW, id: "q-3", display_name: "Anna", station: "Simulator 1", guest_id: "g-3" };

function expectNoCut(root) {
  expect(root.querySelector(".truncate, [class*='line-clamp'], .text-ellipsis")).toBeNull();
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.get.mockResolvedValue({ data: {} });
});

test("Schnelleingabe: Strecke, Fahrer am Start und Gäste stehen ganz", async () => {
  await render(<FastLapQuickEntry challenge={CHALLENGE} track={TRACK} times={[]} guests={GUESTS} queue={{ on_track: [ROW, SECOND], next: [] }} onSaved={vi.fn()} />);
  const root = screen.getByTestId("fl-quick");
  expect(root).toHaveTextContent(LONG_TRACK);
  expect(screen.getByTestId("fl-quick-ontrack")).toHaveTextContent(`${LONG_GUEST} · ${LONG_STATION}`);
  expectNoCut(root);

  await fireEvent.click(screen.getByTestId("fl-quick-driver-tab-guest"));
  const long = screen.getByTestId("fl-quick-driver-guest-g-2");
  expect(long).toHaveTextContent(LONG_WORD);
  // Ein Wort ab 13 Zeichen darf getrennt werden, sonst nur an Leerzeichen und Bindestrich.
  expect(long.querySelector(".tls-wrap")).not.toBeNull();
  expect(screen.getByTestId("fl-quick-driver-guest-g-1").querySelector(".tls-wrap--name")).not.toBeNull();
  expectNoCut(root);

  await fireEvent.click(long);
  expect(screen.getByTestId("fl-quick-driver-selected")).toHaveTextContent(LONG_WORD);
  expectNoCut(root);
});

test("Am Start: Name, Station und Versuch stehen ganz", async () => {
  await render(<FastLapQueuePanel challenge={CHALLENGE} track={TRACK} queue={{ on_track: [ROW], next: [{ ...ROW, id: "q-2" }] }} guests={GUESTS} onChanged={vi.fn()} />);
  const row = screen.getByTestId("fl-queue-row-q-1");
  expect(row).toHaveTextContent(LONG_GUEST);
  expect(row).toHaveTextContent(LONG_STATION);
  expectNoCut(screen.getByTestId("fl-queue"));
});

test("Gästeliste und Verknüpfen: der Name des Gastes steht ganz", async () => {
  await render(<FastLapGuestsPanel guests={GUESTS.map((guest) => ({ ...guest, has_times: true }))} locked={false} onChanged={vi.fn()} />);
  const panel = screen.getByTestId("f1-guests-panel");
  expect(screen.getByTestId("f1-guest-g-2")).toHaveTextContent(LONG_WORD);
  expect(screen.getByTestId("f1-guest-g-2").querySelector(".tls-wrap")).not.toBeNull();
  expectNoCut(panel);

  await render(<FastLapGuestLinkDialog challengeId="c-1" guest={{ id: "g-1", name: LONG_GUEST }} onClose={vi.fn()} onLinked={vi.fn()} />);
  const dialog = screen.getByTestId("fl-link-dialog");
  expect(dialog).toHaveTextContent(`Gast „${LONG_GUEST}“`);
  expectNoCut(dialog);
});
