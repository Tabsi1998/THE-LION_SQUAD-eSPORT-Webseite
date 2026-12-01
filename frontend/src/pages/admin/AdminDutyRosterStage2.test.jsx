import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { runAtTestClock } from "@/testClock";

// Dienstplan (#2635, Stufe 2) an der Seite der Leitung: Reiter „Wünsche“ mit Zahl, bestätigen (gleich eintragen mit dem gelesenen
// Stand oder selbst ändern im vorbefüllten Blatt), ablehnen nur mit Antwort; Pausen-Vorschläge übernehmen oder anpassen; Vorlagen beim
// Anlegen und „Als Vorlage speichern“; Drucken führt in die Druckansicht. Namen sind erfunden.
runAtTestClock();

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (err, fallback) => err?.response?.data?.detail || fallback, resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: (area) => area === "club" }) }));
// Nachfragen: gemerkt und mit der Antwort aus `confirmAnswer` beantwortet.
const confirmCalls = [];
const confirmAnswer = { value: true };
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async (options) => { confirmCalls.push(options); return confirmAnswer.value; } }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn(), warning: vi.fn() } }));

const { default: AdminDutyRosterPage } = await import("./AdminDutyRosterPage");

const DAY = { date: "2026-12-12", start: "10:00", end: "22:00", start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T21:00:00Z", door_at: null, title: "", kind: "event" };
const REQUEST = {
  id: "q-1", kind: "time", kind_label: "Andere Zeit", status: "open", status_label: "Bei der Leitung", user_id: "u-1", name: "Anna Helferin", shift_id: "s-1",
  block_line: "Sa 12. Dezember · 12:00–16:00 · Einlass", wish_text: "Wunschzeit: Sa 12. Dezember · 13:00–17:00", reason: "Ich kann erst ab 13 Uhr.", answer: "",
  partner_name: null, created_at: "2026-11-28T09:00:00Z", decided_at: null, can_apply: true, preset: { event_day: DAY.date, start: "13:00", end: "17:00" },
};
const SUGGESTION = { id: "pause:u-2:2026-12-12T12:45:00+00:00", user_id: "u-2", name: "Ben Lang", area_id: "a-1", area_name: "Einlass", event_day: DAY.date,
  start_at: "2026-12-12T12:45:00Z", end_at: "2026-12-12T13:15:00Z", start: "13:45", end: "14:15", minutes: 30, why: "no_break", staffing_ok: true, shift_id: "s-2",
  reason: "sonst 8 Std. am Stück ohne Pause", warning: "" };

function viewWith(overrides = {}) {
  return {
    event: { id: "e-1", name: "Winterfest", slug: "winterfest", status: "scheduled", days: [DAY], locations: [], parent_event: null },
    roster: { id: "r-1", status: "published", version: 7, published_version: 6, published_at: "2026-11-27T09:00:00Z",
      rules: { break_minutes: 30, break_after_minutes: 360, max_block_minutes: 360, rest_minutes: 660, grid_minutes: 15 }, schedule_changed_at: null,
      areas: [{ id: "a-1", name: "Einlass", color: "#4FD1C5", description: "Bänder", tasks: ["Bänder ausgeben"], staffing: [{ id: "w-1", event_day: DAY.date, start: "10:00", end: "18:00", min: 2, want: 3 }],
        contact_name: null, contact_phone: null }] },
    shifts: [
      { id: "s-1", user_id: "u-1", area_id: "a-1", kind: "duty", event_day: DAY.date, start_at: "2026-12-12T11:00:00Z", end_at: "2026-12-12T15:00:00Z", start: "12:00", end: "16:00", minutes: 240, name: "Anna Helferin", state: "published", hints: [] },
      { id: "s-2", user_id: "u-2", area_id: "a-1", kind: "duty", event_day: DAY.date, start_at: "2026-12-12T09:00:00Z", end_at: "2026-12-12T17:00:00Z", start: "10:00", end: "18:00", minutes: 480, name: "Ben Lang", state: "published", hints: ["no_break"] },
    ],
    removed: [], people: [{ id: "u-1", name: "Anna Helferin" }, { id: "u-2", name: "Ben Lang" }], coverage: {},
    hints: [{ code: "no_break", level: "warn", text: "Ben Lang: 8 Std. am Stück ohne Pause.", user_id: "u-2", event_day: DAY.date, shift_ids: ["s-2"] }],
    pending: { first_publish: false, has_changes: false, count: 0, people: [] },
    requests: [REQUEST], requests_open: 1, break_suggestions: [SUGGESTION],
    ...overrides,
  };
}

function serve(view = viewWith(), templates = []) {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/duty-templates" ? { templates } : view }));
}

function renderPage(path = "/admin/events/e-1/dienstplan") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes><Route path="/admin/events/:id/dienstplan" element={<AdminDutyRosterPage />} /></Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => Object.values(apiMock).forEach((fn) => fn.mockReset()));

