import { render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// „Mein Dienst“ am Event (#2635): eigene Dienste mit Ort, Aufgaben, Pause und Ansprechperson - Telefon nur, wenn der Server es
// schickt (eigener Bereich); darunter der ganze Plan mit Namen. Wer nicht eingeteilt ist, liest einen Satz. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));

const { default: EventDutyPage, myDays } = await import("./EventDutyPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z" };
const VIEW = {
  event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", cancelled: false, url: null, days: [DAY] },
  published_at: "2026-11-27T18:00:00Z",
  first_seen: true,
  mine: [
    { id: "s-1", kind: "duty", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", minutes: 240 },
    { id: "p-1", kind: "break", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T13:00:00Z", end_at: "2026-12-12T13:30:00Z", minutes: 30 },
  ],
  areas: [
    { id: "a-1", name: "Einlass", color: "#4FD1C5", description: "", tasks: ["Bänder ausgeben"], place: "Haupteingang", location: null,
      contact_name: "Lena Leitung", contact_phone: "+43 660 1234567", mine: true },
    { id: "a-2", name: "Bar", color: "#B794F4", description: "", tasks: [], place: "", location: null, contact_name: "Max Theke", contact_phone: null, mine: false },
  ],
  plan: [{ date: DAY.date, areas: [
    { area_id: "a-1", blocks: [{ id: "s-1", kind: "duty", start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", name: "Anna Helferin", me: true }] },
    { area_id: "a-2", blocks: [{ id: "s-2", kind: "duty", start_at: "2026-12-12T12:00:00Z", end_at: "2026-12-12T18:00:00Z", name: "Ben Helfer", me: false }] },
  ] }],
};

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/events/winterfest/dienst"]}>
      <Routes><Route path="/events/:slug/dienst" element={<EventDutyPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => apiMock.get.mockReset());

test("die eigenen Dienste mit Pause, Aufgaben, Ort und Telefon der Ansprechperson", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  renderPage();
  const card = await screen.findByTestId("event-duty-block-s-1");
  expect(card).toHaveTextContent("12:00–16:00");
  expect(card).toHaveTextContent("Einlass");
  expect(card).toHaveTextContent("Haupteingang");
  expect(card).toHaveTextContent("Bänder ausgeben");
  expect(card).toHaveTextContent("Pause 14:00–14:30");
  expect(within(card).getByTestId("event-duty-phone")).toHaveAttribute("href", "tel:+436601234567");
  expect(screen.queryByTestId("event-duty-block-p-1")).toBeNull();
  expect(screen.getByTestId("event-duty-stand")).toHaveTextContent("Stand vom Fr 27. November · 19:00");
  expect(apiMock.get).toHaveBeenCalledWith("/events/winterfest/dienst");
});

test("der ganze Plan mit Namen - die eigene Zeile als „du“", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  renderPage();
  const plan = await screen.findByTestId("event-duty-plan");
  expect(plan).toHaveTextContent("Anna Helferin (du)");
  expect(plan).toHaveTextContent("Ben Helfer");
  expect(plan).not.toHaveTextContent("+43");
  // Die vereinsinterne Event-Seite ist für die Person zu: kein Link dorthin, der Dienst steht trotzdem.
  expect(screen.queryByRole("link", { name: "Winterfest" })).toBeNull();
});

test("nicht eingeteilt: ein Satz statt einer leeren Seite", async () => {
  apiMock.get.mockImplementation((url) => (String(url || "").endsWith("/dienst")
    ? Promise.reject(Object.assign(new Error("Nicht gefunden"), { response: { status: 404 } }))
    : Promise.resolve({ data: {} })));
  renderPage();
  expect(await screen.findByTestId("event-duty-missing")).toHaveTextContent("Kein Dienst gefunden");
});

test("Pausen gehören zum Dienst, in dem sie liegen", () => {
  const days = myDays(VIEW.mine);
  expect(days).toHaveLength(1);
  expect(days[0].blocks.map((block) => [block.id, block.breaks.map((pause) => pause.id)])).toEqual([["s-1", ["p-1"]]]);
});

test("abgesagt: deutlich oben, die Dienste als entfallen markiert", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, event: { ...VIEW.event, status: "cancelled", cancelled: true } } });
  renderPage();
  expect(await screen.findByTestId("event-duty-cancelled")).toHaveTextContent("Das Event ist abgesagt – deine Dienste entfallen.");
  const card = screen.getByTestId("event-duty-block-s-1");
  expect(card).toHaveAttribute("data-cancelled", "true");
  expect(card).toHaveTextContent("Entfällt");
});

test("Stufe 4: nach dem Dienst steht am eigenen Dienst, was die Leitung erfasst hat", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, mine: [{ ...VIEW.mine[0], done_state: "done", done_minutes: 210 }, VIEW.mine[1]] } });
  renderPage();
  expect(await screen.findByTestId("event-duty-done-s-1")).toHaveTextContent("Geleistet · 3 Std. 30 Min.");
});

test("Stufe 4: „nicht erschienen“ und ohne Stand kein Chip", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, mine: [{ ...VIEW.mine[0], done_state: "no_show", done_minutes: 0 }, VIEW.mine[1]] } });
  const { unmount } = renderPage();
  expect(await screen.findByTestId("event-duty-done-s-1")).toHaveTextContent("Nicht erschienen");
  unmount();
  apiMock.get.mockResolvedValue({ data: VIEW });
  renderPage();
  await screen.findByTestId("event-duty-block-s-1");
  expect(screen.queryByTestId("event-duty-done-s-1")).toBeNull();
});

test("Stufe 4, Teil 3: Ansprechpersonen finden den Weg zu „Geleistet“", async () => {
  apiMock.get.mockResolvedValue({ data: { ...VIEW, contact_done_url: "/events/winterfest/dienst/geleistet" } });
  renderPage();
  expect(await screen.findByTestId("event-duty-contact-done")).toHaveAttribute("href", "/events/winterfest/dienst/geleistet");
});
