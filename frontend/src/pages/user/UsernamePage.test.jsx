import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";

// Benutzername wählen (#2700): vorausgefüllt mit dem Vorschlag, Regel wie beim Registrieren, nach dem Speichern weiter zu
// `next` (nur Pfade dieser Website). Fehler des Servers (vergeben, Wortfilter) stehen beim Feld.

const apiMock = { post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("sonner", () => ({ toast: { success: vi.fn() } }));
const authState = { user: { id: "u1", username: "Loewe4711" }, refresh: vi.fn() };
vi.mock("@/context/AuthContext", () => ({ useAuth: () => authState }));

const { default: UsernamePage } = await import("./UsernamePage");

function renderAt(path) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/benutzername" element={<UsernamePage />} />
        <Route path="/turniere/herbst" element={<div data-testid="ziel">ziel</div>} />
        <Route path="/dashboard" element={<div data-testid="dashboard">dashboard</div>} />
      </Routes>
    </MemoryRouter>,
  );
}

beforeEach(() => {
  apiMock.post.mockReset();
  authState.refresh.mockReset();
});

test("vorausgefüllt mit dem Vorschlag - übernehmen bestätigt ihn und führt weiter", async () => {
  apiMock.post.mockResolvedValue({ data: { username: "Loewe4711", username_chosen: true } });
  renderAt(`/benutzername?next=${encodeURIComponent("/turniere/herbst")}`);
  expect(screen.getByTestId("username-choice-input")).toHaveValue("Loewe4711");
  expect(screen.getByTestId("username-choice")).toHaveTextContent("für alle sichtbar, auch wenn dein Profil privat ist");
  // Ändern geht später (Runde 4): kein „Danach steht er fest“ mehr.
  expect(screen.getByTestId("username-choice")).toHaveTextContent("Ändern kannst du ihn später in den Grunddaten, höchstens alle 30 Tage.");
  expect(screen.getByTestId("username-choice")).not.toHaveTextContent("steht er fest");
  await userEvent.click(screen.getByTestId("username-choice-submit"));
  expect(apiMock.post).toHaveBeenCalledWith("/users/me/username", { username: "Loewe4711" });
  expect(await screen.findByTestId("ziel")).toBeInTheDocument();
  expect(authState.refresh).toHaveBeenCalled();
});

test("die Regel prüft schon vorher, der Server sagt „vergeben“ - und ein fremdes Ziel gilt nicht", async () => {
  renderAt(`/benutzername?next=${encodeURIComponent("https://example.com/")}`);
  const input = screen.getByTestId("username-choice-input");
  await userEvent.clear(input);
  await userEvent.type(input, "ä ö");
  await userEvent.click(screen.getByTestId("username-choice-submit"));
  expect(apiMock.post).not.toHaveBeenCalled();
  expect(screen.getByTestId("username-choice-error")).toHaveTextContent("Benutzername:");

  apiMock.post.mockRejectedValueOnce({ response: { data: { detail: "Benutzername bereits vergeben" } } });
  await userEvent.clear(input);
  await userEvent.type(input, "Nachtfalke");
  await userEvent.click(screen.getByTestId("username-choice-submit"));
  expect(await screen.findByTestId("username-choice-error")).toHaveTextContent("Benutzername bereits vergeben");

  apiMock.post.mockResolvedValueOnce({ data: { username: "Nachtfalke2" } });
  await userEvent.type(input, "2");
  await userEvent.click(screen.getByTestId("username-choice-submit"));
  await waitFor(() => expect(screen.getByTestId("dashboard")).toBeInTheDocument());
});
