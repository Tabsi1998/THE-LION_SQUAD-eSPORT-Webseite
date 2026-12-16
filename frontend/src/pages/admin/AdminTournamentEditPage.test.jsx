import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { ConfirmDialogProvider } from "@/components/tls/ConfirmDialog";

// Diese Seite ist mit ueber 2000 Zeilen die groesste im Frontend und schreibt
// Turnierdaten. Der Test haelt fest, dass sie mit realistischen API-Antworten
// laedt, ihre Reiter bedienbar bleiben und dass eine Statusaenderung genau
// einen PATCH mit dem gewaehlten Status ausloest. Damit hat die geplante
// Zerlegung in Unterkomponenten ein Sicherheitsnetz.

const apiMock = {
  get: vi.fn(),
  post: vi.fn(),
  patch: vi.fn(),
  delete: vi.fn(),
};

vi.mock("@/lib/api", () => ({
  API: "http://test.local/api",
  api: apiMock,
  formatApiError: (error, fallback) => fallback || String(error),
  formatRequestError: (error, fallback) => fallback || String(error),
  resolveMediaUrl: (value) => value || "",
}));

// Der Bereich Finanzen (#322) entscheidet, ob das Startgeld (#319) im Formular steht.
const authState = { areas: [], lead: true };
vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ isTournamentLead: authState.lead, user: { id: "admin-1", display_name: "Admin" }, can: (area) => authState.areas.includes(area) }),
}));

vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));

vi.mock("@/components/tls/AdminLayout", () => ({
  AdminLayout: ({ children }) => <div data-testid="admin-layout">{children}</div>,
}));
vi.mock("@/components/tls/BracketTree", () => ({ BracketTree: () => <div data-testid="bracket-tree" /> }));
vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => <div data-testid="image-upload" /> }));
vi.mock("@/components/tls/MarkdownEditor", () => ({ MarkdownEditor: () => <div data-testid="markdown-editor" /> }));
vi.mock("@/components/tls/AccessLinksPanel", () => ({ AccessLinksPanel: () => <div data-testid="access-links" /> }));
vi.mock("@/components/tls/TournamentFlowStepper", () => ({ TournamentFlowStepper: () => <div data-testid="flow-stepper" /> }));

vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), message: vi.fn(), info: vi.fn(), warning: vi.fn() } }));

const { AdminTournamentEditPage } = await import("./AdminTournamentEditPage").then((module) => ({
  AdminTournamentEditPage: module.default || module.AdminTournamentEditPage,
}));

const TOURNAMENT = {
  id: "t-1",
  slug: "winter-cup",
  title: "Winter Cup 2026",
  status: "registration_open",
  game: "rocket_league",
  format: "single_elim",
  team_size: 3,
  max_teams: 16,
  registration_enabled: true,
  // Rechte je Turnier (#1353), wie sie der Server der Turnierleitung schickt.
  can_manage_structure: true,
  can_manage_results: true,
  can_manage_all_results: true,
  can_plan_matches: true,
  staff_scopes: [],
  can_check_in: true,
  can_manage_participants: true,
  can_assign_stations: true,
  can_use_staff_tools: true,
};

function routeFor(url) {
  if (url.includes("/registrations")) return { data: [] };
  if (url.includes("/bracket")) return { data: { rounds: [] } };
  if (url.includes("/stages")) return { data: [] };
  if (url.includes("/matches-v2")) return { data: [] };
  if (url.includes("/groups")) return { data: [] };
  if (url.includes("/staff")) return { data: [] };
  if (url.includes("/assignable-users")) return { data: [] };
  if (url.includes("/stations")) return { data: [] };
  if (url.startsWith("/users")) return { data: [] };
  if (url.startsWith("/teams")) return { data: [] };
  if (url.includes("/tournaments/t-1")) return { data: TOURNAMENT };
  return { data: [] };
}

function renderPage() {
  return render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/tournaments/t-1"]}>
        <Routes>
          <Route path="/admin/tournaments/:id" element={<AdminTournamentEditPage />} />
        </Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
}

beforeEach(() => {
  authState.areas = [];
  authState.lead = true;
  apiMock.get.mockImplementation((url) => Promise.resolve(routeFor(String(url))));
  apiMock.post.mockResolvedValue({ data: {} });
  apiMock.patch.mockImplementation((_url, body) => Promise.resolve({ data: { ...TOURNAMENT, ...body } }));
  apiMock.delete.mockResolvedValue({ data: {} });
});

// Startgeld (#319): nur der Bereich Finanzen sieht den Abschnitt, und nur dann geht `billing`
// beim Speichern mit - der Server lehnt es sonst mit 403 ab.
test("ohne Bereich Finanzen gibt es im Formular kein Startgeld", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  expect(await screen.findByTestId("tr-edit-save")).toBeInTheDocument();
  expect(screen.queryByTestId("event-billing")).not.toBeInTheDocument();
});

test("Finanzen schaltet das Startgeld ein und Speichern schickt es mit den Turnier-Schaltern", async () => {
  authState.areas = ["finance"];
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  const section = await screen.findByTestId("event-billing");
  expect(section).toHaveTextContent("Startgeld");
  await user.click(screen.getByTestId("event-billing-enabled"));
  await user.type(screen.getByTestId("event-billing-amount-0"), "10");
  await user.click(screen.getByTestId("tournament-billing-substitutes"));
  expect(screen.getByTestId("tr-edit-unsaved")).toBeInTheDocument();
  await user.click(screen.getByTestId("tr-edit-save"));

  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({
    billing: expect.objectContaining({
      enabled: true, count_substitutes: true, included_in_event: false,
      positions: [expect.objectContaining({ label: "Startgeld", amount_cents: 1000, basis: "per_person" })],
    }),
  })));
});

// „Ohne Discord“ (#572): keine Meldung, kein Thread, kein Bracket - der Haken geht beim Speichern mit.
test("„Ohne Discord“ geht beim Speichern mit", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  const skip = await screen.findByTestId("tr-edit-discord-skip");
  expect(skip).not.toBeChecked();
  expect(skip.closest("label")).toHaveTextContent("kein Thread, kein Bracket");
  await user.click(skip);
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ discord_skip: true })));
});

test("laedt das Turnier und zeigt Titel und Status", async () => {
  renderPage();

  expect(await screen.findByRole("heading", { name: "Winter Cup 2026" })).toBeInTheDocument();
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith(expect.stringContaining("/tournaments/t-1")));
  expect(screen.getByTestId("admin-tr-status-select")).toHaveValue("registration_open");
});

test("die Arbeitsreiter sind vorhanden und lassen sich wechseln", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  for (const key of ["participants", "bracket", "stages", "staff", "edit"]) {
    expect(screen.getByTestId(`admin-tr-tab-${key}`)).toBeInTheDocument();
  }

  const editTab = screen.getByTestId("admin-tr-tab-edit");
  await user.click(editTab);

  expect(editTab.className).toContain("border-b-2");
});

// Map-Pool (#1616): ein Reiter „Maps“ nur, wenn das Turnier ein Spiel hat - ein maploser Cup bleibt wie er ist.
test("der Reiter Maps erscheint nur mit Spiel und zeigt den Pool-Editor", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.queryByTestId("admin-tr-tab-maps")).not.toBeInTheDocument();
  cleanup();

  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.startsWith("/map-pools/")) return Promise.resolve({ data: { game: null, library: [], tournament: null, stages: [] } });
    const routed = routeFor(path);
    return Promise.resolve(routed.data === TOURNAMENT ? { data: { ...TOURNAMENT, game_id: "g-1" } } : routed);
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-maps"));
  expect(await screen.findByTestId("map-pool-panel")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/map-pools/tournaments/t-1/admin");
});

test("der Gruppenreiter erscheint nur bei Gruppenformat", async () => {
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  expect(screen.queryByTestId("admin-tr-tab-groups")).not.toBeInTheDocument();
});

test("eine Statusaenderung schickt genau einen Aufruf mit dem neuen Status", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();

  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "registration_closed");

  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith(
    expect.stringContaining("/tournaments/t-1/status"),
    expect.objectContaining({ status: "registration_closed" })
  ));
  const statusCalls = apiMock.post.mock.calls.filter(([url]) => String(url).includes("/status"));
  expect(statusCalls).toHaveLength(1);
});

test("ein Ladefehler wird angezeigt statt endlos zu laden", async () => {
  apiMock.get.mockRejectedValue(new Error("Backend nicht erreichbar"));

  renderPage();

  expect(await screen.findByTestId("admin-tr-load-error")).toBeInTheDocument();
  expect(screen.queryByRole("heading", { name: "Winter Cup 2026" })).not.toBeInTheDocument();
});

