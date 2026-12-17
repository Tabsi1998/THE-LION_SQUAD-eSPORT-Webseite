import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useNavigate } from "react-router-dom";

// Team-Seite: Termine und letzte Spiele (#1191), „Einladen“ mit Link und QR-Code, Beitreten über den Link.
// Erfundene Daten, keine echten Personen.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback, resolveMediaUrl: (v) => v || "" }));
const authState = { user: null, isAdmin: false };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <div data-testid="branded-qr-code" data-value={value} /> }));
const confirmMock = vi.fn();
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock, useOptionalPrompt: () => null }));
const invalidation = { reload: null };
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: (callback, resources = []) => { if (resources.includes("teams")) invalidation.reload = callback; } }));
vi.mock("@/hooks/useLiveRefresh", () => ({ useLiveRefresh: () => {} }));
vi.mock("@/hooks/useChats", () => ({ useChatRead: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));
vi.mock("@/hooks/useTilt", () => ({ useTilt: () => null }));
vi.mock("@/pages/user/profile/TeamsPanel", () => ({ TeamsPanel: () => null }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: TeamsPage, teamTabFrom } = await import("./TeamsPage");

const MEMBERS = [
  { id: "u-cap", username: "neonfalke", display_name: "NeonFalke" },
  { id: "u-co", username: "pixelpanther", display_name: "PixelPanther" },
  { id: "u-3", username: "lunabyte", display_name: "LunaByte" },
];
const TEAM = {
  id: "t-1", name: "Lions Rocket", tag: "LRK", leader_id: "u-cap", co_leader_ids: ["u-co"], member_ids: MEMBERS.map((m) => m.id),
  members: MEMBERS, is_member: true, can_manage: true, join_code: "Kx7pQ2", awards: [],
};
const OVERVIEW = {
  upcoming: [{ registration_id: "r-1", status: "approved", status_label: "Angemeldet", tournament: { id: "tt-1", slug: "rl-herbst", title: "Rocket League Herbst-Cup", start_date: "2026-10-17T14:00:00Z" } }],
  recent: [{ match_id: "m-1", kind: "duel", outcome: "win", score: "3:1", opponent: "Pixelpiraten", round_label: "Finale", tournament: { title: "Liga Herbst" } }],
};

function serve(team = TEAM, extra = {}) {
  apiMock.get.mockImplementation(async (url) => {
    if (url in extra) {
      const value = extra[url];
      if (value instanceof Error) throw value;
      return { data: value };
    }
    if (url === "/teams/t-1") return { data: team };
    if (url === "/teams/t-1/overview") return { data: OVERVIEW };
    if (url === "/teams/t-1/invite-link") return { data: { url: "https://lionsquad.at/teams/t-1?einladung=AbC123", token: "AbC123" } };
    if (url === "/teams/t-1/level") throw new Error("kein Level");
    if (url === "/teams/t-1/chat") return { data: [] };
    return { data: {} };
  });
}

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/teams/:id" element={<TeamsPage />} />
      </Routes>
    </MemoryRouter>
  );
}

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  confirmMock.mockReset();
  authState.user = { id: "u-cap", username: "neonfalke" };
});

test("Team-Seite: Angemeldet für und Letzte Spiele; Einladen öffnet Link mit QR-Code", async () => {
  serve();
  renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-upcoming")).toHaveTextContent("Rocket League Herbst-Cup");
  expect(screen.getByTestId("team-recent")).toHaveTextContent("3:1 gegen Pixelpiraten");
  fireEvent.click(screen.getByTestId("team-invite-open"));
  await waitFor(() => expect(screen.getByTestId("branded-qr-code")).toHaveAttribute("data-value", "https://lionsquad.at/teams/t-1?einladung=AbC123"));
  expect(screen.getByTestId("team-join-code-box")).toHaveTextContent("Kx7pQ2");
});

test("Einladungs-Link für ein privates Team: nur die Einladung mit „Beitreten“", async () => {
  authState.user = { id: "u-9", username: "kiwikomet" };
  const missing = Object.assign(new Error("404"), { response: { status: 404 } });
  serve(TEAM, {
    "/teams/t-1": missing,
    "/teams/t-1/invite-link/check": { valid: true, already_member: false, team: { name: "Lions Rocket", member_count: 3 } },
  });
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  renderAt("/teams/t-1?einladung=AbC123");
  expect(await screen.findByText("Du bist eingeladen: Lions Rocket")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("team-join-invite-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t-1/join-link", { token: "AbC123" }));
});

// Kein stummer Knopf (#2113, L-C6): die Teamleitung sieht statt „Team verlassen“, was sie tun kann; andere den Knopf.
test("Teamleitung: Hinweis „erst übergeben oder auflösen“ statt „Team verlassen“; Mitglieder sehen den Knopf", async () => {
  serve();
  const { unmount } = renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-leave-leader-hint")).toHaveTextContent("Übergib zuerst die Leitung");
  expect(screen.queryByTestId("team-leave")).toBeNull();
  unmount();
  authState.user = { id: "u-3", username: "lunabyte" };
  serve({ ...TEAM, can_manage: false });
  renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-leave")).toHaveTextContent("Team verlassen");
  expect(screen.queryByTestId("team-leave-leader-hint")).toBeNull();
});

