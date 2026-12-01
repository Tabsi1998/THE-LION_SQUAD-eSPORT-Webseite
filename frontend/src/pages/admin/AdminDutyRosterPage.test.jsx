import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Dienstplan (#2635): Raster und Tagesliste aus dem Stand des Servers, jede Änderung mit dem gelesenen Stand, Veröffentlichen mit
// Hinweisliste und „wer was bekommt“; ein veralteter Stand lädt neu. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: (area) => area === "tournaments" }) }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const { default: AdminDutyRosterPage } = await import("./AdminDutyRosterPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", door_at: null, title: "" };

function viewWith(overrides = {}) {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", days: [DAY], locations: [], parent_event: null },
    roster: {
      id: "r-1", status: "draft", version: 4, published_version: null, published_at: null, rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15 },
      schedule_changed_at: null,
      areas: [{ id: "a-1", name: "Einlass", color: "#4FD1C5", tasks: ["Bänder ausgeben"], staffing: [], contact_name: "Lena Leitung", contact_phone: "+43 660 1" }],
    },
    shifts: [{ id: "s-1", user_id: "u-1", area_id: "a-1", kind: "duty", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z",
      start: "12:00", end: "16:00", minutes: 240, name: "Anna Helferin", state: "new", hints: ["understaffed"] }],
    removed: [],
    people: [{ id: "u-1", name: "Anna Helferin" }],
    coverage: { "a-1": { [DAY.date]: [{ start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", count: 1, min: 2, want: 2, state: "short", staffed: true }] } },
    hints: [{ code: "understaffed", level: "warn", text: "Einlass: Sa 12. Dezember · 12:00–16:00 nur 1 von 2 besetzt.", area_id: "a-1", event_day: DAY.date, shift_ids: ["s-1"] }],
    pending: { first_publish: true, has_changes: false, count: 1, people: [{ user_id: "u-1", name: "Anna Helferin", kind: "new", lines: ["Sa 12. Dezember · 12:00–16:00 · Einlass"] }] },
    ...overrides,
  };
}

function renderPage(path = "/admin/events/e-1/dienstplan") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/admin/events/:id/dienstplan" element={<AdminDutyRosterPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  Object.values(apiMock).forEach((fn) => fn.mockReset());
});

test("zeigt Stand, Raster und Tagesliste mit Besetzung und Hinweis am Block", async () => {
  apiMock.get.mockResolvedValue({ data: viewWith() });
  renderPage();
  expect(await screen.findByTestId("duty-roster-title")).toHaveTextContent("Dienstplan · Winterfest");
  expect(screen.getByTestId("duty-roster-state")).toHaveTextContent("Entwurf");
  expect(screen.getByTestId("duty-publish")).toHaveTextContent("Veröffentlichen");
  expect(screen.getByTestId("duty-roster-back")).toHaveAttribute("href", "/admin/events/e-1");
  const block = screen.getByTestId("duty-block-s-1");
  // Im Entwurf ist alles noch nicht veröffentlicht - das sagt der Block erst nach dem ersten Veröffentlichen.
  expect(block).toHaveAttribute("aria-label", "Dienst Anna Helferin, 12:00–16:00, 4 Std., mit Hinweis");
  expect(screen.getByTestId("duty-legend")).not.toHaveTextContent("Noch nicht veröffentlicht");
  expect(within(screen.getByTestId("duty-grid")).getByTestId("duty-coverage-short")).toHaveAttribute("aria-label", "12:00–16:00: 1 eingeteilt, mindestens 2 – fehlt");
  // Die Tagesliste fürs Handy steht daneben (per CSS ausgeblendet ab Tablet) - mit derselben Lücke als Wort.
  const list = screen.getByTestId("duty-list-area-a-1");
  expect(list).toHaveTextContent("1 von 2");
  expect(list).toHaveTextContent("fehlt");
  expect(screen.getByTestId("duty-tab-hinweise")).toHaveTextContent("Hinweise (1)");
});

test("Einteilen schickt den gelesenen Stand und zeigt vorher, was gespeichert wird", async () => {
  apiMock.get.mockImplementation((url) => (url.includes("people/search")
    ? Promise.resolve({ data: [{ id: "u-2", name: "Ben Nacht", context: "Community" }] })
    : Promise.resolve({ data: viewWith() })));
  apiMock.post.mockResolvedValue({ data: viewWith({ roster: { ...viewWith().roster, version: 5 } }) });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-add-shift"));
  const sheet = screen.getByTestId("duty-shift-sheet");
  fireEvent.change(within(sheet).getByTestId("duty-shift-person-search"), { target: { value: "Ben" } });
  fireEvent.click(await within(sheet).findByTestId("duty-shift-person-option-u-2"));
  fireEvent.change(within(sheet).getByTestId("duty-shift-start"), { target: { value: "22:00" } });
  fireEvent.change(within(sheet).getByTestId("duty-shift-end"), { target: { value: "02:00" } });
  expect(within(sheet).getByTestId("duty-shift-preview")).toHaveTextContent("Sa 12. Dezember · 22:00–02:00 (So) · 4 Std.");
  fireEvent.click(within(sheet).getByTestId("duty-shift-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/shifts", {
    user_id: "u-2", area_id: "a-1", kind: "duty", event_day: "2026-12-12", start: "22:00", end: "02:00", version: 4,
  }));
  await waitFor(() => expect(screen.queryByTestId("duty-shift-sheet")).toBeNull());
});

test("die Überschneidung meldet der Server mit einem Satz - das Blatt bleibt offen", async () => {
  apiMock.get.mockResolvedValue({ data: viewWith() });
  apiMock.patch.mockRejectedValue({ response: { status: 409, data: { detail: "Anna Helferin hat zu dieser Zeit schon einen Dienst. Überschneidungen bei einer Person gehen nicht." } } });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-block-s-1"));
  fireEvent.click(screen.getByTestId("duty-shift-save"));
  expect(await screen.findByTestId("duty-shift-problem")).toHaveTextContent("Überschneidungen bei einer Person gehen nicht.");
  expect(screen.getByTestId("duty-shift-hints")).toHaveTextContent("Unter Mindestbesetzung");
  // Kein Neuladen des Plans (die Vorlagen für Bereiche lädt die Seite einmal für sich, Stufe 2).
  expect(apiMock.get.mock.calls.filter(([url]) => url.endsWith("/duty"))).toHaveLength(1);
});

test("ein veralteter Stand lädt neu", async () => {
  apiMock.get.mockResolvedValue({ data: viewWith() });
  apiMock.patch.mockRejectedValue({ response: { status: 409, data: { detail: "Inzwischen hat jemand anderes den Dienstplan geändert. Bitte neu laden – deine letzte Änderung ist nicht gespeichert." } } });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-block-s-1"));
  fireEvent.click(screen.getByTestId("duty-shift-save"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
});

test("Veröffentlichen zeigt Hinweise und wer was bekommt", async () => {
  apiMock.get.mockResolvedValue({ data: viewWith() });
  const published = viewWith({ roster: { ...viewWith().roster, version: 5, published_version: 5, status: "published" }, pending: { first_publish: false, has_changes: false, count: 0, people: [] } });
  apiMock.post.mockResolvedValue({ data: { ...published, sent: { first: true, recipients: 1 } } });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-publish"));
  const sheet = screen.getByTestId("duty-publish-sheet");
  expect(within(sheet).getByTestId("duty-publish-summary")).toHaveTextContent("1 Person bekommt genau eine Nachricht");
  expect(within(sheet).getByTestId("duty-publish-hints-list")).toHaveTextContent("nur 1 von 2 besetzt");
  expect(within(sheet).getByTestId("duty-publish-people")).toHaveTextContent("Anna Helferin");
  fireEvent.click(within(sheet).getByTestId("duty-publish-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/publish", { version: 4 }));
  expect(await screen.findByTestId("duty-roster-state")).toHaveTextContent("Veröffentlicht");
  expect(screen.getByTestId("duty-publish")).toBeDisabled();
});

test("nach dem Veröffentlichen: geänderte Blöcke gestrichelt, „Änderungen veröffentlichen“ mit Zahl", async () => {
  const base = viewWith();
  apiMock.get.mockResolvedValue({ data: viewWith({
    roster: { ...base.roster, status: "published", published_version: 3 },
    shifts: [{ ...base.shifts[0], state: "changed" }],
    pending: { first_publish: false, has_changes: true, count: 1, people: [{ user_id: "u-1", name: "Anna Helferin", kind: "changed", lines: ["Geändert: …"] }] },
  }) });
  renderPage();
  expect(await screen.findByTestId("duty-block-s-1")).toHaveAttribute("aria-label", expect.stringContaining("noch nicht veröffentlicht"));
  expect(screen.getByTestId("duty-legend")).toHaveTextContent("Noch nicht veröffentlicht");
  expect(screen.getByTestId("duty-roster-state")).toHaveTextContent("Änderungen offen");
  expect(screen.getByTestId("duty-publish")).toHaveTextContent("Änderungen veröffentlichen (1)");
});

test("verschoben: Hinweis „Dienstplan prüfen“ mit „Geprüft“", async () => {
  apiMock.get.mockResolvedValue({ data: viewWith({ roster: { ...viewWith().roster, schedule_changed_at: "2026-11-27T10:00:00Z" } }) });
  apiMock.post.mockResolvedValue({ data: viewWith() });
  renderPage();
  expect(await screen.findByTestId("duty-schedule-changed")).toHaveTextContent("Das Event wurde verschoben – Dienstplan prüfen.");
  fireEvent.click(screen.getByTestId("duty-schedule-checked"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/schedule-checked", { version: 4 }));
});

test("ohne Bereich führt der Plan zum ersten Bereich", async () => {
  apiMock.get.mockResolvedValue({ data: viewWith({ roster: { ...viewWith().roster, areas: [] }, shifts: [], coverage: {}, hints: [] }) });
  renderPage();
  fireEvent.click(await screen.findByTestId("duty-first-area"));
  expect(screen.getByTestId("duty-area-sheet")).toBeInTheDocument();
  expect(screen.getByTestId("duty-panel-bereiche")).toBeInTheDocument();
});

test("Aufbau-Tag: eigener Tag im Plan, ohne Event-Zeiten, Vorgaben mit Aufbau- und Abbau-Tagen", async () => {
  const setup = { date: "2026-12-11", kind: "setup", title: "Aufbau", start: null, end: null, start_at: null, end_at: null, door_at: null };
  const base = viewWith();
  apiMock.get.mockResolvedValue({ data: viewWith({ event: { ...base.event, days: [setup, { ...DAY, kind: "event" }] },
    roster: { ...base.roster, rules: { ...base.roster.rules, setup_days: 1, teardown_days: 0 } } }) });
  apiMock.put.mockResolvedValue({ data: base });
  renderPage();
  expect(await screen.findByTestId("duty-day-summary")).toHaveTextContent("Event 10:00–22:00");
  expect(screen.getByTestId("duty-roster-title").nextSibling).toHaveTextContent("Sa 12. Dezember");
  fireEvent.click(screen.getByTestId("duty-day-2026-12-11"));
  expect(screen.getByTestId("duty-day-2026-12-11")).toHaveTextContent("Aufbau");
  expect(screen.getByTestId("duty-day-summary")).toHaveTextContent("Aufbau-Tag, ohne Event-Zeiten");
  expect(screen.getByTestId("duty-grid")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("duty-tab-vorgaben"));
  fireEvent.change(screen.getByTestId("duty-rule-teardown"), { target: { value: "2" } });
  fireEvent.change(screen.getByTestId("duty-rule-break_minutes"), { target: { value: "300" } });
  fireEvent.click(screen.getByTestId("duty-rules-save"));
  expect(screen.getByTestId("duty-rules-problem")).toHaveTextContent("„Pause (Minuten)“: erlaubt sind 0 bis 240 Minuten.");
  expect(apiMock.put).not.toHaveBeenCalled();
  fireEvent.change(screen.getByTestId("duty-rule-break_minutes"), { target: { value: "45" } });
  fireEvent.click(screen.getByTestId("duty-rules-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/admin/events/e-1/duty/rules", expect.objectContaining({ break_minutes: 45, setup_days: 1, teardown_days: 2, version: 4 })));
});

test("Kleinigkeiten: Reiter zählt alle Hinweise, die Tageszeile die des Tages, Legende mit „Ohne Vorgabe“, „Zu viele“ nicht in Cyan", async () => {
  const base = viewWith();
  // Der Reiter zählt alle Hinweise, die Tageszeile nur die dieses Tages (Review #2635, dritte Runde).
  const otherDay = { code: "outside", level: "info", text: "Anna Helferin: Dienst liegt außerhalb.", event_day: "2026-12-13", shift_ids: ["s-2"] };
  const noDay = { code: "reinstated", level: "info", text: "Absage zurückgenommen." };
  apiMock.get.mockResolvedValue({ data: viewWith({ hints: [...base.hints, otherDay, noDay] }) });
  renderPage();
  expect(await screen.findByTestId("duty-tab-hinweise")).toHaveTextContent("Hinweise (3)");
  expect(screen.getByTestId("duty-day-summary")).toHaveTextContent("1 Hinweis");
  expect(screen.getByTestId("duty-day-summary")).not.toHaveTextContent("Hinweise");
  const legend = screen.getByTestId("duty-legend");
  expect(legend).toHaveTextContent("Ohne Vorgabe");
  expect(legend.innerHTML).not.toMatch(/23AAE1|(?:bg|border)-brand\b/i);
});

test("Geprüft auch für „Absage zurückgenommen“ allein; das Banner nennt, wie viele Dienste auf einem anderen Tag liegen", async () => {
  const reinstated = { code: "reinstated", level: "info", text: "Absage zurückgenommen: 2 Eingeteilte haben … bekommen.", recipients: 2 };
  apiMock.get.mockResolvedValue({ data: viewWith({ hints: [...viewWith().hints, reinstated] }) });
  apiMock.post.mockResolvedValue({ data: viewWith() });
  const { unmount } = renderPage();
  const banner = await screen.findByTestId("duty-schedule-changed");
  expect(banner).toHaveTextContent("Absage zurückgenommen – Dienstplan prüfen.");
  expect(banner).toHaveTextContent("2 Eingeteilte haben „Event findet doch statt – dein Dienst gilt wieder“ bekommen.");
  fireEvent.click(screen.getByTestId("duty-schedule-checked"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/schedule-checked", { version: 4 }));
  unmount();

  const moved = (id) => ({ code: "day_changed", level: "warn", text: `Dienst ${id} liegt jetzt auf einem Aufbau-Tag.`, event_day: DAY.date, shift_ids: [id] });
  apiMock.get.mockResolvedValue({ data: viewWith({ roster: { ...viewWith().roster, schedule_changed_at: "2026-11-27T10:00:00Z" },
    hints: [moved("s-1"), moved("s-2"), moved("s-3")] }) });
  renderPage();
  const again = await screen.findByTestId("duty-schedule-changed");
  expect(again).toHaveTextContent("Das Event wurde verschoben – Dienstplan prüfen.");
  expect(again).toHaveTextContent("3 Dienste liegen jetzt auf einem anderen Tag.");
});
