import { fireEvent, render, screen } from "@testing-library/react";

// Druck-Einstellungen je Event (#2781, Teil 2): leer heißt „wie beim Event“, Sponsoren-Auswahl nur bei „eigene Auswahl“.

const apiMock = { get: vi.fn(), put: vi.fn(), defaults: { baseURL: "/api" } };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/tls/ImageUpload", () => ({
  ImageUpload: ({ value, onChange, testId }) => (
    <input data-testid={testId} value={value || ""} onChange={(event) => onChange(event.target.value)} />
  ),
}));

const { PrintSettingsPanel, formFromSettings, settingsFromForm } = await import("./PrintSettingsPanel");

const VIEW = {
  settings: { photo_url: null, focus_x: null, focus_y: null, title: null, kicker: null, message: null, cta: null, sponsor_mode: "event", sponsor_ids: [] },
  defaults: { title: "Weberei Cup", kicker: "Mario Kart", message: "Rennen!", cta: "Jetzt anmelden", sponsors: ["Event-Sponsor"] },
  sponsors: [{ id: "s1", name: "Event-Sponsor" }, { id: "s2", name: "Druck-Sponsor" }],
};

beforeEach(() => vi.clearAllMocks());

test("leere Felder zeigen die Event-Angaben als Platzhalter", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  render(<PrintSettingsPanel eventId="e/1" />);
  expect(await screen.findByTestId("print-settings-title")).toHaveAttribute("placeholder", "Weberei Cup");
  expect(apiMock.get).toHaveBeenCalledWith("/exports/events/e%2F1/print/settings");
  expect(screen.getByTestId("print-settings-cta")).toHaveAttribute("placeholder", "Jetzt anmelden");
  expect(screen.getByTestId("print-settings-event-sponsors")).toHaveTextContent("Vom Event: Event-Sponsor");
  expect(screen.queryByTestId("print-settings-sponsors")).not.toBeInTheDocument();
});

test("eigene Texte und Sponsoren speichern", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  apiMock.put.mockImplementation(async (_url, body) => ({ data: { ...VIEW, settings: body } }));
  const onSaved = vi.fn();
  render(<PrintSettingsPanel eventId="e1" onSaved={onSaved} />);
  fireEvent.change(await screen.findByTestId("print-settings-title"), { target: { value: "  Winter-Cup " } });
  fireEvent.change(screen.getByTestId("print-settings-sponsor-mode"), { target: { value: "custom" } });
  fireEvent.click(screen.getByTestId("print-settings-sponsor-s2"));
  fireEvent.click(screen.getByTestId("print-settings-save"));
  await vi.waitFor(() => expect(onSaved).toHaveBeenCalled());
  expect(apiMock.put).toHaveBeenCalledWith("/exports/events/e1/print/settings", expect.objectContaining({
    title: "Winter-Cup", kicker: null, sponsor_mode: "custom", sponsor_ids: ["s2"], photo_url: null, focus_x: null,
  }));
});

test("Fehler beim Speichern bleibt sichtbar", async () => {
  apiMock.get.mockResolvedValue({ data: VIEW });
  apiMock.put.mockRejectedValue(new Error("422"));
  render(<PrintSettingsPanel eventId="e1" />);
  fireEvent.click(await screen.findByTestId("print-settings-save"));
  expect(await screen.findByTestId("print-settings-error")).toHaveTextContent("nicht gespeichert");
});

test("Formular und Einstellungen wandeln sich ineinander um", () => {
  const form = formFromSettings({ ...VIEW.settings, focus_x: 30, sponsor_mode: "none", sponsor_ids: ["s1"] });
  expect(form.focus_x).toBe(30);
  expect(form.title).toBe("");
  // Ohne „eigene Auswahl“ gehen keine Sponsoren mit.
  expect(settingsFromForm(form)).toMatchObject({ focus_x: 30, focus_y: null, sponsor_mode: "none", sponsor_ids: [] });
});
