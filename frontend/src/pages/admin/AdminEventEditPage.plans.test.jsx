import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Plan A/B/C beim Ort (#2613) und Abstimmungen (#2612) in der Verwaltung: Pläne beim Ort statt der Ortsfelder, Umschalten
// mit einem Klick und der Frage „Angemeldete informieren?“, ein eigener Abschnitt „Abstimmungen“ mit Zahlen statt Namen
// und „Als Ort übernehmen“, wenn die Antworten die Pläne sind.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_err, fallback) => fallback, formatApiError: (detail) => detail || "", resolveMediaUrl: (url) => url }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/DiscordPreview", () => ({ DiscordPreview: () => null }));
vi.mock("@/components/tls/SharePreviewToggle", () => ({ SharePreviewToggle: () => null }));
vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => null }));
vi.mock("@/components/tls/MarkdownEditor", () => ({ MarkdownEditor: ({ testId }) => <textarea data-testid={testId} readOnly /> }));
vi.mock("@/components/tls/AccessLinksPanel", () => ({ AccessLinksPanel: () => null }));
vi.mock("@/components/tls/EventBillingSection", () => ({ EventBillingSection: () => null }));
vi.mock("@/components/tls/RichContent", () => ({ appendEmbedToken: (text) => text }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ can: () => false }) }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn(), warning: vi.fn() } }));
const confirmMock = vi.fn(async () => true);
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));

const AdminEventEditPage = (await import("./AdminEventEditPage")).default;
const { toast } = await import("sonner");

const PLANS = [
  { key: "plan-a", label: "Plan A", letter: "A", name: "Rodelbahn Hochegg", address: "Hocheggweg 1", postal_code: "6410", city: "Telfs", country: "Österreich", note: "", active: true },
  { key: "plan-b", label: "Plan B", letter: "B", name: "Rodelbahn Gaisalm", address: "Gaisweg 5", postal_code: "6410", city: "Telfs", country: "Österreich", note: "Bei wenig Schnee", active: false },
];
const EVENT = {
  id: "ev-1", name: "Silvesterparty", slug: "silvester", status: "registration_open", event_type: "general", visibility: "public",
  start_date: "2026-12-31T17:00:00Z", location: "Rodelbahn Hochegg", address: "Hocheggweg 1", postal_code: "6410", city: "Telfs", country: "Österreich",
  active_registration_count: 3, place_plans: PLANS, place_plan: { ...PLANS[0], total: 2, alternative: false }, active_place_plan: "plan-a", place_plan_history: [],
};
const POLL = {
  id: "p1", question: "Welcher Ort?", options: [{ code: "plan-a", label: "Plan A: Rodelbahn Hochegg" }, { code: "plan-b", label: "Plan B: Rodelbahn Gaisalm" }],
  max_choices: 1, status: "closed", closes_at: "2026-12-20T17:00:00Z", results_visibility: "after_close", voters_count: 3, eligible_count: 3, place_plan_poll: true,
  result: { outcome_label: "Mehrheit", winner: "plan-b", winner_label: "Plan B: Rodelbahn Gaisalm", valid: 3,
    counts: [{ code: "plan-a", label: "Plan A: Rodelbahn Hochegg", count: 1 }, { code: "plan-b", label: "Plan B: Rodelbahn Gaisalm", count: 2 }] },
};

let current = EVENT;
function renderAt(path = "/admin/events/ev-1") {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/admin/events" element={<div data-testid="events-list" />} />
        <Route path="/admin/events/new" element={<AdminEventEditPage />} />
        <Route path="/admin/events/:id" element={<AdminEventEditPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  current = EVENT;
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/events/meta") return { data: { types: [], statuses: [], visibilities: [] } };
    if (url === "/admin/events/ev-1") return { data: current };
    if (url === "/admin/events/ev-1/polls") return { data: [POLL] };
    return { data: [] };
  });
});

