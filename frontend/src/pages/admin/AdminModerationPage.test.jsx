import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Moderation mit Wortfilter (#417): drei Reiter; die Wortliste lässt sich einschalten und füllen,
// zurückgehaltene Funde lassen sich freigeben, markierte als gesehen abhaken.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), put: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_err, fallback) => fallback }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("sonner", () => ({ toast: toastMock }));
// Wer gerade moderiert (#1350): Moderator oder Superadmin.
const authState = { isSuperAdmin: false };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ isSuperAdmin: authState.isSuperAdmin }) }));

const { default: AdminModerationPage, PROTECTED_PERSON_TEXT } = await import("./AdminModerationPage");

const FILTER_OFF = { enabled: false, entries: [], counts: { entries: 0, pending: 0, flagged: 0 } };
const FILTER_ON = { enabled: true, entries: [{ id: "e1", term: "Scheiße", action: "hold", note: "grob" }], counts: { entries: 1, pending: 1, flagged: 0 } };
const ITEMS = [
  { id: "i1", kind: "direct", kind_label: "Direktnachricht", state: "pending", action: "hold", excerpt: "So eine sch31sse!", matched: ["Scheiße"], user: { username: "paula", display_name: "Paula" }, created_at: "2026-09-23T10:00:00Z" },
  { id: "i2", kind: "team_name", kind_label: "Teamname", state: "flagged", action: "flag", excerpt: "Noob Slayers", matched: ["noob"], user: { username: "otto" }, created_at: "2026-09-23T10:01:00Z" },
];

const PEOPLE = [{ user_id: "u1", user: { id: "u1", username: "paula", display_name: "Paula" }, strikes: 2, active_strikes: 2, sanctions: 1, open_appeal: true, last_event_at: "2026-09-24T01:00:00Z",
  active: { id: "s1", action: "warning", label: "Verwarnung mit Chat-Sperre", chat_blocked_until: "2026-09-25T01:00:00Z" } }];
const DETAIL = {
  user: { id: "u1", username: "paula", display_name: "Paula" }, active_strike_count: 2, settings: { strike_ttl_months: 12, levels: [] },
  strikes: [{ id: "k1", source_label: "Wortfilter", note: "Beleidigung", created_at: "2026-09-23T20:00:00Z", revoked: false }],
  sanctions: [{ id: "s1", action: "warning", label: "Verwarnung mit Chat-Sperre", status: "active", automatic: true, reason: "2. Treffer", created_at: "2026-09-24T01:00:00Z" }],
  active: { id: "s1", action: "warning", label: "Verwarnung mit Chat-Sperre", chat_blocked_until: "2026-09-25T01:00:00Z", appeal: { status: "open", message: "War ein Missverständnis.", created_at: "2026-09-24T02:00:00Z" } },
  reports: [],
};
const LEVELS = { levels: [{ strikes: 1, action: "notice", chat_hours: 0 }, { strikes: 2, action: "warning", chat_hours: 24 }, { strikes: 3, action: "suspension", chat_hours: 0 }], strike_ttl_months: 12 };

const REPORT = { id: "r1", category: "harassment", status: "open", details: "Beleidigt mich im Chat.", target_user_id: "u-rohe-kennung",
  target_user: { id: "u-rohe-kennung", name: "Paula", display_name: "Paula", username: "paula", deleted: false }, reporter_id: "u-otto",
  reporter: { id: "u-otto", name: "Otto", username: "otto", deleted: false }, message_id: null, message_excerpt: "Du Noob!", message_deleted: false,
  place: { kind: "team", label: "Team-Chat", name: "Lions Rocket" }, target_protected: false, created_at: "2026-09-23T10:00:00Z" };
const CONTEXT = {
  report_id: "r1", place: REPORT.place,
  lines: [
    { author: "Gelöschtes Konto", author_deleted: true, is_target: false, text: null, deleted: true, created_at: "2026-09-23T09:56:00Z", reported: false },
    { author: "Paula", author_deleted: false, is_target: true, text: "Wer spielt mit?", deleted: false, created_at: "2026-09-23T09:57:00Z", reported: false },
    { author: "Paula", author_deleted: false, is_target: true, text: "Du Noob!", deleted: false, created_at: "2026-09-23T09:58:00Z", reported: true },
    { author: "Otto", author_deleted: false, is_target: false, text: "Lass das.", deleted: false, created_at: "2026-09-23T09:59:00Z", reported: false },
    { author: "Paula", author_deleted: false, is_target: true, text: "Selber.", deleted: false, created_at: "2026-09-23T10:00:00Z", reported: false },
  ],
  history: { active_strike_count: 1, strike_ttl_months: 12, active: null, sanction_count: 1, report_count: 1,
    sanctions: [{ id: "s9", label: "Hinweis", status: "expired", automatic: true, reason: "1. Treffer", created_at: "2026-08-01T10:00:00Z" }],
    reports: [{ id: "r0", category: "spam", status: "justified", created_at: "2026-07-31T10:00:00Z" }] },
};