// Der Kopf trug dreizehn Bedienelemente in einer Reihe: nächster Schritt,
// Status, Sperren, Stationen, Planung, Zurücksetzen, Format-Aktion und fünf
// Downloads. Die Tests halten fest, dass oben nur noch steht, was das Turnier
// weiterschiebt, und der Rest hinter benannten Gruppen liegt.

test("der Kopf zeigt nur die Ablaufaktionen, Werkzeuge liegen in einer Gruppe", async () => {
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  expect(screen.getByTestId("admin-tr-primary-action")).toBeInTheDocument();
  expect(screen.getByTestId("admin-tr-status-select")).toBeInTheDocument();

  const tools = screen.getByTestId("admin-tr-tools");
  expect(tools).not.toHaveAttribute("open");
  expect(tools).toContainElement(screen.getByTestId("admin-tr-planning-check"));
  expect(tools).toContainElement(screen.getByTestId("admin-tr-reset"));
});

test("die Werkzeuggruppe lässt sich öffnen und nennt ihre Anzahl", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  const tools = screen.getByTestId("admin-tr-tools");
  // Ohne Stationen bleiben Planung prüfen und Zurücksetzen.
  expect(tools.querySelector("summary")).toHaveTextContent(/Werkzeuge\s*2/);

  await user.click(tools.querySelector("summary"));

  expect(tools).toHaveAttribute("open");
});

test("die Downloads liegen vollständig in ihrer eigenen Gruppe", async () => {
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  const downloads = screen.getByTestId("admin-tr-downloads");
  expect(downloads).not.toHaveAttribute("open");
  // Druck-PDFs (#2781) gehören dazu - ein eigener Block im Kopf schob die Reiter am Telefon nach unten.
  for (const key of ["participants", "checkin", "registration-qr", "matches", "match-plan", "print-poster-a3", "print-poster-a2", "print-stations"]) {
    expect(downloads).toContainElement(screen.getByTestId(`admin-tr-download-${key}`));
  }
});

test("die Format-Aktion steht oben und nicht in den Werkzeugen", async () => {
  renderPageWithFormat("swiss");
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  const swiss = screen.getByTestId("admin-tr-swiss-next");
  expect(swiss).toBeInTheDocument();
  expect(screen.getByTestId("admin-tr-tools")).not.toContainElement(swiss);
  expect(screen.getByTestId("admin-tr-downloads")).not.toContainElement(swiss);
});

// Die Turnierstruktur ist das einzige Strukturfeld, das im Bearbeiten-Formular
// sichtbar ist. Welcher Strukturtyp daraus folgt, entscheidet das Backend
// (services/competition_formats.py). Schickt das Formular dabei einen eigenen
// Strukturtyp mit, gewinnt dieser - deshalb darf es nur mitschicken, was
// wirklich gewählt wurde.
function renderPageWithFormat(format) {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/tournaments/t-1") && !path.includes("/registrations") && !path.includes("/bracket")
      && !path.includes("/stages") && !path.includes("/matches-v2") && !path.includes("/groups")
      && !path.includes("/staff") && !path.includes("/stations")) {
      return Promise.resolve({ data: { ...TOURNAMENT, format } });
    }
    return Promise.resolve(routeFor(path));
  });  return renderPage();
}

async function applyStructure(user) {
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  apiMock.post.mockClear();
  await user.click(await screen.findByTestId("tr-edit-save-rebuild"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith(
    expect.stringContaining("/bracket/from-format"),
    expect.anything()
  ));
  const [, body] = apiMock.post.mock.calls.find(([url]) => String(url).includes("/bracket/from-format"));
  return body;
}

test.each([
  ["league", "single_elimination"],
  ["round_robin", "single_elimination"],
  ["groups", "single_elimination"],
  ["ffa", "single_elimination"],
])("Struktur anwenden macht aus %s keine Einzelausscheidung", async (format) => {
  const user = userEvent.setup();
  renderPageWithFormat(format);
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  const body = await applyStructure(user);

  expect(body.stage_type).not.toBe("single_elimination");
});

test("ein Formatwechsel im Formular überschreibt den Strukturtyp nicht mehr selbst", async () => {
  const user = userEvent.setup();
  renderPageWithFormat("single_elim");
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  const formatSelect = await screen.findByLabelText("Turnierstruktur");
  await user.selectOptions(formatSelect, "league");

  apiMock.post.mockClear();
  await user.click(screen.getByTestId("tr-edit-save-rebuild"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith(
    expect.stringContaining("/bracket/from-format"),
    expect.anything()
  ));
  const [, body] = apiMock.post.mock.calls.find(([url]) => String(url).includes("/bracket/from-format"));

  expect(body.stage_type).not.toBe("single_elimination");
});

test("eine vorhandene Phase behält ihren Strukturtyp", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/stages")) {
      return Promise.resolve({ data: [{ id: "s-1", stage_type: "round_robin_groups", match_type: "duel", settings: {} }] });
    }
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });

  const body = await applyStructure(user);

  expect(body.stage_type).toBe("round_robin_groups");
});

test("ein Ausfall der Nebendaten blockiert das Turnier nicht", async () => {
  // Nur Personal-, Nutzer- und Teamlisten fallen aus: die Seite muss trotzdem stehen.
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/staff") || path.startsWith("/users") || path.startsWith("/teams")) {
      return Promise.reject(new Error("Teil-API nicht erreichbar"));
    }
    return Promise.resolve(routeFor(path));
  });

  renderPage();

  expect(await screen.findByRole("heading", { name: "Winter Cup 2026" })).toBeInTheDocument();
  expect(screen.queryByTestId("admin-tr-load-error")).not.toBeInTheDocument();
});

// Spielwochen gibt es nur bei Formaten, die in Wochen spielen. Ein
// K.-o.-Turnier hat Runden - dort waeren die Felder nur Ballast.

test("die Spielwochen-Einstellungen erscheinen nur bei Wochenformaten", async () => {
  const user = userEvent.setup();
  renderPageWithFormat("league");
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  expect(await screen.findByTestId("tr-edit-matchdays")).toBeInTheDocument();
  expect(screen.getByTestId("tr-edit-matchday-days")).toHaveValue(7);
  expect(screen.getByTestId("tr-edit-matchday-time")).toHaveValue("20:00");
  expect(screen.getByLabelText("Standardtag")).toHaveValue("6");
});

// Spielwochen nur online und hybrid (#2111, T1): vor Ort plant der Stationsplaner Runden an einem Tag.
test("vor Ort gibt es auch im Wochenformat keine Spielwochen", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, format: "league", event_mode: "local" } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  await screen.findByTestId("tr-edit-format");
  expect(screen.queryByTestId("tr-edit-matchdays")).not.toBeInTheDocument();
  await user.selectOptions(screen.getByLabelText("Austragung"), "hybrid");
  expect(screen.getByTestId("tr-edit-matchdays")).toBeInTheDocument();
});

test("ein K.-o.-Turnier zeigt keine Spielwochen-Einstellungen", async () => {
  const user = userEvent.setup();
  renderPageWithFormat("single_elim");
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  await screen.findByLabelText("Turnierstruktur");
  expect(screen.queryByTestId("tr-edit-matchdays")).not.toBeInTheDocument();
});

test("Anmeldung im Discord (#885): Vorgabe an, Abwahl geht beim Speichern mit", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  const box = await screen.findByTestId("tr-edit-discord-registration");
  expect(box).toBeChecked();
  expect(box.closest("label")).toHaveTextContent("Teamleitung");
  await user.click(box);
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ discord_registration: false })));
});

