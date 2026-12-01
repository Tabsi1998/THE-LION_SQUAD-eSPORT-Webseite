import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Schichten im Dienstplan (#2718) an der Seite der Leitung: Schicht-Raster als Ansicht neben dem Uhrzeit-Raster, Besetzung je Zelle wie
// bisher, Schicht-Wünsche am Namen und beim Einteilen (nie eine Sperre), mehrere Personen in einem Schritt, Überschneidung hält an,
// Reiter „Schichten“ mit Bearbeiten und „Schicht-Wünsche abfragen“. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: (area) => area === "club" }) }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn(), warning: vi.fn() } }));

const { default: AdminDutyRosterPage } = await import("./AdminDutyRosterPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", door_at: null, title: "", kind: "event" };
const EARLY = { id: "sd-1", name: "Früh", start: "10:00", end: "14:00", days: null };
const LATE = { id: "sd-2", name: "Spät", start: "14:00", end: "18:00", days: null };
const at = (clock) => `2026-12-12T${String(Number(clock.slice(0, 2)) - 1).padStart(2, "0")}:${clock.slice(3)}:00Z`;
const cell = (area, def, extra = {}) => ({ event_day: DAY.date, shift_id: def.id, area_id: area, start: def.start, end: def.end, start_at: at(def.start),
  end_at: at(def.end), minutes: 240, overridden: false, block_ids: [], user_ids: [], count: 0, min: 0, want: 0, state: "free", gaps: [], ...extra });

function viewWith(overrides = {}) {
  return {
    event: { id: "e-1", name: "Frühjahrsmesse", slug: "messe", status: "scheduled", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: "published", version: 7, published_version: 6, published_at: "2026-11-27T09:00:00Z", schedule_changed_at: null,
      rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15 },
      areas: [{ id: "a-1", name: "Einlass", color: "#4FD1C5", staffing: [], shift_overrides: [] },
        { id: "a-2", name: "Bar", color: "#B794F4", staffing: [], shift_overrides: [{ shift_id: "sd-2", off: true }] }],
      shift_defs: [EARLY, LATE] },
    shifts: [
      { id: "s-1", user_id: "u-1", area_id: "a-1", kind: "duty", event_day: DAY.date, start_at: at("10:00"), end_at: at("14:00"), start: "10:00", end: "14:00",
        minutes: 240, name: "Anna Helferin", state: "published", hints: ["wish_cannot"], shift_id: "sd-1", shift_name: "Früh", shift_moved: false },
      { id: "s-9", user_id: "u-4", area_id: "a-2", kind: "duty", event_day: DAY.date, start_at: at("09:00"), end_at: at("11:00"), start: "09:00", end: "11:00",
        minutes: 120, name: "Dora Frei", state: "new", hints: [], shift_id: null, shift_name: null, shift_moved: false },
    ],
    shift_cells: [cell("a-1", EARLY, { block_ids: ["s-1"], user_ids: ["u-1"], count: 1, min: 2, want: 3, state: "short" }), cell("a-1", LATE), cell("a-2", EARLY)],
    day_free: [{ user_id: "u-1", event_day: DAY.date, name: "Anna Helferin", text: "ab 14:00 frei", free_shifts: ["Spät"] }],
    shift_wishes: { round: { id: "w-1", deadline_at: "2026-12-10T23:00:00Z", open: true, mail: false }, days: [DAY.date], invited: 3, answered: 2, rows: [
      { user_id: "u-1", name: "Anna Helferin", event_day: DAY.date, choice: "cannot", choice_label: "Kann nicht", note: "", answered_at: "x" },
      { user_id: "u-2", name: "Ben Früh", event_day: DAY.date, choice: "sd-1", choice_label: "Früh", note: "Erst ab 10:15 da", answered_at: "x" },
      { user_id: "u-3", name: "Carla Offen", event_day: DAY.date, choice: null, choice_label: null, note: "", answered_at: null },
    ] },
    removed: [], people: [{ id: "u-1", name: "Anna Helferin" }, { id: "u-4", name: "Dora Frei" }], coverage: {},
    hints: [{ code: "wish_cannot", level: "warn", text: "Anna Helferin hat „kann nicht“ angegeben.", user_id: "u-1", event_day: DAY.date, shift_ids: ["s-1"] }],
    pending: { first_publish: false, has_changes: false, count: 0, people: [] }, requests: [], requests_open: 0, break_suggestions: [],
    ...overrides,
  };
}