// Suchfeld auf der öffentlichen Liste (#2128, TM7): fragt den Server, damit auch ältere Teams gefunden werden.
test("Teamliste: Suche fragt den Server und sagt, wenn nichts passt", async () => {
  authState.user = null;
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/teams?limit=90") return { data: [{ id: "t-1", name: "Lions Rocket", tag: "LRK" }] };
    if (url === "/teams?limit=90&q=Alte%20L%C3%B6wen") return { data: [{ id: "t-2", name: "Alte Löwen", tag: "ALT" }] };
    if (url === "/teams?limit=90&q=Niemand") return { data: [] };
    return { data: {} };
  });
  render(<MemoryRouter initialEntries={["/teams"]}><Routes><Route path="/teams" element={<TeamsPage />} /></Routes></MemoryRouter>);
  expect(await screen.findByTestId("team-card-LRK")).toBeInTheDocument();
  fireEvent.change(screen.getByTestId("teams-search"), { target: { value: " Alte Löwen " } });
  expect(await screen.findByTestId("team-card-ALT")).toBeInTheDocument();
  expect(screen.queryByTestId("team-card-LRK")).toBeNull();
  fireEvent.change(screen.getByTestId("teams-search"), { target: { value: "Niemand" } });
  expect(await screen.findByTestId("teams-empty")).toHaveTextContent("KEIN TEAM GEFUNDEN");
});

// „Team verlassen“ mit Rückfrage (#2128, TM4) - wie in der App: erst das Ja verlässt das Team.
test("Team verlassen fragt nach; abgelehnt passiert nichts", async () => {
  authState.user = { id: "u-3", username: "lunabyte" };
  serve({ ...TEAM, can_manage: false });
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  renderAt("/teams/t-1");
  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(await screen.findByTestId("team-leave"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ title: "Team verlassen?" })));
  expect(apiMock.post).not.toHaveBeenCalled();
  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(screen.getByTestId("team-leave"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t-1/leave"));
});

// Freigabe „Turnierleitung“ (#2202): nur die Pflege - die Seite zeigt nichts, was der Server dann ablehnt.
test("Nur Pflege (can_edit_team): „Bearbeiten“ und Co-Teams, aber kein Einladen, keine Mitgliederverwaltung, kein Chat", async () => {
  authState.user = { id: "u-grant", username: "freigabe" };
  serve({ ...TEAM, is_member: false, member_ids: ["u-cap"], can_manage: false, can_edit_team: true, join_code: undefined }, { "/teams/t-1/squads": [] });
  renderAt("/teams/t-1");

  expect(await screen.findByTestId("team-edit-open")).toBeInTheDocument();
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/teams/t-1/squads"));
  expect(screen.queryByTestId("team-invite-open")).toBeNull();
  expect(screen.queryByTestId("team-manage-members")).toBeNull();
  expect(screen.queryByTestId("team-chat")).toBeNull();
  expect(apiMock.get).not.toHaveBeenCalledWith("/teams/t-1/chat");
  expect(apiMock.get).not.toHaveBeenCalledWith("/teams/t-1/invite-link");
});

test("Nur Pflege (can_edit_team): die Maske zeigt kein Banner und schickt keins mit", async () => {
  authState.user = { id: "u-grant", username: "freigabe" };
  serve({ ...TEAM, banner_url: "/uploads/alt.webp", is_member: false, member_ids: ["u-cap"], can_manage: false, can_edit_team: true, join_code: undefined }, { "/teams/t-1/squads": [] });
  apiMock.patch.mockReset();
  apiMock.patch.mockResolvedValue({ data: {} });
  renderAt("/teams/t-1");

  fireEvent.click(await screen.findByTestId("team-edit-open"));
  expect(screen.queryByText("Banner")).toBeNull();
  fireEvent.click(screen.getByTestId("team-save"));

  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  expect(apiMock.patch.mock.calls[0][1]).not.toHaveProperty("banner_url");
});

test("Volle Verwaltung (can_manage): die Maske zeigt das Banner und schickt es mit", async () => {
  serve({ ...TEAM, banner_url: "/uploads/alt.webp" }, { "/teams/t-1/squads": [] });
  apiMock.patch.mockReset();
  apiMock.patch.mockResolvedValue({ data: {} });
  renderAt("/teams/t-1");

  fireEvent.click(await screen.findByTestId("team-edit-open"));
  expect(screen.getByText("Banner")).toBeInTheDocument();
  fireEvent.click(screen.getByTestId("team-save"));

  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  expect(apiMock.patch.mock.calls[0][1].banner_url).toBe("/uploads/alt.webp");
});

// Kader unter Mindestgröße (#2202): der Abgang bleibt möglich, die Rückfrage sagt vorher, was er bewirkt.
const LEAGUE_SQUADS = [{ id: "s-1", name: "Rocket A", member_ids: ["u-3", "u-co"], league_requirement: { min_size: 2, title: "Staffel A" } }];

test("Team verlassen: die Rückfrage warnt, wenn ein Liga-Kader dadurch zu klein wird", async () => {
  authState.user = { id: "u-3", username: "lunabyte" };
  serve({ ...TEAM, can_manage: false }, { "/teams/t-1/squads": LEAGUE_SQUADS });
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  confirmMock.mockResolvedValueOnce(true);
  renderAt("/teams/t-1");

  fireEvent.click(await screen.findByTestId("team-leave"));

  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t-1/leave"));
  expect(confirmMock.mock.calls[0][0].description).toContain("„Rocket A“ unter den Mindestkader (Staffel A): noch 1 von mindestens 2 Spielern");
});

test("Mitglied entfernen: die Rückfrage warnt ebenso", async () => {
  serve({ ...TEAM, can_remove_members: true }, { "/teams/t-1/squads": LEAGUE_SQUADS });
  apiMock.delete.mockResolvedValue({ data: { ok: true } });
  confirmMock.mockResolvedValueOnce(true);
  renderAt("/teams/t-1");

  fireEvent.click(await screen.findByTestId("team-kick-u-3"));

  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/teams/t-1/members/u-3"));
  expect(confirmMock.mock.calls[0][0].description).toContain("noch 1 von mindestens 2 Spielern");
});

