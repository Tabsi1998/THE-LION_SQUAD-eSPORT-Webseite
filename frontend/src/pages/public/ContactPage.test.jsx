import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Kontakt vorbelegt (#1252, #1254): „Interesse melden“ an einer offenen Vorstandsfunktion und „Unterlagen anfordern“
// bringen Thema und Betreff über die Adresse mit.

const apiMock = { get: vi.fn(), post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler" }));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: null }) }));
vi.mock("@/hooks/usePublicSiteSettings", () => ({ usePublicSiteSettings: () => ({}) }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/useDocumentTitle", () => ({ useDocumentTitle: () => {} }));

const { default: ContactPage } = await import("./ContactPage");

beforeEach(() => {
  apiMock.get.mockResolvedValue({ data: [{ value: "general", label: "Allgemeine Anfrage" }, { value: "volunteer", label: "Mitarbeit im Verein" }, { value: "sponsorship", label: "Sponsoring" }] });
});

test("Thema und Betreff kommen aus der Adresse", async () => {
  render(<MemoryRouter initialEntries={[`/contact?topic=volunteer&subject=${encodeURIComponent("Interesse: Jugendreferent:in")}`]}><ContactPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("contact-topic")).toHaveValue("volunteer"));
  expect(screen.getByTestId("contact-subject")).toHaveValue("Interesse: Jugendreferent:in");
});

test("das Namensfeld begrenzt wie der Server (#2131)", async () => {
  render(<MemoryRouter initialEntries={["/contact"]}><ContactPage /></MemoryRouter>);
  expect(screen.getByTestId("contact-name")).toHaveAttribute("maxlength", "120");
});

// Fehler melden (#2131): Seite, Gerät und Version gehen mit - die Person sieht es vor dem Absenden.
test("beim Thema „Fehler melden“ steht, was mitgeht, und nur dann geht es mit", async () => {
  const { default: userEvent } = await import("@testing-library/user-event");
  apiMock.get.mockImplementation(async (url) => (url === "/spam-guard/token" ? { data: TOKEN } : { data: [{ value: "general", label: "Allgemeine Anfrage" }, { value: "report_bug", label: "Fehler melden" }] }));
  apiMock.post.mockResolvedValue({ data: { ok: true, id: "c1" } });
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={[`/contact?topic=report_bug&from=${encodeURIComponent("/events/herbst")}&version=1.9.3`]}><ContactPage /></MemoryRouter>);
  const box = await screen.findByTestId("contact-bug-context");
  expect(box).toHaveTextContent("Seite: /events/herbst");
  expect(box).toHaveTextContent("Version: 1.9.3");
  await waitFor(() => expect(screen.getByTestId("contact-topic")).toHaveValue("report_bug"));
  await fillContact(user);
  await user.click(screen.getByTestId("contact-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/contact/submit", expect.objectContaining({
    context: expect.objectContaining({ page: "/events/herbst", version: "1.9.3", device: expect.any(String) }),
  })));
});

test("die Seite geht ohne Kennung mit, auch wenn sie von Hand in der Adresse steht", async () => {
  apiMock.get.mockImplementation(async (url) => (url === "/spam-guard/token" ? { data: TOKEN } : { data: [{ value: "report_bug", label: "Fehler melden" }] }));
  render(<MemoryRouter initialEntries={[`/contact?topic=report_bug&from=${encodeURIComponent("/karte/pruefen/abc123")}`]}><ContactPage /></MemoryRouter>);
  const box = await screen.findByTestId("contact-bug-context");
  expect(box).toHaveTextContent("Seite: /karte/pruefen/…");
  expect(box).not.toHaveTextContent("abc123");
});

test("eine fremde Adresse oder Abfrage kommt nicht als Seite mit, und ohne Fehler-Thema geht nichts mit", async () => {
  const { default: userEvent } = await import("@testing-library/user-event");
  apiMock.get.mockImplementation(async (url) => (url === "/spam-guard/token" ? { data: TOKEN } : { data: [{ value: "general", label: "Allgemeine Anfrage" }, { value: "report_bug", label: "Fehler melden" }] }));
  apiMock.post.mockResolvedValue({ data: { ok: true, id: "c1" } });
  const user = userEvent.setup();
  const { unmount } = render(<MemoryRouter initialEntries={[`/contact?topic=report_bug&from=${encodeURIComponent("https://fremd.example/x?token=geheim")}`]}><ContactPage /></MemoryRouter>);
  expect(await screen.findByTestId("contact-bug-context")).not.toHaveTextContent("fremd.example");
  unmount();
  render(<MemoryRouter initialEntries={[`/contact?from=${encodeURIComponent("/events/herbst")}`]}><ContactPage /></MemoryRouter>);
  await screen.findByTestId("contact-topic");
  expect(screen.queryByTestId("contact-bug-context")).toBeNull();
  await fillContact(user);
  await user.click(screen.getByTestId("contact-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalled());
  expect(apiMock.post.mock.calls.at(-1)[1].context).toBeUndefined();
});

// Spamschutz (#2067): Token beim Laden holen, unsichtbares Feld mitschicken, Turnstile nur bei Bedarf.
const TOKEN = { token: "contact.1700000000.0123456789abcdef.sig", honeypot: "hp_fax", min_seconds: 0, max_age_seconds: 7200, turnstile: null };
const TOPICS = [{ value: "general", label: "Allgemeine Anfrage" }];

function serveToken(token = TOKEN) {
  apiMock.get.mockImplementation(async (url) => (url === "/spam-guard/token" ? { data: token } : { data: TOPICS }));
}

async function fillContact(user) {
  await user.type(screen.getByTestId("contact-name"), "Jürgen Müller-Lüdenscheidt");
  await user.type(screen.getByTestId("contact-email-input"), "juergen@lionsquad-test.at");
  await user.type(screen.getByTestId("contact-subject"), "Turnier");
  await user.type(screen.getByTestId("contact-message"), "Hallo, wann ist das nächste Turnier?");
  await user.click(screen.getByTestId("contact-privacy"));
}

test("Spamschutz: Token wird geholt und mitgeschickt, das unsichtbare Feld ist da, aber nicht zu sehen", async () => {
  const { default: userEvent } = await import("@testing-library/user-event");
  serveToken();
  apiMock.post.mockResolvedValue({ data: { ok: true, id: "c1" } });
  const user = userEvent.setup();
  render(<MemoryRouter initialEntries={["/contact"]}><ContactPage /></MemoryRouter>);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/spam-guard/token", { params: { form: "contact" } }));

  const trap = screen.getByTestId("contact-honeypot");
  expect(trap).toHaveAttribute("aria-hidden", "true");
  expect(trap).toHaveStyle({ position: "absolute", left: "-10000px", height: "1px", overflow: "hidden" });
  const input = screen.getByTestId("contact-honeypot-input");
  expect(input).toHaveAttribute("name", "hp_fax");
  expect(input).toHaveAttribute("tabindex", "-1");
  expect(input).toHaveAttribute("autocomplete", "off");
  // Für Screenreader nicht vorhanden.
  expect(screen.queryByRole("textbox", { name: /Fax/ })).toBeNull();
  // Ohne Turnstile wird kein Skript von Cloudflare geladen.
  expect(screen.queryByTestId("contact-turnstile")).toBeNull();
  expect(document.getElementById("cf-turnstile-script")).toBeNull();

  await fillContact(user);
  await user.click(screen.getByTestId("contact-submit"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/contact/submit", expect.objectContaining({
    form_token: TOKEN.token, hp_fax: "", name: "Jürgen Müller-Lüdenscheidt",
  })));
  expect(apiMock.post.mock.calls[0][1]).not.toHaveProperty("turnstile_token");
  expect(await screen.findByTestId("contact-success")).toBeInTheDocument();
});

test("Spamschutz „nur bei Verdacht“: der Server verlangt Turnstile, das Widget erscheint und die Antwort geht mit", async () => {
  const { default: userEvent } = await import("@testing-library/user-event");
  serveToken();
  const render_ = vi.fn((element, options) => { options.callback("cf-antwort"); return "widget-1"; });
  window.turnstile = { render: render_, remove: vi.fn() };
  apiMock.post
    .mockRejectedValueOnce({ response: { status: 428, data: { detail: { code: "turnstile_required", msg: "Bitte bestätige kurz, dass du kein Bot bist.",
      turnstile: { site_key: "0x4AAAAAAAoeffentlich", mode: "suspect", action: "contact" } } } } })
    .mockResolvedValueOnce({ data: { ok: true, id: "c2" } });
  const user = userEvent.setup();
  try {
    render(<MemoryRouter initialEntries={["/contact"]}><ContactPage /></MemoryRouter>);
    await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/spam-guard/token", { params: { form: "contact" } }));
    await fillContact(user);
    await user.click(screen.getByTestId("contact-submit"));
    expect(await screen.findByText("Bitte bestätige kurz, dass du kein Bot bist.")).toBeInTheDocument();
    await waitFor(() => expect(render_).toHaveBeenCalled());
    expect(render_.mock.calls[0][1]).toEqual(expect.objectContaining({ sitekey: "0x4AAAAAAAoeffentlich", action: "contact", theme: "dark" }));
    await user.click(screen.getByTestId("contact-submit"));
    await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/contact/submit", expect.objectContaining({ turnstile_token: "cf-antwort" })));
  } finally {
    delete window.turnstile;
  }
});

test("ohne Angaben bleibt es bei „Allgemeine Anfrage“ und leerem Betreff; Unsinn im Thema zählt nicht", async () => {
  render(<MemoryRouter initialEntries={["/contact?topic=<script>"]}><ContactPage /></MemoryRouter>);
  await waitFor(() => expect(screen.getByTestId("contact-topic")).toHaveValue("general"));
  expect(screen.getByTestId("contact-subject")).toHaveValue("");
});

// Tickets (#2252): mit verknüpftem Discord-Konto führt ein Link in den privaten Ticket-Kanal - nur zu discord.com.
test("nach dem Absenden zeigt die Seite den Ticket-Kanal, aber nie eine fremde Adresse", async () => {
  const { default: userEvent } = await import("@testing-library/user-event");
  apiMock.get.mockImplementation(async (url) => (url === "/spam-guard/token" ? { data: TOKEN } : { data: [{ value: "general", label: "Allgemeine Anfrage" }] }));
  apiMock.post.mockResolvedValue({ data: { ok: true, id: "c1", ticket: { url: "https://discord.com/channels/1/2" } } });
  const user = userEvent.setup();
  const view = render(<MemoryRouter initialEntries={["/contact"]}><ContactPage /></MemoryRouter>);
  await fillContact(user);
  await user.click(screen.getByTestId("contact-submit"));
  expect(await screen.findByTestId("contact-ticket-link")).toHaveAttribute("href", "https://discord.com/channels/1/2");
  view.unmount();

  apiMock.post.mockResolvedValue({ data: { ok: true, id: "c2", ticket: { url: "https://example.test/falle" } } });
  render(<MemoryRouter initialEntries={["/contact"]}><ContactPage /></MemoryRouter>);
  await fillContact(user);
  await user.click(screen.getByTestId("contact-submit"));
  await screen.findByTestId("contact-success");
  expect(screen.queryByTestId("contact-ticket")).toBeNull();
});

// Formular-Felder (#1326): alles ist nötig - oben steht ein Satz statt Sternen; zu kurz sagt, wie viel noch fehlt.
test("ein Satz statt Sternen, „Noch 4 Zeichen“ unter der Nachricht, verbunden mit dem Feld", async () => {
  const { default: userEvent } = await import("@testing-library/user-event");
  serveToken();
  const user = userEvent.setup();
  const { container } = render(<MemoryRouter initialEntries={["/contact"]}><ContactPage /></MemoryRouter>);
  await screen.findByRole("option", { name: "Allgemeine Anfrage" });
  expect(screen.getByTestId("contact-all-needed")).toHaveTextContent("Alle Felder sind nötig.");
  expect(container.querySelector("form")).not.toHaveTextContent("*");
  expect(screen.getByRole("textbox", { name: "Nachricht" })).toBe(screen.getByTestId("contact-message"));
  await user.type(screen.getByTestId("contact-message"), "a");
  await user.click(screen.getByTestId("contact-submit"));
  const message = screen.getByTestId("contact-message");
  expect(message).toHaveAttribute("aria-invalid", "true");
  expect(message).toHaveAccessibleDescription("Noch 4 Zeichen - mindestens 5.");
  expect(screen.getByTestId("contact-name")).toHaveAccessibleDescription("Bitte gib deinen Namen ein.");
  expect(screen.getByTestId("contact-name")).toHaveFocus();
  expect(apiMock.post).not.toHaveBeenCalled();
});
