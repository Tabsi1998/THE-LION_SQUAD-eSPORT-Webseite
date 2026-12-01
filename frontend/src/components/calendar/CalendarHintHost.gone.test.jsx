import { act, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { CALENDAR_HINT_EVENT } from "@/lib/calendarHint";

// Rückfall `Gone` (#2650, Review): Lädt der Kasten des Abo-Hinweises nicht (Datei nach einem Deploy weg), schließt sich der
// Hinweis still - nichts wird als gesehen gemeldet, und die Frage nach Browser-Benachrichtigungen, die auf sein Schließen
// wartet, hängt nicht, sondern erscheint.

const apiMock = vi.hoisted(() => ({ get: vi.fn(async () => ({ data: {} })), post: vi.fn(async () => ({ data: {} })) }));
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => ({ user: { id: "u1" } }) }));
vi.mock("@/lib/webPush", async (importOriginal) => ({ ...(await importOriginal()), syncWebPush: vi.fn(async () => "skipped") }));
// Erst der Zugriff auf den Export wirft - genau dort, wo lazyPage den Baustein aus dem geladenen Modul nimmt.
vi.mock("./CalendarHintCard", () => ({
  get CalendarHintCard() {
    throw new TypeError("Failed to fetch dynamically imported module: https://lionsquad.at/assets/CalendarHintCard-abc123.js");
  },
}));

const { CalendarHintHost } = await import("./CalendarHintHost");
const { WebPushHost, loadWebPushHint } = await import("@/components/notifications/WebPushHost");
const { WEB_PUSH_EVENT } = await import("@/lib/webPush");
const { chunkReloadPending } = await import("@/lib/chunkReload");

const settle = () => act(async () => { for (let i = 0; i < 5; i += 1) await new Promise((done) => setTimeout(done, 0)); });

beforeAll(() => loadWebPushHint());

test("Kasten lädt nicht: Hinweis zu, nichts als gesehen gemeldet, die Push-Frage erscheint", async () => {
  window.localStorage.clear();
  render(<MemoryRouter><CalendarHintHost /><WebPushHost /></MemoryRouter>);
  act(() => { window.dispatchEvent(new CustomEvent(CALENDAR_HINT_EVENT)); });
  act(() => { window.dispatchEvent(new CustomEvent(WEB_PUSH_EVENT, { detail: { mode: "ask", reason: "own" } })); });
  // Solange der Hinweis offen ist, wartet die Frage.
  expect(screen.queryByTestId("web-push-hint")).toBeNull();
  await settle();
  expect(screen.queryByTestId("calendar-hint")).toBeNull();
  expect(apiMock.post).not.toHaveBeenCalledWith("/calendar/hint");
  expect(await screen.findByTestId("web-push-hint")).toBeInTheDocument();
  expect(chunkReloadPending()).toBe(false);
});
