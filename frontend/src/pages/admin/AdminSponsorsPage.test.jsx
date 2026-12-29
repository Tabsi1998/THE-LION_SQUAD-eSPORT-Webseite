import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Sponsoren aus Dolibarr (#405, Schalter seit #510 unter Dolibarr → Funktionen): der Block über der
// Liste zeigt den Stand und lädt nach; bei einem Sponsor aus Dolibarr sind Name, Stufe, Laufzeit und
// Kontakt gesperrt, Beschreibung und Platzierung bleiben frei.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };
vi.mock("@/lib/api", () => ({ API: "/api", api: apiMock, formatApiError: (detail) => detail || "Fehler", resolveMediaUrl: (value) => value || "" }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => <div data-testid="image-upload" /> }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("@/components/tls/GermanDateField", () => ({
  GermanDateField: ({ label, value, onChange, testId, disabled }) => <label>{label}<input data-testid={testId} value={value || ""} disabled={disabled} onChange={(e) => onChange(e.target.value)} /></label>,
}));
vi.mock("@/hooks/useApiInvalidation", () => ({ useApiInvalidation: () => {} }));
vi.mock("sonner", () => ({ toast: toastMock }));
// Ohne Anmeldung im Test (null) gilt die volle Pflege wie bisher; mit Finanzen allein nur lesen und berichten (#2723).
const authState = { value: null };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState.value }));

const AdminSponsorsPage = (await import("./AdminSponsorsPage")).default;

const SOURCE_OFF = { from_dolibarr: false, connected: true, sponsor_category: "Sponsor", partner_category: "Partner", categories: {}, counts: { sponsors: 0, partners: 0 }, locked: { sponsors: ["name", "tier", "contract_start", "contract_end", "contact_email", "contact_phone"], partners: ["name", "kind"] } };
const SOURCE_ON = { ...SOURCE_OFF, from_dolibarr: true, fetched_at: "2026-09-23T10:00:00Z", counts: { sponsors: 2, partners: 1 }, categories: { sponsor: { label: "Sponsor", found: true, sub: ["Gold"] }, partner: { label: "Partner", found: true, sub: [] } } };
const SPONSORS = [
  { id: "s1", name: "Alpha Energy", tier: "gold", source: "dolibarr", contract_start: "2024-01-01", contract_end: "2026-12-31", contact_email: "office@alpha.test", description: "Handtext", is_active: true, effective_status: "active",
    // Bilder aus dem Vereinsmodul (#880): das Vorschaubild ist das, was die Website zeigt - nicht das Upload.
    logo_url: "/uploads/alpha.png", dolibarr_images: { logo: { dark: { url: "/api/static/uploads/dolibarr-partner-7-logo-dark-abc.png" } } },
    dolibarr_image_summary: { logo: { variants: ["dark"], shown: "dolibarr-dark" }, banner: { variants: [], shown: null } } },
  { id: "s2", name: "Handfirma", tier: "bronze", is_active: true, effective_status: "active" },
];

function mockApi(source) {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/dolibarr/sponsors") return { data: source };
    if (url === "/sponsors/admin") return { data: SPONSORS };
    return { data: [] };
  });
}

beforeEach(() => {
  apiMock.patch.mockReset();
  toastMock.success.mockReset();
  toastMock.error.mockReset();
  authState.value = null;
});

// Rechte (#2723, Entscheidung vom 01.12.2026): Finanzen sieht die Sponsoren nur lesend und öffnet „Bericht & Verlängerung“.
test("Finanzen allein: kein Anlegen, kein Bearbeiten, aber der Bericht", async () => {
  authState.value = { user: { id: "u-kassa", role: "player", areas: ["finance"], mfa_enabled: true, auth_mfa_verified: true } };
  apiMock.get.mockReset();
  mockApi(SOURCE_ON);
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-read-only")).toHaveTextContent("die Sponsoren selbst pflegt die Redaktion");
  expect(screen.getByTestId("sponsor-report-s1")).toBeInTheDocument();
  expect(screen.queryByTestId("sponsor-new-btn")).toBeNull();
  expect(screen.queryByTestId("sponsor-archive-s1")).toBeNull();
  expect(screen.queryByTestId("dolibarr-source")).toBeNull();
  expect(apiMock.get.mock.calls.some(([url]) => String(url).startsWith("/events"))).toBe(false);
});

