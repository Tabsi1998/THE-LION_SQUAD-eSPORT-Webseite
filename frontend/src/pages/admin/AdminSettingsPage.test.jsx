import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { ConfirmDialogProvider } from "@/components/tls/ConfirmDialog";

// Diese Seite pflegt Mail-, Discord- und Branding-Zugaenge. Der wichtigste
// Punkt hier ist eine Sicherheitszusage aus der Dokumentation: ein leer
// gelassenes Secret-Feld darf gespeicherte Zugangsdaten NICHT ueberschreiben.
// Ginge das schief, wuerde ein harmloses Speichern der Absenderadresse in
// Produktion den SMTP- oder Resend-Zugang loeschen.

const apiMock = { get: vi.fn(), post: vi.fn(), put: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn(), info: vi.fn(), message: vi.fn(), warning: vi.fn() };

vi.mock("@/lib/api", () => ({
  api: apiMock,
  formatApiError: (detail) => String(detail || "Fehler"),
  formatRequestError: (error, fallback) => fallback || String(error),
  resolveMediaUrl: (value) => value || "",
}));
vi.mock("@/context/AuthContext", () => ({
  useAuth: () => ({ isAdmin: true, isSuperadmin: false, user: { id: "admin-1" } }),
}));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("@/lib/brandingEvents", () => ({ setCachedBranding: vi.fn() }));
vi.mock("@/components/tls/AdminLayout", () => ({
  AdminLayout: ({ children }) => <div data-testid="admin-layout">{children}</div>,
}));
vi.mock("@/components/tls/ImageUpload", () => ({
  ImageUpload: () => <div data-testid="image-upload" />,
  useImageUploadBusy: () => false,
}));
vi.mock("sonner", () => ({ toast: toastMock }));

const AdminSettingsPage = (await import("./AdminSettingsPage")).default;

const EMAIL_SETTINGS = {
  enabled: true,
  sender_name: "THE LION SQUAD",
  sender_email: "noreply@lionsquad.at",
  reply_to_email: "office@lionsquad.at",
  resend_api_key_masked: "re_****abcd",
};

function responseFor(url) {
  const path = String(url);
  if (path.startsWith("/settings/email/logs")) return { data: [] };
  if (path.startsWith("/settings/email")) return { data: EMAIL_SETTINGS };
  if (path.startsWith("/settings/branding")) return { data: { club_name: "THE LION SQUAD" } };
  if (path.startsWith("/settings/discord")) return { data: { enabled: false } };
  if (path.startsWith("/settings/smtp")) return { data: { smtp_host: "192.168.2.106", smtp_pass_masked: "****" } };
  return { data: [] };
}

function renderPage() {
  return render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings/resend"]}>
        <Routes><Route path="/admin/settings/:section" element={<AdminSettingsPage />} /></Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
}

beforeEach(() => {
  apiMock.get.mockImplementation((url) => Promise.resolve(responseFor(url)));
  apiMock.put.mockResolvedValue({ data: {} });
  apiMock.post.mockResolvedValue({ data: {} });
});

async function waitForLoadedEmailTab() {
  await waitFor(() => expect(screen.getByTestId("email-sender-name")).toHaveValue("THE LION SQUAD"));
}

test("laedt die Mail-Einstellungen in die Felder", async () => {
  renderPage();

  await waitForLoadedEmailTab();
  expect(screen.getByTestId("email-sender-email")).toHaveValue("noreply@lionsquad.at");
  expect(screen.getByTestId("email-reply-to")).toHaveValue("office@lionsquad.at");
});

test("das Secret-Feld startet leer, damit der gespeicherte Key nicht im Browser landet", async () => {
  renderPage();
  await waitForLoadedEmailTab();

  expect(screen.getByTestId("email-api-key")).toHaveValue("");
});

test("ein leeres Secret-Feld ueberschreibt den gespeicherten Key nicht", async () => {
  const user = userEvent.setup();
  renderPage();
  await waitForLoadedEmailTab();

  await user.clear(screen.getByTestId("email-sender-name"));
  await user.type(screen.getByTestId("email-sender-name"), "TLS Turnierleitung");
  await user.click(screen.getByTestId("email-save"));

  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/settings/email", expect.anything()));
  const [, payload] = apiMock.put.mock.calls.at(-1);
  expect(payload.sender_name).toBe("TLS Turnierleitung");
  expect("resend_api_key" in payload).toBe(false);
});

test("ein ausgefuelltes Secret-Feld wird dagegen gespeichert", async () => {
  const user = userEvent.setup();
  renderPage();
  await waitForLoadedEmailTab();

  await user.type(screen.getByTestId("email-api-key"), "re_neuer_key");
  await user.click(screen.getByTestId("email-save"));

  await waitFor(() => expect(apiMock.put).toHaveBeenCalled());
  const [, payload] = apiMock.put.mock.calls.at(-1);
  expect(payload.resend_api_key).toBe("re_neuer_key");
});

