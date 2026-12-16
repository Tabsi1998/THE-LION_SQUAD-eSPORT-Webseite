import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Vereinsstil an einer Stelle (#2785): laden, Entwurf in der Vorschau, Fehler sperren das Speichern, speichern meldet
// es der Gestaltung (die ihre Vorschauen neu lädt), Standard wiederherstellen nur bei eigener Fassung.

const apiMock = { get: vi.fn(), put: vi.fn(), post: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => String(detail || "Fehler") }));
vi.mock("sonner", () => ({ toast: toastMock }));

const { DiscordClubStylePanel } = await import("./DiscordClubStylePanel");

const CLUB = "THE LION SQUAD - eSPORTS";
const DEFAULT = { accent: "#23AAE1", footer: CLUB, image: "" };
const STYLE = { ...DEFAULT, default: DEFAULT, customized: false, changed: null, footer_max: 200 };

beforeEach(() => {
  vi.clearAllMocks();
  vi.spyOn(window, "confirm").mockReturnValue(true);
  apiMock.get.mockResolvedValue({ data: STYLE });
  apiMock.post.mockImplementation(async (url, body) => ({
    data: {
      embed: { title: "Neue News", color: parseInt(String(body.accent || "#23AAE1").slice(1), 16) || 0, footer: { text: body.footer } },
      errors: body.footer.includes(CLUB) ? [] : [`Die Fußzeile muss den Vereinsnamen exakt enthalten: „${CLUB}“.`],
    },
  }));
  apiMock.put.mockImplementation(async (url, body) => ({ data: { ...STYLE, ...body, customized: true } }));
  apiMock.delete.mockResolvedValue({ data: STYLE });
});

test("zeigt den Stil, prüft den Entwurf in der Vorschau und speichert ihn", async () => {
  const onSaved = vi.fn();
  render(<DiscordClubStylePanel onSaved={onSaved} />);
  const accent = await screen.findByTestId("discord-club-style-accent");
  expect(accent).toHaveValue("#23AAE1");
  expect(screen.getByTestId("discord-club-style-save")).toBeDisabled();
  expect(screen.getByTestId("discord-club-style-reset")).toBeDisabled();

  fireEvent.change(accent, { target: { value: "#112233" } });
  fireEvent.change(screen.getByTestId("discord-club-style-footer"), { target: { value: `${CLUB} · Discord` } });
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/settings/discord/style/preview", { accent: "#112233", footer: `${CLUB} · Discord`, image: "" }));
  expect(await screen.findByTestId("discord-club-style-message")).toBeInTheDocument();
  await waitFor(() => expect(screen.getByTestId("discord-club-style-save")).toBeEnabled());

  fireEvent.click(screen.getByTestId("discord-club-style-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/settings/discord/style", { accent: "#112233", footer: `${CLUB} · Discord`, image: "" }));
  await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));
  expect(toastMock.success).toHaveBeenCalled();
  await waitFor(() => expect(screen.getByTestId("discord-club-style-reset")).toBeEnabled());

  fireEvent.click(screen.getByTestId("discord-club-style-reset"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/settings/discord/style"));
  await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(2));
});

test("ein Fehler im Entwurf steht da und sperrt das Speichern", async () => {
  render(<DiscordClubStylePanel />);
  fireEvent.change(await screen.findByTestId("discord-club-style-footer"), { target: { value: "Die Löwen" } });
  expect(await screen.findByTestId("discord-club-style-errors")).toHaveTextContent("Vereinsnamen exakt");
  expect(screen.getByTestId("discord-club-style-save")).toBeDisabled();
});