// Seit #510 liegt der Schalter unter Dolibarr → Funktionen: aus = ein Satz mit dem Weg, an = Stand und „Jetzt nachlesen“.
test("aus: nur der Weg zum Schalter; an: Stand, Nachlesen lädt die Liste neu", async () => {
  mockApi(SOURCE_OFF);
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("dolibarr-source-off")).toHaveTextContent("Dolibarr → Funktionen");
  expect(screen.getByTestId("dolibarr-source-features")).toHaveAttribute("href", "/admin/dolibarr?tab=features");
  expect(screen.queryByTestId("dolibarr-source-switch")).toBeNull();
  expect(screen.queryByTestId("dolibarr-source-refresh")).toBeNull();

  mockApi(SOURCE_ON);
  apiMock.post.mockResolvedValue({ data: { ok: true, sponsors: { total: 2 }, partners: { total: 1 }, view: SOURCE_ON } });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  const state = (await screen.findAllByTestId("dolibarr-source-state")).at(-1);
  expect(state).toHaveTextContent("2 Sponsoren, 1 Partner");
  expect(screen.getAllByTestId("dolibarr-source").at(-1)).toHaveTextContent("Kategorie „Sponsor“");
  fireEvent.click(screen.getAllByTestId("dolibarr-source-refresh").at(-1));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/dolibarr/sponsors/refresh"));
  await waitFor(() => expect(toastMock.success).toHaveBeenCalled());
  expect(apiMock.get.mock.calls.filter(([url]) => url === "/sponsors/admin").length).toBeGreaterThanOrEqual(3);
});

test("Sponsor aus Dolibarr: Dolibarr-Felder gesperrt, Website-Felder frei; Handeintrag bleibt ganz frei", async () => {
  mockApi(SOURCE_ON);
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-dolibarr-s1")).toBeInTheDocument();
  expect(screen.queryByTestId("sponsor-dolibarr-s2")).toBeNull();
  expect(screen.getByTestId("sponsor-images-s1")).toHaveAttribute("title", "Logo aus Dolibarr (dunkel)");
  expect(screen.queryByTestId("sponsor-images-s2")).toBeNull();
  expect(screen.getByTestId("sponsor-card-s1").querySelector("img")).toHaveAttribute("src", "/api/static/uploads/dolibarr-partner-7-logo-dark-abc.png");

  fireEvent.click(screen.getByTestId("sponsor-card-s1").querySelector("button"));
  expect(screen.getByTestId("sponsor-locked-hint")).toBeInTheDocument();
  expect(screen.getByTestId("sponsor-images-hint")).toHaveTextContent("Logo aus Dolibarr (dunkel). Die Website und die App zeigen die Fassung für dunklen Hintergrund");
  expect(screen.getByTestId("sponsor-name")).toBeDisabled();
  expect(screen.getByTestId("sponsor-tier")).toBeDisabled();
  expect(screen.getByTestId("sponsor-contract-end")).toBeDisabled();
  expect(screen.getByTestId("sponsor-contact-email")).toBeDisabled();
  expect(screen.getByTestId("sponsor-description")).not.toBeDisabled();
  expect(screen.getByTestId("sponsor-show-home")).not.toBeDisabled();
  fireEvent.click(screen.getByTestId("sponsor-sheet-cancel"));

  fireEvent.click(screen.getByTestId("sponsor-card-s2").querySelector("button"));
  expect(screen.queryByTestId("sponsor-locked-hint")).toBeNull();
  expect(screen.getByTestId("sponsor-name")).not.toBeDisabled();
});

// TAB-745: Banner und Logo als verschiedene Dateien - die Karte zeigt nur das Banner, die Verwaltung sagt es dazu.
test("Banner und Logo beide gesetzt: Hinweis in der Liste und im Formular, sonst keiner", async () => {
  const both = { ...SPONSORS[0], id: "s3", name: "Bank", tier: "bronze",
    dolibarr_images: { logo: { dark: { url: "/api/static/uploads/dolibarr-partner-9-logo-dark-111.png", sha256: "111" } },
      banner: { dark: { url: "/api/static/uploads/dolibarr-partner-9-banner-dark-222.png", sha256: "222" } } },
    dolibarr_image_summary: { logo: { variants: ["dark"], shown: "dolibarr-dark" }, banner: { variants: ["dark"], shown: "dolibarr-dark" } } };
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/dolibarr/sponsors") return { data: SOURCE_ON };
    if (url === "/sponsors/admin") return { data: [...SPONSORS, both] };
    return { data: [] };
  });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-banner-only-s3")).toHaveTextContent("Banner statt Logo");
  expect(screen.queryByTestId("sponsor-banner-only-s1")).toBeNull();
  fireEvent.click(screen.getByTestId("sponsor-card-s3").querySelector("button"));
  expect(screen.getByTestId("sponsor-banner-only-hint")).toHaveTextContent("zeigt nur ein Bild: das Banner");
  fireEvent.click(screen.getByTestId("sponsor-sheet-cancel"));
  fireEvent.click(screen.getByTestId("sponsor-card-s1").querySelector("button"));
  expect(screen.queryByTestId("sponsor-banner-only-hint")).toBeNull();
});