// Personensuche (#1354): Helfer, Teams und Personen laden je für sich. Die ganze Kontoliste (/users) lädt die Seite nie;
// fehlt das Recht für eine Liste, steht dort ein Satz und der Rest geht weiter.
test("Team-Turnier: fehlt das Recht für die Teams, steht ein Satz – Helfer laden trotzdem, /users nie", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path === "/admin/choices/teams") return Promise.reject({ response: { status: 403, data: { detail: "fehlt" } } });
    if (path.includes("/staff")) return Promise.resolve({ data: [{ id: "s-1", role: "referee", scope: "tournament", is_active: true, user: { display_name: "Pia Pokal", username: "pia.pokal" } }] });
    if (path.includes("/tournaments/t-1") && !path.includes("/", 15)) return Promise.resolve({ data: { ...TOURNAMENT, team_mode: "team" } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(await screen.findByTestId("participant-add-teams-error")).toHaveTextContent("Dafür fehlt dir das Recht: Teams dieses Turniers.");
  // Der Reiter heißt „Helfer“ (#1384) - „Team“ sind in diesem Turnier die Teilnehmer.
  expect(screen.getByTestId("admin-tr-tab-staff")).toHaveTextContent("Helfer");
  await user.click(screen.getByTestId("admin-tr-tab-staff"));
  expect(await screen.findByText("Pia Pokal")).toBeInTheDocument();
  expect(screen.getByText("@pia.pokal")).toBeInTheDocument();
  expect(apiMock.get.mock.calls.map(([url]) => String(url))).not.toContain("/users");
});

test("Teilnehmer über die Personensuche: die Anmeldung geht mit der Kennung des Kontos", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path === "/admin/people/search") return Promise.resolve({ data: [{ id: "u-9", name: "Erika Beispiel", context: "Mitglied" }] });
    if (path === "/admin/choices/teams") return Promise.resolve({ data: [] });
    return Promise.resolve(routeFor(path));
  });
  apiMock.post.mockResolvedValue({ data: { id: "r-1" } });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.type(screen.getByTestId("participant-add-user-search"), "eri");
  await user.click(await screen.findByTestId("participant-add-user-option-u-9"));
  expect(screen.getByTestId("participant-add-user-selected")).toHaveTextContent("Erika Beispiel");
  await user.click(screen.getByTestId("participant-add-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/registrations", expect.objectContaining({ user_id: "u-9" })));
});

test("Überbuchen nur nach Rückfrage (#2904): voll → Hinweis, „Trotzdem eintragen“ schickt allow_overbooking", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => Promise.resolve(routeFor(String(url))));
  const full = { response: { status: 409, data: { detail: { code: "tournament_full", taken: 32, limit: 32, message: "Das Turnier ist voll (32 von 32 Plätzen). Trotzdem eintragen - oder auf die Warteliste setzen?" } } } };
  apiMock.post.mockReset();
  apiMock.post.mockRejectedValueOnce(full).mockResolvedValueOnce({ data: { registration: { id: "r-33" } } });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.type(screen.getByTestId("participant-add-display"), "Gast 33");
  await user.click(screen.getByTestId("participant-add-submit"));
  const dialog = await screen.findByTestId("confirm-dialog");
  expect(dialog).toHaveTextContent("32 von 32 Plätzen");
  expect(apiMock.post).toHaveBeenCalledTimes(1);
  expect(apiMock.post.mock.calls[0][1]).not.toHaveProperty("allow_overbooking");
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledTimes(2));
  expect(apiMock.post.mock.calls[1]).toEqual(["/tournaments/t-1/registrations", expect.objectContaining({ display_name: "Gast 33", allow_overbooking: true })]);
});

test("Überbuchen abgebrochen (#2904): kein zweiter Versuch", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => Promise.resolve(routeFor(String(url))));
  apiMock.post.mockReset();
  apiMock.post.mockRejectedValueOnce({ response: { status: 409, data: { detail: { code: "tournament_full", taken: 2, limit: 2, message: "Das Turnier ist voll (2 von 2 Plätzen)." } } } });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.type(screen.getByTestId("participant-add-display"), "Gast 3");
  await user.click(screen.getByTestId("participant-add-submit"));
  await screen.findByTestId("confirm-dialog");
  await user.click(screen.getByTestId("confirm-dialog-cancel"));
  await waitFor(() => expect(screen.queryByTestId("confirm-dialog")).toBeNull());
  expect(apiMock.post).toHaveBeenCalledTimes(1);
});

// Zweiter Weg (#2904, Abnahme): Warteliste → Bestätigt in einem vollen Turnier fragt genauso nach.
function serveWaitlist() {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [{ id: "r-3", status: "waitlist", display_name: "Erika Warte" }] });
    return Promise.resolve(routeFor(path));
  });
  apiMock.patch.mockReset();
  apiMock.patch.mockRejectedValueOnce({ response: { status: 409, data: { detail: { code: "tournament_full", taken: 2, limit: 2, message: "Das Turnier ist voll (2 von 2 Plätzen)." } } } })
    .mockResolvedValueOnce({ data: { id: "r-3", status: "approved" } });
  return renderPage();
}

test("Überbuchen über den Status (#2904): voll → Rückfrage, „Trotzdem eintragen“ schickt allow_overbooking", async () => {
  const user = userEvent.setup();
  serveWaitlist();
  await screen.findAllByText("Erika Warte");
  await user.selectOptions(screen.getByTestId("admin-reg-status-r-3"), "approved");
  expect(await screen.findByTestId("confirm-dialog")).toHaveTextContent("2 von 2 Plätzen");
  expect(apiMock.patch).toHaveBeenCalledTimes(1);
  expect(apiMock.patch.mock.calls[0][1]).toEqual({ status: "approved" });
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledTimes(2));
  expect(apiMock.patch.mock.calls[1]).toEqual(["/tournaments/t-1/registrations/r-3", { status: "approved", allow_overbooking: true }]);
});

test("Überbuchen über den Status abgebrochen (#2904): kein zweiter Versuch", async () => {
  const user = userEvent.setup();
  serveWaitlist();
  await screen.findAllByText("Erika Warte");
  await user.selectOptions(screen.getByTestId("admin-reg-status-r-3"), "approved");
  await screen.findByTestId("confirm-dialog");
  await user.click(screen.getByTestId("confirm-dialog-cancel"));
  await waitFor(() => expect(screen.queryByTestId("confirm-dialog")).toBeNull());
  expect(apiMock.patch).toHaveBeenCalledTimes(1);
});

// Knöpfe nach den Rechten je Turnier (#1353): eine Stream-Betreuung sieht keine Check-in-, Entfernen- oder Aufbau-Knöpfe
// und keinen Reiter „Team“; eine Redaktion (kein Recht in diesem Turnier) gar keine Werkzeuge.
const NO_RIGHTS = {
  can_manage_structure: false, can_manage_results: false, can_manage_all_results: false, can_plan_matches: false, staff_scopes: [], can_check_in: false, can_manage_participants: false,
  can_assign_stations: false, can_use_staff_tools: false,
};

function serveTournament(rights) {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [{ id: "r-1", status: "approved", display_name: "Max Muster" }] });
    if (path.includes("/tournaments/t-1") && !path.includes("/", 15)) return Promise.resolve({ data: { ...TOURNAMENT, ...NO_RIGHTS, ...rights } });
    return Promise.resolve(routeFor(path));
  });
}

