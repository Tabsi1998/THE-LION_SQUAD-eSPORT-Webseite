import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ConfirmDialogProvider } from "@/components/tls/ConfirmDialog";

// Server-Verzeichnis (#624): Hauptserver mit Krone und ohne Aus-Schalter, Unterserver an/aus und „Zum Hauptserver“
// mit Rückfrage, fehlende Rechte in Worten, Prüfen, Einladungslink, Notiz, Test am Unterserver nur mit Bestätigung.

const apiMock = { get: vi.fn(), patch: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler" }));
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("sonner", () => ({ toast: toastMock }));

const { DiscordGuildsPanel, guildStatusText, rolesSyncText } = await import("./DiscordGuildsPanel");

const MAIN = { guild_id: "1", name: "THE LION SQUAD", role: "main", enabled: true, member_count: 120, missing_permissions: [], invite_url: "https://discord.gg/lions", note: "", games: [] };
const SUB = { guild_id: "2", name: "Rocket League", role: "sub", enabled: false, member_count: 30, invite_url: null, note: "",
  missing_permissions: [{ key: "manage_roles", label: "Rollen verwalten", why: "Rollen" }],
  games: [{ id: "g1", name: "Rocket League", inherited: false }, { id: "g2", name: "RL Classic", inherited: true }] };
const GONE = { guild_id: "3", name: "Alter Server", role: "sub", enabled: false, left_at: "2026-10-01T10:00:00Z", missing_permissions: [] };

function renderPanel() {
  return render(<MemoryRouter><ConfirmDialogProvider><DiscordGuildsPanel /></ConfirmDialogProvider></MemoryRouter>);
}

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: { guilds: [MAIN, SUB, GONE], connected: true, bot_invite_url: "https://discord.com/oauth2/authorize?client_id=9" } });
  apiMock.patch.mockResolvedValue({ data: {} });
  apiMock.post.mockImplementation(async (url) => {
    if (url.endsWith("/health")) return { data: { ok: false, checks: [{ key: "present", ok: true, text: "Der Bot ist auf diesem Server." }, { key: "permissions", ok: false, text: "Dem Bot fehlen: „Rollen verwalten“." }] } };
    if (url.endsWith("/invite")) return { data: { ok: true, url: "https://discord.gg/rl" } };
    return { data: { ok: true } };
  });
});

test("Spiele auf diesem Server (#626): eigene und geerbte; der Hauptserver nimmt alle ohne eigenen", async () => {
  renderPanel();
  expect(await screen.findByTestId("discord-guild-2-games")).toHaveTextContent("Rocket League, RL Classic (vom Hauptspiel)");
  expect(screen.getByTestId("discord-guild-2-games").querySelector("a")).toHaveAttribute("href", "/admin/games/g1");
  expect(screen.getByTestId("discord-guild-1-games")).toHaveTextContent("alle Spiele ohne eigenen Server");
  expect(screen.queryByTestId("discord-guild-3-games")).toBeNull();
});

test("Stand in Worten", () => {
  expect(guildStatusText(MAIN)).toBe("Hauptserver · an");
  expect(guildStatusText(SUB)).toBe("Unterserver · aus");
  expect(guildStatusText(GONE)).toBe("Bot nicht mehr auf dem Server");
});