test("Anbindung aus: kein Abgleich, Löschen ist frei (#2130)", async () => {
  mockApi({ ...SOURCE_ON, connected: false });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-delete-s1")).not.toBeDisabled();
});

test("Sponsor aus Dolibarr lässt sich nicht löschen, solange der Schalter an ist (#2130)", async () => {
  mockApi(SOURCE_ON);
  const on = render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-delete-s1")).toBeDisabled();
  expect(screen.getByTestId("sponsor-delete-s1")).toHaveAttribute("title", expect.stringContaining("aus der Kategorie"));
  expect(screen.getByTestId("sponsor-delete-s2")).not.toBeDisabled();
  on.unmount();
  mockApi(SOURCE_OFF);
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  await screen.findByTestId("dolibarr-source-off");
  expect(screen.getByTestId("sponsor-delete-s1")).not.toBeDisabled();
});

test("Archivieren und Zurückholen schalten „Aktiv“; ein Sponsor in Verwendung zeigt den Grund beim Löschen (#2130)", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/dolibarr/sponsors") return { data: SOURCE_OFF };
    if (url === "/sponsors/admin") return { data: [{ id: "s4", name: "Archiv GmbH", tier: "gold", is_active: false, effective_status: "inactive" }, { id: "s5", name: "Laufend GmbH", tier: "gold", is_active: true, effective_status: "active" }] };
    return { data: [] };
  });
  apiMock.patch.mockResolvedValue({ data: {} });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-card-s4")).toHaveTextContent("Archiviert");
  fireEvent.click(screen.getByTestId("sponsor-archive-s5"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/sponsors/s5", { is_active: false }));
  fireEvent.click(screen.getByTestId("sponsor-restore-s4"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/sponsors/s4", { is_active: true }));

  apiMock.delete.mockRejectedValue({ response: { data: { detail: "Dieser Sponsor wird noch verwendet: 1 Event." } } });
  fireEvent.click(screen.getByTestId("sponsor-delete-s5"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Dieser Sponsor wird noch verwendet: 1 Event."));
});

test("ein Satz sagt den Unterschied zu den Partnern; die Bild-Wartung ist hier weg (#2130)", async () => {
  mockApi(SOURCE_OFF);
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByRole("link", { name: "Partner" })).toHaveAttribute("href", "/admin/partners");
  expect(screen.queryByText("Bilder prüfen")).toBeNull();
});

test("ein Schalter: kein Vertragsstatus mehr, die Vorschau rechnet mit Schalter und Laufzeit (#2130)", async () => {
  mockApi(SOURCE_OFF);
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  fireEvent.click((await screen.findByTestId("sponsor-card-s2")).querySelector("button"));
  expect(screen.queryByTestId("sponsor-contract-status")).toBeNull();
  const preview = screen.getByTestId("sponsor-placement-preview");
  expect(preview).toHaveTextContent("Wird ausgespielt");
  fireEvent.click(screen.getByTestId("sponsor-active"));
  expect(preview).toHaveTextContent("Nicht öffentlich");
  fireEvent.click(screen.getByTestId("sponsor-active"));
  fireEvent.change(screen.getByTestId("sponsor-contract-end"), { target: { value: "2020-01-01" } });
  expect(preview).toHaveTextContent("Nicht öffentlich");
  apiMock.patch.mockResolvedValue({ data: {} });
  fireEvent.click(screen.getByTestId("sponsor-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalled());
  expect(apiMock.patch.mock.calls[0][1]).not.toHaveProperty("contract_status");
});

// Event-Sponsoren (#1371): nur der Sponsor sagt, wo er erscheint - „bei allen Events“ oder „bei ausgewählten Events“.
test("Events: bei allen leert die Auswahl, bei ausgewählten verlangt mindestens ein Event", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/dolibarr/sponsors") return { data: SOURCE_OFF };
    if (url === "/sponsors/admin") return { data: [{ id: "s3", name: "Pixelbäckerei", tier: "gold", is_active: true, show_on_events: true, event_ids: ["e1"] }] };
    if (url.startsWith("/events")) return { data: [{ id: "e1", name: "Herbst-LAN" }, { id: "e2", name: "Winter-LAN" }] };
    return { data: [] };
  });
  apiMock.patch.mockResolvedValue({ data: {} });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  fireEvent.click((await screen.findByTestId("sponsor-card-s3")).querySelector("button"));
  expect(screen.getByTestId("sponsor-event-scope-selected")).toBeChecked();
  expect(await screen.findByTestId("sponsor-event-list")).toHaveTextContent("Herbst-LAN");

  fireEvent.click(screen.getByLabelText("Herbst-LAN"));
  fireEvent.click(screen.getByTestId("sponsor-save"));
  await waitFor(() => expect(toastMock.error).toHaveBeenCalledWith("Wähle mindestens ein Event – oder „bei allen Events“."));
  expect(apiMock.patch).not.toHaveBeenCalled();

  fireEvent.click(screen.getByTestId("sponsor-event-scope-all"));
  expect(screen.queryByTestId("sponsor-event-list")).toBeNull();
  fireEvent.click(screen.getByTestId("sponsor-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/sponsors/s3", expect.objectContaining({ show_on_events: true, event_ids: [] })));
});

// Haken „Im Stream zeigen“ (#2783): mit Hinweis, wird gespeichert, keine Stufe gibt ihn vor, die Karte nennt ihn.
test("Im Stream zeigen: Haken mit Hinweis, „Vorgabe der Stufe“ lässt ihn stehen, Speichern schickt ihn mit", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/dolibarr/sponsors") return { data: SOURCE_OFF };
    if (url === "/sponsors/admin") return { data: [
      { id: "s6", name: "Stream GmbH", tier: "main", is_active: true, effective_status: "active", show_on_tv: true, show_on_stream: true },
      { id: "s7", name: "Nur TV GmbH", tier: "main", is_active: true, effective_status: "active", show_on_tv: true, show_on_stream: false },
    ] };
    return { data: [] };
  });
  apiMock.patch.mockResolvedValue({ data: {} });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  expect(await screen.findByTestId("sponsor-stream-s6")).toHaveTextContent("Stream");
  expect(screen.queryByTestId("sponsor-stream-s7")).toBeNull();

  fireEvent.click(screen.getByTestId("sponsor-card-s7").querySelector("button"));
  const box = screen.getByTestId("sponsor-show-stream");
  expect(box).not.toBeChecked();
  expect(screen.getByText("Logo erscheint im Twitch-/YouTube-Stream des Vereins.")).toBeInTheDocument();
  fireEvent.click(box);
  fireEvent.click(screen.getByText("Vorgabe der Stufe"));
  expect(screen.getByTestId("sponsor-show-stream")).toBeChecked();
  fireEvent.click(screen.getByTestId("sponsor-save"));
  await waitFor(() => expect(apiMock.patch).toHaveBeenCalledWith("/sponsors/s7", expect.objectContaining({ show_on_stream: true, show_on_tv: true })));
});