test("Stream-Betreuung: nur die Werkzeuge zum Lesen, kein Check-in, kein Entfernen, kein Team", async () => {
  authState.lead = false;
  serveTournament({ can_use_staff_tools: true });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await screen.findAllByText("Max Muster");
  expect(screen.queryByRole("button", { name: "Check-in" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Entfernen" })).toBeNull();
  expect(screen.queryByTestId("participant-add-submit")).toBeNull();
  expect(screen.queryByTestId("admin-tr-reset")).toBeNull();
  expect(screen.getByTestId("admin-tr-planning-check")).toBeInTheDocument();
  expect(screen.queryByTestId("admin-tr-tab-staff")).toBeNull();
  expect(apiMock.get.mock.calls.map(([url]) => String(url))).not.toContain("/admin/choices/teams");
});

test("Disqualifizieren und Austritt (#1553): nur mit Struktur-Recht und nur im laufenden Turnier", async () => {
  authState.lead = false;
  serveTournament({ can_use_staff_tools: true, can_check_in: true, can_manage_participants: true, can_manage_results: true });
  const { unmount } = renderPage();
  await screen.findAllByText("Max Muster");
  expect(screen.queryByTestId("admin-reg-disqualify-r-1")).toBeNull();
  unmount();
  serveTournament({ can_use_staff_tools: true, can_manage_structure: true, status: "live" });
  renderPage();
  await screen.findAllByText("Max Muster");
  expect(screen.getAllByTestId("admin-reg-disqualify-r-1").length).toBeGreaterThan(0);
  expect(screen.getAllByTestId("admin-reg-withdraw-r-1").length).toBeGreaterThan(0);
});

test("Ergebnisdienst: Weg zum Check-in und Teilnehmer ja, Turnierbaum zurücksetzen nein", async () => {
  authState.lead = false;
  serveTournament({ can_use_staff_tools: true, can_check_in: true, can_manage_participants: true, can_manage_results: true });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(await screen.findByRole("link", { name: /Zum Check-in/ })).toBeInTheDocument();
  expect(screen.getAllByRole("button", { name: "Entfernen" }).length).toBeGreaterThan(0);
  expect(screen.queryByTestId("admin-tr-reset")).toBeNull();
});

test("Redaktion ohne Recht in diesem Turnier: keine Werkzeuge", async () => {
  authState.lead = false;
  serveTournament({});
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await screen.findAllByText("Max Muster");
  expect(screen.queryByRole("button", { name: "Check-in" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Entfernen" })).toBeNull();
  expect(screen.queryByTestId("admin-tr-tools")).toBeNull();
  expect(screen.queryByTestId("admin-tr-tab-staff")).toBeNull();
  expect(apiMock.get.mock.calls.map(([url]) => String(url)).some((url) => url.startsWith("/stations"))).toBe(false);
});

// Nach Codex-Prüfung (#1353): „Bearbeiten“ speichert per PATCH, das nur die Turnierleitung darf - Helfer sehen den Reiter
// nicht, auch nicht über ?tab=edit.
test("Helfer sehen den Reiter „Bearbeiten“ nicht", async () => {
  authState.lead = false;
  serveTournament({ can_use_staff_tools: true, can_manage_structure: true, can_check_in: true, can_manage_participants: true });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.queryByTestId("admin-tr-tab-edit")).toBeNull();
  expect(screen.queryByTestId("tr-edit-save")).toBeNull();
});

test("die Turnierleitung sieht „Bearbeiten“", async () => {
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.getByTestId("admin-tr-tab-edit")).toBeInTheDocument();
});

// Ein Einsatz nur für ein Spiel (#1353): „Ergebnis eintragen“ steht nur bei diesem Spiel, nicht bei allen.
test("an ein Spiel gebundener Ergebnisdienst: Ergebnis-Knopf nur bei seinem Spiel", async () => {
  const user = userEvent.setup();
  authState.lead = false;
  const slots = [{ status: "filled", registration_id: "r-a" }, { status: "filled", registration_id: "r-b" }];
  const matches = [
    { id: "m-mine", stage_id: "st-1", match_key: "A1", status: "ready", slots, results: [] },
    { id: "m-other", stage_id: "st-1", match_key: "A2", status: "ready", slots, results: [] },
  ];
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/stages")) return Promise.resolve({ data: [{ id: "st-1", name: "Hauptrunde", match_type: "ffa", stage_type: "ffa_custom_bracket", status: "running", settings: {} }] });
    if (path.includes("/matches-v2")) return Promise.resolve({ data: matches });
    if (path.includes("/tournaments/t-1") && !path.includes("/", 15)) {
      return Promise.resolve({ data: { ...TOURNAMENT, ...NO_RIGHTS, status: "live", can_manage_results: true, can_use_staff_tools: true,
        staff_scopes: [{ scope: "match", scope_id: "m-mine", results: true, plan: false }] } });
    }
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-stages"));
  expect(await screen.findByTestId("matchplan-result-m-mine")).toBeInTheDocument();
  expect(screen.queryByTestId("matchplan-result-m-other")).toBeNull();
});

// Spielplaner (#1552): kein stilles Mitlaufen mehr. „Planen“ zeigt die Vorschau, „Übernehmen“ schreibt alles
// auf einmal - und ein Statuswechsel plant nichts nebenbei.
function renderPageWithStation() {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/stations")) return Promise.resolve({ data: [{ id: "st-1", name: "1", device_type: "switch2", status: "free" }] });
    return Promise.resolve(routeFor(path));
  });
  return renderPage();
}

test("ein Statuswechsel plant keine Stationen mehr nebenbei", async () => {
  const user = userEvent.setup();
  apiMock.post.mockImplementation((url) => {
    if (String(url).includes("/status")) return Promise.resolve({ data: { status: "check_in", auto_generated_bracket: { ok: true, match_count: 3 } } });
    return Promise.resolve({ data: {} });
  });
  renderPageWithStation();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();

  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "check_in");

  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith(expect.stringContaining("/status"), expect.anything()));
  const urls = apiMock.post.mock.calls.map(([url]) => String(url));
  expect(urls.some((url) => url.includes("auto-assign") || url.includes("/schedule/"))).toBe(false);
});

test("Werkzeuge → Planen öffnet den Matchplan statt eines eigenen Dialogs", async () => {
  const user = userEvent.setup();
  apiMock.post.mockImplementation((url) => (String(url).includes("/schedule/plan")
    ? Promise.resolve({ data: { mode: "stations", fingerprint: "abc123", planned_at: "2026-10-31T09:58:00+00:00", assignments: [], warnings: [] } })
    : Promise.resolve({ data: {} })));
  renderPageWithStation();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tools").querySelector("summary"));
  await user.click(screen.getByTestId("admin-tr-plan-schedule"));
  expect(await screen.findByTestId("mp-settings")).toBeInTheDocument();
  expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  expect(apiMock.post.mock.calls.some(([url]) => String(url).includes("/schedule/apply"))).toBe(false);
});

// Spiel-Daten (#1554): ohne eigene Matchdauer plant das Turnier mit dem Spiel - das Formular sagt es, und die
// Wahl des Spiels füllt Best-of und Laufgröße vor.
const KART = {
  id: "g-kart", name: "Mario Kart 8 Deluxe", slug: "mk8",
  match_modes: [
    { mode: "gp4", label: "Grand Prix 4 Rennen", minutes: 12, per_game: false },
    { mode: "race", label: "Einzelrennen", minutes: 4, per_game: true },
  ],
  setup_minutes: 3, default_best_of: 3, players_per_run_local: 4, players_per_run_online: 12,
};
const OTHER_GAME = { id: "g-other", name: "Rocket League", slug: "rl" };

function renderWithGames(tournament) {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path === "/games") return Promise.resolve({ data: [KART, OTHER_GAME] });
    if (path.includes("/tournaments/t-1") && !path.includes("/registrations") && !path.includes("/bracket")
      && !path.includes("/stages") && !path.includes("/matches-v2") && !path.includes("/groups")
      && !path.includes("/staff") && !path.includes("/stations")) {
      return Promise.resolve({ data: { ...TOURNAMENT, ...tournament } });
    }
    return Promise.resolve(routeFor(path));
  });
  return renderPage();
}

test("ohne eigene Matchdauer steht „vom Spiel: 15 Min.“ - mit Modus und Aufbauzeit", async () => {
  const user = userEvent.setup();
  renderWithGames({ game_id: "g-kart", match_duration_minutes: null, best_of: 1 });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  const duration = await screen.findByTestId("tr-edit-duration");
  expect(duration).toHaveValue(null);
  await waitFor(() => expect(screen.getByTestId("tr-edit-duration-source")).toHaveTextContent("vom Spiel: 15 Min. (Grand Prix 4 Rennen)"));

  await user.selectOptions(screen.getByTestId("tr-edit-game-mode"), "race");
  await user.clear(screen.getByTestId("tr-edit-bo"));
  await user.type(screen.getByTestId("tr-edit-bo"), "3");
  // Einzelrennen 4 Min. × 2,5 (Bo3) = 10, plus 3 Min. Aufbau.
  expect(screen.getByTestId("tr-edit-duration-source")).toHaveTextContent("vom Spiel: 13 Min. (Einzelrennen)");
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ game_mode: "race", best_of: 3 })));
  expect(apiMock.patch.mock.calls.at(-1)[1]).not.toHaveProperty("match_duration_minutes");
});

// Spielmodi mit Zustand (#2206): ein inaktiver Modus steht nur da, wo das Turnier ihn schon hat - archivierte sonst gar nicht.
test("Spielmodus: inaktive und archivierte nur, wenn das Turnier sie schon hat", async () => {
  const user = userEvent.setup();
  KART.match_modes.push({ mode: "alt", label: "Altmodus", minutes: 5, status: "archived" });
  KART.match_modes[1].status = "inactive";
  try {
    renderWithGames({ game_id: "g-kart", match_duration_minutes: null, best_of: 1, game_mode: "alt" });
    await screen.findByRole("heading", { name: "Winter Cup 2026" });
    await user.click(screen.getByTestId("admin-tr-tab-edit"));
    const select = await screen.findByTestId("tr-edit-game-mode");
    await waitFor(() => expect([...select.options].map((option) => option.value)).toEqual(["", "gp4", "alt"]));
    expect(select).toHaveValue("alt");
    expect(select.options[2].textContent).toContain("Altmodus (archiviert)");
    expect(select.options[0].textContent).toContain("Erster Modus (Grand Prix 4 Rennen)");
  } finally {
    KART.match_modes.pop();
    delete KART.match_modes[1].status;
  }
});

