import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Startseite der Verwaltung je Rolle (#1353, #992): jeder Knopf, jede Aufgabe und jede Anfrage hängt an dem Bereich, den
// auch die Seite dahinter und der Server verlangen. Der Kassier bekommt seine Startseite, aber keine Turnier-Knöpfe;
// „+ Turnier“ und Co. nur mit Turnierleitung, „Setup prüfen“ und der Systemstand nur mit System. Admins mit
// Helfer-Einsatz sehen ihre Einsätze oben (#1352).

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const authState = { user: null };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/hooks/useLiveRefresh", () => ({ useLiveRefresh: () => {} }));
vi.mock("@/components/tls/AdminLayout", async (importOriginal) => ({
  ...(await importOriginal()),
  AdminLayout: ({ children }) => <div data-testid="admin-layout">{children}</div>,
}));
vi.mock("recharts", () => {
  const Box = ({ children }) => <div>{children}</div>;
  return { ResponsiveContainer: Box, ComposedChart: Box, Area: () => null, Line: () => null, XAxis: () => null, YAxis: () => null, Tooltip: () => null, CartesianGrid: () => null };
});

const { canOpenAdminLink } = await import("@/components/tls/AdminLayout");
const { default: AdminDashboardPage } = await import("./AdminDashboardPage");

const mfa = { mfa_enabled: true, auth_mfa_verified: true };
const DASHBOARD = {
  daily_tasks: { reported_results: 1, moderation_reports: 2, contact_messages: 1, billing_cases: 1, sponsors_expiring: 1 },
  open_disputes: 1, membership_applications: { pending: 1 }, prize_pickups: { pending: 1 },
  tournament_registrations: { pending: 1 }, finance_attention: { overdue: 1 }, mobile_push: { ticket_errors: 1 },
  shop_orders: { release: 1, failed: 0, review: 2, held: 0 },
  client_logs: { open: 1, critical_open: 1 }, ops: { checks: { status: "warn" } }, discord_broken: [{ label: "News", text: "kein Recht" }],
  today: [{ kind: "check_in", at: "2026-10-13T16:00:00Z", title: "Check-in: Cup", url: "/admin/tournaments/t-1" }],
  recent_audit_logs: [],
  team_count: 7, player_count: 3,
};

function serve() {
  apiMock.get.mockImplementation((url) => {
    if (url === "/admin/dashboard") return Promise.resolve({ data: DASHBOARD });
    if (url === "/users/me/duty") return Promise.resolve({ data: { assignments: [{ kind: "tournament", id: "t-9", title: "Helfer-Cup", roles: ["referee"], today: true, starts_at: null, url: "/tournaments/helfer-cup/leitung", admin_url: "/admin/tournaments/t-9" }], moderation: null, lead_today: [] } });
    if (url === "/setup/status") return Promise.resolve({ data: { completed: false, health_score: 50, missing: [] } });
    return Promise.resolve({ data: {} });
  });
}

async function renderAs(user) {
  authState.user = user;
  serve();
  const view = render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/dashboard"));
  await screen.findByTestId("dashboard-task-reported-results").catch(() => null);
  return view;
}

const requested = () => apiMock.get.mock.calls.map(([url]) => String(url));
const adminLinks = (container) => [...container.querySelectorAll("a[href]")].map((a) => a.getAttribute("href")).filter((href) => href.startsWith("/admin") || href.startsWith("/setup"));

beforeEach(() => apiMock.get.mockReset());

test.each([
  ["Kassier", { id: "k", role: "player", areas: ["finance"], ...mfa }],
  ["Redaktion", { id: "r", role: "player", areas: ["content"], ...mfa }],
  ["Turnierleitung", { id: "l", role: "tournament_admin", ...mfa }],
  ["Club-Admin", { id: "c", role: "club_admin", ...mfa }],
  ["Superadmin", { id: "s", role: "superadmin", ...mfa }],
])("%s: jeder Knopf führt auf eine Seite, die er öffnen darf", async (_name, user) => {
  const { container } = await renderAs(user);
  const links = adminLinks(container);
  expect(links.length).toBeGreaterThan(0);
  for (const href of links) expect([href, canOpenAdminLink(user, href)]).toEqual([href, true]);
});

test("Kassier: Startseite mit seinen Aufgaben, kein Schnellzugriff, keine Systemanfragen", async () => {
  await renderAs({ id: "k", role: "player", areas: ["finance"], ...mfa });
  expect(await screen.findByTestId("dashboard-task-billing-cases")).toBeInTheDocument();
  expect(screen.queryByTestId("dashboard-quick-actions")).toBeNull();
  expect(screen.queryByTestId("dashboard-live-status")).toBeNull();
  expect(screen.queryByTestId("dashboard-settings-hub")).toBeNull();
  for (const url of ["/admin/system-status", "/settings/auth", "/setup/status", "/users/me/duty"]) expect(requested()).not.toContain(url);
  // Der Check-in von heute steht da - ohne Link in die Turnierverwaltung, die der Kassier nicht öffnen darf.
  expect(screen.getByText("Check-in: Cup").closest("a")).toBeNull();
});

test("Turnierleitung: „+ Turnier“, „+ Fast Lap“, Events und Stationen - aber kein „Setup prüfen“", async () => {
  await renderAs({ id: "l", role: "tournament_admin", ...mfa });
  for (const testId of ["quick-new-tournament", "quick-new-f1", "quick-events", "quick-stations"]) expect(screen.getByTestId(testId)).toBeInTheDocument();
  expect(screen.queryByTestId("dashboard-setup-cta")).toBeNull();
  expect(document.querySelector('a[href="/setup"]')).toBeNull();
  expect(requested()).not.toContain("/settings/auth");
});

test("Redaktion: kein Schnellzugriff für Turniere", async () => {
  await renderAs({ id: "r", role: "player", areas: ["content"], ...mfa });
  expect(screen.queryByTestId("quick-new-tournament")).toBeNull();
  expect(screen.queryByTestId("dashboard-quick-actions")).toBeNull();
});

test("Superadmin: Systemstand, Setup und Login-Schalter werden geladen", async () => {
  await renderAs({ id: "s", role: "superadmin", ...mfa });
  await waitFor(() => expect(requested()).toEqual(expect.arrayContaining(["/admin/system-status", "/setup/status", "/settings/auth"])));
  expect(await screen.findByTestId("dashboard-setup-cta")).toBeInTheDocument();
});

test("Admin mit Helfer-Einsatz: die Einsätze stehen oben", async () => {
  await renderAs({ id: "r", role: "player", areas: ["content"], has_staff_assignment: true, ...mfa });
  expect(await screen.findByTestId("dashboard-duty")).toHaveTextContent("Helfer-Cup");
  expect(screen.getByTestId("duty-open-t-9")).toHaveAttribute("href", "/tournaments/helfer-cup/leitung");
  // Leitstand (E.4): Die Startseite fragt „Mein Dienst“ ohne die Leitstände ab - die rechnet nur die Seite „Mein Dienst“.
  const duty = apiMock.get.mock.calls.filter(([url]) => url === "/users/me/duty");
  expect(duty.length).toBeGreaterThan(0);
  for (const call of duty) expect(call[1]?.params?.desks).toBeUndefined();
});

// Nach Codex-Prüfung (#1353): der Server schickt dem Kassier nur die Finanz-Blöcke - die Seite zeigt dann auch nur die,
// ohne leere Zahlenkacheln, Termine, Protokoll oder Wachstum.
test("Kassier mit der Antwort des Servers: nur Finanz-Aufgaben, keine fremden Blöcke, kein Wachstum", async () => {
  authState.user = { id: "k", role: "player", areas: ["finance"], ...mfa };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/dashboard" ? { daily_tasks: { billing_cases: 2 }, finance_attention: { overdue: 1 } } : {} }));
  render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  expect(await screen.findByTestId("dashboard-task-billing-cases")).toBeInTheDocument();
  expect(screen.getByTestId("dashboard-task-finance-attention")).toBeInTheDocument();
  for (const testId of ["dashboard-kpis", "dashboard-today", "dashboard-audit-log", "dashboard-growth-widget"]) expect(screen.queryByTestId(testId)).toBeNull();
  expect(requested()).not.toContain("/admin/growth-stats?days=30");
});

// Shop-Bestellungen (#1723): nur für Finanzen, der Link öffnet den dringendsten Schnellfilter.
test("Kassier: Aufgabe Shop-Bestellungen führt in den Schnellfilter", async () => {
  authState.user = { id: "k", role: "player", areas: ["finance"], ...mfa };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/dashboard" ? { shop_orders: { release: 1, failed: 0, review: 2, held: 1 } } : {} }));
  render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  const task = await screen.findByTestId("dashboard-task-shop-orders");
  expect(task).toHaveTextContent("1 zur Freigabe, 0 Fehler, 2 Prüffälle, 1 angehalten");
  expect(task.closest("a") || task.querySelector("a")).toHaveAttribute("href", "/admin/shop/orders?quick=held");
});

test("Ohne Finanzen keine Shop-Aufgabe", async () => {
  authState.user = { id: "r", role: "player", areas: ["content"], ...mfa };
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/dashboard" ? { shop_orders: { release: 1 }, daily_tasks: { sponsors_expiring: 1 } } : {} }));
  render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  expect(await screen.findByTestId("dashboard-task-sponsors-expiring")).toBeInTheDocument();
  expect(screen.queryByTestId("dashboard-task-shop-orders")).toBeNull();
});

// Kasten „Wachstum“ (#1378): Konten heißen Konten, die neuen Vereinsmitglieder kommen aus der Mitgliedschaft; alle
// Zahlen in richtiger Ein- und Mehrzahl.
test("Vereinsverwaltung: Wachstum nennt Konten Konten und zählt neue Vereinsmitglieder extra", async () => {
  authState.user = { id: "c", role: "club_admin", ...mfa };
  apiMock.get.mockImplementation((url) => {
    if (url === "/admin/dashboard") return Promise.resolve({ data: DASHBOARD });
    if (url === "/admin/growth-stats?days=30") {
      return Promise.resolve({ data: { window_days: 30, new_members: 1, days: [
        { date: "2026-10-01", logins: 3, new_users: 2, total_users: 40 },
        { date: "2026-10-02", logins: 1, new_users: 1, total_users: 41 },
      ] } });
    }
    return Promise.resolve({ data: {} });
  });
  render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  const box = await screen.findByTestId("dashboard-growth-widget");
  await waitFor(() => expect(screen.getByTestId("growth-new-accounts")).toHaveTextContent("3"));
  expect(screen.getByTestId("growth-total-accounts")).toHaveTextContent("41");
  expect(screen.getByTestId("growth-new-club-members")).toHaveTextContent("1");
  expect(box).toHaveTextContent("Neue Konten");
  expect(box).toHaveTextContent("Konten gesamt");
  expect(box).toHaveTextContent("Neue Vereinsmitglieder");
  expect(box.textContent).not.toMatch(/Neue Mitglieder|Mitglieder gesamt/);
});

test("Startseite: Zahlen in richtiger Ein- und Mehrzahl, Streitfälle statt Disputes", async () => {
  await renderAs({ id: "s", role: "superadmin", ...mfa });
  await screen.findByTestId("dashboard-task-reported-results");
  const page = document.body.textContent;
  for (const text of ["1 offener Streitfall", "2 offene Meldungen", "1 Vertrag endet in 30 Tagen", "1 offener Antrag", "1 wartet auf Bestätigung", "1 Prüffall"]) {
    expect(page).toContain(text);
  }
  for (const wrong of ["Disputes", "1 offene Anträge", "1 Verträge", "1 warten", "1 Prüffälle"]) expect(page).not.toContain(wrong);
});

// Kachel „Teams“ (#2128, TM7): führt zur Teamverwaltung, die anderen Zahlen bleiben Zahlen.
test("die Kachel „Teams“ führt zur Teamverwaltung", async () => {
  await renderAs({ id: "s", role: "superadmin", ...mfa });
  const tile = await screen.findByTestId("kpi-Teams");
  expect(tile.closest("a")).toHaveAttribute("href", "/admin/teams");
  expect(screen.getByTestId("kpi-Spieler").closest("a")).toBeNull();
});

// Paket D (#2262): Streitfälle der Liga stehen getrennt und führen in den Leitstand ihrer Season - nicht in die Turnierliste.
test("Liga-Streitfälle: eigene Aufgabe mit Weg in den Leitstand der Season, bei mehreren Seasons auf die Liga", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/dashboard" ? { ...DASHBOARD, league_disputes: { count: 2, season_id: "s1" } } : {} }));
  authState.user = { id: "s", role: "superadmin", ...mfa };
  const { unmount } = render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  const task = await screen.findByTestId("dashboard-task-league-disputes");
  expect(task).toHaveAttribute("href", "/admin/leagues/seasons/s1#leitstand");
  expect(task).toHaveTextContent("2 offene Streitfälle");
  expect(screen.getByTestId("dashboard-task-Ergebnis-Konflikte")).toHaveAttribute("href", "/admin/tournaments?status=live");
  unmount();
  apiMock.get.mockImplementation((url) => Promise.resolve({ data: url === "/admin/dashboard" ? { ...DASHBOARD, league_disputes: { count: 3, season_id: null } } : {} }));
  render(<MemoryRouter><AdminDashboardPage /></MemoryRouter>);
  expect(await screen.findByTestId("dashboard-task-league-disputes")).toHaveAttribute("href", "/admin/leagues");
});

test("ohne Bereich Ligen keine Liga-Streitfälle", async () => {
  await renderAs({ id: "l", role: "tournament_admin", ...mfa });
  await screen.findByTestId("dashboard-tasks");
  expect(screen.queryByTestId("dashboard-task-league-disputes")).toBeNull();
});
