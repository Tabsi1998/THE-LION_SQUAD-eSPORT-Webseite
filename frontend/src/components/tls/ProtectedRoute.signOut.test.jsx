import { useLayoutEffect } from "react";
import { act, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";

// Gewollt abmelden auf einer geschützten Seite (#2390): Der Weg zur Startseite ist in React Router ein Übergang und
// kommt nach dem leeren Konto an. Vorher leitete die offene Seite in diesem Augenblick zur Anmeldung
// („/login?next=…“) - nach „Konto löschen“ landete man so ab und zu auf der Anmeldung statt auf der Startseite.
// Echter AuthProvider, echte ProtectedRoute, nur die API ist nachgestellt. Erfundene Daten.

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

function renderApp(start, konto = null) {
  return render(
    <AuthProvider>
      <MemoryRouter initialEntries={[start]}>
        <Here />
        <Routes>
          <Route path="/" element={<div data-testid="start" />} />
          <Route path="/login" element={<div data-testid="login" />} />
          <Route path="/einstellungen/datenschutz" element={<ProtectedRoute><div data-testid="privat" /></ProtectedRoute>} />
          <Route path="/einstellungen/rechnungen" element={<ProtectedRoute><div data-testid="rechnungen" /></ProtectedRoute>} />
          {konto && <Route path="/einstellungen/konto" element={<ProtectedRoute>{konto}</ProtectedRoute>} />}
        </Routes>
      </MemoryRouter>
    </AuthProvider>,
  );
}

async function signedInOn(path) {
  apiMock.get.mockResolvedValue({ data: { id: "u-k", username: "kiesel" }, headers: {} });
  renderApp(path);
  await screen.findByTestId(path.includes("rechnungen") ? "rechnungen" : "privat", {}, WAIT);
}

const path = () => screen.getByTestId("here").dataset.path;
// Unter Last in der CI braucht der Weg mehr als die üblichen 1000 ms - gewartet wird auf das Ergebnis, nicht auf die Zeit.
const WAIT = { timeout: 5000 };

beforeEach(() => {
  apiMock.get.mockReset();
  apiMock.post.mockReset();
  window.localStorage.clear();
});

test("„Konto löschen“: erst der Weg zur Startseite, dann abmelden - es bleibt bei der Startseite", async () => {
  await signedInOn("/einstellungen/datenschutz");
  apiMock.post.mockRejectedValue(new Error("Network Error"));
  // Wie PrivacyAccountPage: Weg zur Startseite (Übergang), gleich danach das Abmelden, das am Netz scheitert.
  await act(async () => {
    navigate("/", { replace: true });
    await auth.logout({ afterDelete: true, to: "/" });
  });
  await screen.findByTestId("start", {}, WAIT);
  expect(path()).toBe("/");
  expect(screen.queryByTestId("login")).toBeNull();
  expect(auth.user).toBeNull();
});

test("Abmelden über das Menü: erst abmelden, dann der Weg - die offene geschützte Seite führt zur Startseite", async () => {
  await signedInOn("/einstellungen/rechnungen");
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  await act(async () => {
    if (await auth.logout()) navigate("/");
  });
  await screen.findByTestId("start", {}, WAIT);
  expect(path()).toBe("/");
});

test("neues Passwort: das Abmelden führt zur Anmeldung", async () => {
  await signedInOn("/einstellungen/datenschutz");
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  await act(async () => {
    await auth.logout({ to: "/login" });
    navigate("/login");
  });
  await screen.findByTestId("login", {}, WAIT);
  expect(path()).toBe("/login");
});

test("abgemeldet eine geschützte Seite öffnen führt wie immer zur Anmeldung mit Rückweg", async () => {
  await signedInOn("/einstellungen/datenschutz");
  apiMock.post.mockResolvedValue({ data: { ok: true } });
  await act(async () => {
    await auth.logout();
    navigate("/");
  });
  await screen.findByTestId("start", {}, WAIT);
  // Später, weiter abgemeldet: eine andere geschützte Seite - die kennt das Abmelden nicht und will die Anmeldung.
  // Der Weg ist in React Router ein Übergang - abwarten, sonst hängt er unter Last.
  await act(async () => {
    navigate("/einstellungen/rechnungen");
  });
  await screen.findByTestId("login", {}, WAIT);
  expect(path()).toBe(`/login?next=${encodeURIComponent("/einstellungen/rechnungen")}`);
});

// Unter Last (der wackelnde CI-Test): Die Seite mit Konto braucht länger als ein Zeitfenster von React (5 ms), die
// Effekte nach dem Zeichnen kommen erst im nächsten. Wird das Abmelden dazwischen fertig, darf sein Ziel nicht verloren
// gehen - vorher setzte der nachgeholte Effekt „Konto da -> Ziel zurücksetzen“ das eben gesetzte Ziel wieder auf leer,
// und die offene Seite leitete zur Anmeldung mit Rückweg. Die Seite hier ist absichtlich langsam und meldet sofort ab.
function KontoLoeschenGleichNachDemZeichnen() {
  const { logout } = useAuth();
  useLayoutEffect(() => {
    const bis = performance.now() + 20;
    while (performance.now() < bis) {
      // langsam wie unter Last
    }
    void logout({ afterDelete: true, to: "/" });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps -- nur einmal, beim ersten Zeichnen mit Konto
  return <div data-testid="konto" />;
}

test("Abmelden, bevor die Effekte nach dem Zeichnen gelaufen sind - es bleibt beim Ziel des Abmeldens", async () => {
  apiMock.get.mockResolvedValue({ data: { id: "u-k", username: "kiesel" }, headers: {} });
  apiMock.post.mockRejectedValue(new Error("Network Error"));
  renderApp("/einstellungen/konto", <KontoLoeschenGleichNachDemZeichnen />);
  await waitFor(() => expect(screen.queryByTestId("start") || screen.queryByTestId("login")).not.toBeNull(), WAIT);
  expect(path()).toBe("/");
  expect(auth.user).toBeNull();
  expect(auth.signOutTo).toBe("/");
});

test("abgelaufene Sitzung ohne Abmelden: die geschützte Seite will die Anmeldung mit Rückweg", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 401 } });
  renderApp("/einstellungen/datenschutz");
  await screen.findByTestId("login", {}, WAIT);
  await waitFor(() => expect(path()).toBe(`/login?next=${encodeURIComponent("/einstellungen/datenschutz")}`), WAIT);
});