test("eine eigene Matchdauer schlägt das Spiel, leeren heißt wieder „vom Spiel“", async () => {
  const user = userEvent.setup();
  renderWithGames({ game_id: "g-kart", match_duration_minutes: 40 });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));

  const duration = await screen.findByTestId("tr-edit-duration");
  expect(duration).toHaveValue(40);
  await waitFor(() => expect(screen.getByTestId("tr-edit-duration-source")).toHaveTextContent("Leer lassen: vom Spiel: 15 Min."));
  await user.clear(duration);
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ match_duration_minutes: null })));
});

test("die Wahl des Spiels füllt Best-of und Laufgröße vor", async () => {
  const user = userEvent.setup();
  renderWithGames({ game_id: "g-other", format: "ffa_custom_bracket", best_of: 1, event_mode: "local" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  await screen.findByRole("option", { name: "Mario Kart 8 Deluxe" });

  await user.selectOptions(screen.getByLabelText("Spiel"), "g-kart");
  expect(screen.getByTestId("tr-edit-bo")).toHaveValue(3);
  expect(screen.getByTestId("tr-edit-stage-size")).toHaveValue(4);
  expect(screen.getByTestId("tr-edit-bo-source")).toHaveTextContent("vom Spiel: Best of 3");
  expect(screen.getByTestId("tr-edit-stage-size-source")).toHaveTextContent("vom Spiel: 4 je Lauf vor Ort");
});

test("der Neuaufbau schreibt die Matchdauer nicht mehr in die Phase", async () => {
  const user = userEvent.setup();
  renderWithGames({ game_id: "g-kart", match_duration_minutes: 40 });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  const body = await applyStructure(user);
  expect(body.settings).not.toHaveProperty("duration_minutes");
});

// Grand Final (#1549): im Bearbeiten-Formular nur beim Doppel-K.-o., mit dem gespeicherten Wert.
test("Bearbeiten: Grand Final nur beim Doppel-K.-o., gespeicherter Wert vorbelegt", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => Promise.resolve(String(url).includes("/tournaments/t-1") && !String(url).includes("/t-1/")
    ? { data: { ...TOURNAMENT, format: "double_elim", grand_final_mode: "none" } }
    : routeFor(String(url))));
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  const select = await screen.findByTestId("tr-edit-grand-final");
  expect(select).toHaveValue("none");
  await user.selectOptions(select, "reset");
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ grand_final_mode: "reset" })));
});

// Läufe umbauen (#1550): die Einstellung nur beim FFA-Turnierbaum; der offene Vorschlag steht als Leiste über den
// Reitern, solange die Turnierleitung Struktur-Recht hat.
test("Bearbeiten: „Läufe umbauen“ nur beim FFA-Turnierbaum, und der Vorschlag steht als Leiste da", async () => {
  const user = userEvent.setup();
  const plan = { id: "plan-1", summary: "Runde 1: Läufe C und D (2 + 2) werden zusammengelegt zu C mit 4.", ops: [{ kind: "merged", text: "Runde 1: Läufe C und D (2 + 2) werden zusammengelegt zu C mit 4." }] };
  apiMock.get.mockImplementation((url) => Promise.resolve(String(url).includes("/tournaments/t-1") && !String(url).includes("/t-1/")
    ? { data: { ...TOURNAMENT, format: "ffa_custom_bracket", heat_rebuild_mode: "auto", heat_rebuild_plan: plan, can_manage_structure: true } }
    : routeFor(String(url))));
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.getByTestId("admin-tr-heat-rebuild")).toHaveTextContent("zusammengelegt zu C mit 4");
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  const select = await screen.findByTestId("tr-edit-heat-rebuild");
  expect(select).toHaveValue("auto");
  expect(screen.queryByTestId("tr-edit-grand-final")).not.toBeInTheDocument();
  await user.selectOptions(select, "suggest");
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ heat_rebuild_mode: "suggest" })));
});

// Weiterkommen in vier Modi (#1548, #1590): Auswahl mit Erklärtext je Modus, gespeicherter Wert vorbelegt (auch aus
// dem alten Schalter), geht als advancement_mode mit; die Show-Minuten nur bei der Show-Auslosung.
test("Bearbeiten: Weiterkommen – vier Modi mit Erklärtext, Show-Minuten nur bei der Show", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  const select = await screen.findByTestId("tr-edit-advancement");
  expect(select).toHaveValue("fixed");
  expect(screen.getByTestId("tr-edit-advancement-hint")).toHaveTextContent("Sieger aus A trifft Sieger aus B");
  await user.selectOptions(select, "draw_round");
  expect(screen.getByTestId("tr-edit-advancement-hint")).toHaveTextContent(/alle Weiterkommer in einen Topf/);
  expect(screen.queryByTestId("tr-edit-draw-show-minutes")).toBeNull();
  await user.selectOptions(select, "draw_show");
  expect(screen.getByTestId("tr-edit-advancement-hint")).toHaveTextContent(/Jetzt auslosen/);
  expect(screen.getByTestId("tr-edit-draw-show-minutes")).toHaveAttribute("placeholder", "10");
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ advancement_mode: "draw_show" })));
  expect(apiMock.patch.mock.calls[0][1]).not.toHaveProperty("randomize_advancement_rounds");
});

// Weiterkommen nur, wo Sieger in ein nächstes Spiel gehen (#2111, T4): Hin- und Rückrunde hat dafür „Spieltage
// auslosen“, Jeder gegen jeden einfach, Gruppen und Schweizer System haben keins.
test("Bearbeiten: bei Hin- und Rückrunde nur „Spieltage auslosen“, bei Jeder gegen jeden einfach nichts", async () => {
  const user = userEvent.setup();
  renderPageWithFormat("league");
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  const draw = await screen.findByTestId("tr-edit-matchday-draw");
  expect(screen.queryByTestId("tr-edit-advancement")).toBeNull();
  expect(draw).not.toBeChecked();
  await user.click(draw);
  await user.click(screen.getByTestId("tr-edit-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1", expect.objectContaining({ advancement_mode: "draw_round" })));
  await user.selectOptions(screen.getByTestId("tr-edit-format"), "round_robin");
  expect(screen.queryByTestId("tr-edit-matchday-draw")).toBeNull();
  expect(screen.queryByTestId("tr-edit-advancement")).toBeNull();
});

test("Bearbeiten: der alte Schalter wird als „Auslosung nach der Runde“ vorbelegt", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/tournaments/t-1") && !path.includes("/t-1/")) return Promise.resolve({ data: { ...TOURNAMENT, randomize_advancement_rounds: true } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  expect(await screen.findByTestId("tr-edit-advancement")).toHaveValue("draw_round");
});

// Neu auslosen (#1548): im Betriebs-Reiter mit Aufbau-Recht, solange die Runde nicht begonnen hat.
test("Betrieb: Neu auslosen für eine ausgeloste Runde", async () => {
  const user = userEvent.setup();
  const drawn = (id) => ({
    id, match_key: id, stage_id: "s-1", section: "WB", round: 2, round_name: "Runde 2", status: "ready",
    settings: { draw_group: "WB:2", randomize_advancement_rounds: true },
    draw: { id: "d-1", group: "WB:2", drawn_at: "2026-10-14T10:00:00+00:00" },
    slots: [{ slot: 1, status: "filled", registration_id: "r1", source: { type: "rank", flow: "W", match_key: "A", rank: 1 } }],
  });
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/tournaments/t-1") && !path.includes("/t-1/")) return Promise.resolve({ data: { ...TOURNAMENT, can_manage_structure: true } });
    if (path.includes("/stages")) return Promise.resolve({ data: [{ id: "s-1", name: "Turnierbaum", stage_type: "single_elimination", settings: {} }] });
    if (path.includes("/matches-v2")) return Promise.resolve({ data: [drawn("E"), drawn("F")] });
    return Promise.resolve(routeFor(path));
  });
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-stages"));
  await user.click(await screen.findByTestId("redraw-WB:2"));
  await user.click(await screen.findByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/stages/s-1/redraw", { group: "WB:2" }));
});