test("Reiter „Wünsche“ mit Zahl; bestätigen und eintragen schickt den gelesenen Stand", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith({ requests: [{ ...REQUEST, status: "approved", status_label: "Bestätigt" }], requests_open: 0, decided: { applied: true } }) });
  renderPage("/admin/events/e-1/dienstplan?tab=wuensche");
  expect(await screen.findByTestId("duty-tab-wuensche")).toHaveTextContent("Wünsche (1)");
  const card = screen.getByTestId("duty-request-q-1");
  expect(card).toHaveTextContent("Anna Helferin · Andere Zeit");
  expect(card).toHaveTextContent("Wunschzeit: Sa 12. Dezember · 13:00–17:00");
  expect(card).toHaveTextContent("Ich kann erst ab 13 Uhr.");
  fireEvent.click(within(card).getByTestId("duty-request-apply-q-1"));
  const sheet = screen.getByTestId("duty-decision-sheet");
  fireEvent.change(within(sheet).getByTestId("duty-decision-answer"), { target: { value: "Passt!" } });
  fireEvent.click(within(sheet).getByTestId("duty-decision-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/requests/q-1/approve", { answer: "Passt!", apply: true, version: 7 }));
  await waitFor(() => expect(screen.queryByTestId("duty-decision-sheet")).toBeNull());
  expect(screen.getByTestId("duty-tab-wuensche")).toHaveTextContent(/^Wünsche$/);
  expect(screen.getByTestId("duty-requests-done")).toHaveTextContent("Bestätigt");
});

test("passt eine Pause nach „andere Zeit“ nicht mehr hinein, sagt die Seite es der Leitung", async () => {
  const { toast } = await import("sonner");
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith({ requests: [], requests_open: 0, decided: { applied: true, dropped: ["Sa 12. Dezember · 14:00–14:30 · Pause"] } }) });
  renderPage("/admin/events/e-1/dienstplan?tab=wuensche");
  fireEvent.click(await screen.findByTestId("duty-request-apply-q-1"));
  fireEvent.click(screen.getByTestId("duty-decision-submit"));
  await waitFor(() => expect(toast.warning).toHaveBeenCalledWith(expect.stringContaining("Sa 12. Dezember · 14:00–14:30 · Pause")));
  expect(toast.warning.mock.calls[0][0]).toContain("passte nicht mehr in den Dienst");
});

test("ablehnen geht nur mit Antwort", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith({ requests: [], requests_open: 0 }) });
  renderPage("/admin/events/e-1/dienstplan?tab=wuensche");
  fireEvent.click(await screen.findByTestId("duty-request-reject-q-1"));
  fireEvent.click(screen.getByTestId("duty-decision-submit"));
  expect(await screen.findByTestId("duty-decision-problem")).toHaveTextContent("warum es nicht geht");
  expect(apiMock.post).not.toHaveBeenCalled();
  fireEvent.change(screen.getByTestId("duty-decision-answer"), { target: { value: "Leider voll." } });
  fireEvent.click(screen.getByTestId("duty-decision-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/requests/q-1/reject", { answer: "Leider voll." }));
});