function mockApi({ filter = FILTER_OFF, items = ITEMS, people = PEOPLE, detail = DETAIL, reports = [], context = CONTEXT } = {}) {
  apiMock.get.mockImplementation(async (url) => {
    if (url.startsWith("/moderation/word-filter")) return { data: filter };
    if (url.startsWith("/moderation/items")) return { data: items };
    if (url.endsWith("/context")) return { data: context };
    if (url.startsWith("/moderation/reports")) return { data: reports };
    if (url === "/moderation/people") return { data: people };
    if (url.startsWith("/moderation/people/")) return { data: detail };
    if (url === "/moderation/levels") return { data: LEVELS };
    return { data: [] };
  });
}

beforeEach(() => {
  apiMock.get.mockClear(); apiMock.post.mockReset(); apiMock.patch.mockReset(); apiMock.put.mockReset();
  toastMock.success.mockReset();
  authState.isSuperAdmin = false;
});

test("Wortfilter: einschalten und einen Eintrag anlegen", async () => {
  mockApi();
  apiMock.put.mockResolvedValue({ data: { ...FILTER_OFF, enabled: true } });
  apiMock.post.mockResolvedValue({ data: FILTER_ON });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(screen.getByTestId("moderation-tab-filter"));
  const toggle = await screen.findByTestId("word-filter-enabled");
  expect(toggle).not.toBeChecked();
  fireEvent.click(toggle);
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/moderation/word-filter", { enabled: true }));
  await waitFor(() => expect(screen.getByTestId("word-filter-enabled")).toBeChecked());

  fireEvent.change(screen.getByTestId("word-filter-term"), { target: { value: "Scheiße" } });
  fireEvent.change(screen.getByTestId("word-filter-note"), { target: { value: "grob" } });
  fireEvent.submit(screen.getByTestId("word-filter-form"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/moderation/word-filter/entries", { term: "Scheiße", action: "hold", note: "grob" }));
  expect(await screen.findByTestId("word-filter-entry-e1")).toHaveTextContent("Scheiße");
  expect(screen.getByTestId("word-filter-entry-action-e1")).toHaveValue("hold");
});

test("Funde: zurückgehaltene Nachricht freigeben, markierten Fund als gesehen abhaken", async () => {
  mockApi({ filter: FILTER_ON });
  apiMock.patch.mockResolvedValue({ data: { ok: true } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(screen.getByTestId("moderation-tab-items"));
  const pending = await screen.findByTestId("moderation-item-i1");
  expect(pending).toHaveTextContent("Direktnachricht · wartet · zurückgehalten");
  expect(pending).toHaveTextContent("Treffer: Scheiße");
  fireEvent.click(screen.getByTestId("item-release-i1"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/moderation/items/i1", { decision: "release", note: null }));
  expect(toastMock.success).toHaveBeenCalledWith("Nachricht freigegeben.");

  expect(screen.queryByTestId("item-release-i2")).toBeNull();
  fireEvent.click(screen.getByTestId("item-noted-i2"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenLastCalledWith("/moderation/items/i2", { decision: "noted", note: null }));
});

test("Meldungen bleiben der erste Reiter", async () => {
  mockApi();
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  expect(await screen.findByText("Keine Meldungen in diesem Stand.")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/moderation/reports?status=open");
});

// Meldungen mit Zusammenhang (#1403, vorher #2122): Namen und Ort statt Kennungen, die gemeldete Nachricht mit zwei Zeilen
// davor und danach, die Geschichte der Person - und drei Knöpfe mit Rückfrage statt einer Auswahl, die sofort speichert.
const openReport = async (id = "r1") => {
  fireEvent.click(await screen.findByTestId(`report-${id}`));
  return screen.findByTestId(`report-detail-${id}`);
};

test("Meldung in der Liste: Namen, Ort, Grund und Stand als Wort - kein Rohwert, kein Zusammenhang ungefragt", async () => {
  mockApi({ reports: [REPORT] });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  const row = await screen.findByTestId("report-r1");
  expect(row).toHaveTextContent("Belästigung");
  expect(screen.getByTestId("report-status-r1")).toHaveTextContent("Offen");
  expect(row).toHaveTextContent("Gegen Paula");
  expect(row).toHaveTextContent("Team-Chat · Lions Rocket");
  expect(screen.getByTestId("report-message-r1")).toHaveTextContent("Du Noob!");
  for (const raw of ["harassment", "rohe-kennung", "open", "team"]) expect(row.textContent).not.toContain(raw);
  expect(screen.queryByRole("combobox")).toBeNull();
  expect(screen.queryByText("Community Safety")).toBeNull();
  // Die Nachrichten rundherum holt erst das Öffnen - der Server schreibt jeden Abruf ins Protokoll.
  expect(apiMock.get).not.toHaveBeenCalledWith("/moderation/reports/r1/context");
});

test("Geöffnet: wer, wo, die Nachricht mit zwei Zeilen davor und danach und die Geschichte der Person", async () => {
  mockApi({ reports: [REPORT] });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  const detail = await openReport();
  expect(apiMock.get).toHaveBeenCalledWith("/moderation/reports/r1/context");
  expect(screen.getByTestId("report-target-r1")).toHaveTextContent("Paula");
  expect(screen.getByTestId("report-reporter-r1")).toHaveTextContent("Otto");
  expect(screen.getByTestId("report-place-r1")).toHaveTextContent("Team-Chat · Lions Rocket");
  expect(screen.getByTestId("report-details-r1")).toHaveTextContent("Beleidigt mich im Chat.");
  await screen.findByTestId("report-line-r1-4");
  const lines = [0, 1, 2, 3, 4].map((index) => screen.getByTestId(`report-line-r1-${index}`));
  expect(lines.map((line) => line.dataset.reported === "true")).toEqual([false, false, true, false, false]);
  expect(lines[2]).toHaveTextContent("Gemeldet");
  expect(lines[2]).toHaveTextContent("Du Noob!");
  expect(lines[0]).toHaveTextContent("Gelöschtes Konto");
  expect(lines[0]).toHaveTextContent("Nachricht gelöscht");
  expect(screen.getByTestId("report-history-r1")).toHaveTextContent("1 Treffer in den letzten 12 Monaten · 1 Maßnahme · 1 frühere Meldung");
  expect(screen.getByTestId("report-history-r1")).toHaveTextContent("Meldung: Spam · Berechtigt");
  for (const raw of ["harassment", "rohe-kennung", "justified", "notice", "u-otto"]) expect(detail.textContent).not.toContain(raw);
});

test("Drei Knöpfe: Verwarnen speichert nichts ohne Grund und nennt vorher die Folgen", async () => {
  mockApi({ reports: [REPORT] });
  apiMock.patch.mockResolvedValue({ data: { ok: true, strike: "k1", sanction: { label: "Hinweis" } } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  for (const key of ["dismiss", "warn", "chat", "review"]) expect(screen.getByTestId(`report-step-${key}-r1`)).toBeInTheDocument();
  expect(screen.getByTestId("report-step-warn-r1")).toHaveTextContent("Verwarnen");
  fireEvent.click(screen.getByTestId("report-step-warn-r1"));
  expect(apiMock.patch).not.toHaveBeenCalled();
  expect(screen.getByTestId("report-decision-r1")).toHaveTextContent("Zählt als Treffer gegen Paula");
  expect(screen.getByTestId("report-save-r1")).toBeDisabled();

  fireEvent.change(screen.getByTestId("report-reason-r1"), { target: { value: " Beleidigung bestätigt " } });
  fireEvent.click(screen.getByTestId("report-save-r1"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/moderation/reports/r1", { status: "justified", resolution_note: "Beleidigung bestätigt" }));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Als Treffer gezählt: Hinweis."));
});

test("Chat-Sperre: Dauer wählen, die Rückfrage nennt sie, gespeichert wird berechtigt mit Stunden", async () => {
  mockApi({ reports: [REPORT] });
  apiMock.patch.mockResolvedValue({ data: { ok: true, strike: "k1", sanction: { action: "warning" }, chat_hours: 72 } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  fireEvent.click(screen.getByTestId("report-step-chat-r1"));
  fireEvent.click(screen.getByTestId("report-hours-72-r1"));
  expect(screen.getByTestId("report-hint-r1")).toHaveTextContent("Paula kann 3 Tage lang in keinem Chat schreiben");
  expect(screen.getByTestId("report-save-r1")).toHaveTextContent("Chat sperren");
  fireEvent.change(screen.getByTestId("report-reason-r1"), { target: { value: "Beleidigung im Team-Chat" } });
  fireEvent.click(screen.getByTestId("report-save-r1"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/moderation/reports/r1", { status: "justified", resolution_note: "Beleidigung im Team-Chat", chat_hours: 72 }));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Chat gesperrt für 3 Tage."));
});

test("Zurückstellen braucht einen Grund, sagt was mit dem Treffer passiert und erinnert an die laufende Maßnahme", async () => {
  mockApi({ reports: [{ ...REPORT, status: "justified", resolution_note: "Damals bestätigt" }] });
  apiMock.patch.mockResolvedValue({ data: { ok: true, strikes_revoked: 1, sanction_active: true } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  expect(screen.getByTestId("report-note-r1")).toHaveTextContent("Damals bestätigt");
  expect(screen.queryByTestId("report-step-warn-r1")).toBeNull();
  fireEvent.click(screen.getByTestId("report-step-reopen-r1"));
  expect(screen.getByTestId("report-step-reopen-r1")).toHaveTextContent("Zurückstellen");
  expect(screen.getByTestId("report-decision-r1")).toHaveTextContent("Treffer aus dieser Meldung wird zurückgenommen");
  expect(screen.getByTestId("report-save-r1")).toBeDisabled();
  fireEvent.change(screen.getByTestId("report-reason-r1"), { target: { value: "War ein Missverständnis" } });
  fireEvent.click(screen.getByTestId("report-save-r1"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/moderation/reports/r1", { status: "reviewing", resolution_note: "War ein Missverständnis" }));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith(expect.stringContaining("Es läuft noch eine Maßnahme")));
});

test("ein Stand, den es nicht mehr gibt, gilt als offen - die Knöpfe sind da", async () => {
  mockApi({ reports: [{ ...REPORT, status: "new" }] });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  expect(await screen.findByTestId("report-status-r1")).toHaveTextContent("Offen");
  await openReport();
  expect(screen.getByTestId("report-step-warn-r1")).toBeInTheDocument();
  expect(screen.getByTestId("report-step-review-r1")).toHaveTextContent("In Prüfung nehmen");
});

test("Abbrechen schließt die Rückfrage, ohne etwas zu speichern", async () => {
  mockApi({ reports: [REPORT] });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  fireEvent.click(screen.getByTestId("report-step-dismiss-r1"));
  fireEvent.click(screen.getByTestId("report-cancel-r1"));
  expect(screen.queryByTestId("report-decision-r1")).toBeNull();
  expect(apiMock.patch).not.toHaveBeenCalled();
});

test("Konto mit Adminbereich: die Moderation kann nur verwerfen, der Superadmin alles", async () => {
  mockApi({ reports: [{ ...REPORT, target_protected: true }] });
  const { unmount } = render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  expect(screen.getByTestId("report-locked-r1")).toHaveTextContent("nur der Superadmin");
  expect(screen.queryByTestId("report-step-warn-r1")).toBeNull();
  expect(screen.queryByTestId("report-step-chat-r1")).toBeNull();
  expect(screen.getByTestId("report-step-dismiss-r1")).toBeInTheDocument();
  unmount();

  authState.isSuperAdmin = true;
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  expect(screen.getByTestId("report-step-chat-r1")).toBeInTheDocument();
});

test("Gelöschtes Konto: kein Name, kein Weg zur Akte, nur Verwerfen", async () => {
  mockApi({ reports: [{ ...REPORT, target_user: { id: null, name: "Gelöschtes Konto", deleted: true } }], context: { ...CONTEXT, history: null } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  expect(await screen.findByTestId("report-r1")).toHaveTextContent("Gegen Gelöschtes Konto");
  await openReport();
  expect(screen.getByTestId("report-target-r1").tagName).toBe("SPAN");
  expect(screen.queryByTestId("report-open-person-r1")).toBeNull();
  expect(screen.queryByTestId("report-step-warn-r1")).toBeNull();
  expect(screen.getByTestId("report-step-dismiss-r1")).toBeInTheDocument();
});

// Review #1403: ein nicht bestätigter Wortlaut aus der Meldung ist ein Zitat der meldenden Person - nie eine Zeile der
// gemeldeten; eine längere Chat-Sperre bleibt und die Meldung sagt das.
test("Zitat ohne bestätigte Nachricht: als „laut Meldung, nicht mehr im Chat“, nie als Zeile der gemeldeten Person", async () => {
  const quoted = { ...REPORT, message_excerpt: null, quoted_text: "Ich hasse alle X", place: { kind: "chat", label: "Chat", name: null } };
  mockApi({ reports: [quoted], context: { report_id: "r1", place: quoted.place, lines: [], quoted_text: "Ich hasse alle X", message_missing: false, history: CONTEXT.history } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  expect(await screen.findByTestId("report-quote-row-r1")).toHaveTextContent("„Ich hasse alle X“ · laut Meldung, nicht mehr im Chat");
  expect(screen.queryByTestId("report-message-r1")).toBeNull();
  await openReport();
  const quote = await screen.findByTestId("report-quote-r1");
  expect(quote).toHaveTextContent("Ich hasse alle X");
  expect(quote).toHaveTextContent("Laut Meldung, nicht mehr im Chat – nicht als Nachricht von Paula bestätigt.");
  expect(screen.queryByTestId("report-line-r1-0")).toBeNull();
});

test("Chat-Sperre neben einer längeren: die längere bleibt, und die Meldung sagt es", async () => {
  mockApi({ reports: [REPORT] });
  apiMock.patch.mockResolvedValue({ data: { ok: true, strike: "k1", sanction: null, chat_hours: null, kept: { action: "warning", label: "Verwarnung mit Chat-Sperre", chat_blocked_until: "2026-10-20T10:00:00Z" } } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  fireEvent.click(screen.getByTestId("report-step-chat-r1"));
  expect(screen.getByTestId("report-hint-r1")).toHaveTextContent("Läuft schon eine längere Chat-Sperre oder eine Sperre bis zur Entscheidung, bleibt sie.");
  fireEvent.change(screen.getByTestId("report-reason-r1"), { target: { value: "Spam" } });
  fireEvent.click(screen.getByTestId("report-save-r1"));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith(expect.stringMatching(/^Als Treffer gezählt\. Die längere Chat-Sperre bis .+ bleibt\.$/)));
});

test("Der Name führt zur Akte unter „Personen“", async () => {
  mockApi({ reports: [REPORT] });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  await openReport();
  expect(screen.getByTestId("report-target-r1")).toHaveAttribute("href", "/admin/moderation?tab=people&person=u-rohe-kennung");
  fireEvent.click(screen.getByTestId("report-target-r1"));
  expect(await screen.findByTestId("people-detail")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/moderation/people/u-rohe-kennung");
  expect(screen.getByTestId("moderation-tab-people")).toHaveAttribute("aria-selected", "true");
});

// Verwarnungen mit Stufen (#416): Personen mit Historie, Stufe von Hand, Einspruch entscheiden; Stufen einstellbar.
test("Personen: Historie öffnen, Einspruch annehmen, Stufe von Hand setzen", async () => {
  mockApi();
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  render(<MemoryRouter initialEntries={["/admin/moderation?tab=people"]}><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(await screen.findByTestId("people-row-paula"));
  const detail = await screen.findByTestId("people-detail");
  expect(detail).toHaveTextContent("2 Treffer in den letzten 12 Monaten");
  expect(screen.getByTestId("people-active")).toHaveTextContent("Verwarnung mit Chat-Sperre");
  expect(screen.getByTestId("people-appeal")).toHaveTextContent("War ein Missverständnis.");
  fireEvent.click(screen.getByTestId("appeal-lift-s1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/moderation/sanctions/s1/appeal-decision", { decision: "lift", note: null }));

  fireEvent.change(screen.getByTestId("people-sanction-action"), { target: { value: "suspension" } });
  fireEvent.change(screen.getByTestId("people-sanction-reason"), { target: { value: "Wiederholte Beleidigungen trotz Verwarnung" } });
  fireEvent.click(screen.getByTestId("people-sanction-set"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/moderation/people/u1/sanctions", { action: "suspension", reason: "Wiederholte Beleidigungen trotz Verwarnung" }));
  fireEvent.click(screen.getByTestId("strike-revoke-k1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/moderation/strikes/k1/revoke", { note: null }));
  expect(screen.getByTestId("people-export")).toHaveAttribute("href", "/api/moderation/people/export.csv");
});

test("Stufen: laden, Verfall ändern, speichern", async () => {
  mockApi();
  apiMock.put.mockResolvedValue({ data: { ...LEVELS, strike_ttl_months: 6 } });
  render(<MemoryRouter><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(screen.getByTestId("moderation-tab-levels"));
  expect(await screen.findByTestId("levels-row-2")).toBeInTheDocument();
  expect(screen.getByTestId("levels-hours-1")).toHaveValue(24);
  fireEvent.change(screen.getByTestId("levels-ttl"), { target: { value: "6" } });
  fireEvent.click(screen.getByTestId("levels-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/moderation/levels", { levels: LEVELS.levels, strike_ttl_months: 6 }));
  expect(toastMock.success).toHaveBeenCalledWith("Stufen gespeichert.");
});

// Rollen II (#1350): Konten mit Adminbereich verwarnt und sperrt im Chat nur der Superadmin - die Seite zeigt statt der
// Knöpfe einen Satz, wie bei „Alle Benutzer“.
const PROTECTED_PEOPLE = [{ ...PEOPLE[0], protected: true }];
const PROTECTED_DETAIL = { ...DETAIL, protected: true };

test("Personen: geschütztes Konto zeigt der Moderation den Satz statt der Knöpfe", async () => {
  mockApi({ people: PROTECTED_PEOPLE, detail: PROTECTED_DETAIL });
  render(<MemoryRouter initialEntries={["/admin/moderation?tab=people"]}><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(await screen.findByTestId("people-row-paula"));
  await screen.findByTestId("people-detail");
  expect(screen.getByTestId("people-locked")).toHaveTextContent(PROTECTED_PERSON_TEXT);
  for (const testId of ["people-strike-add", "people-sanction-set", "strike-revoke-k1", "sanction-lift-s1", "appeal-lift-s1", "appeal-keep-s1"]) {
    expect(screen.queryByTestId(testId)).toBeNull();
  }
  // Lesen bleibt: Historie, Einspruch und Stand stehen da.
  expect(screen.getByTestId("people-appeal")).toHaveTextContent("War ein Missverständnis.");
  expect(screen.getByTestId("people-active")).toHaveTextContent("Verwarnung mit Chat-Sperre");
});

test("Personen: der Superadmin sieht beim geschützten Konto alle Knöpfe", async () => {
  authState.isSuperAdmin = true;
  mockApi({ people: PROTECTED_PEOPLE, detail: PROTECTED_DETAIL });
  render(<MemoryRouter initialEntries={["/admin/moderation?tab=people"]}><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(await screen.findByTestId("people-row-paula"));
  await screen.findByTestId("people-detail");
  expect(screen.queryByTestId("people-locked")).toBeNull();
  expect(screen.getByTestId("people-strike-add")).toBeInTheDocument();
  expect(screen.getByTestId("people-sanction-set")).toBeInTheDocument();
  expect(screen.getByTestId("sanction-lift-s1")).toBeInTheDocument();
});

// Moderations-Protokoll (#2254): Bann, Kick, Timeout auf einem Discord-Server stehen in der Akte unter „Personen“.
test("Personen: Discord-Maßnahmen mit Server, Ende des Timeouts, wer und Grund", async () => {
  const discord = [{ id: "d1", kind: "timeout", label: "Timeout", guild_name: "CoD", until: "2026-12-20T12:00:00Z", actor_name: "Mod", reason: "Ton", created_at: "2026-12-17T10:00:00Z" }];
  mockApi({ people: PEOPLE.map((row) => ({ ...row, discord: 1 })), detail: { ...DETAIL, discord } });
  render(<MemoryRouter initialEntries={["/admin/moderation?tab=people"]}><AdminModerationPage /></MemoryRouter>);
  const row = await screen.findByTestId("people-row-paula");
  expect(row).toHaveTextContent("1 Discord");
  fireEvent.click(row);
  const entry = await screen.findByTestId("people-discord-d1");
  expect(entry).toHaveTextContent("Timeout · CoD · bis");
  expect(entry).toHaveTextContent("durch Mod · Ton");
});

test("Personen: ohne Discord-Maßnahmen kein Discord-Kasten", async () => {
  mockApi();
  render(<MemoryRouter initialEntries={["/admin/moderation?tab=people"]}><AdminModerationPage /></MemoryRouter>);
  fireEvent.click(await screen.findByTestId("people-row-paula"));
  await screen.findByTestId("people-detail");
  expect(screen.queryByTestId("people-discord")).toBeNull();
});
