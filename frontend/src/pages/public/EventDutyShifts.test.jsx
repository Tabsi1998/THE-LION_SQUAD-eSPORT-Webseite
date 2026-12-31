import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Schichten für Helfer (#2718): „Mein Dienst“ zeigt den Schicht-Namen beim Dienst („Früh · 10:00–14:00“), „halber Tag frei“ am Tag und
// führt zu einer laufenden Abfrage; die Abfrage selbst (/events/<slug>/dienst/wuensche) mit einer Wahl je Tag, Notiz, Speichern nur der
// Änderungen und gesperrt nach der Frist. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, resolveMediaUrl: (url) => url, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: EventDutyPage } = await import("./EventDutyPage");
const { default: EventDutyWishesPage, changedAnswers } = await import("./EventDutyWishesPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z" };
const MINE = {
  event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", status: "scheduled", cancelled: false, url: null, days: [DAY] },
  published_at: "2026-11-27T18:00:00Z", first_seen: false,
  mine: [{ id: "s-1", kind: "duty", area_id: "a-1", event_day: DAY.date, start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T13:00:00Z", start: "10:00",
    end: "14:00", minutes: 240, shift_id: "sd-1", shift_name: "Frühschicht" }],
  areas: [{ id: "a-1", name: "Einlass", color: "#4FD1C5", description: "", tasks: [], place: "", location: null, contact_name: null, contact_phone: null, mine: true, wishable: true }],
  plan: [], requests: [], incoming: [],
  day_free: { [DAY.date]: { text: "ab 14:00 frei", free_shifts: ["Spätschicht"] } },
  shift_wishes: { deadline_at: "2026-12-10T23:00:00Z", answered: false, url: "/events/messe/dienst/wuensche" },
};
const WISHES = {
  event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", cancelled: false }, deadline_at: "2026-12-10T23:00:00Z", closed_at: null, open: true,
  varies: true, note_max: 200, assigned: true,
  days: [
    { date: DAY.date, title: "", kind: "event", choice: null, note: "", answered_at: null, options: [
      { key: "sd-1", label: "Früh", time: "10:00–14:00" }, { key: "sd-2", label: "Spät", time: "14:00–18:00" },
      { key: "all", label: "Ganzer Tag", time: null }, { key: "cannot", label: "Kann nicht", time: null }] },
    { date: "2026-12-13", title: "Abbau", kind: "teardown", choice: "all", note: "Bis Mittag", answered_at: "x", options: [
      { key: "all", label: "Ganzer Tag", time: null }, { key: "cannot", label: "Kann nicht", time: null }] },
  ],
};

beforeEach(() => Object.values(apiMock).forEach((fn) => fn.mockReset()));

test("Mein Dienst: Schicht-Name beim Dienst, halber Tag frei am Tag, Weg zur laufenden Abfrage", async () => {
  apiMock.get.mockResolvedValue({ data: MINE });
  render(<MemoryRouter initialEntries={["/events/messe/dienst"]}><Routes><Route path="/events/:slug/dienst" element={<EventDutyPage />} /></Routes></MemoryRouter>);
  expect(await screen.findByTestId("event-duty-time-s-1")).toHaveTextContent("Frühschicht · 10:00–14:00");
  expect(screen.getByTestId(`event-duty-free-${DAY.date}`)).toHaveTextContent("Halber Tag frei · ab 14:00 frei");
  const banner = screen.getByTestId("event-duty-wishes");
  expect(banner).toHaveAttribute("href", "/events/messe/dienst/wuensche");
  expect(banner).toHaveTextContent("Welche Schicht passt dir?");
  expect(banner).toHaveTextContent("bis Do 10. Dezember");
});

function renderWishes() {
  return render(
    <MemoryRouter initialEntries={["/events/messe/dienst/wuensche"]}>
      <Routes><Route path="/events/:slug/dienst/wuensche" element={<EventDutyWishesPage />} /></Routes>
    </MemoryRouter>,
  );
}

test("Abfrage: je Tag eine Wahl mit Zeit, Notiz mit Zählung, gespeichert wird nur, was sich geändert hat", async () => {
  apiMock.get.mockResolvedValue({ data: WISHES });
  apiMock.put.mockResolvedValue({ data: { ...WISHES, days: [{ ...WISHES.days[0], choice: "sd-1", note: "Ab 9 da" }, WISHES.days[1]] } });
  renderWishes();
  const day = await screen.findByTestId(`duty-wishes-day-${DAY.date}`);
  expect(screen.getByTestId("duty-wishes-deadline")).toHaveTextContent("Bis Do 10. Dezember");
  expect(within(day).getByTestId(`duty-wishes-option-${DAY.date}-sd-1`)).toHaveTextContent("Früh10:00–14:00");
  expect(screen.getByTestId("duty-wishes-save")).toBeDisabled();
  expect(screen.queryByTestId("duty-wishes-saved")).toBeNull();
  fireEvent.click(within(day).getByTestId(`duty-wishes-option-${DAY.date}-sd-1`));
  expect(within(day).getByTestId(`duty-wishes-option-${DAY.date}-sd-1`)).toHaveAttribute("aria-checked", "true");
  fireEvent.change(within(day).getByTestId(`duty-wishes-note-${DAY.date}`), { target: { value: "Ab 9 da" } });
  expect(day).toHaveTextContent("7/200");
  expect(screen.getByTestId("duty-wishes-dirty")).toHaveTextContent("1 Tag geändert");
  fireEvent.click(screen.getByTestId("duty-wishes-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/events/messe/dienst/schicht-wuensche", { answers: [
    { event_day: DAY.date, choice: "sd-1", note: "Ab 9 da" }] }));
  expect(await screen.findByTestId("duty-wishes-dirty")).toHaveTextContent("Alles gespeichert");
  // Der Haken nach dem Speichern (#1680) zeichnet sich - und verschwindet mit der nächsten Änderung.
  expect(screen.getByTestId("duty-wishes-saved")).toHaveAttribute("data-play", "on");
  // Noch einmal tippen nimmt die Wahl zurück.
  fireEvent.click(within(screen.getByTestId(`duty-wishes-day-${DAY.date}`)).getByTestId(`duty-wishes-option-${DAY.date}-sd-1`));
  expect(screen.queryByTestId("duty-wishes-saved")).toBeNull();
  expect(changedAnswers({ days: [{ date: DAY.date, choice: "sd-1", note: "" }] }, { [DAY.date]: { choice: "", note: "" } }))
    .toEqual([{ event_day: DAY.date, choice: null, note: "" }]);
});

test("nach der Frist: alles lesbar, nichts änderbar; nicht gefragt: eine Seite ohne Abfrage", async () => {
  apiMock.get.mockResolvedValue({ data: { ...WISHES, open: false } });
  const { unmount } = renderWishes();
  expect(await screen.findByTestId("duty-wishes-deadline")).toHaveTextContent("Frist vorbei");
  expect(screen.getByTestId("duty-wishes-option-2026-12-13-all")).toBeDisabled();
  expect(screen.getByTestId("duty-wishes-note-2026-12-13")).toHaveValue("Bis Mittag");
  expect(screen.queryByTestId("duty-wishes-save")).toBeNull();
  unmount();
  apiMock.get.mockRejectedValue({ response: { status: 404 } });
  renderWishes();
  expect(await screen.findByTestId("duty-wishes-missing")).toHaveTextContent("Keine Abfrage gefunden");
});