test("Lädt die Co-Team-Liste nicht, kommt die Rückfrage trotzdem - ohne Warnung", async () => {
  authState.user = { id: "u-3", username: "lunabyte" };
  serve({ ...TEAM, can_manage: false }, { "/teams/t-1/squads": new Error("kaputt") });
  confirmMock.mockResolvedValueOnce(false);
  renderAt("/teams/t-1");

  fireEvent.click(await screen.findByTestId("team-leave"));

  await waitFor(() => expect(confirmMock).toHaveBeenCalled());
  expect(confirmMock.mock.calls[0][0].description).not.toContain("Mindestkader");
});

// Verwaistes Team (#2128, TM6): Club-Admins sehen Rollen und Übergabe, wie es der Server erlaubt.
test("Club-Admin: Rollen und Übergabe auch ohne eigene Teamleitung; Turnierleitung ohne das Recht nicht", async () => {
  authState.user = { id: "u-adm", username: "vorstand" };
  serve({ ...TEAM, can_manage: true, can_remove_members: true, can_dissolve: true, can_change_roles: true });
  const { unmount } = renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-transfer-u-co")).toBeInTheDocument();
  expect(screen.getByTestId("team-demote-u-co")).toBeInTheDocument();
  expect(screen.getByTestId("team-promote-u-3")).toBeInTheDocument();
  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(screen.getByTestId("team-transfer-u-co"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ description: expect.stringContaining("bisherige Teamleitung") })));
  unmount();

  serve({ ...TEAM, can_manage: true, can_remove_members: false, can_change_roles: false });
  renderAt("/teams/t-1");
  await screen.findByTestId("team-manage-members");
  expect(screen.queryByTestId("team-transfer-u-co")).toBeNull();
  expect(screen.queryByTestId("team-promote-u-3")).toBeNull();
});