test("bestätigen, selbst ändern: erst der Block, bestätigt wird nach dem Speichern - geschlossen bleibt der Wunsch offen", async () => {
  serve();
  apiMock.patch.mockResolvedValue({ data: viewWith({ roster: { ...viewWith().roster, version: 8 } }) });
  apiMock.post.mockResolvedValue({ data: viewWith({ requests: [], requests_open: 0 }) });
  renderPage("/admin/events/e-1/dienstplan?tab=wuensche");
  fireEvent.click(await screen.findByTestId("duty-request-self-q-1"));
  fireEvent.change(screen.getByTestId("duty-decision-answer"), { target: { value: "Ich trage dich ab 13 Uhr ein." } });
  fireEvent.click(screen.getByTestId("duty-decision-submit"));
  let sheet = await screen.findByTestId("duty-shift-sheet");
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(within(sheet).getByTestId("duty-shift-start")).toHaveValue("13:00");
  expect(within(sheet).getByTestId("duty-shift-end")).toHaveValue("17:00");
  expect(within(sheet).getByTestId("duty-shift-request-note")).toHaveTextContent("Die Person wird nach dem Speichern benachrichtigt");
  // Ohne Speichern geschlossen: der Wunsch bleibt offen.
  fireEvent.click(within(sheet).getByTestId("duty-shift-sheet-cancel"));
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.getByTestId("duty-tab-wuensche")).toHaveTextContent("Wünsche (1)");

  fireEvent.click(screen.getByTestId("duty-request-self-q-1"));
  fireEvent.click(screen.getByTestId("duty-decision-submit"));
  sheet = await screen.findByTestId("duty-shift-sheet");
  fireEvent.click(within(sheet).getByTestId("duty-shift-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/admin/events/e-1/duty/shifts/s-1", expect.objectContaining({ start: "13:00", end: "17:00", version: 7 })));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/requests/q-1/approve", { answer: null, apply: false }));
  await waitFor(() => expect(screen.queryByTestId("duty-shift-sheet")).toBeNull());
});

test("Tausch selbst ändern: beide Blöcke nacheinander, bestätigt nach dem zweiten", async () => {
  const swap = { ...REQUEST, id: "q-2", kind: "swap", kind_label: "Tausch", partner_id: "u-2", partner_name: "Ben Lang", wish: { swap_shift_id: "s-2" },
    wish_text: "Tausch mit Ben Lang", can_apply: true, preset: { user_id: "u-2" } };
  serve(viewWith({ requests: [swap] }));
  apiMock.patch.mockResolvedValue({ data: viewWith({ requests: [swap] }) });
  apiMock.post.mockResolvedValue({ data: viewWith({ requests: [], requests_open: 0 }) });
  renderPage("/admin/events/e-1/dienstplan?tab=wuensche");
  fireEvent.click(await screen.findByTestId("duty-request-self-q-2"));
  fireEvent.click(screen.getByTestId("duty-decision-submit"));
  let sheet = await screen.findByTestId("duty-shift-sheet");
  expect(within(sheet).getByTestId("duty-shift-request-note")).toHaveTextContent("Block 1 von 2");
  expect(within(sheet).getByTestId("duty-shift-person-selected")).toHaveTextContent("Ben Lang");
  fireEvent.click(within(sheet).getByTestId("duty-shift-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/admin/events/e-1/duty/shifts/s-1", expect.objectContaining({ user_id: "u-2" })));
  sheet = await screen.findByTestId("duty-shift-sheet");
  await waitFor(() => expect(within(sheet).getByTestId("duty-shift-request-note")).toHaveTextContent("Block 2 von 2"));
  expect(within(sheet).getByTestId("duty-shift-person-selected")).toHaveTextContent("Anna Helferin");
  expect(apiMock.post).not.toHaveBeenCalled();
  fireEvent.click(within(sheet).getByTestId("duty-shift-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenLastCalledWith("/admin/events/e-1/duty/shifts/s-2", expect.objectContaining({ user_id: "u-1" })));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/requests/q-2/approve", { answer: null, apply: false }));
});

test("Pausen-Vorschläge: alle übernehmen schickt die Kennungen, anpassen öffnet die Pause im Formular", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: viewWith({ break_suggestions: [], applied: 1 }) });
  renderPage("/admin/events/e-1/dienstplan?tab=hinweise");
  const box = await screen.findByTestId("duty-break-suggestions");
  expect(box).toHaveTextContent("Ben Lang · Pause Sa 12. Dezember · 13:45–14:15 · Einlass");
  expect(box).toHaveTextContent("sonst 8 Std. am Stück ohne Pause");
  fireEvent.click(within(box).getByText("Anpassen"));
  const sheet = screen.getByTestId("duty-shift-sheet");
  expect(within(sheet).getByTestId("duty-shift-kind-break")).toHaveAttribute("aria-checked", "true");
  expect(within(sheet).getByTestId("duty-shift-start")).toHaveValue("13:45");
  fireEvent.click(within(sheet).getByTestId("duty-shift-sheet-cancel"));
  fireEvent.click(within(screen.getByTestId("duty-break-suggestions")).getByTestId(`duty-break-apply-${SUGGESTION.id}`));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/break-suggestions", { version: 7, ids: [SUGGESTION.id] }));
  await waitFor(() => expect(screen.queryByTestId("duty-break-suggestions")).toBeNull());
});

