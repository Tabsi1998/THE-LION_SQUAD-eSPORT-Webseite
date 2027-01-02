import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Team-Seite (#1191): Abschnitte „Angemeldet für“ und „Letzte Spiele“, Beitreten über den Einladungs-Link,
// das Blatt „Einladen“ mit QR-Code und neuem Link. Erfundene Daten.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback, resolveMediaUrl: (v) => v || "" }));
const confirmMock = vi.fn();
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <div data-testid="branded-qr-code" data-value={value} /> }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { TeamSchedule } = await import("./TeamSchedule");
const { TeamJoinCard } = await import("./TeamJoinCard");
const { TeamInviteSheet, InviteMemberPanel } = await import("./TeamInviteSheet");

const OVERVIEW = {
  upcoming: [{ registration_id: "r-1", status: "approved", status_label: "Angemeldet", tournament: { id: "t1", slug: "rl-herbst", title: "Rocket League Herbst-Cup", start_date: "2026-10-17T14:00:00Z", event_name: "Herbst-LAN" } }],
  recent: [
    { match_id: "m-1", kind: "duel", outcome: "win", score: "3:1", opponent: "Pixelpiraten", round_label: "Finale", tournament: { title: "Liga Herbst" } },
    { match_id: "m-2", kind: "duel", outcome: "loss", score: "1:2", opponent: "Team Kaktus", round_label: "Halbfinale", tournament: { title: "Liga Herbst" } },
  ],
};

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  confirmMock.mockReset();
});

test("„Angemeldet für“ und „Letzte Spiele“ mit Stand, Ergebnis und Sieg oder Niederlage", () => {
  render(<MemoryRouter><TeamSchedule overview={OVERVIEW} /></MemoryRouter>);
  const upcoming = screen.getByTestId("team-upcoming");
  expect(within(upcoming).getByText("Rocket League Herbst-Cup")).toBeInTheDocument();
  expect(screen.getByTestId("team-upcoming-status-r-1")).toHaveTextContent("Angemeldet");
  expect(screen.getByTestId("team-upcoming-r-1")).toHaveAttribute("href", "/tournaments/rl-herbst");
  expect(screen.getByTestId("team-recent-m-1")).toHaveTextContent("3:1 gegen Pixelpiraten");
  expect(screen.getByTestId("team-recent-m-1")).toHaveTextContent("Liga Herbst · Finale");
  expect(screen.getByTestId("team-recent-outcome-m-1")).toHaveTextContent("Sieg");
  expect(screen.getByTestId("team-recent-outcome-m-2")).toHaveTextContent("Niederlage");
  expect(screen.getByTestId("team-recent-m-2")).toHaveAttribute("href", "/matches/m-2");
});

test("ohne Termine und Spiele bleibt der Abschnitt weg", () => {
  const { container } = render(<MemoryRouter><TeamSchedule overview={{ upcoming: [], recent: [] }} /></MemoryRouter>);
  expect(container).toBeEmptyDOMElement();
});

