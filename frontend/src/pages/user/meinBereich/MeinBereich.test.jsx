import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";

// „Mein Bereich“ (#2059): Seitenleiste mit den Gruppen (Verein nur für Mitglieder), „Zu tun“ aus vorhandenen Daten,
// Reiter unter „Rechnungen & Unterlagen“ und die Weiterleitung der alten Adressen. Erfundene Daten, keine echten Namen.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const authState = { user: null, adminNeedsSecondFactor: false };

vi.mock("@/lib/api", () => ({
  api: apiMock,
  API: "/api",
  formatApiError: (value) => String(value || ""),
  formatRequestError: (_error, fallback) => fallback,
  formatMemberSince: (value) => String(value || ""),
  resolveMediaUrl: (value) => value || "",
}));
vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ ...authState, refresh: vi.fn(), logout: vi.fn() }),
  useOptionalAuth: () => ({ ...authState }),
}));
vi.mock("@/components/tls/PublicLayout", () => ({ PublicLayout: ({ children }) => <div data-testid="public-layout">{children}</div> }));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/hooks/usePublicSiteSettings", () => ({ usePublicSiteSettings: () => ({ settings: {}, loading: false }) }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));

const { default: MeinBereichLayout } = await import("./MeinBereichLayout");
const { default: UebersichtSeite } = await import("./UebersichtSeite");
const { RechnungenSeite, MitgliedschaftSeite, Einwilligungen } = await import("./GruppenSeiten");
const { MeinBereichUmleitung } = await import("./Umleitung");
const { BereichSeite } = await import("./BereichSeite");
const { gemeinsamVergessen } = await import("@/lib/gemeinsamLaden");
const { useEffect, useState } = await import("react");

function Wo() {
  const location = useLocation();
  return <div data-testid="wo" data-path={location.pathname} data-search={location.search} data-hash={location.hash} />;
}

function renderAt(entry) {
  return render(
    <MemoryRouter initialEntries={[entry]}>
      <Routes>
        <Route path="/einstellungen" element={<MeinBereichLayout />}>
          <Route index element={<UebersichtSeite />} />
          <Route path="rechnungen" element={<RechnungenSeite />} />
          <Route path="mitgliedschaft" element={<MitgliedschaftSeite />} />
          <Route path="einwilligungen" element={<Einwilligungen />} />
          <Route path="*" element={<Wo />} />
        </Route>
        {["/mein-bereich", "/mein-bereich/*", "/profile", "/members/area", "/members/membership", "/members/meetings", "/account/invoices", "/account/documents", "/my/prizes", "/my/penalties", "/privacy-account"].map((path) => (
          <Route key={path} path={path} element={<MeinBereichUmleitung />} />
        ))}
        <Route path="*" element={<Wo />} />
      </Routes>
      <Wo />
    </MemoryRouter>,
  );
}

function serve(extra = {}) {
  apiMock.get.mockImplementation(async (url) => {
    if (url in extra) return { data: extra[url] };
    if (url === "/account/invoices") return { data: { summary: { count: 0, open_count: 0 }, invoices: [] } };
    if (url === "/prizes/me/open-count") return { data: { count: 0 } };
    return { data: null };
  });
}

beforeEach(() => {
  gemeinsamVergessen();
  vi.clearAllMocks();
  authState.user = { id: "u-1", username: "nachtfuchs", display_name: "Nachtfuchs", is_club_member: false };
  authState.adminNeedsSecondFactor = false;
  serve();
});

test("Seitenleiste: nur die Gruppen, ohne Verein für Nicht-Mitglieder; die aktive ist die aktuelle Seite (#2753)", async () => {
  renderAt("/einstellungen/rechnungen");
  const nav = await screen.findByTestId("mein-bereich-nav");
  expect(within(nav).getAllByRole("link").map((link) => link.textContent)).toEqual([
    "Profil", "Mitgliedschaft", "Rechnungen & Unterlagen", "Benachrichtigungen", "Konto & Sicherheit", "Datenschutz",
  ]);
  expect(within(nav).getByTestId("mein-bereich-nav-rechnungen")).toHaveAttribute("aria-current", "page");
  expect(within(nav).queryByTestId("mein-bereich-nav-start")).toBeNull();
});