// Check-in an einem Ort (#1161): die Verwaltung hat keine Check-in-Knöpfe mehr, nur den Weg zum Reiter der
// Turnierleitung. Freigeben bzw. Ablehnen und das PDF bleiben hier. („Nicht erschienen“ mit Nachrücker: CheckinBoard.test.)
test("Check-in nur in der Turnierleitung: kein Abhaken hier, ein Link zum Reiter", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [
      { id: "r-paul", status: "approved", display_name: "PistenPaul" },
      { id: "r-anna", status: "checked_in", display_name: "Anna" },
    ] });
    if (path.includes("/tournaments/t-1") && !path.includes("/t-1/")) return Promise.resolve({ data: { ...TOURNAMENT, status: "check_in", can_check_in: true } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await screen.findAllByText("PistenPaul");
  for (const name of ["Check-in", "Auschecken", "Nicht erschienen"]) expect(screen.queryByRole("button", { name })).toBeNull();
  const link = screen.getByRole("link", { name: /Zum Check-in/ });
  expect(link.getAttribute("href")).toBe(`/tournaments/${TOURNAMENT.slug || TOURNAMENT.id}/leitung?reiter=checkin`);
  expect(screen.getByTestId("admin-tr-download-checkin")).toBeInTheDocument();
});

// Die Vor-Ort-Anmeldung per QR gibt es nur vor Ort und hybrid (#2111, TA4) - ein Online-Turnier fragt sie nicht ab.
test("ein Turnier vor Ort fragt die Vor-Ort-Anmeldung weiter ab, ein Online-Turnier nicht", async () => {
  const onsiteCalls = () => apiMock.get.mock.calls.map(([url]) => String(url)).filter((url) => url.includes("/onsite-access"));
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(onsiteCalls()).toEqual([]);
  cleanup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/onsite-access")) return Promise.resolve({ data: {} });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, event_mode: "hybrid" } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await waitFor(() => expect(onsiteCalls().length).toBeGreaterThan(0));
});

// Liga-Staffel in der Turnierverwaltung (#2109): nur, was die Liga braucht.
const STAFFEL = { ...TOURNAMENT, can_edit_staffel: true, title: "Probe-Liga Season 1 · Liga 1 · Staffel A", status: "draft", format: "league", team_mode: "team",
  game_id: "g-1", league_context: { league_id: "l1", season_id: "s1", division_id: "d1", staffel: "A" },
  league_links: { league_name: "Probe-Liga", season_name: "Season 1", division_label: "Liga 1", staffel: "A",
    season_admin_path: "/admin/leagues/seasons/s1", public_path: "/liga/probe-liga/season-1" } };

// Paket D (#2262, Nr. 192): Staffeln stehen auf der Staffel-Seite der Liga-Verwaltung. Die alte Adresse leitet dorthin weiter -
// alte Lesezeichen, Glocken-Einträge und Mail-Links gehen weiter, `?tab=` landet am passenden Reiter.
function renderRedirect(entry) {
  return render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route path="/admin/tournaments/:id" element={<AdminTournamentEditPage />} />
          <Route path="/admin/leagues/staffeln/:tournamentId" element={<StaffelTarget />} />
        </Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
}

function StaffelTarget() {
  const location = useLocation();
  return <div data-testid="staffel-target">{`${location.pathname}${location.hash}`}</div>;
}

test.each([
  ["/admin/tournaments/t-1", "/admin/leagues/staffeln/t-1"],
  ["/admin/tournaments/t-1?tab=participants", "/admin/leagues/staffeln/t-1#teilnehmer"],
  ["/admin/tournaments/t-1?tab=matchplan", "/admin/leagues/staffeln/t-1#spielplan"],
  ["/admin/tournaments/t-1?tab=stages", "/admin/leagues/staffeln/t-1#spiele"],
  ["/admin/tournaments/t-1?tab=bracket", "/admin/leagues/staffeln/t-1#tabelle"],
  ["/admin/tournaments/t-1?tab=maps", "/admin/leagues/staffeln/t-1#vorgaben"],
  ["/admin/tournaments/t-1?tab=staff", "/admin/leagues/staffeln/t-1#helfer"],
  ["/admin/tournaments/t-1?tab=unbekannt", "/admin/leagues/staffeln/t-1"],
])("Staffel: %s leitet auf %s", async (entry, target) => {
  serveStaffel();
  renderRedirect(entry);
  expect(await screen.findByTestId("staffel-target")).toHaveTextContent(target);
});

test("Staffel: die Weiterleitung lädt nur die Staffel - keine Anmeldungen, Helfer oder Teams, also keine 403", async () => {
  serveStaffel();
  renderRedirect("/admin/tournaments/t-1?tab=participants");
  await screen.findByTestId("staffel-target");
  expect(apiMock.get.mock.calls.map(([url]) => String(url))).toEqual(["/tournaments/t-1?include_draft=true"]);
  expect(screen.queryByRole("heading", { name: STAFFEL.title })).toBeNull();
});

test("ein gewöhnliches Turnier bleibt in der Turnierverwaltung", async () => {
  renderRedirect("/admin/tournaments/t-1?tab=matchplan");
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.queryByTestId("staffel-target")).toBeNull();
});

function serveStaffel(overrides = {}, registrations = []) {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.startsWith("/map-pools/")) return Promise.resolve({ data: { game: null, library: [], tournament: null, stages: [] } });
    if (path.includes("/squad-candidates")) return Promise.resolve({ data: { teams: [] } });
    if (path.includes("/registrations")) return Promise.resolve({ data: registrations });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...STAFFEL, ...overrides } });
    return Promise.resolve(routeFor(path));
  });
}

test("ein gewöhnliches Turnier behält alle Status", async () => {
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  const values = [...screen.getByTestId("admin-tr-status-select").querySelectorAll("option")].map((option) => option.value);
  expect(values).toContain("check_in");
  expect(values).toContain("registration_open");
});

test("Format Liga ohne Staffel: Co-Teams sind nur eine Möglichkeit", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, format: "league", team_mode: "team" } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.getByText(/Optional: Co-Team zuteilen/)).toBeInTheDocument();
  expect(screen.queryByText(/Teilnehmer dieser Liga sind Co-Teams/)).toBeNull();
  expect(screen.getByTestId("participant-add-submit")).toBeInTheDocument();
  expect(screen.getByTestId("admin-tr-tab-bracket")).toHaveTextContent("Tabelle");
});

// Folgenschwere Aktionen (#2120): Rückfragen mit Zahlen, keine Vorschau über echten Spielen, Absage mit Grund.
const FIXED_MATCHES = [
  { id: "m-1", stage_id: "s-1", status: "completed", round: 1, results: [{ registration_id: "r-1", rank: 1 }], slots: [{ registration_id: "r-1" }, { registration_id: "r-2" }] },
  { id: "m-2", stage_id: "s-1", status: "ready", round: 2, slots: [{ registration_id: "r-1" }, { registration_id: null }] },
];

function serveFixed(overrides = {}, matches = FIXED_MATCHES) {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) {
      return Promise.resolve({ data: [
        { id: "r-1", status: "approved", display_name: "Max Muster" },
        { id: "r-3", status: "waitlist", display_name: "Erika Warte" },
      ] });
    }
    if (path.includes("/matches-v2")) return Promise.resolve({ data: matches });
    if (path.includes("/stages")) return Promise.resolve({ data: [{ id: "s-1", name: "Turnierbaum", stage_type: "single_elimination", match_type: "duel", settings: {} }] });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, status: "live", ...overrides } });
    return Promise.resolve(routeFor(path));
  });
  return renderPage();
}

// Review #2120: erst ohne force - es gelten die Zahlen des Servers, nicht die der Seite.
const RESET_REFUSAL = { response: { status: 409, data: { detail: {
  code: "confirm_destruction", match_count: 5, played_count: 2,
  message: "Zurücksetzen löscht alle Spiele (5 Spiele, davon 2 begonnen oder gewertet) samt Ergebnissen und Berichten. Der Status bleibt.",
} } } };

test("Zurücksetzen fragt mit den Zahlen des Servers und schickt erst dann force", async () => {
  const user = userEvent.setup();
  serveFixed();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();
  apiMock.post.mockImplementation((url) => (url === "/tournaments/t-1/reset-bracket"
    ? Promise.reject(RESET_REFUSAL)
    : Promise.resolve({ data: { ok: true } })));
  await user.click(screen.getByTestId("admin-tr-tools").querySelector("summary"));
  await user.click(screen.getByTestId("admin-tr-reset"));
  expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/reset-bracket");
  const dialog = await screen.findByTestId("confirm-dialog");
  expect(dialog).toHaveTextContent("5 Spiele, davon 2 begonnen oder gewertet");
  expect(dialog).toHaveTextContent("Der Status bleibt");
  expect(screen.getByTestId("confirm-dialog-confirm")).toHaveTextContent("5 Spiele löschen");
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/reset-bracket?force=true"));
});

