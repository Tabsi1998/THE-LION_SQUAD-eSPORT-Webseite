import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";

// Speziallinks (#1354): die Person kommt aus der Personensuche, die ganze Kontoliste mit E-Mail-Adressen lädt das Feld
// nicht mehr. Ist eine Person gewählt, holt der Server die Adresse selbst aus dem Konto.

const apiMock = { get: vi.fn(), post: vi.fn(), delete: vi.fn() };
vi.mock("@/lib/api", () => ({
  api: apiMock,
  formatRequestError: (_error, fallback) => fallback,
  resolveMediaUrl: (value) => value || "",
}));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));

const { AccessLinksPanel } = await import("./AccessLinksPanel");
const { toast } = await import("sonner");

beforeEach(() => {
  window.localStorage.clear();
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/people/search") return { data: [{ id: "u-3", name: "Pia Pokal", context: "Community" }] };
    return { data: [] };
  });
  apiMock.post.mockResolvedValue({ data: { url: "/tournaments/x?access=abc" } });
  Object.assign(navigator, { clipboard: { writeText: vi.fn().mockResolvedValue() } });
});

test("Person über die Suche binden: der Link geht mit der Kennung, ohne Adresse vom Browser, ohne Kontoliste", async () => {
  render(<AccessLinksPanel targetType="tournament" targetId="t-1" />);
  fireEvent.change(screen.getByTestId("access-link-person-tournament-search"), { target: { value: "pia" } });
  await act(async () => { await new Promise((resolve) => setTimeout(resolve, 260)); });
  fireEvent.click(await screen.findByTestId("access-link-person-tournament-option-u-3"));
  expect(screen.getByText("Der Link gilt nur für dieses Konto; die Adresse kommt aus dem Konto.")).toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /Erstellen/ }));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/access-links", expect.objectContaining({ user_id: "u-3", email: null })));
  expect(apiMock.get.mock.calls.map(([url]) => url)).not.toContain("/users");
});

test("Satz unter der Überschrift in richtigem Deutsch (#2262) - je Ziel", async () => {
  const { accessLinksHint } = await import("./AccessLinksPanel");
  expect(accessLinksHint("tournament")).toBe("Gezielt Zugriff auf ein gesperrtes oder internes Turnier geben.");
  expect(accessLinksHint("event")).toBe("Gezielt Zugriff auf ein gesperrtes oder internes Event geben.");
  expect(accessLinksHint("fastlap")).toBe("Gezielt Zugriff auf eine gesperrte oder interne Fast-Lap geben.");
  expect(accessLinksHint("staffel")).toBe("Gezielt Zugriff auf die Staffel geben, solange sie nicht öffentlich ist.");
});

test("die Liste zeigt Wörter statt Rohwerten (#1377): Stand als Schild, Rechte, Aktionen in Ein- und Mehrzahl", async () => {
  apiMock.get.mockImplementation(async (url) => (url === "/access-links"
    ? { data: [
      { id: "l1", grants: ["view", "register"], use_count: 1, user_id: "u-3", is_active: true },
      { id: "l2", grants: ["view"], use_count: 3, max_uses: 10, is_active: false },
    ] }
    : { data: [] }));
  render(<AccessLinksPanel targetType="tournament" targetId="t-1" allowRegister />);
  const active = await screen.findByTestId("access-link-state-l1");
  expect(active).toHaveTextContent("Aktiv");
  expect(active).toHaveAttribute("data-kind", "joined");
  expect(screen.getByTestId("access-link-state-l2")).toHaveTextContent("Deaktiviert");
  expect(screen.getByText(/Ansehen und Anmelden/)).toBeInTheDocument();
  expect(screen.getByText(/^1 Aktion\b/)).toBeInTheDocument();
  expect(screen.getByText(/3\/10 Aktionen/)).toBeInTheDocument();
  expect(screen.getByText(/nur für ein Konto/)).toBeInTheDocument();
  expect(document.body).not.toHaveTextContent(/\bview\b|\bregister\b|usergebunden/);
});

test("Kopieren scheitert (#2484): die Meldung sagt nicht „kopiert“, der zweite Klick meldet den Fehler", async () => {
  navigator.clipboard.writeText.mockRejectedValue(new Error("NotAllowedError"));
  toast.success.mockReset();
  toast.error.mockReset();
  render(<AccessLinksPanel targetType="tournament" targetId="t-1" />);
  fireEvent.click(screen.getByRole("button", { name: /Erstellen/ }));
  await waitFor(() => expect(toast.success).toHaveBeenCalledWith("Speziallink erstellt - bitte den Link unten kopieren."));
  fireEvent.click(await screen.findByRole("button", { name: /Kopieren/ }));
  await waitFor(() => expect(toast.error).toHaveBeenCalledWith("Kopieren ging nicht - bitte den Link markieren und kopieren."));
  expect(toast.success).not.toHaveBeenCalledWith("Link kopiert.");
});
