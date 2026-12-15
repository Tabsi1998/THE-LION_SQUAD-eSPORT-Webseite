import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// 403 (#292): die Seite nennt den fehlenden Bereich und wer ihn vergibt.

vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
const authState = { current: null };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState.current }));
const noteLostLion = vi.fn();
vi.mock("@/seasons/secretFinds", () => ({ noteLostLion: (...args) => noteLostLion(...args) }));
const apiPost = vi.fn();
vi.mock("@/lib/api", () => ({ api: { post: (...args) => apiPost(...args) } }));

beforeEach(() => {
  authState.current = null;
  noteLostLion.mockClear();
  apiPost.mockReset();
});

const { ForbiddenPage, NotFoundPage, ServerErrorPage } = await import("./ErrorPages");

// Verlaufen (geheimer Erfolg, #615): der Löwe auf der 404-Seite meldet sich - auf 403 und 500 nicht.
test("auf der 404-Seite zählt ein Klick auf den Löwen, auf anderen Fehlerseiten nicht", () => {
  const { unmount } = render(<MemoryRouter initialEntries={["/gibt-es-nicht"]}><NotFoundPage /></MemoryRouter>);
  fireEvent.click(screen.getByTestId("lion-art-search"));
  expect(noteLostLion).toHaveBeenCalledTimes(1);
  unmount();
  render(<MemoryRouter><ServerErrorPage /></MemoryRouter>);
  fireEvent.click(screen.getByTestId("error-lion"));
  expect(noteLostLion).toHaveBeenCalledTimes(1);
});

// Löwen-Sprung (#3018): nur auf der 404-Seite das Spiel im Rahmen und ein Knopf, der die Suche öffnet.
test("404 zeigt das Mini-Spiel und öffnet die Suche, 500 nicht", () => {
  const opened = vi.fn();
  window.addEventListener("tls:open-search", opened);
  const { unmount } = render(<MemoryRouter initialEntries={["/gibt-es-nicht"]}><NotFoundPage /></MemoryRouter>);
  const frame = screen.getByTestId("error-game-frame");
  expect(frame).toHaveAttribute("src", "/spiel/loewen-sprung.html?eingebettet");
  expect(frame).toHaveAttribute("title", "Mini-Spiel Löwen-Sprung");
  expect(screen.getByTestId("error-home-btn")).toHaveTextContent("Zur Startseite");
  fireEvent.click(screen.getByTestId("error-search-btn"));
  expect(opened).toHaveBeenCalledTimes(1);
  unmount();
  render(<MemoryRouter><ServerErrorPage /></MemoryRouter>);
  expect(screen.queryByTestId("error-game")).toBeNull();
  expect(screen.queryByTestId("error-search-btn")).toBeNull();
  window.removeEventListener("tls:open-search", opened);
});

// Löwen-Sprung, Teil 2 (#3018): Angemeldete melden Runden aus dem Spielrahmen an den Server, Gäste nicht; Nachrichten
// von anderswo zählen nie.
test("404: Runden aus dem Spielrahmen gehen für Angemeldete an den Server und werden gefeiert", async () => {
  authState.current = { user: { id: "u-1" } };
  apiPost.mockImplementation(async (path) => (path.endsWith("/start") ? { data: { token: "1.abc", threshold: 500 } } : { data: { counted: true, newly_awarded: 1 } }));
  const awarded = vi.fn();
  window.addEventListener("tls:achievements-awarded", awarded);
  render(<MemoryRouter initialEntries={["/gibt-es-nicht"]}><NotFoundPage /></MemoryRouter>);
  const source = screen.getByTestId("error-game-frame").contentWindow;
  const send = (data, from = source) => window.dispatchEvent(new window.MessageEvent("message", { data, source: from, origin: window.location.origin }));
  send({ type: "loewen-sprung", event: "start" }, window);
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(apiPost).not.toHaveBeenCalled();
  send({ type: "loewen-sprung", event: "start" });
  send({ type: "loewen-sprung", event: "ende", score: 640, coins: 2, seconds: 45.5 });
  await vi.waitFor(() => expect(awarded).toHaveBeenCalledTimes(1));
  expect(apiPost).toHaveBeenNthCalledWith(1, "/spiel/loewen-sprung/start", {}, { skipInvalidation: true });
  expect(apiPost).toHaveBeenNthCalledWith(2, "/spiel/loewen-sprung/ende", { token: "1.abc", score: 640, coins: 2, seconds: 45.5 }, { skipInvalidation: true });
  window.removeEventListener("tls:achievements-awarded", awarded);
});

test("404 als Gast: das Spiel läuft, gemeldet wird nichts", async () => {
  render(<MemoryRouter initialEntries={["/gibt-es-nicht"]}><NotFoundPage /></MemoryRouter>);
  const source = screen.getByTestId("error-game-frame").contentWindow;
  window.dispatchEvent(new window.MessageEvent("message", { data: { type: "loewen-sprung", event: "start" }, source, origin: window.location.origin }));
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(apiPost).not.toHaveBeenCalled();
});