test("Hauptserver ohne Aus-Schalter; Unterserver mit Schalter, fehlenden Rechten und „Zum Hauptserver“ nach Rückfrage", async () => {
  const user = userEvent.setup();
  renderPanel();
  expect(await screen.findByTestId("discord-guild-1")).toHaveTextContent("Hauptserver · an · 120 Mitglieder");
  expect(screen.queryByTestId("discord-guild-1-enabled")).toBeNull();
  expect(screen.getByTestId("discord-guilds-invite-bot").querySelector("a")).toHaveAttribute("href", "https://discord.com/oauth2/authorize?client_id=9");
  expect(screen.getByTestId("discord-guild-2-missing")).toHaveTextContent("„Rollen verwalten“");
  expect(screen.queryByTestId("discord-guild-3-test")).toBeNull();

  await user.click(screen.getByTestId("discord-guild-2-enabled"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/2", { enabled: true }));

  await user.click(screen.getByTestId("discord-guild-2-main"));
  await user.click(await screen.findByRole("button", { name: "Hauptserver" }));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/2", { role: "main" }));
});

test("Prüfen zeigt den Bericht, Einladung erzeugen, Notiz speichern", async () => {
  const user = userEvent.setup();
  renderPanel();
  await user.click(await screen.findByTestId("discord-guild-2-health"));
  expect(await screen.findByTestId("discord-guild-2-report")).toHaveTextContent("Dem Bot fehlen: „Rollen verwalten“.");
  await user.click(screen.getByTestId("discord-guild-2-invite"));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Einladungslink erzeugt."));
  await user.type(screen.getByTestId("discord-guild-2-note"), "Server für Rocket League");
  await user.click(screen.getByTestId("discord-guild-2-note-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/2", { note: "Server für Rocket League" }));
});

test("Test: am Hauptserver sofort, am Unterserver erst nach Bestätigung (Systemkanal ist öffentlich)", async () => {
  const user = userEvent.setup();
  renderPanel();
  await user.click(await screen.findByTestId("discord-guild-1-test"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/settings/discord/guilds/1/test", {}));
  await user.click(screen.getByTestId("discord-guild-2-test"));
  expect(await screen.findByText(/den sehen alle auf diesem Server/)).toBeInTheDocument();
  await user.click(screen.getByRole("button", { name: "Senden" }));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/settings/discord/guilds/2/test", { confirm: true }));
});

test("ohne bekannte Server ein ruhiger Satz", async () => {
  apiMock.get.mockResolvedValue({ data: { guilds: [], connected: false, bot_invite_url: null } });
  renderPanel();
  expect(await screen.findByTestId("discord-guilds-empty")).toHaveTextContent("Noch kein Server bekannt");
  expect(screen.getByTestId("discord-guilds")).toHaveTextContent("nicht verbunden");
});

// Kanäle je Server (#625): ein Unterserver wählt Community, News und Events aus seiner eigenen Kanalliste.
test("Unterserver: Kanäle aus seiner Liste wählen und speichern; der Hauptserver hat hier keine Kanalwahl", async () => {
  const user = userEvent.setup();
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/settings/discord/guilds/2/channels") return { data: { ok: true, channels: [{ id: "200000000000000001", name: "allgemein", can_send: true }, { id: "200000000000000002", name: "regeln", can_send: false }] } };
    return { data: { guilds: [MAIN, { ...SUB, channels: {} }], connected: true, bot_invite_url: null } };
  });
  renderPanel();
  const select = await screen.findByTestId("discord-guild-2-channel-community");
  await waitFor(() => expect(select.querySelectorAll("option")).toHaveLength(3));
  expect(select.querySelector("option[value='200000000000000002']").disabled).toBe(true);
  expect(screen.queryByTestId("discord-guild-1-channels")).toBeNull();
  expect(screen.getByTestId("discord-guild-2-channels")).toHaveTextContent("nur am Hauptserver");
  await user.selectOptions(select, "200000000000000001");
  await user.click(screen.getByTestId("discord-guild-2-channels-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/2", { channels: { community: "200000000000000001", news: "", events: "" } }));
});

// Rollen je Server (#629): Stand in Worten, was fehlt, Schalter „Fehlende Rollen anlegen“ - nur, wo abgeglichen wird.
test("Rollen je Server: Stand, Fehlendes und der Schalter zum Anlegen", async () => {
  expect(rolesSyncText(null)).toContain("noch kein Abgleich");
  expect(rolesSyncText({ at: "2026-10-05T10:00:00Z", changes: 3, limited: true, created: ["CoD-Spieler"] })).toMatch(/^zuletzt .* · 3 Änderungen · Rest im nächsten Lauf · angelegt: CoD-Spieler$/);
  const main = { ...MAIN, roles_sync: { at: "2026-10-05T10:00:00Z", changes: 2, missing: ["Turnierleitung"], missing_games: ["CoD-Spieler"], error: "403 Missing Permissions" } };
  const sub = { ...SUB, enabled: true, create_roles: true };
  apiMock.get.mockResolvedValue({ data: { guilds: [main, sub, GONE], connected: true } });
  const user = userEvent.setup();
  renderPanel();
  expect(await screen.findByTestId("discord-guild-1-roles-missing")).toHaveTextContent("Fehlt im Discord: „Turnierleitung“");
  expect(screen.getByTestId("discord-guild-1-roles-games")).toHaveTextContent("„CoD-Spieler“ – nur nötig, wenn ihr sie hier wollt");
  expect(screen.getByTestId("discord-guild-1-roles-error")).toHaveTextContent("Missing Permissions");
  expect(screen.getByTestId("discord-guild-2-create-roles")).toBeChecked();
  expect(screen.queryByTestId("discord-guild-3-roles")).toBeNull();
  await user.click(screen.getByTestId("discord-guild-1-create-roles"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/1", { create_roles: true }));
});

test("ausgeschalteter Unterserver: kein Rollenabgleich, also kein Rollen-Kasten", async () => {
  renderPanel();
  expect(await screen.findByTestId("discord-guild-1-roles")).toBeInTheDocument();
  expect(screen.queryByTestId("discord-guild-2-roles")).toBeNull();
});

// Löwenrang als Rolle (#2233): Schalter nur am Unterserver, Hinweis ohne Rollen-Icons.
test("Löwenrang-Rollen: Schalter je Unterserver, keiner am Hauptserver", async () => {
  const sub = { ...SUB, enabled: true, roles_sync: { at: "2026-10-05T10:00:00Z", changes: 0, rank_roles: { icons: false, missing: [] } } };
  apiMock.get.mockResolvedValue({ data: { guilds: [MAIN, sub], connected: true } });
  const user = userEvent.setup();
  renderPanel();
  const toggle = await screen.findByTestId("discord-guild-2-rank-roles");
  expect(toggle).not.toBeChecked();
  expect(screen.queryByTestId("discord-guild-1-rank-roles")).toBeNull();
  expect(screen.getByTestId("discord-guild-2-rank-icons")).toHaveTextContent("Boost-Stufe 2");
  await user.click(toggle);
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/2", { rank_roles: true }));
});

// Spiel-Ränge aus den Rangfragen (#2243): Schalter auf jedem Server, auch am Hauptserver, Vorgabe aus.
test("Spiel-Ränge melden: Schalter am Haupt- und Unterserver, schickt nur game_rank_posts", async () => {
  const sub = { ...SUB, enabled: true, game_rank_posts: true };
  apiMock.get.mockResolvedValue({ data: { guilds: [MAIN, sub], connected: true } });
  const user = userEvent.setup();
  renderPanel();
  const main = await screen.findByTestId("discord-guild-1-game-ranks");
  expect(main).not.toBeChecked();
  expect(screen.getByTestId("discord-guild-2-game-ranks")).toBeChecked();
  await user.click(main);
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/1", { game_rank_posts: true }));
});

// Moderations-Protokoll (#2254): Kanal je Server, Arten einzeln an/aus, Hinweis ohne „Audit-Log anzeigen“.
test("Moderations-Protokoll: Kanal wählen, eine Art abschalten, speichern; ohne Audit-Recht ein Hinweis", async () => {
  const events = [{ key: "ban", label: "Bann", on: true }, { key: "message_edit", label: "Bearbeitete Nachrichten", on: true }];
  const sub = { ...SUB, enabled: true, missing_permissions: [{ key: "view_audit_log", label: "Audit-Log anzeigen", why: "Protokoll" }],
    modlog: { channel_id: null, off: [], events } };
  apiMock.get.mockImplementation(async (url) => {
    if (url.endsWith("/channels")) return { data: { ok: true, channels: [{ id: "200000000000000003", name: "mod-log", can_send: true }] } };
    return { data: { guilds: [{ ...MAIN, modlog: { channel_id: null, off: [], events } }, sub], connected: true } };
  });
  const user = userEvent.setup();
  renderPanel();
  const select = await screen.findByTestId("discord-guild-2-modlog-channel");
  expect(screen.getByTestId("discord-guild-2-modlog-audit")).toHaveTextContent("Audit-Log anzeigen");
  expect(screen.queryByTestId("discord-guild-1-modlog-audit")).toBeNull();
  expect(screen.queryByTestId("discord-guild-2-modlog-ban")).toBeNull();
  await waitFor(() => expect(select.querySelectorAll("option")).toHaveLength(2));
  await user.selectOptions(select, "200000000000000003");
  await user.click(screen.getByTestId("discord-guild-2-modlog-message_edit"));
  await user.click(screen.getByTestId("discord-guild-2-modlog-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/2",
    { modlog: { channel_id: "200000000000000003", events: { ban: true, message_edit: false } } }));
  expect(screen.getByTestId("discord-guild-2-modlog")).not.toHaveTextContent("geheim");
});

test("Begrüßung (#2253): Kanal und DM einschalten, Kanal wählen, Text speichern; Vorschau mit Konto und „an mich senden“", async () => {
  const greeting = { channel: false, dm: false, farewell: false, channel_id: null, text: "Schön, dass du da bist, {user}!", farewell_text: "{name} hat {server} verlassen.",
    custom_text: false, custom_farewell: false, default_text: "Schön, dass du da bist, {user}!", default_farewell: "{name} hat {server} verlassen.", max_length: 1000 };
  apiMock.get.mockImplementation(async (url) => {
    if (url.endsWith("/channels")) return { data: { ok: true, channels: [{ id: "200000000000000004", name: "willkommen", can_send: true }] } };
    return { data: { guilds: [{ ...MAIN, greeting }, { ...SUB, enabled: true, greeting }], connected: true } };
  });
  apiMock.post.mockImplementation(async (url) => {
    if (url.endsWith("/greeting/preview")) return { data: { embed: { title: "Willkommen, Paula!", description: "Hallo", fields: [{ name: "So geht's los", value: "Löwenrang **Goldmähne**" }] }, buttons: [] } };
    return { data: { ok: true } };
  });
  const user = userEvent.setup();
  renderPanel();
  await screen.findByTestId("discord-guild-1-greeting");
  expect(screen.queryByTestId("discord-guild-1-greeting-save")).toBeNull();
  await user.click(screen.getByTestId("discord-guild-1-greeting-channel"));
  expect(screen.getByTestId("discord-guild-1-greeting-needs-channel")).toBeInTheDocument();
  expect(screen.getByTestId("discord-guild-1-greeting-save")).toBeDisabled();
  const select = screen.getByTestId("discord-guild-1-greeting-channel-id");
  await waitFor(() => expect(select.querySelectorAll("option")).toHaveLength(2));
  await user.selectOptions(select, "200000000000000004");
  await user.click(screen.getByTestId("discord-guild-1-greeting-dm"));
  await user.type(screen.getByTestId("discord-guild-1-greeting-text"), "Servus");
  await user.click(screen.getByTestId("discord-guild-1-greeting-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/settings/discord/guilds/1",
    { greeting: { channel: true, dm: true, farewell: false, channel_id: "200000000000000004", text: "Servus", farewell_text: "" } }));

  await user.click(screen.getByTestId("discord-guild-1-greeting-preview-linked"));
  expect(apiMock.post).toHaveBeenCalledWith("/settings/discord/guilds/1/greeting/preview", { kind: "welcome", linked: true, text: "Servus" });
  expect(await screen.findByTestId("discord-guild-1-greeting-message")).toHaveTextContent("Willkommen, Paula!");
  await user.click(screen.getByTestId("discord-guild-1-greeting-test"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/settings/discord/guilds/1/greeting/test", { kind: "welcome", text: "Servus" }));
  expect(toastMock.success).toHaveBeenCalledWith("Begrüßung als Direktnachricht an dich gesendet.");
  expect(screen.queryByTestId("discord-guild-3-greeting")).toBeNull();
});

test("Hinweis „Konto verknüpfen“ (#2240): erst mit Kanal der Begrüßung, Senden nach Rückfrage, danach „Erneut senden“", async () => {
  const greeting = { channel: true, dm: false, farewell: false, channel_id: "200000000000000004", text: "Hallo", farewell_text: "Tschüss",
    custom_text: false, custom_farewell: false, max_length: 1000 };
  let pinned = null;
  apiMock.get.mockImplementation(async (url) => {
    if (url.endsWith("/channels")) return { data: { ok: true, channels: [] } };
    return { data: { guilds: [{ ...MAIN, greeting, link_pin: pinned }, { ...SUB, enabled: true }], connected: true } };
  });
  apiMock.post.mockImplementation(async (url) => {
    if (url.endsWith("/link-pin/preview")) return { data: { embed: { title: "🔗 So verknüpfst du dein Konto" }, buttons: [{ label: "Konto verknüpfen", url: "https://example.org/x" }] } };
    if (url.endsWith("/link-pin")) {
      pinned = { channel_id: "200000000000000004", message_id: "9", posted_at: "2026-12-20T18:30:00+00:00", pinned: true };
      return { data: { ok: true, ...pinned } };
    }
    return { data: { ok: true } };
  });
  const user = userEvent.setup();
  renderPanel();
  expect(await screen.findByTestId("discord-guild-1-link-pin-state")).toHaveTextContent("Noch nicht gesendet");
  expect(screen.getByTestId("discord-guild-2-link-pin-state")).toHaveTextContent("Erst unter „Begrüßung“ einen Kanal wählen");
  expect(screen.getByTestId("discord-guild-2-link-pin-post")).toBeDisabled();

  await user.click(screen.getByTestId("discord-guild-1-link-pin-preview"));
  expect(await screen.findByTestId("discord-guild-1-link-pin-message")).toHaveTextContent("So verknüpfst du dein Konto");

  await user.click(screen.getByTestId("discord-guild-1-link-pin-post"));
  await user.click(await screen.findByRole("button", { name: "Senden" }));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/settings/discord/guilds/1/link-pin", { again: false }));
  expect(toastMock.success).toHaveBeenCalledWith("Hinweis gesendet und angepinnt.");
  expect(await screen.findByTestId("discord-guild-1-link-pin-post")).toHaveTextContent("Erneut senden");
  expect(screen.getByTestId("discord-guild-1-link-pin-state")).toHaveTextContent("Angepinnt seit");
});