function serve(view = viewWith()) {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/duty-templates" ? { templates: [] }
    : url === "/admin/people/search" ? [{ id: "u-9", name: "Zoe Neu" }, { id: "u-4", name: "Dora Frei" }]
      : url === "/admin/duty-shift-sets" ? { sets: [] } : url.endsWith("/wish-sources") ? { sources: [] } : view }));
}

function Where() {
  const location = useLocation();
  return <span data-testid="where">{location.search}</span>;
}

function renderPage(path = "/admin/events/e-1/dienstplan") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/admin/events/:id/dienstplan" element={<><AdminDutyRosterPage /><Where /></>} /></Routes>
    </MemoryRouter>,
  );
}

async function pick(sheet, name) {
  fireEvent.change(within(sheet).getByTestId("duty-cell-person-search"), { target: { value: name.slice(0, 3) } });
  fireEvent.click(await within(sheet).findByText(name));
}

beforeEach(() => Object.values(apiMock).forEach((fn) => fn.mockReset()));

test("mit Schichten öffnet das Schicht-Raster: Besetzung je Zelle, Wünsche am Namen, „gilt hier nicht“, halber Tag frei", async () => {
  serve();
  renderPage();
  const early = await screen.findByTestId("duty-shift-cell-a-1-sd-1");
  expect(screen.getByTestId("duty-mode-schichten")).toHaveAttribute("aria-pressed", "true");
  expect(within(early).getByTestId("duty-shift-staffing-a-1-sd-1")).toHaveTextContent("1 von 2fehlt");
  expect(early).toHaveAttribute("data-state", "short");
  const anna = within(early).getByTestId("duty-shift-name-s-1");
  expect(anna).toHaveAttribute("data-wish", "cannot");
  expect(anna).toHaveTextContent("Anna Helferin");
  expect(anna).toHaveTextContent("kann nicht");
  expect(anna).toHaveTextContent("Halber Tag frei, ab 14:00 frei");
  expect(screen.getByTestId("duty-shift-cell-a-2-sd-2")).toHaveTextContent("Gilt hier nicht");
  expect(screen.getByTestId("duty-day-free")).toHaveTextContent("Anna Helferin · ab 14:00 frei");
  expect(screen.getByTestId("duty-shift-loose")).toHaveTextContent("1 Dienst hat eine freie Uhrzeit");
  // Umschalten auf das Uhrzeit-Raster - in der Adresse gemerkt.
  fireEvent.click(screen.getByTestId("duty-mode-uhrzeit"));
  expect(await screen.findByTestId("duty-grid")).toBeInTheDocument();
  expect(screen.getByTestId("where")).toHaveTextContent("ansicht=uhrzeit");
  expect(screen.queryByTestId("duty-shift-cell-a-1-sd-1")).toBeNull();
});

test("Einteilen in eine Zelle: Wünsche antippen, weitere Personen suchen, alle in einem Schritt mit dem gelesenen Stand", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: { ...viewWith(), created: ["s-20", "s-21"] } });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-shift-add-a-1-sd-1"));
  const sheet = screen.getByTestId("duty-cell-sheet");
  const wishes = within(sheet).getByTestId("duty-cell-wishes");
  // Wer schon da ist, steht nicht zur Wahl; „passt“ zuerst, „noch keine Antwort“ danach.
  expect(within(wishes).queryByTestId("duty-cell-wish-u-1")).toBeNull();
  expect(within(wishes).getAllByRole("button").map((button) => button.dataset.fit)).toEqual(["match", "open"]);
  expect(within(wishes).getByTestId("duty-cell-wish-u-2")).toHaveTextContent("„Erst ab 10:15 da“");
  fireEvent.click(within(wishes).getByTestId("duty-cell-wish-u-2"));
  expect(within(wishes).getByTestId("duty-cell-wish-u-2")).toHaveAttribute("aria-pressed", "true");
  await pick(sheet, "Zoe Neu");
  expect(within(sheet).getByTestId("duty-cell-save")).toHaveTextContent("2 Personen einteilen");
  fireEvent.click(within(sheet).getByTestId("duty-cell-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/shifts/bulk", { version: 7, blocks: [
    { user_id: "u-2", area_id: "a-1", event_day: DAY.date, shift_id: "sd-1" }, { user_id: "u-9", area_id: "a-1", event_day: DAY.date, shift_id: "sd-1" }] }));
  await waitFor(() => expect(screen.queryByTestId("duty-cell-sheet")).toBeNull());
});