// „Beitrittscode erneuern“ (#2128, TM10): mit Rückfrage; danach steht der neue Code da.
test("Beitrittscode erneuern fragt nach und zeigt den neuen Code", async () => {
  serve();
  apiMock.post.mockResolvedValue({ data: { join_code: "N3uCode" } });
  renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-invite-open"));
  expect(await screen.findByTestId("team-join-code-value")).toHaveTextContent("Kx7pQ2");
  confirmMock.mockResolvedValueOnce(false);
  fireEvent.click(screen.getByTestId("team-join-code-renew"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledWith(expect.objectContaining({ title: "Neuen Beitrittscode erzeugen?" })));
  expect(apiMock.post).not.toHaveBeenCalled();
  confirmMock.mockResolvedValueOnce(true);
  fireEvent.click(screen.getByTestId("team-join-code-renew"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/teams/t-1/join-code"));
  expect(await screen.findByTestId("team-join-code-value")).toHaveTextContent("N3uCode");
});

// Privat (#2128, TM9): Außenstehende sehen die Teamseite nicht - das Blatt verspricht nichts, was dort nicht geht.
test("Einladen im privaten Team: der Hinweis zum Beitrittscode sagt, was geht", async () => {
  serve({ ...TEAM, is_public: false });
  const { unmount } = renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-invite-open"));
  expect(await screen.findByTestId("team-join-code-hint")).toHaveTextContent("Das Team ist privat");
  unmount();

  serve();
  renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-invite-open"));
  expect(await screen.findByTestId("team-join-code-hint")).toHaveTextContent("Falls der Link nicht geht");
});

test("alter Link zu einem privaten Team: kein Verweis auf „Team beitreten“", async () => {
  authState.user = { id: "u-9", username: "kiwikomet" };
  const missing = Object.assign(new Error("404"), { response: { status: 404 } });
  serve(TEAM, { "/teams/t-1": missing, "/teams/t-1/invite-link/check": missing });
  renderAt("/teams/t-1?einladung=AltesToken");
  const card = await screen.findByTestId("team-join-invalid");
  expect(card).toHaveTextContent("Frag im Team nach einem neuen Link.");
  expect(card).not.toHaveTextContent("Team beitreten");
});

// Schalter „öffentlich/privat“ (#2128, TM9): nur die Teamleitung; der Hinweis sagt, was privat bedeutet.
test("Teamleitung stellt das Team auf privat, der Hinweis nennt die Folgen; Co-Leitung sieht den Schalter nicht", async () => {
  serve();
  apiMock.patch.mockResolvedValue({ data: {} });
  const { unmount } = renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  const toggle = await screen.findByTestId("team-public-toggle");
  expect(toggle).toBeChecked();
  fireEvent.click(toggle);
  expect(screen.getByTestId("team-public-hint")).toHaveTextContent("nicht in der Teamliste");
  fireEvent.click(screen.getByTestId("team-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/teams/t-1", expect.objectContaining({ is_public: false })));
  unmount();

  apiMock.patch.mockClear();
  authState.user = { id: "u-co", username: "pixelpanther" };
  serve({ ...TEAM, is_public: false });
  renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-private-chip")).toHaveTextContent("Privat");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  await screen.findByTestId("team-edit-sheet");
  expect(screen.queryByTestId("team-public-toggle")).toBeNull();
  fireEvent.click(screen.getByTestId("team-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  expect(apiMock.patch.mock.calls[0][1]).not.toHaveProperty("is_public");
});

// Keine Teamleitung aus einem gelöschten Konto (#2113): „Zur Teamleitung machen“ fehlt dort.
test("gelöschtes Mitglied: kein Knopf „Zur Teamleitung machen“", async () => {
  serve({ ...TEAM, members: [MEMBERS[0], { ...MEMBERS[2], is_gone: true }, MEMBERS[1]] });
  renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-transfer-u-co")).toBeInTheDocument();
  expect(screen.queryByTestId("team-transfer-u-3")).toBeNull();
});

// „Löschen“ nicht neben „Bearbeiten“ (#1274): oben nur Einladen und Bearbeiten; „Team auflösen“ ganz unten im
// Bearbeiten-Blatt, mit einem Satz, was passiert, und erst mit dem richtig eingetippten Teamnamen.
test("oben nur Einladen und Bearbeiten - kein roter Lösch-Knopf", async () => {
  serve();
  renderAt("/teams/t-1");
  await screen.findByTestId("team-header-actions");
  expect(screen.getByTestId("team-invite-open")).toHaveTextContent("Einladen");
  expect(screen.getByTestId("team-edit-open")).toHaveTextContent("Bearbeiten");
  expect(screen.queryByTestId("team-delete")).toBeNull();
  expect(screen.getByTestId("team-header-actions").querySelector(".tls-btn--danger")).toBeNull();
});

test("Auflösen im Bearbeiten-Blatt: falscher Name sperrt, richtiger Name löst auf", async () => {
  serve(TEAM, {
    "/teams/t-1/dissolve-preview": { member_count: 3, chat_messages: 4, withdraw: [{ registration_id: "r-1", tournament_id: "tt-1", title: "Rocket League Herbst-Cup" }], blocked: [], can_dissolve: true },
  });
  apiMock.delete.mockResolvedValue({ data: { ok: true, withdrawn: 1, restore_until: "2099-01-01T00:00:00+00:00" } });
  renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  const sheet = await screen.findByTestId("team-edit-sheet");
  await waitFor(() => expect(screen.getByTestId("team-dissolve-sentence")).toHaveTextContent("Alle 3 Mitglieder verlieren das Team, der Team-Chat mit 4 Nachrichten ist nicht mehr erreichbar und die Anmeldung für „Rocket League Herbst-Cup“ wird zurückgezogen."));
  // Das Auflösen steht nach dem Formular, ganz unten im Blatt.
  const order = [...sheet.querySelectorAll("[data-testid]")].map((node) => node.getAttribute("data-testid"));
  expect(order.indexOf("team-dissolve")).toBeGreaterThan(order.indexOf("team-color-picker"));
  const submit = screen.getByTestId("team-dissolve-submit");
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByTestId("team-dissolve-name"), { target: { value: "Lions" } });
  expect(submit).toBeDisabled();
  fireEvent.change(screen.getByTestId("team-dissolve-name"), { target: { value: "lions rocket" } });
  expect(submit).not.toBeDisabled();
  fireEvent.click(submit);
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/teams/t-1", { params: { confirm: "lions rocket" } }));
});

test("läuft ein Turnier, bleibt Auflösen gesperrt und das Turnier steht da; Co-Leitungen sehen das Auflösen nicht", async () => {
  serve(TEAM, {
    "/teams/t-1/dissolve-preview": { member_count: 3, chat_messages: 0, withdraw: [], blocked: [{ registration_id: "r-9", tournament_id: "tt-9", slug: "liga", title: "Liga live", reason: "Das Turnier läuft gerade – das klärt die Turnierleitung." }], can_dissolve: false },
  });
  const { unmount } = renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  expect(await screen.findByTestId("team-dissolve-blocked")).toHaveTextContent("Liga live");
  fireEvent.change(screen.getByTestId("team-dissolve-name"), { target: { value: "Lions Rocket" } });
  expect(screen.getByTestId("team-dissolve-submit")).toBeDisabled();
  unmount();

  authState.user = { id: "u-co", username: "pixelpanther" };
  serve();
  renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  await screen.findByTestId("team-edit-sheet");
  expect(screen.queryByTestId("team-dissolve")).toBeNull();
});

// Weich aufgelöst (#2128, TM8): alte Links landen nicht im Leeren.
test("aufgelöstes Team: die Seite sagt, was los ist", async () => {
  const gone = Object.assign(new Error("404"), { response: { status: 404, data: { detail: "Lions Rocket wurde aufgelöst." } } });
  serve(TEAM, { "/teams/t-1": gone });
  renderAt("/teams/t-1");
  const missing = await screen.findByTestId("team-missing");
  expect(missing).toHaveTextContent("Team aufgelöst");
  expect(missing).toHaveTextContent("Lions Rocket wurde aufgelöst.");
});

test("ohne Netz oder bei einem Serverfehler: Fehler mit „Nochmal versuchen“ statt ewigem Laden oder „nicht gefunden“ (#983, #1152)", async () => {
  const offline = new Error("Network Error");
  serve(TEAM, { "/teams/t-1": offline });
  renderAt("/teams/t-1");
  const error = await screen.findByTestId("public-error-state");
  expect(error).toHaveAttribute("data-kind", "offline");
  expect(screen.queryByTestId("team-missing")).toBeNull();
  serve(TEAM);
  fireEvent.click(screen.getByTestId("public-error-retry"));
  expect(await screen.findByText("Lions Rocket")).toBeInTheDocument();
  expect(screen.queryByTestId("public-error-state")).toBeNull();
});

test("404 ist „Team nicht gefunden“", async () => {
  serve(TEAM, { "/teams/t-1": Object.assign(new Error("404"), { response: { status: 404 } }) });
  renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-missing")).toBeInTheDocument();
});

// Teamwechsel (#1047): Chat-Entwurf und Anhänge bleiben beim Team, für das sie gedacht waren.
function GoTo({ to }) {
  const navigate = useNavigate();
  return <button type="button" data-testid={`goto-${to}`} onClick={() => navigate(to)}>wechseln</button>;
}

test("Wechsel zu einem anderen Team: der Team-Chat startet ohne Anhänge des vorigen", async () => {
  authState.user = { id: "u-cap", username: "neonfalke" };
  const urlSpies = [vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:vorschau"), vi.spyOn(URL, "revokeObjectURL").mockImplementation(() => {})];
  const other = { ...TEAM, id: "t-2", name: "Lions Valorant", tag: "LVA" };
  apiMock.get.mockImplementation(async (url) => {
    const match = String(url).match(/^\/teams\/(t-[12])(\/.*)?$/);
    if (!match) return { data: {} };
    const [, id, rest = ""] = match;
    if (rest === "") return { data: id === "t-1" ? TEAM : other };
    if (rest === "/overview") return { data: OVERVIEW };
    if (rest === "/chat") return { data: [] };
    if (rest === "/level") throw new Error("kein Level");
    return { data: {} };
  });
  apiMock.post.mockImplementation(async (url) => (url === "/chat-attachments" ? { data: { id: "att-t1", kind: "image" } } : { data: {} }));
  try {
    render(
      <MemoryRouter initialEntries={["/teams/t-1"]}>
        <Routes><Route path="/teams/:id" element={<><GoTo to="/teams/t-2" /><TeamsPage /></>} /></Routes>
      </MemoryRouter>,
    );
    await screen.findByTestId("team-chat");
    fireEvent.change(screen.getByTestId("team-chat-attach-input"), { target: { files: [new File(["x"], "bild.png", { type: "image/png" })] } });
    await waitFor(() => expect(screen.getByTestId("chat-attachment-drafts").querySelector('[data-status="ready"]')).not.toBeNull());

    fireEvent.click(screen.getByTestId("goto-/teams/t-2"));
    expect(await screen.findAllByText("Lions Valorant")).not.toHaveLength(0);
    await screen.findByTestId("team-chat");
    expect(screen.queryByTestId("chat-attachment-drafts")).toBeNull();
  } finally {
    urlSpies.forEach((spy) => spy.mockRestore());
    authState.user = null;
  }
});

test("Kontowechsel auf der Teamseite: Einladung und Bearbeiten des vorigen Kontos sind zu", async () => {
  serve();
  const page = () => (
    <MemoryRouter initialEntries={["/teams/t-1"]}>
      <Routes><Route path="/teams/:id" element={<TeamsPage />} /></Routes>
    </MemoryRouter>
  );
  const view = render(page());
  fireEvent.click(await screen.findByTestId("team-invite-open"));
  expect(await screen.findByTestId("team-invite-sheet")).toBeInTheDocument();

  authState.user = { id: "u-3", username: "lunabyte" };
  view.rerender(page());

  await waitFor(() => expect(screen.queryByTestId("team-invite-sheet")).toBeNull());
});

test("die Anmeldung lädt erst nach der Seite: kein zweiter Aufbau der Teamseite", async () => {
  authState.user = undefined;
  serve();
  const page = () => (
    <MemoryRouter initialEntries={["/teams/t-1"]}>
      <Routes><Route path="/teams/:id" element={<TeamsPage />} /></Routes>
    </MemoryRouter>
  );
  const view = render(page());
  const upcoming = await screen.findByTestId("team-upcoming");
  const loads = apiMock.get.mock.calls.filter(([url]) => url === "/teams/t-1").length;

  authState.user = { id: "u-cap", username: "neonfalke" };
  view.rerender(page());

  expect(await screen.findByTestId("team-chat")).toBeInTheDocument();
  expect(upcoming.isConnected).toBe(true);
  expect(apiMock.get.mock.calls.filter(([url]) => url === "/teams/t-1")).toHaveLength(loads);
});

// Verwaltung nur mit bestätigter Zwei-Faktor-Anmeldung (#1479): was eine Admin-Rolle am fremden Team darf, sagt der
// Server (`can_manage`, `can_remove_members`, `can_dissolve`). Fehlt nur die Zwei-Faktor-Anmeldung, steht statt der
// Knöpfe „2FA einrichten“ da - mit dem Weg zurück zum Team.
const FOREIGN = { ...TEAM, is_member: false, can_manage: false, can_remove_members: false, can_dissolve: false, admin_needs_second_factor: false };

describe("Admin-Rollen am fremden Team (#1479)", () => {
  afterEach(() => { authState.isAdmin = false; });

  test("Club-Admin ohne Zwei-Faktor: keine Verwaltungs-Knöpfe, dafür „2FA einrichten“", async () => {
    authState.user = { id: "u-admin", username: "clubadmin", role: "club_admin", mfa_enabled: true, auth_mfa_verified: false };
    authState.isAdmin = true;
    serve({ ...FOREIGN, admin_needs_second_factor: true });
    renderAt("/teams/t-1");
    const hint = await screen.findByTestId("team-mfa-setup");
    expect(hint).toHaveTextContent("2FA einrichten");
    expect(hint).toHaveAttribute("href", "/einstellungen/konto?mfa=required&next=%2Fteams%2Ft-1");
    expect(screen.queryByTestId("team-edit-open")).toBeNull();
    expect(screen.queryByTestId("team-invite-open")).toBeNull();
    expect(screen.queryByTestId("team-manage-members")).toBeNull();
  });

  test("Club-Admin mit Zwei-Faktor: Bearbeiten, Mitglieder entfernen und Auflösen - kein Hinweis", async () => {
    authState.user = { id: "u-admin", username: "clubadmin", role: "club_admin", mfa_enabled: true, auth_mfa_verified: true };
    authState.isAdmin = true;
    serve({ ...FOREIGN, can_manage: true, can_remove_members: true, can_dissolve: true }, {
      "/teams/t-1/dissolve-preview": { member_count: 3, chat_messages: 0, withdraw: [], blocked: [], can_dissolve: true },
    });
    renderAt("/teams/t-1");
    expect(await screen.findByTestId("team-edit-open")).toBeInTheDocument();
    expect(screen.queryByTestId("team-mfa-setup")).toBeNull();
    expect(screen.getByTestId("team-kick-u-3")).toBeInTheDocument();
    fireEvent.click(screen.getByTestId("team-edit-open"));
    expect(await screen.findByTestId("team-dissolve")).toBeInTheDocument();
  });

  test("Turnierleitung mit Zwei-Faktor: bearbeiten ja, Mitglieder entfernen und Auflösen nicht", async () => {
    authState.user = { id: "u-lead", username: "turnierleitung", role: "tournament_admin", mfa_enabled: true, auth_mfa_verified: true };
    authState.isAdmin = true;
    serve({ ...FOREIGN, can_manage: true });
    renderAt("/teams/t-1");
    fireEvent.click(await screen.findByTestId("team-edit-open"));
    await screen.findByTestId("team-edit-sheet");
    expect(screen.queryByTestId("team-kick-u-3")).toBeNull();
    expect(screen.queryByTestId("team-dissolve")).toBeNull();
  });

  test("Besucher und Spieler: keine Knöpfe und kein Hinweis", async () => {
    authState.user = { id: "u-9", username: "kiwikomet", role: "player" };
    serve(FOREIGN);
    renderAt("/teams/t-1");
    await screen.findByTestId("team-header-actions");
    expect(screen.queryByTestId("team-edit-open")).toBeNull();
    expect(screen.queryByTestId("team-mfa-setup")).toBeNull();
  });
});

// Team-Liste (#984): „KEINE TEAMS“ nur nach einer erfolgreichen, leeren Antwort - nie beim Laden oder nach einem Fehler.
function renderList() {
  return render(
    <MemoryRouter initialEntries={["/teams"]}>
      <Routes>
        <Route path="/teams" element={<TeamsPage />} />
      </Routes>
    </MemoryRouter>
  );
}

const serverError = () => Object.assign(new Error("boom"), { response: { status: 500, data: {} } });

test("Team-Liste: ein Serverfehler zeigt den Fehler mit „Nochmal versuchen“ statt „KEINE TEAMS“", async () => {
  authState.user = null;
  serve(TEAM, { "/teams?limit=90": serverError(), "/teams/levels": { levels: {}, crowns: {} } });
  renderList();
  expect(await screen.findByTestId("public-error-state")).toHaveTextContent("Teams konnten nicht geladen werden");
  expect(screen.queryByText("KEINE TEAMS")).toBeNull();
  serve(TEAM, { "/teams?limit=90": [TEAM], "/teams/levels": { levels: {}, crowns: {} } });
  fireEvent.click(screen.getByTestId("public-error-retry"));
  expect(await screen.findByTestId("team-card-LRK")).toBeInTheDocument();
});

test("Team-Liste: erfolgreich leer heißt „KEINE TEAMS“; beim Laden steht es nicht da", async () => {
  authState.user = null;
  let release;
  apiMock.get.mockImplementation((url) => (url === "/teams?limit=90"
    ? new Promise((resolve) => { release = () => resolve({ data: [] }); })
    : Promise.resolve({ data: { levels: {}, crowns: {} } })));
  renderList();
  expect(screen.queryByText("KEINE TEAMS")).toBeNull();
  await waitFor(() => expect(release).toBeTypeOf("function"));
  await act(async () => release());
  expect(await screen.findByText("KEINE TEAMS")).toBeInTheDocument();
});

test("Team-Liste: ohne Level bleiben die Teams stehen; ein gescheitertes Nachladen lässt die Liste stehen", async () => {
  authState.user = null;
  serve(TEAM, { "/teams?limit=90": [TEAM], "/teams/levels": serverError() });
  renderList();
  expect(await screen.findByTestId("team-card-LRK")).toBeInTheDocument();
  serve(TEAM, { "/teams?limit=90": serverError() });
  await act(async () => { await invalidation.reload(); });
  expect(screen.getByTestId("team-card-LRK")).toBeInTheDocument();
  expect(screen.getByTestId("load-stale")).toBeInTheDocument();
});

test("Team-Seite: ein gescheitertes Nachladen lässt das Team stehen und sagt es (#983)", async () => {
  serve(TEAM);
  renderAt("/teams/t-1");
  expect(await screen.findByText("Lions Rocket")).toBeInTheDocument();
  serve(TEAM, { "/teams/t-1": serverError() });
  await act(async () => { await invalidation.reload(); });
  expect(screen.getByText("Lions Rocket")).toBeInTheDocument();
  expect(screen.getByTestId("load-stale")).toBeInTheDocument();
  expect(screen.queryByTestId("public-error-state")).toBeNull();
});

// Nach Codex-Prüfung: Level und Übersicht sind Zusatzdaten - sie halten weder die Liste noch die Team-Seite auf, und
// ein Ausfall zeigt sich nur an ihrem Bereich.
function pending() {
  let resolve;
  let reject;
  const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
  return { promise, resolve, reject };
}

test("Team-Liste: die Teams stehen sofort, die Level kommen nach; ein Level-Fehler bleibt im Level-Bereich", async () => {
  authState.user = null;
  const levels = pending();
  apiMock.get.mockImplementation((url) => (url === "/teams/levels" ? levels.promise : Promise.resolve({ data: [TEAM] })));
  renderList();
  expect(await screen.findByTestId("team-card-LRK")).toBeInTheDocument();
  expect(screen.queryByTestId("team-level-chip-LRK")).toBeNull();
  await act(async () => levels.reject(serverError()));
  expect(screen.getByTestId("team-card-LRK")).toBeInTheDocument();
  expect(screen.getByTestId("teams-levels-error")).toBeInTheDocument();
  expect(screen.queryByTestId("public-error-state")).toBeNull();
});

test("Team-Liste: Level kommen nach und erscheinen an der Karte", async () => {
  authState.user = null;
  const levels = pending();
  apiMock.get.mockImplementation((url) => (url === "/teams/levels" ? levels.promise : Promise.resolve({ data: [TEAM] })));
  renderList();
  await screen.findByTestId("team-card-LRK");
  await act(async () => levels.resolve({ data: { levels: { "t-1": { level: 3, points: 120 } }, crowns: {} } }));
  expect(await screen.findByTestId("team-level-chip-LRK")).toHaveTextContent("LVL 3");
});

test("Team-Seite: das Team steht sofort, Level und Übersicht laden unabhängig; Ausfälle nur an ihrem Bereich", async () => {
  const level = pending();
  const overview = pending();
  apiMock.get.mockImplementation((url) => {
    if (url === "/teams/t-1") return Promise.resolve({ data: TEAM });
    if (url === "/teams/t-1/level") return level.promise;
    if (url === "/teams/t-1/overview") return overview.promise;
    return Promise.resolve({ data: [] });
  });
  renderAt("/teams/t-1");
  expect(await screen.findByText("Lions Rocket")).toBeInTheDocument();
  await act(async () => overview.reject(serverError()));
  expect(screen.getByTestId("team-overview-error")).toBeInTheDocument();
  await act(async () => level.resolve({ data: { level: 4, points: 200, achievements: [] } }));
  expect(await screen.findByTestId("team-level-panel")).toBeInTheDocument();
  expect(screen.queryByTestId("team-level-error")).toBeNull();
  expect(screen.queryByTestId("public-error-state")).toBeNull();
});

// Trophäen (#2425): eigener Reiter mit Vitrine und Filtern, bis zu drei Embleme neben dem Teamnamen, Rankingbanner zum Kopieren.
const EMBLEM = {
  id: "aw-emb", kind: "emblem", rank: 1, rank_label: "1. Platz", date: "2026-11-09", game: { name: "Probe Shooter" },
  tournament: { id: "s-1", slug: "probe-a", title: "Probe-Liga · Season 1" }, league: { division_label: "Liga 1", staffel: "A" },
  reward: { id: "aw-emb", kind: "emblem", kind_label: "Emblem", name: "Meister-Emblem", art: { season: "Season 1", place: "1. Platz", metal: "gold" } },
};
const CUP = { id: "aw-cup", kind: "trophy", rank: 2, rank_label: "2. Platz", date: "2025-05-03", game: { name: "Rennspiel" },
  tournament: { id: "tt-9", slug: "fruehjahrs-cup", title: "Frühjahrs-Cup" }, reward: null };
const BANNERS = [{ key: "s1:sq-1", league: "Probe-Liga", season: "Season 1", division: "Liga 1", staffel: "A", name: "Lions Rocket · A",
  image_url: "/api/leagues/probe-liga/season-1/teams/sq-1/banner.png", page_url: "/liga/probe-liga/season-1" }];

test("Trophäen: eigener Reiter, Embleme neben dem Namen, die Teamleitung wählt bis zu drei", async () => {
  serve({ ...TEAM, awards: [EMBLEM, CUP], featured_emblems: [EMBLEM] });
  apiMock.put.mockResolvedValue({ data: { ok: true, featured_emblems: [] } });
  renderAt("/teams/t-1");
  expect(await screen.findByTestId("team-featured-emblems")).toHaveAttribute("aria-label", "Embleme: Meister-Emblem");
  expect(screen.getByTestId("team-tab-trophies")).toHaveTextContent("Trophäen (2)");
  expect(screen.queryByTestId("team-trophies")).toBeNull();
  fireEvent.click(screen.getByTestId("team-tab-trophies"));
  expect(screen.getByTestId("team-trophies")).toHaveTextContent("Frühjahrs-Cup");
  // Die Übersicht ist nur versteckt, nicht ausgehängt.
  expect(screen.getByTestId("team-overview")).toHaveClass("hidden");
  expect(screen.getByTestId("trophy-emblem-aw-emb")).toHaveTextContent("Emblem 1 ✓");
  fireEvent.click(screen.getByTestId("trophy-emblem-aw-emb"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/teams/t-1/awards/emblems", { award_ids: [] }));
});

test("Trophäen für Gäste: Reiter nur mit Inhalt, ohne Auswahl; über ?tab=trophaeen direkt", async () => {
  authState.user = null;
  serve({ ...TEAM, can_manage: false, is_member: false, awards: [CUP] });
  const { unmount } = renderAt("/teams/t-1?tab=trophaeen");
  expect(await screen.findByTestId("team-trophies")).toHaveTextContent("2. Platz");
  expect(screen.queryByTestId("trophy-banner-aw-cup")).toBeNull();
  unmount();
  serve({ ...TEAM, can_manage: false, is_member: false, awards: [] });
  renderAt("/teams/t-1?tab=trophaeen");
  expect(await screen.findByTestId("team-upcoming")).toBeInTheDocument();
  expect(screen.queryByTestId("team-tabs")).toBeNull();
});

test("Rankingbanner: Vorschau und „Rankingbanner kopieren“ mit der vollen Adresse", async () => {
  const writeText = vi.fn().mockResolvedValue();
  Object.defineProperty(window.navigator, "clipboard", { value: { writeText }, configurable: true });
  serve({ ...TEAM, rank_banners: BANNERS });
  renderAt("/teams/t-1");
  const box = await screen.findByTestId("team-rank-banners");
  expect(box).toHaveTextContent("Probe-Liga · Season 1");
  expect(within(box).getByRole("img")).toHaveAttribute("src", `${window.location.origin}/api/leagues/probe-liga/season-1/teams/sq-1/banner.png`);
  fireEvent.click(screen.getByTestId("team-rank-banners-s1:sq-1-copy-button"));
  await waitFor(() => expect(writeText).toHaveBeenCalledWith(`${window.location.origin}/api/leagues/probe-liga/season-1/teams/sq-1/banner.png`));
  expect(await screen.findByText("Kopiert")).toBeInTheDocument();
});

test("Reiter aus der Adresse wie im Profil; #chat führt immer in die Übersicht", () => {
  expect(["?tab=trophaeen", "?tab=trophies", "?tab=awards"].map((search) => teamTabFrom(search))).toEqual(["trophies", "trophies", "trophies"]);
  expect(teamTabFrom("?tab=unbekannt")).toBe("overview");
  expect(teamTabFrom("?tab=trophaeen", "#chat")).toBe("overview");
  expect(teamTabFrom("", "")).toBe("overview");
});

test("Reiterwechsel: ein ungesendeter Entwurf im Team-Chat bleibt stehen", async () => {
  serve({ ...TEAM, awards: [CUP] });
  renderAt("/teams/t-1");
  await screen.findByTestId("team-chat");
  const box = screen.getByPlaceholderText("Nachricht schreiben, mit @username erwähnen...");
  fireEvent.change(box, { target: { value: "Training heute um acht?" } });
  fireEvent.click(screen.getByTestId("team-tab-trophies"));
  expect(screen.getByTestId("team-overview")).toHaveClass("hidden");
  fireEvent.click(screen.getByTestId("team-tab-overview"));
  expect(screen.getByTestId("team-overview")).not.toHaveClass("hidden");
  expect(screen.getByPlaceholderText("Nachricht schreiben, mit @username erwähnen...")).toHaveValue("Training heute um acht?");
});

test("Link zum Team-Chat (#chat) zeigt die Übersicht, auch mit ?tab=trophaeen", async () => {
  serve({ ...TEAM, awards: [CUP] });
  renderAt("/teams/t-1?tab=trophaeen#chat");
  expect(await screen.findByTestId("team-chat")).toBeVisible();
  expect(screen.queryByTestId("team-trophies")).toBeNull();
});

test("Embleme: ein Doppelklick speichert nur einmal", async () => {
  serve({ ...TEAM, awards: [EMBLEM, CUP], featured_emblems: [] });
  let finish;
  apiMock.put.mockImplementation(() => new Promise((resolve) => { finish = resolve; }));
  renderAt("/teams/t-1?tab=trophaeen");
  const button = await screen.findByTestId("trophy-emblem-aw-emb");
  fireEvent.click(button);
  fireEvent.click(button);
  expect(apiMock.put).toHaveBeenCalledTimes(1);
  await waitFor(() => expect(screen.getByTestId("trophy-emblem-aw-emb")).toBeDisabled());
  await act(async () => finish({ data: { ok: true, featured_emblems: [EMBLEM] } }));
  await waitFor(() => expect(screen.getByTestId("trophy-emblem-aw-emb")).not.toBeDisabled());
  expect(apiMock.put).toHaveBeenCalledTimes(1);
});

// Gastteam (#1665): Verein oder Schule speichert dasselbe „Speichern“ wie der Rest des Blatts - nichts geht beim Schließen verloren.
test("Team-Blatt: Gastteam-Angaben speichert das eine „Speichern“ mit, ohne Änderung bleibt es beim Team", async () => {
  authState.user = { id: "u-cap", username: "neonfalke" };
  serve({ ...TEAM, can_edit_guest_team: true,
    guest_team: { kind: null, name: null, school_name_public: false, confirmed: false, pending: false, badge: null } });
  apiMock.patch.mockResolvedValue({ data: {} });
  apiMock.put.mockResolvedValue({ data: { guest_team: { kind: "school", name: "Probeschule Nord" }, guest_badge: null } });
  renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  expect(await screen.findByTestId("team-guest-section")).toBeInTheDocument();
  expect(screen.queryByTestId("team-guest-save")).toBeNull();
  fireEvent.change(screen.getByTestId("team-guest-kind"), { target: { value: "school" } });
  fireEvent.change(screen.getByTestId("team-guest-name"), { target: { value: "Probeschule Nord" } });
  fireEvent.click(screen.getByTestId("team-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/teams/t-1/guest-team",
    { kind: "school", name: "Probeschule Nord", school_name_public: false }));
  expect(apiMock.patch).toHaveBeenCalledWith("/teams/t-1", expect.any(Object));
});

test("Team-Blatt: ohne Liga-Team kein Gastteam-Abschnitt, und unverändert schickt „Speichern“ nichts dorthin", async () => {
  authState.user = { id: "u-cap", username: "neonfalke" };
  serve({ ...TEAM, can_edit_guest_team: false });
  apiMock.patch.mockResolvedValue({ data: {} });
  apiMock.put.mockClear();
  const { unmount } = renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  await screen.findByTestId("team-edit-sheet");
  expect(screen.queryByTestId("team-guest-section")).toBeNull();
  unmount();

  serve({ ...TEAM, can_edit_guest_team: true, guest_team: { kind: "club", name: "SV Probedorf", confirmed: true, pending: false,
    badge: { label: "Gast", org: "SV Probedorf" } } });
  renderAt("/teams/t-1");
  fireEvent.click(await screen.findByTestId("team-edit-open"));
  await screen.findByTestId("team-guest-section");
  fireEvent.click(screen.getByTestId("team-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  expect(apiMock.put).not.toHaveBeenCalled();
});