test("Pläne ersetzen die Ortsfelder; Umschalten fragt, ob die Angemeldeten es erfahren", async () => {
  apiMock.post.mockImplementation(async (url) => {
    current = { ...EVENT, active_place_plan: "plan-b", place_plan: { ...PLANS[1], total: 2, alternative: true },
      place_plan_history: [{ at: "2026-12-28T17:00:00Z", from_label: "Plan A", to_label: "Plan B", actor_name: "Leitung", notified: 3 }] };
    return { data: { changed: true, notice: { notified: 3 } }, url };
  });
  renderAt();
  const section = await screen.findByTestId("event-place-plans-admin");
  expect(screen.queryByTestId("event-location-name")).toBeNull();
  expect(within(section).getByTestId("event-place-plan-active-0")).toHaveTextContent("Gilt jetzt");
  fireEvent.click(within(section).getByTestId("event-place-plan-switch-1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/ev-1/place-plan", { key: "plan-b", notify: true, expected: "plan-a" }));
  expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ title: "Angemeldete informieren?", cancelLabel: "Ohne Nachricht umschalten" }));
  expect(await within(section).findByTestId("event-place-plan-active-1")).toHaveTextContent("Gilt jetzt");
  expect(toast.success).toHaveBeenCalledWith("Plan B gilt jetzt. 3 Personen informiert.");
  expect(within(section).getByTestId("event-place-plans-history")).toHaveTextContent("Plan A → Plan B · Leitung · 3 informiert");
});