test("Zurücksetzen einer reinen Vorschau: Rückfrage der Seite, dann ohne force", async () => {
  const user = userEvent.setup();
  serveFixed({ status: "registration_open" }, [{ id: "p-1", is_preview: true, status: "pending", slots: [] }]);
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();
  await user.click(screen.getByTestId("admin-tr-tools").querySelector("summary"));
  await user.click(screen.getByTestId("admin-tr-reset"));
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("Die Vorschau wird gelöscht");
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/reset-bracket"));
  expect(apiMock.post.mock.calls.some(([url]) => String(url).includes("force=true"))).toBe(false);
});

test("nach dem Ende gibt es kein Zurücksetzen mehr", async () => {
  serveFixed({ status: "results_published" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.queryByTestId("admin-tr-reset")).toBeNull();
});

// Abschluss nachholen (#2452): nur bei veröffentlichten Turnieren, mit Rückfrage, ohne Statuswechsel.
test("Abschluss nachholen: Rückfrage, dann derselbe Status mit recheck", async () => {
  const user = userEvent.setup();
  serveFixed({ status: "results_published" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();
  apiMock.post.mockImplementation(() => Promise.resolve({ data: { ok: true, rechecked: true, awards: 8 } }));
  await user.click(screen.getByTestId("admin-tr-tools").querySelector("summary"));
  await user.click(screen.getByTestId("admin-tr-recheck-results"));
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("genau einmal");
  // Ehrlich: Neues wird wie sonst gemeldet - nur kein „Turnier beendet“ und nichts im Discord-Kanal.
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("erhält die übliche Meldung zu Erfolg bzw. Gewinn");
  expect(screen.getByTestId("confirm-dialog")).not.toHaveTextContent("niemand bekommt eine Nachricht");
  expect(apiMock.post).not.toHaveBeenCalled();
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/status", { status: "results_published", recheck: true }));
});

test("Abschluss nachholen mit gescheitertem Schritt: Warnung mit dem Schritt statt „nachgeholt“", async () => {
  const user = userEvent.setup();
  const { toast } = await import("sonner");
  serveFixed({ status: "results_published" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  toast.success.mockClear();
  apiMock.post.mockImplementation(() => Promise.resolve({ data: { ok: false, rechecked: true, awards: 8, failed: ["season_points"], failed_labels: ["Jahreswertung"] } }));
  await user.click(screen.getByTestId("admin-tr-tools").querySelector("summary"));
  await user.click(screen.getByTestId("admin-tr-recheck-results"));
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(toast.warning).toHaveBeenCalledWith(expect.stringContaining("gescheitert: Jahreswertung"), { duration: 12000 }));
  expect(toast.success).not.toHaveBeenCalledWith(expect.stringContaining("Abschluss nachgeholt"));
});

// Veröffentlichen mit gescheitertem Schritt (#2460): Warnung mit dem Schritt und gleich „Abschluss nachholen“ - für den
// neuen Status, nicht den alten Stand der Seite.
test("Veröffentlichen mit gescheitertem Schritt: Warnung mit „Abschluss nachholen“", async () => {
  const user = userEvent.setup();
  const { toast } = await import("sonner");
  serveFixed({ status: "completed" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  toast.warning.mockClear();
  apiMock.post.mockClear();
  apiMock.post.mockImplementation(() => Promise.resolve({ data: { ok: true, failed: ["season_points", "prizes"], failed_labels: ["Jahreswertung", "Gewinne"] } }));
  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "results_published");
  if (screen.queryByTestId("confirm-dialog")) await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(toast.warning).toHaveBeenCalledWith(expect.stringContaining("gescheitert: Jahreswertung, Gewinne"),
    expect.objectContaining({ action: expect.objectContaining({ label: "Abschluss nachholen" }) })));
  expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/status", { status: "results_published", force: false });
  const [, options] = toast.warning.mock.calls.at(-1);
  options.action.onClick();
  await user.click(await screen.findByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/status", { status: "results_published", recheck: true }));
});

test("Veröffentlichen ohne gescheiterten Schritt: keine Warnung", async () => {
  const user = userEvent.setup();
  const { toast } = await import("sonner");
  serveFixed({ status: "completed" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  toast.warning.mockClear();
  apiMock.post.mockImplementation(() => Promise.resolve({ data: { ok: true, failed: [], failed_labels: [] } }));
  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "results_published");
  if (screen.queryByTestId("confirm-dialog")) await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith(expect.stringContaining("Status:")));
  expect(toast.warning).not.toHaveBeenCalled();
});

test("Abschluss nachholen gibt es erst nach dem Veröffentlichen", async () => {
  serveFixed({ status: "completed" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.queryByTestId("admin-tr-recheck-results")).toBeNull();
});

test("im festen Baum: kein Entfernen und kein Ablehnen - wer nicht spielt, bleibt entfernbar", async () => {
  serveFixed();
  await screen.findAllByText("Max Muster");
  const select = screen.getByTestId("admin-reg-status-r-1");
  const option = (value) => [...select.querySelectorAll("option")].find((row) => row.value === value);
  expect(option("rejected")).toBeDisabled();
  expect(option("waitlist")).toBeDisabled();
  expect(option("no_show")).not.toBeDisabled();
  // Eine Entfernen-Zeile je Ansicht (Handy und Tisch) - nur für die Person auf der Warteliste.
  expect(screen.getAllByRole("button", { name: "Entfernen" })).toHaveLength(2);
});

test("im festen Baum: Format und Teilnahme nur lesend, kein „Struktur anwenden“", async () => {
  const user = userEvent.setup();
  serveFixed();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  expect(await screen.findByTestId("tr-edit-format")).toBeDisabled();
  expect(screen.getByTestId("tr-edit-team-mode")).toBeDisabled();
  expect(screen.queryByTestId("tr-edit-save-rebuild")).toBeNull();
  expect(screen.getByTestId("tr-edit-structure-fixed")).toHaveTextContent("Zurücksetzen");
});

test("„Speichern & Struktur anwenden“ vor dem Check-in-Ende schickt kein force mehr", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  const body = await applyStructure(user);
  expect(body).toBeTruthy();
  const [url] = apiMock.post.mock.calls.find(([called]) => String(called).includes("/bracket/from-format"));
  expect(url).toBe("/tournaments/t-1/bracket/from-format?preview=true");
});

test("„Speichern & Struktur anwenden“ über einem eigenen Schema fragt mit „Schema verwerfen“ (#2046)", async () => {
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  const refusal = { response: { status: 409, data: { detail: {
    code: "confirm_destruction", own_schema: true, match_count: 0, played_count: 0,
    message: "Neu bauen aus dem Format verwirft das eigene Schema der Phase „Cup“ – danach steht der Format-Baum.",
  } } } };
  apiMock.post.mockImplementation((url) => (String(url) === "/tournaments/t-1/bracket/from-format?preview=true"
    ? Promise.reject(refusal)
    : Promise.resolve({ data: { ok: true, preview: true, match_count: 3 } })));
  await user.click(screen.getByTestId("admin-tr-tab-edit"));
  await user.click(await screen.findByTestId("tr-edit-save-rebuild"));
  const dialog = await screen.findByTestId("confirm-dialog");
  expect(dialog).toHaveTextContent("eigene Schema der Phase „Cup“");
  expect(screen.getByTestId("confirm-dialog-confirm")).toHaveTextContent("Schema verwerfen");
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith(
    "/tournaments/t-1/bracket/from-format?preview=true&force=true", expect.anything()));
});

test("Gruppen neu generieren: die Rückfrage nennt die Zahlen des Servers, erst dann force", async () => {
  const user = userEvent.setup();
  serveFixed({ format: "groups" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  const refusal = { response: { status: 409, data: { detail: { code: "confirm_destruction", message: "Neue Gruppen löschen 12 Spiele, davon 3 begonnen oder gewertet der Gruppenphase samt Ergebnissen.", match_count: 12, played_count: 3 } } } };
  apiMock.post.mockImplementation((url) => (String(url).endsWith("/groups/generate")
    ? Promise.reject(refusal)
    : Promise.resolve({ data: { group_count: 2, match_count: 12 } })));
  await user.click(screen.getByTestId("admin-tr-groups"));
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  expect(await screen.findByText(/12 Spiele, davon 3 begonnen oder gewertet/)).toBeInTheDocument();
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/groups/generate?force=true", { group_count: 4 }));
});

test("Absagen fragt nach einem freiwilligen Grund und schickt ihn mit", async () => {
  const user = userEvent.setup();
  serveFixed({ status: "registration_open" }, []);
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();
  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "cancelled");
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("Alle 2 Anmeldungen bekommen eine Nachricht");
  await user.type(within(screen.getByTestId("confirm-dialog")).getByRole("textbox"), "Halle nicht verfügbar");
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/status", { status: "cancelled", force: false, reason: "Halle nicht verfügbar" }));
});

test("Ergebnisse veröffentlichen braucht eine Bestätigung - Abbrechen schickt nichts", async () => {
  const user = userEvent.setup();
  serveFixed({ status: "completed" });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockClear();
  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "results_published");
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("Jahreswertung");
  await user.click(screen.getByTestId("confirm-dialog-cancel"));
  expect(apiMock.post.mock.calls.filter(([url]) => String(url).includes("/status"))).toHaveLength(0);
});

test("Schweizer System: die letzte Runde lässt sich zurücknehmen, solange keines ihrer Spiele begonnen hat", async () => {
  const user = userEvent.setup();
  serveFixed({ format: "swiss" }, [{ id: "m-9", status: "ready", round: 3, slots: [] }, { id: "m-8", status: "completed", round: 2, results: [{}], slots: [] }]);
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockResolvedValue({ data: { round: 3, match_count: 1 } });
  await user.click(screen.getByTestId("admin-tr-swiss-undo"));
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("Runde 3 zurücknehmen?");
  await user.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/tournaments/t-1/swiss/undo-round"));
});

// Abgeschlossene Jahreswertung (#2123): der Server sagt beim Veröffentlichen, dass die Punkte bleiben - die Seite zeigt es.
test("ein Hinweis des Servers zur Jahreswertung erscheint als Meldung", async () => {
  const { toast } = await import("sonner");
  const user = userEvent.setup();
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  apiMock.post.mockResolvedValueOnce({ data: { ok: true, season_points_note: "Die Jahrespunkte bleiben unverändert." } });
  await user.selectOptions(screen.getByTestId("admin-tr-status-select"), "registration_closed");
  await waitFor(() => expect(toast.info).toHaveBeenCalledWith("Die Jahrespunkte bleiben unverändert.", { duration: 10000 }));
});
// Statuslisten je Zweck (#2111, TA14): der Filter kennt alle acht Status, die Zeile zeigt Austritt und Disqualifikation
// als aktuellen Stand (vorher „Ausstehend“), „Hinzufügen“ bietet nur, was der Server beim Hinzufügen annimmt.
test("Statuslisten: Filter mit allen acht, Zeile zeigt „Disqualifiziert“, Hinzufügen nur vier", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [
      { id: "r-1", status: "disqualified", display_name: "Max Muster" },
      { id: "r-2", status: "rejected", display_name: "Erika Nein" },
    ] });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findAllByText("Max Muster");
  const values = (select) => [...select.querySelectorAll("option")].map((option) => option.value);
  expect(values(screen.getByTestId("admin-reg-status-filter"))).toEqual(["", "approved", "checked_in", "pending", "waitlist", "rejected", "no_show", "withdrawn", "disqualified"]);
  const row = screen.getByTestId("admin-reg-status-r-1");
  expect(row).toHaveValue("disqualified");
  expect(row.querySelector("option[value='disqualified']")).toBeDisabled();
  expect(values(screen.getByTestId("participant-add-status"))).toEqual(["approved", "checked_in", "pending", "waitlist"]);
});

// Setzplatz (#2111, TA15): bei „Manuell“ bis zum Ende des Check-ins in der Liste änderbar; leer nimmt ihn weg. Bei
// „Zufall“ oder im festen Baum gibt es die Spalte nicht.
test("Setzplatz: bei Manuell in der Liste änderbar, bei Zufall keine Spalte", async () => {
  const user = userEvent.setup();
  const serve = (tournament) => apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [{ id: "r-1", status: "approved", display_name: "Max Muster", seed: 3 }] });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, ...tournament } });
    return Promise.resolve(routeFor(path));
  });
  serve({ seeding_mode: "random" });
  const first = renderPage();
  await screen.findAllByText("Max Muster");
  expect(screen.queryByTestId("admin-reg-seed-r-1")).toBeNull();
  first.unmount();

  serve({ seeding_mode: "manual" });
  renderPage();
  const seed = await screen.findByTestId("admin-reg-seed-r-1");
  expect(seed).toHaveValue(3);
  await user.clear(seed);
  await user.type(seed, "1{Enter}");
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/tournaments/t-1/registrations/r-1", { seed: 1 }));
  await user.clear(seed);
  seed.blur();
  await waitFor(() => expect(apiMock.patch).toHaveBeenLastCalledWith("/tournaments/t-1/registrations/r-1", { seed: null }));
});