test("Einladungs-Link mit Konto: nur noch „Beitreten“ tippen", async () => {
  apiMock.get.mockResolvedValue({ data: { valid: true, already_member: false, team: { name: "Lions Rocket", member_count: 5 } } });
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  const onJoined = vi.fn();
  render(<MemoryRouter><TeamJoinCard teamId="t-1" token="AbC123" user={{ id: "u-9" }} onJoined={onJoined} /></MemoryRouter>);
  expect(await screen.findByText("Du bist eingeladen: Lions Rocket")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/teams/t-1/invite-link/check", { params: { token: "AbC123" } });
  fireEvent.click(screen.getByTestId("team-join-invite-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t-1/join-link", { token: "AbC123" }));
  await waitFor(() => expect(onJoined).toHaveBeenCalledTimes(1));
});

test("Einladungs-Link ohne Konto: anmelden und danach zurück zur Einladung", async () => {
  apiMock.get.mockResolvedValue({ data: { valid: true, already_member: false, team: { name: "Lions Rocket" } } });
  render(<MemoryRouter initialEntries={["/teams/t-1?einladung=AbC123"]}><TeamJoinCard teamId="t-1" token="AbC123" user={null} /></MemoryRouter>);
  const login = await screen.findByTestId("team-join-invite-login");
  expect(login).toHaveAttribute("href", `/login?next=${encodeURIComponent("/teams/t-1?einladung=AbC123")}`);
});

test("ein alter Link sagt, dass er nicht mehr gilt; wer schon drin ist, sieht nichts", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { valid: false, already_member: false, team: { name: "Lions Rocket" } } });
  const { unmount } = render(<MemoryRouter><TeamJoinCard teamId="t-1" token="alt" user={{ id: "u-9" }} /></MemoryRouter>);
  expect(await screen.findByTestId("team-join-invalid")).toHaveTextContent("gilt nicht mehr");
  unmount();
  apiMock.get.mockResolvedValueOnce({ data: { valid: true, already_member: true, team: { name: "Lions Rocket" } } });
  const { container } = render(<MemoryRouter><TeamJoinCard teamId="t-1" token="AbC123" user={{ id: "u-1" }} /></MemoryRouter>);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
  expect(container).toBeEmptyDOMElement();
});