test("zwei Vorschläge für dieselbe Person haben je eine eigene Kennung", async () => {
  const second = { ...SUGGESTION, id: "pause:u-2:2026-12-12T15:45:00+00:00", start_at: "2026-12-12T15:45:00Z", end_at: "2026-12-12T16:15:00Z", start: "16:45", end: "17:15" };
  serve(viewWith({ break_suggestions: [SUGGESTION, second] }));
  apiMock.post.mockResolvedValue({ data: viewWith({ break_suggestions: [] }) });
  renderPage("/admin/events/e-1/dienstplan?tab=hinweise");
  const box = await screen.findByTestId("duty-break-suggestions");
  fireEvent.click(within(box).getByTestId(`duty-break-apply-${second.id}`));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/e-1/duty/break-suggestions", { version: 7, ids: [second.id] }));
});

test("Vorlage beim Anlegen füllt das Blatt vor; „Als Vorlage speichern“ ohne Ansprechperson und Telefon", async () => {
  serve(viewWith(), [{ id: "t-1", name: "Kassa", description: "Wechselgeld zählen", tasks: ["Kassa öffnen"], color: "#F687B3", min: 1, want: 2 }]);
  apiMock.post.mockResolvedValue({ data: { id: "t-2", updated: false, templates: [] } });
  renderPage("/admin/events/e-1/dienstplan?tab=bereiche");
  fireEvent.click(await screen.findByTestId("duty-area-add"));
  const sheet = screen.getByTestId("duty-area-sheet");
  fireEvent.change(within(sheet).getByTestId("duty-area-template"), { target: { value: "t-1" } });
  expect(within(sheet).getByTestId("duty-area-name")).toHaveValue("Kassa");
  expect(within(sheet).getByTestId("duty-area-tasks")).toHaveValue("Kassa öffnen");
  expect(within(sheet).getByTestId("duty-staffing-min-0")).toHaveValue(1);
  expect(within(sheet).getByTestId("duty-staffing-want-0")).toHaveValue(2);
  fireEvent.click(within(sheet).getByTestId("duty-area-sheet-cancel"));

  fireEvent.click(screen.getByTestId("duty-area-edit-a-1"));
  // Das Blatt sagt, welche Besetzung in die Vorlage kommt: die höchste der Zeiträume (Review #2635).
  expect(within(screen.getByTestId("duty-area-sheet")).getByTestId("duty-area-template-staffing")).toHaveTextContent("höchste Besetzung: mindestens 2, Wunsch 3");
  fireEvent.click(within(screen.getByTestId("duty-area-sheet")).getByTestId("duty-area-save-template"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/duty-templates", {
    name: "Einlass", description: "Bänder", tasks: ["Bänder ausgeben"], color: "#4FD1C5", min: 2, want: 3 }));
});

test("eine Vorlage unter vorhandenem Namen ersetzt erst nach Nachfrage", async () => {
  serve(viewWith(), [{ id: "t-1", name: "einlass", description: "", tasks: [], color: null, min: 1, want: 1 }]);
  apiMock.post.mockResolvedValue({ data: { id: "t-1", updated: true, templates: [] } });
  confirmCalls.length = 0;
  confirmAnswer.value = false;
  renderPage("/admin/events/e-1/dienstplan?tab=bereiche");
  fireEvent.click(await screen.findByTestId("duty-area-edit-a-1"));
  fireEvent.click(within(screen.getByTestId("duty-area-sheet")).getByTestId("duty-area-save-template"));
  await waitFor(() => expect(confirmCalls.map((call) => call.title)).toEqual(["Vorlage „einlass“ ersetzen?"]));
  expect(apiMock.post).not.toHaveBeenCalled();
  confirmAnswer.value = true;
  fireEvent.click(within(screen.getByTestId("duty-area-sheet")).getByTestId("duty-area-save-template"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/duty-templates", expect.objectContaining({ name: "Einlass" })));
});

test("Drucken führt in die Druckansicht mit dem Dienstplan", async () => {
  serve();
  renderPage();
  expect(await screen.findByTestId("duty-print")).toHaveAttribute("href", "/print/events/winterfest?teile=dienstplan");
});