test("Mitglieder sehen Verein; ohne Mitgliedschaft zeigt die Gruppe den Weg hinein", async () => {
  authState.user = { ...authState.user, is_club_member: true };
  const view = renderAt("/einstellungen");
  expect(await screen.findByTestId("mein-bereich-nav-verein")).toHaveAttribute("href", "/einstellungen/verein");
  view.unmount();

  authState.user = { ...authState.user, is_club_member: false };
  renderAt("/einstellungen/mitgliedschaft");
  expect(await screen.findByTestId("membership-join-cta")).toHaveAttribute("href", "/membership/join");
  expect(screen.getByTestId("mein-bereich-nav-mitgliedschaft")).toHaveAttribute("aria-current", "page");
});

// Einstellungen (#2753): keine eigene Übersicht mehr - am Handy die Liste der Gruppen, offene Dinge als Zahl an der
// Gruppe; „Zu tun“ selbst steht im Start.
test("Einstellungen am Handy: Liste der Gruppen mit der Zahl an der Gruppe, keine eigene Zu-tun-Liste", async () => {
  authState.user = { ...authState.user, is_club_member: true };
  serve({
    "/account/invoices": { currency: "EUR", summary: { count: 2, open_count: 1, open_total: 25, overdue_count: 0 }, invoices: [] },
    "/membership/me/jersey-number": { available: true, can_choose: true, number: null },
  });
  renderAt("/einstellungen");
  expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent("Einstellungen");
  const liste = screen.getByTestId("mein-bereich-liste");
  expect(within(liste).queryByTestId("mein-bereich-liste-start")).toBeNull();
  await waitFor(() => expect(screen.getByTestId("mein-bereich-liste-rechnungen")).toHaveAttribute("aria-label", "Rechnungen & Unterlagen, 1 offen"));
  expect(screen.getByTestId("mein-bereich-liste-rechnungen")).toHaveAttribute("href", "/einstellungen/rechnungen");
  expect(screen.getByTestId("einstellungen-zum-start")).toHaveAttribute("href", "/dashboard");
  expect(screen.queryByTestId("mein-bereich-todo")).toBeNull();
  expect(screen.queryByTestId("mein-bereich-schnell")).toBeNull();
});