test("wer zur selben Zeit schon Dienst hat, hält das Einteilen an - mit Grund; aus der Auswahl genommen geht es", async () => {
  serve();
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-shift-add-a-1-sd-1"));
  const sheet = screen.getByTestId("duty-cell-sheet");
  await pick(sheet, "Dora Frei");
  expect(within(sheet).getByTestId("duty-cell-chosen-u-4")).toHaveTextContent("Hat zu dieser Zeit schon Dienst (09:00–11:00)");
  expect(within(sheet).getByTestId("duty-cell-save")).toBeDisabled();
  fireEvent.click(within(sheet).getByLabelText("Dora Frei aus der Auswahl nehmen"));
  expect(within(sheet).getByTestId("duty-cell-chosen")).toHaveTextContent("Noch niemand ausgewählt.");
  expect(apiMock.post).not.toHaveBeenCalled();
});

test("ein Fehler des Servers (Überschneidung) bleibt im Blatt stehen", async () => {
  serve();
  apiMock.post.mockRejectedValue({ response: { status: 409, data: { detail: "Ben Früh hat zu dieser Zeit schon einen Dienst. Es wurde niemand eingeteilt." } } });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-shift-add-a-1-sd-1"));
  const sheet = screen.getByTestId("duty-cell-sheet");
  fireEvent.click(within(sheet).getByTestId("duty-cell-wish-u-2"));
  fireEvent.click(within(sheet).getByTestId("duty-cell-save"));
  expect(await within(sheet).findByTestId("duty-cell-problem")).toHaveTextContent("Es wurde niemand eingeteilt.");
});

test("Reiter „Schichten“: bearbeiten schickt die ganze Liste, neue Zeiten melden die mitgezogenen Dienste", async () => {
  const { toast } = await import("sonner");
  serve();
  apiMock.put.mockResolvedValue({ data: { ...viewWith(), retimed: { moved: 2, dropped: [], staffing: 1 } } });
  renderPage("/admin/events/e-1/dienstplan?tab=schichten");
  expect(await screen.findByTestId("duty-tab-schichten")).toHaveTextContent("Schichten (2)");
  expect(screen.getByTestId("duty-def-sd-2")).toHaveTextContent("Spät14:00–18:00Alle Tage");
  expect(screen.getByTestId("duty-wishes-state")).toHaveTextContent("2 von 3 haben geantwortet");
  expect(screen.getByTestId("duty-wish-row-u-2-2026-12-12")).toHaveTextContent("Früh„Erst ab 10:15 da“");
  fireEvent.click(screen.getByTestId("duty-defs-edit"));
  const sheet = screen.getByTestId("duty-defs-sheet");
  fireEvent.change(within(sheet).getByTestId("duty-def-start-0"), { target: { value: "09:00" } });
  fireEvent.click(within(sheet).getByTestId("duty-defs-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e-1/duty/shift-defs", { version: 7, shifts: [
    { id: "sd-1", name: "Früh", start: "09:00", end: "14:00", days: null }, { id: "sd-2", name: "Spät", start: "14:00", end: "18:00", days: null }] }));
  await waitFor(() => expect(toast.info).toHaveBeenCalledWith(expect.stringContaining("2 Dienste sind mit den neuen Schicht-Zeiten mitgezogen")));
  // Besetzung je Schicht zieht mit (Review #2718, N1).
  expect(toast.info).toHaveBeenCalledWith("1 Zeitraum der Besetzung ist mit den Schicht-Zeiten mitgezogen.");
});