test("Einladen: QR-Code mit dem Link, neu erzeugen erst nach Rückfrage", async () => {
  apiMock.get.mockResolvedValue({ data: { url: "https://lionsquad.at/teams/t-1?einladung=Alt111", token: "Alt111" } });
  apiMock.post.mockResolvedValue({ data: { url: "https://lionsquad.at/teams/t-1?einladung=Neu222", token: "Neu222" } });
  render(<MemoryRouter><TeamInviteSheet team={{ id: "t-1", name: "Lions Rocket", tag: "LRK", join_code: "Kx7pQ2" }} onClose={() => {}} /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("team-invite-url")).toHaveValue("https://lionsquad.at/teams/t-1?einladung=Alt111"));
  expect(screen.getByTestId("branded-qr-code")).toHaveAttribute("data-value", "https://lionsquad.at/teams/t-1?einladung=Alt111");
  expect(screen.getByTestId("team-join-code-box")).toHaveTextContent("Kx7pQ2");

  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(screen.getByTestId("team-invite-renew"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
  expect(apiMock.post).not.toHaveBeenCalled();

  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(screen.getByTestId("team-invite-renew"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t-1/invite-link"));
  await waitFor(() => expect(screen.getByTestId("team-invite-url")).toHaveValue("https://lionsquad.at/teams/t-1?einladung=Neu222"));
});

// Wappen-Kopf (#1347): Band in der Team-Farbe, Logo oder Platzhalter mit Kürzel, eine Zeile mit Spiel und Level,
// Gesichter mit Rolle - du mit Ecken-Klammern. Keine Krone über dem Logo, nur das kleine goldene Zeichen am Level.
vi.mock("@/components/tls/Logo", () => ({ MascotBadge: ({ className }) => <img alt="" data-testid="team-lion" className={className} /> }));
const { TeamHeader } = await import("./TeamHeader");
const { avatarTone } = await import("@/lib/avatarPlaceholder");

const HEAD_TEAM = {
  id: "t-1", name: "Lions Rocket", tag: "LRK", description: "Rocket League seit 2024.", leader_id: "u-cap", co_leader_ids: ["u-co"],
  members: [
    { id: "u-3", username: "lunabyte", display_name: "LunaByte" },
    { id: "u-co", username: "pixelpanther", display_name: "PixelPanther", avatar_url: "/api/uploads/pp.png" },
    { id: "u-cap", username: "neonfalke", display_name: "NeonFalke" },
  ],
};

test("Kopf ohne Logo: Platzhalter mit Kürzel, Farbe aus dem Server, Zeile mit Spiel und Level, Krone nur klein am Level", () => {
  render(<MemoryRouter><TeamHeader team={HEAD_TEAM} header={{ color: "violet", color_hex: "#6A47B8", game: { name: "Rocket League" } }} levelInfo={{ level: 9, crown: "gold" }} userId="u-3" /></MemoryRouter>);
  expect(screen.getByTestId("team-header")).toHaveAttribute("data-color", "violet");
  expect(screen.getByTestId("team-band").style.background).toContain("linear-gradient");
  expect(screen.getByTestId("team-crest-placeholder")).toHaveTextContent("LRK");
  expect(screen.getByTestId("team-name")).toHaveTextContent("Lions Rocket");
  expect(screen.getByTestId("team-header-line")).toHaveTextContent("LRK·Rocket League·Level 9");
  expect(screen.getByTestId("team-header-crown")).toBeInTheDocument();
  expect(screen.getByTestId("team-lion")).toBeInTheDocument();
  const faces = within(screen.getByTestId("team-faces")).getAllByRole("listitem").map((item) => item.getAttribute("data-testid"));
  expect(faces).toEqual(["team-face-u-cap", "team-face-u-co", "team-face-u-3"]);
  expect(screen.getByTestId("team-face-role-u-cap")).toHaveTextContent("Teamleitung");
  expect(screen.getByTestId("team-face-role-u-co")).toHaveTextContent("Co-Leitung");
  expect(screen.getByTestId("team-face-role-u-3")).toHaveTextContent("Mitglied");
  // Du: Ecken-Klammern nur an deinem Gesicht.
  expect(within(screen.getByTestId("team-face-u-3")).getByTestId("team-face-you")).toBeInTheDocument();
  expect(within(screen.getByTestId("team-face-u-cap")).queryByTestId("team-face-you")).toBeNull();
  expect(within(screen.getByTestId("team-face-u-co")).getByRole("link")).toHaveAttribute("href", "/u/pixelpanther");
  // Ohne Bild derselbe Platzhalter wie überall (#1319): zwei Buchstaben, Farbe aus der Konto-ID; mit Bild das Foto.
  const luna = screen.getByTestId("team-face-avatar-u-3-initials");
  expect(luna).toHaveTextContent("LB");
  expect(luna).toHaveAttribute("data-tone", avatarTone({ id: "u-3" }).key);
  expect(screen.queryByTestId("team-face-avatar-u-co-initials")).toBeNull();
  expect(screen.getByTestId("team-face-u-co").querySelector("img")).toHaveAttribute("src", expect.stringContaining("pp.png"));
});

test("Kopf mit Logo und ohne Server-Antwort: Bild statt Platzhalter, Farbe des Teams, ohne Level keine Krone", () => {
  render(<MemoryRouter><TeamHeader team={{ ...HEAD_TEAM, logo_url: "/api/uploads/logo.png", color: "green" }} header={null} levelInfo={null} userId={null} /></MemoryRouter>);
  expect(screen.getByTestId("team-header")).toHaveAttribute("data-color", "green");
  expect(within(screen.getByTestId("team-crest")).getByRole("img")).toHaveAttribute("src", "/api/uploads/logo.png");
  expect(screen.queryByTestId("team-crest-placeholder")).toBeNull();
  expect(screen.queryByTestId("team-header-crown")).toBeNull();
  expect(screen.queryByTestId("team-game-plaque")).toBeNull();
  expect(screen.queryAllByTestId("team-face-you")).toHaveLength(0);
});

test("Kopf mit eigenem Banner (#2328): Bild im Band statt Maskottchen, ohne Banner bleibt der Farbverlauf", () => {
  render(<MemoryRouter><TeamHeader team={{ ...HEAD_TEAM, banner_url: "/api/static/uploads/banner.webp" }} header={null} levelInfo={null} userId={null} /></MemoryRouter>);
  expect(screen.getByTestId("team-band-banner")).toHaveAttribute("src", "/api/static/uploads/banner.webp");
  expect(within(screen.getByTestId("team-band")).queryByTestId("team-lion")).toBeNull();
  // Band im Format des Zuschnitts (3:1), damit nichts abgeschnitten wird.
  expect(screen.getByTestId("team-band")).toHaveClass("aspect-[3/1]");
});

test("ohne Banner bleibt der flache Farbstreifen", () => {
  render(<MemoryRouter><TeamHeader team={{ ...HEAD_TEAM, banner_url: null }} header={null} levelInfo={null} userId={null} /></MemoryRouter>);
  expect(screen.getByTestId("team-band")).not.toHaveClass("aspect-[3/1]");
  expect(screen.getByTestId("team-band")).toHaveClass("h-[120px]");
});

// Persönlich einladen (#985): nur die Antwort auf den aktuellen Begriff zählt; ein Fehler ist kein „Keine passenden“.
function deferred() {
  let resolve;
  const promise = new Promise((res) => { resolve = res; });
  return { promise, resolve };
}

test("Einladen-Suche: eine verspätete Antwort für den alten Begriff ändert die Treffer nicht", async () => {
  const slow = deferred();
  apiMock.get.mockImplementation((url) => {
    if (url.endsWith("q=pix")) return Promise.resolve({ data: [{ id: "u-2", username: "pixelpanther" }] });
    if (url.endsWith("q=pi")) return slow.promise;
    return Promise.resolve({ data: [] });
  });
  render(<InviteMemberPanel team={{ id: "t-1" }} />);
  const input = screen.getByPlaceholderText("Username suchen");
  fireEvent.change(input, { target: { value: "pi" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith(expect.stringMatching(/q=pi$/), expect.anything()));
  fireEvent.change(input, { target: { value: "pix" } });
  expect(await screen.findByText("@pixelpanther")).toBeInTheDocument();
  await act(async () => slow.resolve({ data: [{ id: "u-9", username: "pilzkopf" }] }));
  expect(screen.queryByText("@pilzkopf")).toBeNull();
  expect(screen.getByText("@pixelpanther")).toBeInTheDocument();
});

test("Einladen-Suche: Leeren nach einer laufenden Suche zeigt danach keine Treffer", async () => {
  const slow = deferred();
  apiMock.get.mockImplementation(() => slow.promise);
  render(<InviteMemberPanel team={{ id: "t-1" }} />);
  const input = screen.getByPlaceholderText("Username suchen");
  fireEvent.change(input, { target: { value: "pix" } });
  await waitFor(() => expect(apiMock.get).toHaveBeenCalled());
  fireEvent.change(input, { target: { value: "" } });
  await act(async () => slow.resolve({ data: [{ id: "u-2", username: "pixelpanther" }] }));
  expect(screen.queryByText("@pixelpanther")).toBeNull();
});

// Offene Einladungen (#2113, L-A1): die Teamleitung sieht, wen sie eingeladen hat, und zieht nach Rückfrage zurück.
test("offene Einladungen stehen unter der Suche und lassen sich nach Rückfrage zurückziehen", async () => {
  apiMock.delete = vi.fn().mockResolvedValue({ data: { ok: true } });
  apiMock.get.mockImplementation((url) => (url === "/teams/t-1/invites"
    ? Promise.resolve({ data: [{ id: "inv-1", created_at: "2026-10-20T10:00:00Z", user: { id: "u-5", username: "nachtfuchs", display_name: "Nachtfuchs" }, inviter: { id: "u-1", username: "neonfalke", display_name: "NeonFalke" } }] })
    : Promise.resolve({ data: [] })));
  render(<InviteMemberPanel team={{ id: "t-1" }} />);
  const row = await screen.findByTestId("team-pending-invite-inv-1");
  expect(row).toHaveTextContent("Nachtfuchs");
  expect(row).toHaveTextContent("eingeladen von NeonFalke");

  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(screen.getByTestId("team-pending-invite-withdraw-inv-1"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
  expect(apiMock.delete).not.toHaveBeenCalled();

  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(screen.getByTestId("team-pending-invite-withdraw-inv-1"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/teams/t-1/invites/inv-1"));
  await waitFor(() => expect(screen.queryByTestId("team-pending-invites")).toBeNull());
});

test("ohne offene Einladung kein Abschnitt", async () => {
  apiMock.get.mockResolvedValue({ data: [] });
  render(<InviteMemberPanel team={{ id: "t-1" }} />);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/teams/t-1/invites", expect.anything()));
  expect(screen.queryByTestId("team-pending-invites")).toBeNull();
});

test("Einladen-Suche: ein Fehler sagt das, statt „Keine passenden Benutzer“", async () => {
  apiMock.get.mockRejectedValue(Object.assign(new Error("boom"), { response: { status: 500, data: {} } }));
  render(<InviteMemberPanel team={{ id: "t-1" }} />);
  fireEvent.change(screen.getByPlaceholderText("Username suchen"), { target: { value: "pix" } });
  expect(await screen.findByTestId("team-invite-search-error")).toHaveTextContent("Suche hat nicht geklappt");
  expect(screen.queryByText("Keine passenden Benutzer gefunden.")).toBeNull();
});

test("Ecken-Klammern (#1316): dein Gesicht trägt die Winkel ohne Fläche und das Etikett „Du“, die anderen nicht", () => {
  render(<MemoryRouter><TeamHeader team={HEAD_TEAM} header={null} levelInfo={null} userId="u-3" /></MemoryRouter>);
  const own = screen.getByTestId("team-face-u-3");
  expect(within(own).getByTestId("team-face-you")).toHaveClass("tls-you", "tls-you--plain");
  expect(within(own).getByTestId("team-face-you-tag-u-3")).toHaveTextContent(/^Du$/);
  for (const id of ["u-cap", "u-co"]) {
    expect(screen.getByTestId(`team-face-${id}`).querySelector(".tls-you, .tls-you-tag")).toBeNull();
  }
});

test("Fremde (#2697): Mitglieder mit verborgenem Profil kommen mit Ersatzkennung - Rolle und Reihenfolge stimmen, ohne Bild und Profil-Link", () => {
  // So schickt der Server sie (team_routes._outside_people): Name aus ``profile_avatars.hidden_person_name`` - seit #2700
  // der Benutzername im angezeigten Namen, ``username`` bleibt leer.
  const hidden = (id) => ({ id, username: null, display_name: `gamertag-${id}`, avatar_url: null, private: true });
  const team = { ...HEAD_TEAM, leader_id: "anon-a1", co_leader_ids: ["u-co"], members: [hidden("anon-b2"), HEAD_TEAM.members[1], hidden("anon-a1")] };
  render(<MemoryRouter><TeamHeader team={team} header={null} levelInfo={null} userId="u-9" /></MemoryRouter>);
  const faces = within(screen.getByTestId("team-faces")).getAllByRole("listitem").map((item) => item.getAttribute("data-testid"));
  expect(faces).toEqual(["team-face-anon-a1", "team-face-u-co", "team-face-anon-b2"]);
  expect(screen.getByTestId("team-face-role-anon-a1")).toHaveTextContent("Teamleitung");
  expect(screen.getByTestId("team-face-role-anon-b2")).toHaveTextContent("Mitglied");
  for (const id of ["anon-a1", "anon-b2"]) {
    const face = screen.getByTestId(`team-face-${id}`);
    expect(face.querySelector("img")).toBeNull();
    expect(face).toHaveTextContent(`gamertag-${id}`);
    expect(within(face).getByRole("link").getAttribute("href")).not.toContain("/u/");
  }
  expect(within(screen.getByTestId("team-face-u-co")).getByRole("link")).toHaveAttribute("href", "/u/pixelpanther");
});