// QR-Codes (#1955): eine aktive Karte mit Website zeigt den fertigen Link mit Quelle „qr“; archivierte und solche ohne
// Website nicht - die Weiterleitung antwortet für sie mit 404, ein gedruckter Code liefe ins Leere.
test("QR-Link nur bei aktiven Sponsoren mit Website", async () => {
  apiMock.get.mockImplementation(async (url) => {
    if (url === "/admin/dolibarr/sponsors") return { data: SOURCE_OFF };
    if (url === "/sponsors/admin") return { data: [
      { id: "q1", name: "Probe Bäckerei", tier: "gold", link: "https://probe-baeckerei.example", is_active: true, effective_status: "active" },
      { id: "q2", name: "Alt GmbH", tier: "bronze", link: "https://alt.example", is_active: false, effective_status: "archived" },
      { id: "q3", name: "Ohne Website", tier: "bronze", is_active: true, effective_status: "active" },
    ] };
    return { data: [] };
  });
  render(<MemoryRouter><AdminSponsorsPage /></MemoryRouter>);
  const qr = await screen.findByTestId("sponsor-qr-link-q1");
  expect(qr).toHaveTextContent("Link für QR-Codes");
  expect(qr.textContent).toMatch(/^.*https?:\/\/\S+\/sponsors\/q1\/besuch\?quelle=qr$/);
  expect(screen.queryByTestId("sponsor-qr-link-q2")).toBeNull();
  expect(screen.queryByTestId("sponsor-qr-link-q3")).toBeNull();
});