test("„Schicht-Wünsche abfragen“: Tage, Frist, bisher Eingeteilte und einzelne Personen, Mail nur mit Haken", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: { ...viewWith(), asked: { invited: 3, new: 1, notified: 3, mails: 0 } } });
  renderPage("/admin/events/e-1/dienstplan?tab=schichten");
  fireEvent.click(await screen.findByTestId("duty-wishes-ask"));
  const sheet = screen.getByTestId("duty-ask-sheet");
  expect(within(sheet).getByTestId("duty-ask-day-2026-12-12")).toHaveAttribute("aria-pressed", "true");
  expect(within(sheet).getByTestId("duty-ask-assigned")).toBeChecked();
  fireEvent.change(within(sheet).getByTestId("duty-ask-person-search"), { target: { value: "Zoe" } });
  fireEvent.click(await within(sheet).findByText("Zoe Neu"));
  fireEvent.change(within(sheet).getByTestId("duty-ask-deadline"), { target: { value: "2026-12-10" } });
  fireEvent.click(within(sheet).getByTestId("duty-ask-send"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/shift-wishes", {
    days: [DAY.date], deadline: "2026-12-10", include_assigned: true, mail: false, user_ids: ["u-9"], from_event_id: null }));
  await waitFor(() => expect(screen.queryByTestId("duty-ask-sheet")).toBeNull());
});

test("eine Schicht ohne Tag hält das Speichern nicht auf: ein Tag im Plan heißt alle Tage, sonst bleibt sie unberührt", async () => {
  // Review #2718 (N2): Der Plan hat nur noch einen Tag, „Früh“ hing am zweiten.
  const broken = { ...viewWith().roster, shift_defs: [{ ...EARLY, days: ["event:2"] }, LATE] };
  serve(viewWith({ roster: broken, event: { ...viewWith().event, days: [{ ...DAY, key: "event:1" }] } }));
  apiMock.put.mockResolvedValue({ data: viewWith() });
  renderPage("/admin/events/e-1/dienstplan?tab=schichten");
  expect(await screen.findByTestId("duty-def-sd-1")).toHaveTextContent("Event-Tag 2 (gibt es nicht mehr)");
  fireEvent.click(screen.getByTestId("duty-defs-edit"));
  const sheet = screen.getByTestId("duty-defs-sheet");
  expect(within(sheet).getByTestId("duty-def-lost-0")).toHaveTextContent("Event-Tag 2 gibt es nicht mehr");
  expect(within(sheet).getByTestId(`duty-def-day-0-${DAY.date}`)).toBeInTheDocument();
  fireEvent.change(within(sheet).getByTestId("duty-def-end-1"), { target: { value: "19:00" } });
  fireEvent.click(within(sheet).getByTestId("duty-defs-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e-1/duty/shift-defs", { version: 7, shifts: [
    { id: "sd-1", name: "Früh", start: "10:00", end: "14:00", days: null }, { id: "sd-2", name: "Spät", start: "14:00", end: "19:00", days: null }] }));
});

test("mehrere Tage: eine Schicht mit fehlendem Tag bleibt unberührt, bis die Leitung ihre Tage wählt", async () => {
  const second = { ...DAY, date: "2026-12-13", key: "event:2" };
  const days = [{ ...DAY, key: "event:1" }, second];
  const broken = { ...viewWith().roster, shift_defs: [{ ...EARLY, days: ["event:3"] }, LATE] };
  serve(viewWith({ roster: broken, event: { ...viewWith().event, days } }));
  apiMock.put.mockResolvedValue({ data: viewWith({ roster: broken, event: { ...viewWith().event, days } }) });
  renderPage("/admin/events/e-1/dienstplan?tab=schichten");
  fireEvent.click(await screen.findByTestId("duty-defs-edit"));
  const sheet = screen.getByTestId("duty-defs-sheet");
  fireEvent.change(within(sheet).getByTestId("duty-def-end-1"), { target: { value: "19:00" } });
  fireEvent.click(within(sheet).getByTestId("duty-defs-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenLastCalledWith("/admin/events/e-1/duty/shift-defs", { version: 7, shifts: [
    { id: "sd-1", name: "Früh", start: "10:00", end: "14:00", days: ["event:3"] }, { id: "sd-2", name: "Spät", start: "14:00", end: "19:00", days: null }] }));
  // Tage gewählt: dann gilt die Wahl; keiner gewählt sagt das Blatt selbst.
  fireEvent.click(screen.getByTestId("duty-defs-edit"));
  const again = screen.getByTestId("duty-defs-sheet");
  fireEvent.click(within(again).getByTestId("duty-def-day-0-2026-12-13"));
  fireEvent.click(within(again).getByTestId("duty-defs-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenLastCalledWith("/admin/events/e-1/duty/shift-defs", { version: 7, shifts: [
    { id: "sd-1", name: "Früh", start: "10:00", end: "14:00", days: ["event:2"] }, { id: "sd-2", name: "Spät", start: "14:00", end: "18:00", days: null }] }));
});

