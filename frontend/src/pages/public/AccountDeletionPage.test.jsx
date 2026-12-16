import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Konto löschen (#3110): Lösch-Adresse der Store-Einträge - ohne Anmeldung und ohne Server lesbar, beide Wege, was bleibt.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div data-testid="public-layout">{children}</div> }));
const titleMock = vi.fn();
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: (...args) => titleMock(...args) }));

const { default: AccountDeletionPage } = await import("./AccountDeletionPage");

const renderPage = () => render(<MemoryRouter><AccountDeletionPage /></MemoryRouter>);

beforeEach(() => {
  vi.clearAllMocks();
});

test("liest nichts vom Server und steht nicht im Suchindex", () => {
  renderPage();
  expect(screen.getByRole("heading", { level: 1, name: "Konto löschen" })).toBeInTheDocument();
  expect(apiMock.get).not.toHaveBeenCalled();
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(titleMock).toHaveBeenCalledWith("Konto löschen", expect.any(String), { robots: "noindex, follow" });
});

test("nennt den Weg in der App und auf der Website, mit Link zum Reiter", () => {
  renderPage();
  const app = screen.getByTestId("account-deletion-app");
  expect(app).toHaveTextContent("LionsAPP");
  expect(app).toHaveTextContent(/Einstellungen.*Datenschutz.*Konto löschen/);
  const web = screen.getByTestId("account-deletion-web");
  expect(web).toHaveTextContent(/Einstellungen → Datenschutz → Konto löschen/);
  expect(screen.getByTestId("account-deletion-web-link")).toHaveAttribute("href", "/einstellungen/datenschutz?tab=loeschung");
});

test("sagt, was gelöscht wird, was ohne Namen bleibt und was der Verein aufbewahrt", () => {
  renderPage();
  expect(screen.getByTestId("account-deletion-deleted")).toHaveTextContent("E-Mail-Adresse");
  expect(screen.getByTestId("account-deletion-anonymous")).toHaveTextContent("Turnier-Ergebnisse");
  const kept = screen.getByTestId("account-deletion-kept");
  expect(kept).toHaveTextContent(/Rechnungen und Belege.*sieben Jahre/);
  expect(kept).toHaveTextContent(/Einwilligungen.*drei Jahre/);
});

test("ohne Zugang und für Rückfragen führt der Weg zum Kontaktformular", () => {
  renderPage();
  for (const id of ["account-deletion-no-access", "account-deletion-contact"]) {
    expect(within(screen.getByTestId(id)).getByRole("link", { name: "Kontaktformular" })).toHaveAttribute("href", "/contact");
  }
  expect(within(screen.getByTestId("account-deletion-contact")).getByRole("link", { name: "Datenschutzerklärung" })).toHaveAttribute("href", "/privacy");
});