test("nur geaenderte Felder werden geschickt", async () => {
  const user = userEvent.setup();
  renderPage();
  await waitForLoadedEmailTab();

  await user.clear(screen.getByTestId("email-reply-to"));
  await user.type(screen.getByTestId("email-reply-to"), "turniere@lionsquad.at");
  await user.click(screen.getByTestId("email-save"));

  await waitFor(() => expect(apiMock.put).toHaveBeenCalled());
  const [, payload] = apiMock.put.mock.calls.at(-1);
  expect(payload).toEqual({ reply_to_email: "turniere@lionsquad.at" });
});

test("ohne Aenderung wird gar nicht gespeichert", async () => {
  const user = userEvent.setup();
  renderPage();
  await waitForLoadedEmailTab();

  await user.click(screen.getByTestId("email-save"));

  await waitFor(() => expect(toastMock.info).toHaveBeenCalledWith("Keine Änderungen zum Speichern."));
  expect(apiMock.put).not.toHaveBeenCalled();
});

test("ein Ausfall einzelner Bereiche legt die Seite nicht lahm", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.includes("mail-queue") || path.includes("system-status") || path.includes("streams/status")) {
      return Promise.reject(new Error("Teilbereich nicht erreichbar"));
    }
    return Promise.resolve(responseFor(path));
  });

  renderPage();

  await waitForLoadedEmailTab();
  expect(screen.getByTestId("admin-layout")).toBeInTheDocument();
});

// Dreizehn gleich aussehende Reiter, davon fuenf zum Mailversand. Die Gruppen
// sagen, wozu ein Reiter gehoert - "Resend" und "Versandlogs" allein tun das
// nicht.

test("jede Einstellung ist eine eigene Seite: Kopfzeile nennt Gruppe und Seite, keine Reiterleiste (#546)", async () => {
  renderPage();
  await waitForLoadedEmailTab();
  expect(screen.getByTestId("settings-eyebrow")).toHaveTextContent("Verbindungen");
  expect(screen.getByTestId("settings-title")).toHaveTextContent("Resend");
  expect(screen.queryByTestId("settings-tabs")).not.toBeInTheDocument();
});

test("Resend warnt nicht, wenn der Versand über SMTP läuft (#546)", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(String(url).startsWith("/settings/smtp") ? { data: { provider: "smtp", smtp_host: "mail.example.test" } } : responseFor(url)));
  renderPage();
  await waitForLoadedEmailTab();
  await waitFor(() => expect(screen.getByTestId("email-via-smtp")).toBeInTheDocument());
  expect(screen.queryByTestId("email-not-configured")).not.toBeInTheDocument();
});

test("Google und Zugang gibt es nur für Superadmins - andere landen auf der Übersicht der Verbindungen", async () => {
  render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings/google"]}>
        <Routes>
          <Route path="/admin/settings/:section" element={<AdminSettingsPage />} />
          <Route path="/admin/integrations" element={<div data-testid="integrations-overview" />} />
        </Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
  expect(await screen.findByTestId("integrations-overview")).toBeInTheDocument();
});

test("eine unerwartet geformte Antwort legt nicht die ganze Seite lahm", async () => {
  // Der Kern: unten stehen queue.filter, logs.map und discordCounters.map.
  // Kam statt einer Liste etwas anderes, riss das die komplette Seite in die
  // Fehlergrenze - statt nur diesen einen Bereich leer zu lassen.
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.startsWith("/settings/mail-queue?")) return Promise.resolve({ data: { items: [] } });
    if (path.startsWith("/settings/email/logs")) return Promise.resolve({ data: { items: [] } });
    if (path.startsWith("/admin/discord/counters")) return Promise.resolve({ data: {} });
    return Promise.resolve(responseFor(path));
  });

  renderPage();

  await waitForLoadedEmailTab();
  expect(screen.getByTestId("settings-title")).toHaveTextContent("Resend");
});

