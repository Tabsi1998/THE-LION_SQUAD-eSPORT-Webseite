// Sitzungsablauf nach dem Fix aus #2390: Wer nicht selbst abmeldet, kommt weiter zur Anmeldung mit Rückweg.
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "" }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("sonner", () => ({ toast: { error: vi.fn(), success: vi.fn() } }));

const { AuthProvider, useAuth } = await import("@/context/AuthContext");
const { ProtectedRoute } = await import("./ProtectedRoute");

let auth = null;
let navigate = null;
function Here() {
  const loc = useLocation();
  auth = useAuth();
  navigate = useNavigate();
  return <div data-testid="here" data-path={`${loc.pathname}${loc.search}`} />;
}

function renderApp(start) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[start]}>
        <Here />
        <Routes>
          <Route path="/" element={<div data-testid="start" />} />
          <Route path="/login" element={<div data-testid="login" />} />
          <Route path="/einstellungen/datenschutz" element={<ProtectedRoute><div data-testid="privat" /></ProtectedRoute>} />
          <Route path="/einstellungen/rechnungen" element={<ProtectedRoute><div data-testid="rechnungen" /></ProtectedRoute>} />
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}
const path = () => screen.getByTestId("here").dataset.path;
// Unter Last in der CI braucht der Weg mehr als die üblichen 1000 ms - gewartet wird auf das Ergebnis, nicht auf die Zeit.
const WAIT = { timeout: 5000 };
const ME = { data: { id: "u-k", username: "kiesel" }, headers: {} };

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  window.localStorage.clear();
});

test("Seite mit Konto offen, Sitzung läuft ab (refresh -> 401) -> Anmeldung mit Rückweg", async () => {
  apiMock.get.mockResolvedValue(ME);
  renderApp("/einstellungen/datenschutz");
  await screen.findByTestId("privat", {}, WAIT);
  apiMock.get.mockRejectedValue({ response: { status: 401 } });
  await act(async () => { await auth.refresh(); });
  await screen.findByTestId("login", {}, WAIT);
  expect(path()).toBe(`/login?next=${encodeURIComponent("/einstellungen/datenschutz")}`);
});

test("abmelden, neu anmelden, geschützte Seite, Sitzung läuft ab -> Anmeldung mit Rückweg (Merker zurückgesetzt)", async () => {
  apiMock.get.mockResolvedValue(ME);
  renderApp("/einstellungen/datenschutz");
  await screen.findByTestId("privat", {}, WAIT);
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  await act(async () => { if (await auth.logout()) navigate("/"); });
  await screen.findByTestId("start", {}, WAIT);
  expect(auth.signOutTo).toBe("/");
  apiMock.post.mockResolvedValue({ data: { id: "u-k", username: "kiesel" } });
  await act(async () => { await auth.login("a@b.c", "x"); });
  await waitFor(() => expect(auth.signOutTo).toBeNull(), WAIT);
  await act(async () => { navigate("/einstellungen/rechnungen"); });
  await screen.findByTestId("rechnungen", {}, WAIT);
  apiMock.get.mockRejectedValue({ response: { status: 401 } });
  await act(async () => { await auth.refresh(); });
  await screen.findByTestId("login", {}, WAIT);
  expect(path()).toBe(`/login?next=${encodeURIComponent("/einstellungen/rechnungen")}`);
});

test("Abmelden scheitert am Netz (ohne afterDelete) -> Seite bleibt, kein Merker", async () => {
  apiMock.get.mockResolvedValue(ME);
  renderApp("/einstellungen/datenschutz");
  await screen.findByTestId("privat", {}, WAIT);
  apiMock.post.mockRejectedValue(new Error("Network Error"));
  let ok;
  await act(async () => { ok = await auth.logout(); });
  expect(ok).toBe(false);
  expect(auth.signOutTo).toBeNull();
  expect(screen.getByTestId("privat")).toBeInTheDocument();
});