test("ungespeicherte Pläne: erst speichern, dann umschalten; ein neuer aktiver Ort fragt beim Speichern", async () => {
  apiMock.patch.mockResolvedValue({ data: EVENT });
  renderAt();
  const section = await screen.findByTestId("event-place-plans-admin");
  fireEvent.change(within(section).getByTestId("event-place-plan-address-0"), { target: { value: "Hocheggweg 3" } });
  expect(within(section).getByTestId("event-place-plan-switch-1")).toBeDisabled();
  expect(within(section).getByTestId("event-place-plans-save-first")).toBeInTheDocument();
  fireEvent.submit(screen.getByTestId("event-form"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
  const [, patch] = apiMock.patch.mock.calls[0];
  expect(patch.place_plans[0]).toMatchObject({ key: "plan-a", address: "Hocheggweg 3" });
  expect(patch.notify_registrants).toBe(true);
});

// Review #2636 (P2): Ist die Zeit aus den Standorten abgeleitet, zeigt die Maske die geplante Zeit mit Hinweis - Speichern
// ändert sie, statt still zu verpuffen.
test("abgeleitete Zeit: Hinweis, geplante Zeit in den Feldern, Speichern schickt die neue geplante", async () => {
  current = { ...EVENT, place_plans: [], place_plan: null, active_place_plan: null,
    start_date: "2026-12-31T18:00:00Z", planned_times: { start_date: "2026-12-31T13:00:00Z", end_date: "2027-01-01T01:00:00Z", door_time: null },
    sites: [{ key: "rodeln", label: "Rodeln", cancelled: true, has_plans: true, plans: [] }, { key: "party", label: "Party", cancelled: false, has_plans: false, plans: [] }] };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/events/ev-1") return { data: current };
    return { data: [] };
  });
  apiMock.patch.mockResolvedValue({ data: current });
  renderAt();
  expect(await screen.findByTestId("event-times-derived")).toHaveTextContent("Rodeln abgesagt");
  // Die Maske zeigt Ortszeit des Browsers - lokal Wien, in der CI UTC: Erwartung daraus rechnen, nicht fest eintragen.
  const localInput = (iso) => {
    const d = new Date(iso);
    const p = (n) => String(n).padStart(2, "0");
    return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
  };
  const start = screen.getByTestId("event-start");
  expect(start).toHaveValue(localInput("2026-12-31T13:00:00Z"));
  expect(screen.getByText("Geplanter Start (gilt wieder, wenn alle Standorte stattfinden)")).toBeInTheDocument();
  fireEvent.change(start, { target: { value: localInput("2026-12-31T12:00:00Z") } });
  fireEvent.submit(screen.getByTestId("event-form"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
  expect(new Date(apiMock.patch.mock.calls[0][1].start_date).toISOString()).toBe("2026-12-31T12:00:00.000Z");
});

// Seit #2636 hängen Pläne an einem Standort: Ein neuer Ausweichort macht aus dem Ort den Standort 1 mit Plan A und B.
test("ein Ausweichort beginnt mit dem eingetragenen Ort als Plan A – am Standort", async () => {
  current = { ...EVENT, place_plans: [], place_plan: null, active_place_plan: null };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/events/ev-1") return { data: current };
    return { data: [] };
  });
  apiMock.patch.mockResolvedValue({ data: current });
  renderAt();
  fireEvent.click(await screen.findByTestId("event-place-plans-start"));
  expect(screen.queryByTestId("event-place-plans-admin")).toBeNull();
  const plans = screen.getByTestId("event-location-0-plans");
  expect(within(plans).getByTestId("event-location-0-plan-0-name")).toHaveValue("Rodelbahn Hochegg");
  // Noch nicht gespeichert: weder absagen noch festlegen.
  expect(within(plans).queryByTestId("event-location-0-plan-1-cancel")).toBeNull();
  fireEvent.change(screen.getByTestId("event-location-name-0"), { target: { value: "Rodeln" } });
  fireEvent.change(within(plans).getByTestId("event-location-0-plan-1-name"), { target: { value: "Vereinsheim" } });
  fireEvent.submit(screen.getByTestId("event-form"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
  const [, patch] = apiMock.patch.mock.calls[0];
  expect(patch).not.toHaveProperty("place_plans");
  expect(patch.locations[0].name).toBe("Rodeln");
  expect(patch.locations[0].plans.map((plan) => plan.name)).toEqual(["Rodelbahn Hochegg", "Vereinsheim"]);
});

// Review-Befund 4: Einmal gespeicherte Pläne lassen sich wieder entfernen - der Plan, der gerade gilt, bleibt als Ort.
test("Ausweichorte entfernen: Rückfrage, dann gilt der aktive Plan als Ort", async () => {
  current = { ...EVENT, active_place_plan: "plan-b", place_plan: { ...PLANS[1], total: 2, alternative: true },
    location: "Rodelbahn Gaisalm", address: "Gaisweg 5" };
  apiMock.patch.mockResolvedValue({ data: current });
  renderAt();
  const section = await screen.findByTestId("event-place-plans-admin");
  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(within(section).getByTestId("event-place-plans-remove-all"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ title: "Ausweichorte entfernen?" })));
  expect(screen.getByTestId("event-place-plans-admin")).toBeInTheDocument();
  fireEvent.click(within(section).getByTestId("event-place-plans-remove-all"));
  await waitFor(() => expect(screen.queryByTestId("event-place-plans-admin")).toBeNull());
  expect(screen.getByTestId("event-location-name")).toHaveValue("Rodelbahn Gaisalm");
  fireEvent.submit(screen.getByTestId("event-form"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(1));
  const [, patch] = apiMock.patch.mock.calls[0];
  expect(patch.place_plans).toEqual([]);
  expect(patch).not.toHaveProperty("notify_registrants");
});

// Review-Befund 3: Hat inzwischen jemand umgeschaltet, sagt die Maske das in Klartext beim Ort - mit „Neu laden“.
test("Speichern nach fremdem Umschalten: Hinweis beim Ort statt stiller Fehler", async () => {
  apiMock.patch.mockRejectedValue({ response: { status: 409, data: { detail: "Inzwischen wurde umgeschaltet – bitte neu laden. Deine Änderungen am Ort sind nicht gespeichert." } } });
  renderAt();
  const section = await screen.findByTestId("event-place-plans-admin");
  fireEvent.change(within(section).getByTestId("event-place-plan-note-1"), { target: { value: "Neu: Talstation" } });
  fireEvent.submit(screen.getByTestId("event-form"));
  const conflict = await screen.findByTestId("event-place-plans-conflict");
  expect(conflict).toHaveTextContent("Inzwischen wurde umgeschaltet");
  expect(within(conflict).getByRole("button", { name: "Neu laden" })).toBeInTheDocument();
});

test("Abstimmungen: Zahlen statt Namen, Ergebnis als Ort übernehmen", async () => {
  apiMock.post.mockResolvedValue({ data: { changed: true, notice: null } });
  confirmMock.mockResolvedValueOnce(false);
  renderAt();
  const poll = await screen.findByTestId("event-poll-admin-p1");
  expect(within(poll).getByTestId("event-poll-admin-p1-turnout")).toHaveTextContent("3 von 3 abgestimmt");
  expect(within(poll).getByTestId("event-poll-admin-p1-result-plan-b")).toHaveAttribute("data-winner", "1");
  fireEvent.click(within(poll).getByTestId("event-poll-admin-p1-take-over"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/ev-1/place-plan", { key: "plan-b", notify: false, expected: "plan-a" }));
});

test("neue Abstimmung: Frage, Antworten, Frist, mehrere Antworten und Nachricht", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "p2", notice: { notified: 2 } } });
  renderAt();
  await screen.findByTestId("event-poll-admin-p1");
  fireEvent.click(screen.getByTestId("event-poll-new"));
  const form = screen.getByTestId("event-poll-form");
  expect(within(form).getByTestId("event-poll-save")).toBeDisabled();
  fireEvent.change(within(form).getByTestId("event-poll-question"), { target: { value: "Garage oder Garten?" } });
  fireEvent.change(within(form).getByTestId("event-poll-option-0"), { target: { value: "Garage" } });
  fireEvent.change(within(form).getByTestId("event-poll-option-1"), { target: { value: "garage" } });
  expect(within(form).getByTestId("event-poll-form-error")).toHaveTextContent("doppelt");
  fireEvent.change(within(form).getByTestId("event-poll-option-1"), { target: { value: "Garten" } });
  fireEvent.click(within(form).getByTestId("event-poll-option-add"));
  fireEvent.change(within(form).getByTestId("event-poll-option-2"), { target: { value: "Beides" } });
  fireEvent.click(within(form).getByTestId("event-poll-multiple"));
  fireEvent.change(within(form).getByTestId("event-poll-results"), { target: { value: "after_close" } });
  fireEvent.click(within(form).getByTestId("event-poll-notify"));
  fireEvent.click(within(form).getByTestId("event-poll-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/ev-1/polls", {
    question: "Garage oder Garten?", options: [{ label: "Garage" }, { label: "Garten" }, { label: "Beides" }], max_choices: 2,
    closes_at: null, results_visibility: "after_close", voters: "registered", reminder_hours: 24, notify: true,
  }));
  expect(toast.success).toHaveBeenCalledWith("Abstimmung angelegt, 2 informiert.");
});