test("Branding: Logos vereinfacht – eigene Datei zurück auf automatisch, „Neu erzeugen“ ruft den Server und meldet, was nicht ging (#2073)", async () => {
  const auto = { favicon_url: "/api/static/uploads/kreis.png", logo_light_url: "/api/static/uploads/hell.svg" };
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.startsWith("/settings/branding")) return Promise.resolve({ data: { club_name: "THE LION SQUAD", logo_dark_url: "/api/static/uploads/dunkel.svg", favicon_url: "/api/static/uploads/eigen.png", logo_light_url: auto.logo_light_url, brand_auto: auto } });
    return Promise.resolve(responseFor(path));
  });
  apiMock.post.mockResolvedValue({ data: { favicon_url: "/api/static/uploads/eigen.png", brand_auto: { ...auto, favicon_url: "/api/static/uploads/neu.png" }, brand_auto_notes: ["Favicon hell: entsteht nur aus einem SVG-Maskottchen - bitte eigene Datei hochladen."] } });
  const user = userEvent.setup();
  render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings/branding"]}>
        <Routes><Route path="/admin/settings/:section" element={<AdminSettingsPage />} /></Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );

  expect(await screen.findByTestId("brand-derived-logo_light_url-state")).toHaveTextContent("Automatisch");
  expect(screen.getByTestId("brand-derived-favicon_url-state")).toHaveTextContent("Eigene Datei");
  await user.click(screen.getByTestId("brand-derived-favicon_url-reset"));
  expect(screen.getByTestId("brand-derived-favicon_url-state")).toHaveTextContent("Automatisch");
  expect(screen.queryByTestId("brand-derived-favicon_url-reset")).not.toBeInTheDocument();

  await user.click(screen.getByTestId("brand-logos-derive"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/settings/branding/logos/derive"));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalledWith("Logos, Favicons und Banner neu erzeugt."));
  expect(toastMock.warning).toHaveBeenCalledWith(expect.stringContaining("Favicon hell"));
});

// Kanäle aus Dolibarr (#326 Teil 4): der Haken auf „Social Links“ speichert das Feld mit.
test("Social Links: der Stand „Kanäle aus Dolibarr“ steht da, geschaltet wird auf der Dolibarr-Seite", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(responseFor(url)));
  render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings/socials"]}>
        <Routes><Route path="/admin/settings/:section" element={<AdminSettingsPage />} /></Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
  // Seit #510 liegt der Schalter unter Dolibarr → Funktionen; hier steht der Stand und der Weg dorthin.
  expect(await screen.findByTestId("socials-dolibarr-title")).toHaveTextContent("Kanäle von Hand");
  expect(screen.getByTestId("socials-dolibarr-features")).toHaveAttribute("href", "/admin/dolibarr?tab=features");
  expect(screen.queryByTestId("channels-from-dolibarr")).toBeNull();
  expect(screen.getByTestId("socials-dolibarr")).toHaveTextContent("Kanäle und Konten");
});

test("der alte Link auf den Reiter Rechtliches landet auf der Seite Vereinsdaten (#509)", async () => {
  apiMock.get.mockImplementation((url) => Promise.resolve(responseFor(url)));
  render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings?tab=legal"]}>
        <Routes>
          <Route path="/admin/settings" element={<AdminSettingsPage />} />
          <Route path="/admin/club" element={<div data-testid="club-data-page" />} />
        </Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
  expect(await screen.findByTestId("club-data-page")).toBeInTheDocument();
});

test("alte Reiter-Links landen auf der neuen Seite: ?tab=email → Resend (#546)", async () => {
  render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings?tab=email"]}>
        <Routes>
          <Route path="/admin/settings" element={<AdminSettingsPage />} />
          <Route path="/admin/settings/:section" element={<div data-testid="settings-section" />} />
        </Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
  expect(await screen.findByTestId("settings-section")).toBeInTheDocument();
});

// Countdown nur, wenn es bald so weit ist (#1264): die Schwelle steht unter Branding, leer heißt Vorgabe 14.
test("Branding: „Countdown ab … Tagen vorher“ speichert die Zahl, leer geht als „Vorgabe“ zurück", async () => {
  apiMock.get.mockImplementation((url) => {
    const path = String(url);
    if (path.startsWith("/settings/branding")) return Promise.resolve({ data: { club_name: "THE LION SQUAD", countdown_days: 10 } });
    return Promise.resolve(responseFor(path));
  });
  const user = userEvent.setup();
  render(
    <ConfirmDialogProvider>
      <MemoryRouter initialEntries={["/admin/settings/branding"]}>
        <Routes><Route path="/admin/settings/:section" element={<AdminSettingsPage />} /></Routes>
      </MemoryRouter>
    </ConfirmDialogProvider>
  );
  const field = await screen.findByTestId("brand-countdown-days");
  await waitFor(() => expect(field).toHaveValue(10));
  expect(field).toHaveAttribute("placeholder", "14");
  await user.clear(field);
  await user.type(field, "21");
  await user.click(screen.getByTestId("brand-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/settings/branding", { countdown_days: 21 }));

  apiMock.put.mockClear();
  await user.clear(screen.getByTestId("brand-countdown-days"));
  await user.click(screen.getByTestId("brand-save"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/settings/branding", { countdown_days: null }));
});
