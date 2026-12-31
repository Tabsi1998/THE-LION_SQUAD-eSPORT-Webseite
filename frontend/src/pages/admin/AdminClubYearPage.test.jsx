import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// Vereinsjahr (#1959): Jahr wählen, Abschnitte schalten, Einleitung, öffentliche Seite - gespeichert wird nur die Auswahl je Jahr.

const apiMock = { get: vi.fn(), put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));

const { default: AdminClubYearPage } = await import("./AdminClubYearPage");

function view(year = 2026, overrides = {}) {
  return {
    year,
    years: [2026, 2025],
    settings: { intro: "", hidden: ["fastlap"], public: false },
    sections: [
      { key: "members", label: "Mitglieder", available: true },
      { key: "fastlap", label: "Fast-Lap-Bestzeiten", available: true },
      { key: "helpers", label: "Danke an die Helferinnen und Helfer", available: false },
    ],
    document: { title: `Das Vereinsjahr ${year}`, meta: `Jahr ${year}`, filename: `vereinsjahr-${year}.pdf`, sections: [] },
    ...overrides,
  };
}

function renderPage() {
  return render(<MemoryRouter><AdminClubYearPage /></MemoryRouter>);
}

beforeEach(() => {
  vi.clearAllMocks();
  globalThis.URL.createObjectURL = vi.fn(() => "blob:vorschau");
  globalThis.URL.revokeObjectURL = vi.fn();
  apiMock.get.mockImplementation((path, options) => {
    if (path.endsWith("vorschau.png")) return Promise.resolve({ data: new Blob(["png"]) });
    return Promise.resolve({ data: view(options?.params?.jahr || 2026) });
  });
  apiMock.put.mockImplementation((_path, body) => Promise.resolve({ data: { settings: body } }));
});

test("Schalter zeigen, was leer ist, und die Vorschau kommt als Bild", async () => {
  renderPage();
  expect(await screen.findByTestId("vereinsjahr-key-members")).toBeChecked();
  expect(screen.getByTestId("vereinsjahr-key-fastlap")).not.toBeChecked();
  expect(screen.getByTestId("vereinsjahr-empty-helpers")).toHaveTextContent("keine Daten");
  expect(await screen.findByTestId("vereinsjahr-preview")).toHaveAttribute("src", "blob:vorschau");
  expect(screen.getByTestId("vereinsjahr-beamer")).toHaveAttribute("href", "/admin/vereinsjahr/beamer?jahr=2026");
});

test("Speichern schickt nur die Auswahl für das gewählte Jahr", async () => {
  const user = userEvent.setup();
  renderPage();
  await user.click(await screen.findByTestId("vereinsjahr-key-members"));
  await user.click(screen.getByTestId("vereinsjahr-key-fastlap"));
  await user.type(screen.getByTestId("vereinsjahr-intro"), "Danke für das Jahr.");
  await user.click(screen.getByTestId("vereinsjahr-public-toggle"));
  await user.click(screen.getByTestId("vereinsjahr-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledTimes(1));
  expect(apiMock.put).toHaveBeenCalledWith("/admin/vereinsjahr/einstellungen",
    { intro: "Danke für das Jahr.", hidden: ["members"], public: true }, { params: { jahr: 2026 } });
  expect(await screen.findByTestId("vereinsjahr-notice")).toHaveTextContent("Gespeichert.");
});

test("ein anderes Jahr lädt dessen eigene Auswahl", async () => {
  const user = userEvent.setup();
  renderPage();
  await user.selectOptions(await screen.findByTestId("vereinsjahr-year"), "2025");
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr", { params: { jahr: 2025 } }));
  expect(await screen.findByTestId("vereinsjahr-beamer")).toHaveAttribute("href", "/admin/vereinsjahr/beamer?jahr=2025");
});

test("ohne Vereinsverwaltung gibt es keinen Haken für Geldbeträge", async () => {
  apiMock.get.mockImplementation((path, options) => {
    if (path.endsWith("vorschau.png") || path.endsWith("/pdf")) return Promise.resolve({ data: new Blob(["x"]) });
    return Promise.resolve({ data: view(options?.params?.jahr || 2026) });
  });
  const user = userEvent.setup();
  renderPage();
  expect(await screen.findByTestId("vereinsjahr-preview")).toBeInTheDocument();
  expect(screen.queryByTestId("vereinsjahr-money")).toBeNull();
  // PDF und Vorschau fragen gleich an - ohne Geldbeträge.
  expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr/vorschau.png", { params: { jahr: 2026, finanzen: 0 }, responseType: "blob" });
  await user.click(screen.getByTestId("vereinsjahr-pdf"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr/pdf", { params: { jahr: 2026, finanzen: 0 }, responseType: "blob" }));
});

test("der Vorstand nimmt Einnahmen und Ausgaben für einen Aushang aus PDF und Vorschau (#1694)", async () => {
  apiMock.get.mockImplementation((path, options) => {
    if (path.endsWith("vorschau.png") || path.endsWith("/pdf")) return Promise.resolve({ data: new Blob(["x"]) });
    return Promise.resolve({ data: view(options?.params?.jahr || 2026, { finance_pdf: true }) });
  });
  const user = userEvent.setup();
  renderPage();
  const toggle = await screen.findByTestId("vereinsjahr-money-toggle");
  expect(toggle).toBeChecked();
  expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr/vorschau.png", { params: { jahr: 2026 }, responseType: "blob" });
  await user.click(screen.getByTestId("vereinsjahr-pdf"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr/pdf", { params: { jahr: 2026 }, responseType: "blob" }));
  await user.click(toggle);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr/vorschau.png", { params: { jahr: 2026, finanzen: 0 }, responseType: "blob" }));
  await user.click(screen.getByTestId("vereinsjahr-pdf"));
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr/pdf", { params: { jahr: 2026, finanzen: 0 }, responseType: "blob" }));
});

test("Fehler beim Laden steht als Hinweis da", async () => {
  apiMock.get.mockRejectedValue(new Error("weg"));
  renderPage();
  expect(await screen.findByTestId("vereinsjahr-error")).toHaveTextContent("Der Rückblick konnte nicht geladen werden.");
});