test("Besetzung je Schicht am Bereich: je Schicht Mindest- und Wunschzahl, gespeichert als Zeitraum mit genau ihren Zeiten", async () => {
  const view = viewWith();
  view.roster.areas[0].staffing = [{ id: "w-1", event_day: DAY.date, start: "10:00", end: "14:00", min: 2, want: 3 },
    { id: "w-2", event_day: DAY.date, start: "11:00", end: "12:00", min: 4, want: 4 }];
  serve(view);
  apiMock.patch.mockResolvedValue({ data: { ...view, retimed: { moved: 0, dropped: [] } } });
  renderPage("/admin/events/e-1/dienstplan?tab=bereiche");
  fireEvent.click(await screen.findByTestId("duty-area-edit-a-1"));
  const sheet = screen.getByTestId("duty-area-sheet");
  const perShift = within(sheet).getByTestId("duty-shift-staffing");
  expect(within(perShift).getByTestId(`duty-shift-staffing-min-${DAY.date}-sd-1`)).toHaveValue(2);
  expect(within(perShift).getByTestId(`duty-shift-staffing-want-${DAY.date}-sd-2`)).toHaveValue(null);
  // Der freie Zeitraum (11–12) steht nur unter „Weitere Zeiträume“.
  expect(within(sheet).getAllByTestId(/^duty-staffing-min-/)).toHaveLength(1);
  fireEvent.change(within(perShift).getByTestId(`duty-shift-staffing-min-${DAY.date}-sd-2`), { target: { value: "1" } });
  fireEvent.click(within(sheet).getByTestId("duty-area-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  const [, body] = apiMock.patch.mock.calls[0];
  expect(body.staffing).toEqual([
    { id: "w-2", event_day: DAY.date, start: "11:00", end: "12:00", min: 4, want: 4 },
    { id: "w-1", event_day: DAY.date, start: "10:00", end: "14:00", min: 2, want: 3 },
    { id: null, event_day: DAY.date, start: "14:00", end: "18:00", min: 1, want: 1 }]);
});

test("Worst case: lange Namen und viele Schichten stehen ganz da - nichts abgeschnitten", async () => {
  const long = "Bereich mit einem außergewöhnlich langen Namen für die Garderobe im Obergeschoss";
  const person = "Maximiliane-Theresia von und zu Hohenberg-Schwarzenfeld";
  const defs = Array.from({ length: 12 }, (_, index) => ({ id: `d-${index}`, name: `Schicht ${index + 1} mit langem Namen`, start: "10:00", end: "14:00", days: null }));
  serve(viewWith({
    roster: { ...viewWith().roster, areas: [{ id: "a-1", name: long, color: null, staffing: [], shift_overrides: [] }], shift_defs: defs },
    shifts: [{ ...viewWith().shifts[0], name: person, shift_id: "d-0" }],
    shift_cells: defs.map((def, index) => cell("a-1", def, index === 0 ? { block_ids: ["s-1"], user_ids: ["u-1"], count: 1 } : {})),
  }));
  renderPage();
  const row = await screen.findByTestId("duty-shift-row-a-1");
  expect(row).toHaveTextContent(long);
  expect(screen.getByTestId("duty-shift-col-d-11")).toHaveTextContent("Schicht 12 mit langem Namen");
  expect(screen.getByTestId("duty-shift-name-s-1")).toHaveTextContent(person);
  expect(document.querySelector(".truncate, .line-clamp-1, .text-ellipsis")).toBeNull();
});
