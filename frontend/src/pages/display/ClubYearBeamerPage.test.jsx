import { act, fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Vereinsjahr (#1959): Beamer-Ansicht und öffentliche Seite zeigen dieselben Abschnitte wie das Dokument der Verwaltung.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (_e, fallback) => fallback }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/Breadcrumbs", () => ({ Breadcrumbs: () => null }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));

const { default: ClubYearBeamerPage } = await import("./ClubYearBeamerPage");
const { default: ClubYearPage } = await import("@/pages/public/ClubYearPage");

const DOC = {
  year: 2026, title: "Das Vereinsjahr 2026", kicker: "Jahresrückblick · Generalversammlung", meta: "Jahr 2026 · nur Summen, keine Personen",
  intro: "Ein gutes Jahr.\nDanke!", info: "Nur Summen.", filename: "vereinsjahr-2026.pdf",
  sections: [
    { key: "members", title: "Mitglieder", tiles: [{ label: "Neue Mitglieder", value: 24, text: "24", note: "Beginn 2026" }], rows: [] },
    { key: "fastlap", title: "Fast-Lap-Bestzeiten", tiles: [{ label: "Strecken", value: 2, text: "2", note: "" }], rows_title: "Bestzeit je Strecke",
      rows: [{ label: "Probe-Ring", note: "", text: "1:21.500" }] },
    { key: "sponsors", title: "Sponsoren und Partner", tiles: [{ label: "Logo-Einblendungen", value: 900, text: "900", note: "" }], rows: [],
      names: ["Muster AG", "Probe GmbH"] },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
});

function renderBeamer() {
  apiMock.get.mockResolvedValue({ data: { document: DOC } });
  return render(<MemoryRouter initialEntries={["/admin/vereinsjahr/beamer?jahr=2026"]}><ClubYearBeamerPage /></MemoryRouter>);
}

test("Beamer: Titel, je Abschnitt eine Folie, Dank am Ende - mit Pfeiltasten und Knöpfen", async () => {
  renderBeamer();
  expect(await screen.findByTestId("beamer-title")).toHaveTextContent("Das Vereinsjahr 2026");
  expect(apiMock.get).toHaveBeenCalledWith("/admin/vereinsjahr", { params: { jahr: "2026" } });
  expect(screen.getByTestId("beamer-position")).toHaveTextContent("1 / 5");
  // Erst die Tasten-Zuhörer (useEffect) abwarten, sonst geht die erste Taste unter hoher Last verloren.
  await act(async () => {});
  fireEvent.keyDown(window, { key: "ArrowRight" });
  expect(screen.getByTestId("beamer-slide-members")).toBeInTheDocument();
  expect(screen.getByTestId("vereinsjahr-tile-members-0")).toHaveTextContent("24");
  fireEvent.click(screen.getByTestId("beamer-next"));
  expect(screen.getByTestId("beamer-slide-fastlap")).toHaveTextContent("1:21.500");
  fireEvent.keyDown(window, { key: "End" });
  expect(screen.getByTestId("beamer-slide-end")).toHaveTextContent("Danke!");
  expect(screen.getByTestId("beamer-next")).toBeDisabled();
  fireEvent.keyDown(window, { key: "Home" });
  expect(screen.getByTestId("beamer-slide-title")).toBeInTheDocument();
  expect(screen.getByTestId("beamer-prev")).toBeDisabled();
});

test("Beamer: ohne Recht oder Fehler ein Hinweis statt einer leeren Folie", async () => {
  apiMock.get.mockRejectedValue(new Error("403"));
  render(<MemoryRouter initialEntries={["/admin/vereinsjahr/beamer"]}><ClubYearBeamerPage /></MemoryRouter>);
  expect(await screen.findByTestId("beamer-error")).toHaveTextContent("Der Rückblick konnte nicht geladen werden.");
});

function renderPublic(year = "2026") {
  return render(
    <MemoryRouter initialEntries={[`/verein/jahr/${year}`]}>
      <Routes><Route path="/verein/jahr/:year" element={<ClubYearPage />} /></Routes>
    </MemoryRouter>,
  );
}

test("öffentliche Seite: dieselben Abschnitte in derselben Reihenfolge", async () => {
  apiMock.get.mockResolvedValue({ data: { document: DOC } });
  renderPublic();
  expect(await screen.findByTestId("vereinsjahr-title")).toHaveTextContent("Das Vereinsjahr 2026");
  expect(apiMock.get).toHaveBeenCalledWith("/vereinsjahr/2026");
  const shown = screen.getAllByTestId(/^vereinsjahr-section-/).map((node) => node.dataset.testid.replace("vereinsjahr-section-", ""));
  expect(shown).toEqual(DOC.sections.map((section) => section.key));
  expect(screen.getByTestId("vereinsjahr-names-sponsors")).toHaveTextContent("Danke an Muster AG, Probe GmbH.");
});

test("öffentliche Seite: nicht freigegeben heißt „Kein Rückblick“", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 404 } });
  renderPublic("2025");
  expect(await screen.findByTestId("vereinsjahr-missing")).toHaveTextContent("Kein Rückblick für dieses Jahr");
});