test("Einstellungen am PC: /einstellungen öffnet gleich Profil; ohne Mitgliedschaft keine Abfragen des Vereins", async () => {
  const original = window.matchMedia;
  window.matchMedia = (query) => ({ matches: query === "(min-width: 1024px)", media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
  try {
    renderAt("/einstellungen");
    await waitFor(() => expect(screen.getAllByTestId("wo").at(-1)).toHaveAttribute("data-path", "/einstellungen/profil"));
    expect(apiMock.get).not.toHaveBeenCalledWith("/membership/me");
  } finally {
    window.matchMedia = original;
  }
});

test("Rechnungen & Unterlagen: fünf Reiter, der Reiter steht in der Adresse", async () => {
  const user = userEvent.setup();
  renderAt("/einstellungen/rechnungen");
  const reiter = await screen.findByTestId("mein-bereich-reiter");
  expect(within(reiter).getAllByRole("button").map((button) => button.textContent.trim())).toEqual(["Rechnungen", "Unterlagen", "Gewinne", "Strafen", "Anfragen"]);
  expect(screen.getByTestId("mein-bereich-tab-rechnungen")).toHaveAttribute("aria-current", "page");
  await user.click(screen.getByTestId("mein-bereich-tab-strafen"));
  await waitFor(() => expect(screen.getAllByTestId("wo").at(-1)).toHaveAttribute("data-search", "?tab=strafen"));
  expect(screen.getByTestId("mein-bereich-tab-strafen")).toHaveAttribute("aria-current", "page");
});

test.each([
  ["/profile?tab=security&mfa=required", "/einstellungen/konto", "?mfa=required", ""],
  ["/members/area#versammlung", "/einstellungen/verein", "", "#versammlung"],
  ["/members/membership#mitgliedskarte", "/einstellungen/mitgliedschaft", "", "#mitgliedskarte"],
  ["/members/meetings?meeting=4", "/einstellungen/verein/versammlungen", "?meeting=4", ""],
  ["/account/invoices?invoice=d-12", "/einstellungen/rechnungen", "?invoice=d-12", ""],
  ["/my/penalties", "/einstellungen/rechnungen", "?tab=strafen", ""],
  ["/privacy-account", "/einstellungen/datenschutz", "?tab=daten", ""],
  ["/profile?tab=inbox&to=u-9", "/messages/u-9", "", ""],
  // „Mein Bereich“ → „Einstellungen“ (#2753)
  ["/mein-bereich/rechnungen?tab=gewinne", "/einstellungen/rechnungen", "?tab=gewinne", ""],
  ["/mein-bereich/mitgliedschaft#nummer", "/einstellungen/mitgliedschaft", "", "#nummer"],
])("alte Adresse %s → %s%s%s", async (from, path, search, hash) => {
  renderAt(from);
  await waitFor(() => expect(screen.getAllByTestId("wo").at(-1)).toHaveAttribute("data-path", path));
  const where = screen.getAllByTestId("wo").at(-1);
  expect(where).toHaveAttribute("data-search", search);
  expect(where).toHaveAttribute("data-hash", hash);
});

// Fokus nach einem Wechsel (Prüfung #2059): unabhängig davon, ob die Gruppe oder der Rahmen zuerst fertig ist - so wie
// im Produktions-Build, wo Effekte der Seite vor denen des Rahmens laufen.
function Gruppe({ title, children }) {
  return <BereichSeite title={title} testId={`gruppe-${title}`}>{children}</BereichSeite>;
}

test("Wechsel in der Seitenleiste: der Fokus landet auf der Überschrift der neuen Gruppe", async () => {
  const user = userEvent.setup();
  render(
    <MemoryRouter initialEntries={["/einstellungen/profil"]}>
      <Routes>
        <Route path="/einstellungen" element={<MeinBereichLayout />}>
          <Route path="profil" element={<Gruppe title="Profil" />} />
          <Route path="konto" element={<Gruppe title="Konto & Sicherheit" />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByRole("heading", { level: 1, name: "Profil" })).not.toHaveFocus();
  await user.click(screen.getByTestId("mein-bereich-nav-konto"));
  const heading = await screen.findByRole("heading", { level: 1, name: "Konto & Sicherheit" });
  await waitFor(() => expect(heading).toHaveFocus());
});

test("ein Reiterwechsel ist kein Gruppenwechsel: der Fokus bleibt auf dem Reiter", async () => {
  const user = userEvent.setup();
  renderAt("/einstellungen/rechnungen");
  const strafen = await screen.findByTestId("mein-bereich-tab-strafen");
  await user.click(strafen);
  await waitFor(() => expect(screen.getByTestId("mein-bereich-tab-strafen")).toHaveAttribute("aria-current", "page"));
  await new Promise((resolve) => { setTimeout(resolve, 150); });
  expect(screen.getByRole("heading", { level: 1 })).not.toHaveFocus();
  expect(screen.getByTestId("mein-bereich-tab-strafen")).toHaveFocus();
});

// Anker, deren Ziel erst nach dem Laden kommt (Prüfung #2059): #nummer steht in einer Karte, die ihre Daten selbst holt.
function SpaeteKarte() {
  const [da, setDa] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setDa(true), 120);
    return () => clearTimeout(timer);
  }, []);
  return <Gruppe title="Mitgliedschaft">{da ? <div id="nummer" data-testid="spaete-karte">Meine Nummer</div> : <p>lädt</p>}</Gruppe>;
}

