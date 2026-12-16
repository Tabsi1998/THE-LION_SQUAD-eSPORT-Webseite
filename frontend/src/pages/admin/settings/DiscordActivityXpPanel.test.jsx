import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Aktivität gibt XP (#2237): Vorgaben laden, Vorschlag zeigen, Zahlen prüfen, Kanäle ohne Wertung und Server ohne XP speichern.

const apiMock = { get: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler" }));
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("sonner", () => ({ toast: toastMock }));

const { DiscordActivityXpPanel, parseIds } = await import("./DiscordActivityXpPanel");

const DEFAULTS = { message_xp: 1, message_cap: 20, message_gap_seconds: 60, voice_xp: 1, voice_minutes: 5, voice_cap: 24 };
const LIMITS = { message_xp: [0, 50], message_cap: [0, 1000], message_gap_seconds: [0, 3600], voice_xp: [0, 50], voice_minutes: [1, 120], voice_cap: [0, 1000] };
const MAIN = "700000000000000001";
const SUB = "700000000000000002";

beforeEach(() => {
  vi.clearAllMocks();
  let stored = { enabled: true, ...DEFAULTS, excluded_channels: [], disabled_guilds: [] };
  const answer = () => ({ data: { ...stored, defaults: DEFAULTS, limits: LIMITS, counting: true,
    guilds: [{ guild_id: MAIN, name: "Haupt", role: "main" }, { guild_id: SUB, name: "Rocket League", role: "sub" }] } });
  apiMock.get.mockImplementation(async () => answer());
  apiMock.put.mockImplementation(async (_url, body) => { stored = { ...stored, ...body }; return answer(); });
});

test("IDs aus Zeilen und Kommas, ohne Doppelte und ohne Wörter", () => {
  expect(parseIds("123\n456, 123 ; archiv")).toEqual(["123", "456"]);
  expect(parseIds("")).toEqual([]);
});

test("zeigt den Vorschlag des Vereins und speichert Kanäle ohne Wertung und Server ohne XP", async () => {
  const user = userEvent.setup();
  render(<DiscordActivityXpPanel />);
  expect(await screen.findByTestId("discord-activity-xp-defaults")).toHaveTextContent("1 XP je Nachricht, höchstens 20 am Tag, 60 Sekunden Abstand");
  expect(screen.getByTestId("discord-activity-xp-defaults")).toHaveTextContent("1 XP je 5 Minuten im Sprachkanal, höchstens 24 am Tag");
  expect(screen.getByTestId("discord-activity-xp-message_cap")).toHaveValue("20");
  await user.type(screen.getByTestId("discord-activity-xp-excluded"), "710000000000000001");
  await user.click(screen.getByTestId(`discord-activity-xp-guild-${SUB}`));
  await user.click(screen.getByTestId("discord-activity-xp-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/settings/discord/activity-xp", expect.objectContaining({
    enabled: true, message_cap: 20, voice_minutes: 5, excluded_channels: ["710000000000000001"], disabled_guilds: [SUB],
  })));
  expect(toastMock.success).toHaveBeenCalledWith("XP-Regeln gespeichert.");
  expect(screen.getByTestId(`discord-activity-xp-guild-${SUB}`)).not.toBeChecked();
  expect(screen.getByTestId(`discord-activity-xp-guild-${MAIN}`)).toBeChecked();
});

test("leeres oder zu großes Feld sperrt das Speichern, „Vorschlag eintragen“ setzt die Vorgaben", async () => {
  const user = userEvent.setup();
  render(<DiscordActivityXpPanel />);
  const cap = await screen.findByTestId("discord-activity-xp-voice_cap");
  await user.clear(cap);
  expect(screen.getByTestId("discord-activity-xp-save")).toBeDisabled();
  expect(screen.getByTestId("discord-activity-xp-invalid")).toBeInTheDocument();
  await user.type(cap, "5000");
  expect(screen.getByTestId("discord-activity-xp-save")).toBeDisabled();
  await user.click(screen.getByTestId("discord-activity-xp-defaults-apply"));
  expect(cap).toHaveValue("24");
  expect(screen.getByTestId("discord-activity-xp-save")).toBeEnabled();
});
