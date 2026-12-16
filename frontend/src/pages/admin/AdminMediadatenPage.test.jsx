import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Mediadaten-Blatt (#1956): Schalter, Social von Hand, Vorschau und PDF - nur Auskunft, gespeichert wird nur die Auswahl.

const apiMock = { get: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));

const { default: AdminMediadatenPage } = await import("./AdminMediadatenPage");

const SETTINGS = { intro: "Ein Verein", hidden: ["games"], social: [{ channel: "Instagram", followers: 1160, day: "2020-01-01" }], contact_role: "Vorstand", contact_email: "" };

function view(overrides = {}) {
  return {
    period: { preset: "jahr", start: "2026-01-01", end: "2026-12-16", presets: {} },
    settings: SETTINGS,
    keys: [
      { key: "kpi:members", label: "Mitglieder", available: true },
      { key: "kpi:discord", label: "Discord-Community", available: false },
      { key: "games", label: "Gespielt wird", available: true },
    ],
    document: { period: "01.01.–16.12.2026", filename: "mediadaten-2026-12-16.pdf" },
    ...overrides,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  globalThis.URL.createObjectURL = vi.fn(() => "blob:vorschau");
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.get.mockImplementation((path) => Promise.resolve(path.endsWith("vorschau.png") ? { data: new Blob(["png"]) } : { data: view() }));
  apiMock.put.mockImplementation((_path, body) => Promise.resolve({ data: { settings: body } }));
});

test("Schalter zeigen, was leer ist, und die Vorschau kommt als Bild", async () => {
  render(<AdminMediadatenPage />);
  expect(await screen.findByTestId("mediadaten-key-kpi:members")).toBeChecked();
  expect(screen.getByTestId("mediadaten-key-games")).not.toBeChecked();
  expect(screen.getByTestId("mediadaten-empty-kpi:discord")).toHaveTextContent("keine Daten");
  expect(screen.getByTestId("mediadaten-social-0-state")).toHaveTextContent("älter als 90 Tage");
  const preview = await screen.findByTestId("mediadaten-preview");
  expect(preview).toHaveAttribute("src", "blob:vorschau");
  expect(apiMock.get).toHaveBeenCalledWith("/admin/mediadaten/vorschau.png", { params: { zeitraum: "jahr" }, responseType: "blob" });
  expect(document.body).not.toHaveTextContent("€");
});

test("Speichern schickt nur die Auswahl, ein anderer Zeitraum lädt neu", async () => {
  const user = userEvent.setup();
  render(<AdminMediadatenPage />);
  await user.click(await screen.findByTestId("mediadaten-key-kpi:members"));
  await user.click(screen.getByTestId("mediadaten-social-add"));
  await user.click(screen.getByTestId("mediadaten-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalled());
  const [path, body] = apiMock.put.mock.calls[0];
  expect(path).toBe("/admin/mediadaten/einstellungen");
  expect(body.hidden).toEqual(["games", "kpi:members"]);
  expect(body.social).toHaveLength(2);
  expect(Object.keys(body).sort()).toEqual(["contact_email", "contact_role", "hidden", "intro", "social"]);
  expect(await screen.findByTestId("mediadaten-notice")).toHaveTextContent("Gespeichert.");

  await user.click(screen.getByTestId("mediadaten-preset-vorjahr"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/mediadaten", { params: { zeitraum: "vorjahr" } }));
});

test("PDF laden holt das Blatt mit demselben Zeitraum", async () => {
  const user = userEvent.setup();
  render(<AdminMediadatenPage />);
  await user.click(await screen.findByTestId("mediadaten-pdf"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/mediadaten/pdf", { params: { zeitraum: "jahr" }, responseType: "blob" }));
});

test("ein Fehler beim Laden steht da", async () => {
  apiMock.get.mockRejectedValue(new Error("weg"));
  render(<AdminMediadatenPage />);
  expect(await screen.findByTestId("mediadaten-error")).toHaveTextContent("konnte nicht geladen werden");
});