test("Fehler melden nennt den Pfad ohne Kennungen", () => {
  render(<MemoryRouter initialEntries={["/karte/pruefen/abc123"]}><NotFoundPage /></MemoryRouter>);
  const href = screen.getByTestId("error-report-btn").getAttribute("href");
  expect(new URL(href, "https://example.test").searchParams.get("from")).toBe("/karte/pruefen/…");
  expect(href).not.toContain("abc123");
});

// Fehler melden (#2131): mit der Seite, auf der es passiert ist - nur der Pfad, nie eine Abfrage mit möglichen Schlüsseln.
test("404 und 500 führen zum Kontaktformular mit Thema und Seite, 403 nicht", () => {
  const { unmount } = render(<MemoryRouter initialEntries={["/events/weg?token=geheim"]}><NotFoundPage /></MemoryRouter>);
  const href = screen.getByTestId("error-report-btn").getAttribute("href");
  const url = new URL(href, "https://example.test");
  expect(url.pathname).toBe("/contact");
  expect(url.searchParams.get("topic")).toBe("report_bug");
  expect(url.searchParams.get("from")).toBe("/events/weg");
  expect(href).not.toContain("geheim");
  unmount();
  const second = render(<MemoryRouter initialEntries={["/500"]}><ServerErrorPage /></MemoryRouter>);
  expect(screen.getByTestId("error-report-btn")).toBeInTheDocument();
  second.unmount();
  render(<MemoryRouter initialEntries={["/403"]}><ForbiddenPage /></MemoryRouter>);
  expect(screen.queryByTestId("error-report-btn")).toBeNull();
});

test("mit Bereich aus der Weiterleitung steht er im Text", () => {
  render(
    <MemoryRouter initialEntries={[{ pathname: "/403", state: { areas: ["content"] } }]}>
      <ForbiddenPage />
    </MemoryRouter>
  );
  expect(screen.getByTestId("error-detail-403")).toHaveTextContent("Dafür fehlt dir der Bereich „Redaktion“. Vergeben kann ihn der Superadmin unter Admin → Alle Benutzer.");
});

test("ohne Angabe bleibt der allgemeine Text", () => {
  render(<MemoryRouter initialEntries={["/403"]}><ForbiddenPage /></MemoryRouter>);
  expect(screen.getByTestId("error-detail-403")).toHaveTextContent("Du bist nicht berechtigt");
});

// Angemeldet (#1352): kein „Anmelden“-Knopf. Wer einen Dienst hat, liest genau den Bereich der Seite und kommt mit einem
// Tipp zu seiner Arbeit; wer keinen hat, liest den freundlichen Satz mit dem Weg zum Kontaktformular.
const mfa = { mfa_enabled: true, auth_mfa_verified: true };

function renderForbidden(state) {
  return render(<MemoryRouter initialEntries={[{ pathname: "/403", state }]}><ForbiddenPage /></MemoryRouter>);
}

test("angemeldet mit Dienst: genau ein Bereich, kein Anmelden, ein Knopf zur eigenen Arbeit", () => {
  authState.current = { user: { id: "h", role: "player", has_staff_assignment: true } };
  renderForbidden({ areas: ["tournaments"] });
  expect(screen.getByTestId("error-detail-403")).toHaveTextContent("Dafür fehlt dir der Bereich „Turnierleitung“.");
  expect(screen.getByTestId("error-detail-403")).not.toHaveTextContent("Redaktion");
  expect(screen.queryByTestId("error-login-btn")).toBeNull();
  expect(screen.getByTestId("error-duty-btn")).toHaveAttribute("href", "/admin");
  expect(screen.getByTestId("error-duty-btn")).toHaveTextContent("Zu meinem Dienst");
});

test("angemeldet mit Verwaltungsbereich: „Zur Verwaltung“", () => {
  authState.current = { user: { id: "r", role: "player", areas: ["content"], ...mfa } };
  renderForbidden({ areas: ["club"] });
  expect(screen.getByTestId("error-detail-403")).toHaveTextContent("Dafür fehlt dir der Bereich „Vereinsverwaltung“.");
  expect(screen.getByTestId("error-duty-btn")).toHaveTextContent("Zur Verwaltung");
});

test("angemeldet ohne Dienst: der freundliche Satz statt der Bereichsliste, kein Anmelden", () => {
  authState.current = { user: { id: "p", role: "player" } };
  renderForbidden({ noDuty: true });
  expect(screen.getByTestId("error-detail-403")).toHaveTextContent("Die Verwaltung ist für Vereinsdienste. Du möchtest mithelfen? Schreib uns.");
  expect(screen.getByTestId("error-detail-403")).not.toHaveTextContent("Bereich");
  expect(screen.getByTestId("error-contact-link")).toHaveAttribute("href", "/contact");
  expect(screen.queryByTestId("error-login-btn")).toBeNull();
});

test("Gäste behalten den Anmelden-Knopf", () => {
  renderForbidden({ areas: ["content"] });
  expect(screen.getByTestId("error-login-btn")).toBeInTheDocument();
});

// #1657: Bei „Kabel rausgerutscht“ ein kleiner Hinweis auf die Statusseite.
test("die 500er-Seite verweist auf die Statusseite", () => {
  render(<MemoryRouter><ServerErrorPage /></MemoryRouter>);
  expect(screen.getByTestId("error-status-link")).toHaveAttribute("href", "/status");
});