test("Setzplatz: lehnt der Server ab, steht wieder der alte Wert im Feld", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [{ id: "r-1", status: "approved", display_name: "Max Muster", seed: 3 }] });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, seeding_mode: "manual" } });
    return Promise.resolve(routeFor(path));
  });
  apiMock.patch.mockRejectedValueOnce({ response: { status: 409, data: { detail: "Setzplatz 1 hat schon Paula." } } });
  renderPage();
  const seed = await screen.findByTestId("admin-reg-seed-r-1");
  await user.clear(seed);
  await user.type(seed, "1{Enter}");
  await waitFor(() => expect(seed).toHaveValue(3));
});

// Austritt und Disqualifikation nimmt die Turnierleitung über den Status zurück (#2111) - der Check-in bietet dafür nichts an.
test("Ausgeschiedene haben keine Check-in-Knöpfe", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [{ id: "r-1", status: "disqualified", display_name: "Max Muster" }] });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, can_check_in: true } });
    return Promise.resolve(routeFor(path));
  });
  renderPage();
  await screen.findAllByText("Max Muster");
  expect(screen.queryByRole("button", { name: "Check-in" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Nicht erschienen" })).toBeNull();
});

test("Turnier unverändert: die Strukturrolle zeigt Status und Austritt", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/registrations")) return Promise.resolve({ data: [{ id: "r-1", status: "approved", display_name: "Max Muster" }] });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, status: "live", can_manage_participants: false } });
    return Promise.resolve(routeFor(path));
  });
  authState.lead = false;
  renderPage();
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(screen.getByTestId("admin-tr-status-select")).toBeInTheDocument();
  expect((await screen.findAllByTestId("admin-reg-withdraw-r-1")).length).toBeGreaterThan(0);
});

// Schweizer System (#1559): der Stand kommt mit dem Baum vom Server - Runde X von Y, automatisch, abgeschlossen.
function serveSwiss(swiss) {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("/bracket")) return Promise.resolve({ data: { rounds: [], swiss } });
    if (path.match(/\/tournaments\/t-1(\?|$)/)) return Promise.resolve({ data: { ...TOURNAMENT, status: "live", format: "swiss" } });
    return Promise.resolve(routeFor(path));
  });
  return renderPage();
}

test("Schweizer System: der Stand steht über den Reitern, die nächste Runde bleibt von Hand möglich", async () => {
  serveSwiss({ end_rule: "rounds", rounds_played: 2, rounds_total: 5, round_open: true, complete: false, auto_next_round: true, advanced: 0, eliminated: 0, active: 8 });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  expect(await screen.findByTestId("admin-tr-swiss-state")).toHaveTextContent("Runde 2 von 5 läuft · die nächste Runde entsteht automatisch");
  expect(screen.getByTestId("admin-tr-swiss-next")).toBeInTheDocument();
});

test("Schweizer System abgeschlossen: kein Knopf für eine weitere Runde, der Stand sagt warum", async () => {
  serveSwiss({ end_rule: "rounds", rounds_played: 5, rounds_total: 5, round_open: false, complete: true, auto_next_round: true, advanced: 0, eliminated: 0, active: 8 });
  await screen.findByRole("heading", { name: "Winter Cup 2026" });
  const state = await screen.findByTestId("admin-tr-swiss-state");
  expect(state).toHaveTextContent("Schweizer System abgeschlossen: alle 5 Runden gespielt");
  expect(state).toHaveAttribute("data-complete", "true");
  expect(screen.queryByTestId("admin-tr-swiss-next")).toBeNull();
});