test("Erinnerung vor der Frist (#2618): erst mit Frist wählbar, geht mit der Abstimmung an den Server", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "p2", notice: null } });
  renderAt();
  await screen.findByTestId("event-poll-admin-p1");
  fireEvent.click(screen.getByTestId("event-poll-new"));
  const form = screen.getByTestId("event-poll-form");
  const reminder = within(form).getByTestId("event-poll-reminder");
  expect(reminder).toBeDisabled();
  expect(reminder).toHaveValue("24");
  expect(within(form).getByTestId("event-poll-reminder-hint")).toHaveTextContent("Nur mit Frist.");
  // Der Hinweis gehört zur Auswahl (Bildschirmleser lesen ihn mit) - und ist nicht Teil ihres Namens.
  expect(reminder).toHaveAccessibleDescription("Nur mit Frist.");
  expect(reminder).toHaveAccessibleName("Erinnerung vor der Frist");
  fireEvent.change(within(form).getByTestId("event-poll-question"), { target: { value: "Garage oder Garten?" } });
  fireEvent.change(within(form).getByTestId("event-poll-option-0"), { target: { value: "Garage" } });
  fireEvent.change(within(form).getByTestId("event-poll-option-1"), { target: { value: "Garten" } });
  fireEvent.change(within(form).getByTestId("event-poll-closes"), { target: { value: "2030-12-23T18:00" } });
  expect(reminder).toBeEnabled();
  fireEvent.change(reminder, { target: { value: "6" } });
  fireEvent.click(within(form).getByTestId("event-poll-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/ev-1/polls", expect.objectContaining({ reminder_hours: 6 })));
});

test("über die Ort-Pläne abstimmen: je Plan eine Antwort mit dem Schlüssel des Plans", async () => {
  apiMock.post.mockResolvedValue({ data: { id: "p3", notice: null } });
  renderAt();
  await screen.findByTestId("event-poll-admin-p1");
  fireEvent.click(screen.getByTestId("event-poll-new-plans"));
  const form = screen.getByTestId("event-poll-form");
  expect(within(form).getByTestId("event-poll-option-1")).toHaveValue("Plan B: Rodelbahn Gaisalm");
  fireEvent.click(within(form).getByTestId("event-poll-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/events/ev-1/polls", expect.objectContaining({
    question: "Welcher Ort?", options: [{ code: "plan-a", label: "Plan A: Rodelbahn Hochegg" }, { code: "plan-b", label: "Plan B: Rodelbahn Gaisalm" }],
  })));
});