test("Link auf die Wunschnummer (#nummer): der Sprung wartet, bis die Karte da ist", async () => {
  authState.user = { ...authState.user, is_club_member: true };
  const scrolled = [];
  const original = window.Element.prototype.scrollIntoView;
  window.Element.prototype.scrollIntoView = function scrollIntoView() { scrolled.push(this.id || this.tagName); };
  try {
    render(
      <MemoryRouter initialEntries={["/einstellungen/mitgliedschaft#nummer"]}>
        <Routes>
          <Route path="/einstellungen" element={<MeinBereichLayout />}>
            <Route path="mitgliedschaft" element={<SpaeteKarte />} />
          </Route>
        </Routes>
      </MemoryRouter>,
    );
    expect(await screen.findByTestId("spaete-karte")).toBeInTheDocument();
    await waitFor(() => expect(scrolled).toContain("nummer"));
  } finally {
    window.Element.prototype.scrollIntoView = original;
  }
});

// Ein Abruf statt zwei (Prüfung #2059): Rahmen („Zu tun“) und Seite fragen beim Öffnen dasselbe.
test("Rechnungen & Unterlagen: die Rechnungen kommen einmal, nicht für Rahmen und Seite je einmal", async () => {
  renderAt("/einstellungen/rechnungen");
  expect(await screen.findByTestId("my-invoices")).toBeInTheDocument();
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/prizes/me/open-count"));
  await new Promise((resolve) => { setTimeout(resolve, 300); });
  expect(apiMock.get.mock.calls.filter(([url]) => url === "/account/invoices")).toHaveLength(1);
});

test("Verein: Mitgliedschaft und Übersicht des Vereins kommen einmal", async () => {
  authState.user = { ...authState.user, is_club_member: true };
  const { VereinSeite } = await import("./GruppenSeiten");
  render(
    <MemoryRouter initialEntries={["/einstellungen/verein"]}>
      <Routes>
        <Route path="/einstellungen" element={<MeinBereichLayout />}>
          <Route path="verein" element={<VereinSeite />} />
        </Route>
      </Routes>
    </MemoryRouter>,
  );
  expect(await screen.findByTestId("member-area")).toBeInTheDocument();
  await new Promise((resolve) => { setTimeout(resolve, 300); });
  expect(apiMock.get.mock.calls.filter(([url]) => url === "/membership/me")).toHaveLength(1);
  expect(apiMock.get.mock.calls.filter(([url]) => url === "/membership/area-summary")).toHaveLength(1);
});

// Vereins-Einwilligungen (#2579): für jedes Konto wie in der App - ob es sie gibt, sagt der Server, nicht die Mitgliedschaft.
const ZWECK = { code: "fotos", label: "Fotos auf der Website", state: "given", current_version: 2, given_version: 2, can_give: false, can_withdraw: true, text_changed: false };

test.each([
  ["Mitglied", true],
  ["nach dem Austritt", false],
])("Einwilligungen des Vereins: %s sichtbar und widerrufbar", async (_fall, mitglied) => {
  authState.user = { ...authState.user, is_club_member: mitglied };
  serve({ "/membership/me/consents": { available: true, consents: [ZWECK] } });
  renderAt("/einstellungen/einwilligungen");
  expect(await screen.findByTestId("consent-withdraw-fotos")).toHaveTextContent("Widerrufen");
  expect(screen.getByTestId("consents-site")).toBeInTheDocument();
  expect(apiMock.get).toHaveBeenCalledWith("/membership/me/consents");
});

test.each(["not_linked", "not_connected"])("Einwilligungen ohne Vereinsakte (%s): keine Karte, kein Hinweis", async (reason) => {
  serve({ "/membership/me/consents": { available: false, reason } });
  renderAt("/einstellungen/einwilligungen");
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/membership/me/consents"));
  expect(screen.getByTestId("consents-site")).toBeInTheDocument();
  expect(screen.queryByTestId("membership-consents-card")).toBeNull();
  expect(screen.queryByTestId("consents-error")).toBeNull();
});

test.each([
  ["no_capability", "Fähigkeit „Einwilligungen“"],
  ["timeout", "antwortet gerade nicht"],
])("Einwilligungen bei %s: die Karte sagt den Grund", async (reason, text) => {
  serve({ "/membership/me/consents": { available: false, reason, text: `Grund: ${text}.` } });
  renderAt("/einstellungen/einwilligungen");
  const fehler = await screen.findByTestId("consents-error");
  expect(fehler).toHaveTextContent(text);
  expect(screen.getByTestId("consents-retry")).toBeInTheDocument();
});
