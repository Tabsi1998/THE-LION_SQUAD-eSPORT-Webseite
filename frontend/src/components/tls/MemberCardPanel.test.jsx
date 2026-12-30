import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { runAtTestClock } from "@/testClock";

// Feste Uhr (#1307): die Datums-Texte lassen das laufende Jahr weg und sagen „heute“/„morgen“.
runAtTestClock();

// Mitgliedskarte im Web (#346, #1335, #1256): die Karte wie auf „Mitglied werden“, daneben der QR-Code mit dem Prüflink,
// der sich vor Ablauf erneuert; „Als Bild speichern“ nimmt die Karte ohne Code; ohne Netz die zuletzt geladene Karte mit
// „Stand“ und „Prüfcode braucht Netz“; ohne gültige Karte bleibt die Stelle leer.

const apiMock = { get: vi.fn(), post: vi.fn() };
const toBlobMock = vi.fn(async () => new Blob(["png"], { type: "image/png" }));
const shareMock = vi.fn(async () => "downloaded");
vi.mock("@/lib/api", () => ({ api: apiMock, API: "/api" }));
vi.mock("html-to-image", () => ({ toBlob: (...args) => toBlobMock(...args) }));
vi.mock("@/context/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-paula" } }) }));
vi.mock("@/components/tls/BrandedQRCode", () => ({ BrandedQRCode: ({ value }) => <div data-testid="qr">{value}</div> }));
vi.mock("@/lib/memberCardOffline", async () => {
  const actual = await vi.importActual("@/lib/memberCardOffline");
  return { ...actual, shareOrDownload: (...args) => shareMock(...args), storeOfflineCardImage: vi.fn(async () => true) };
});

const { MemberCardPanel } = await import("./MemberCardPanel");
const { clearOfflineCard, saveOfflineCard } = await import("@/lib/memberCardOffline");

function card(expiresInMs) {
  return {
    status: "valid", club_name: "THE LION SQUAD", name: "Paula", member_number: "TLS-0007", type_label: "Ordentliches Mitglied",
    member_since: "2024-03-01", valid_until: "2026-12-31", verify_url: "https://lionsquad.at/karte/pruefen/abc123",
    token_expires_at: new Date(Date.now() + expiresInMs).toISOString(), accent_color: "#FFD700",
  };
}

beforeEach(async () => {
  vi.clearAllMocks();
  await clearOfflineCard();
});

test("zeigt die Karte und den QR-Code mit dem Prüflink; „Code erneuern“ holt einen neuen", async () => {
  apiMock.get.mockResolvedValue({ data: card(5 * 60 * 1000) });
  const user = userEvent.setup();
  render(<MemberCardPanel />);
  expect(await screen.findByTestId("member-card")).toBeInTheDocument();
  expect(screen.getByTestId("qr")).toHaveTextContent("https://lionsquad.at/karte/pruefen/abc123");
  expect(screen.getByTestId("member-card-art")).toHaveTextContent("PaulaNr. TLS-0007 · seit 2024Ordentliches Mitglied · gültig bis 31.12.2026");
  expect(screen.getByText("Gültig bis 31.12.2026")).toBeInTheDocument();
  expect(screen.queryByTestId("member-card-art-offline")).toBeNull();
  expect(apiMock.get).toHaveBeenCalledTimes(1);

  await user.click(screen.getByTestId("member-card-refresh"));
  expect(apiMock.get).toHaveBeenCalledTimes(2);
  expect(apiMock.get).toHaveBeenLastCalledWith("/account/member-card");
});

test("„Als Bild speichern“: die Karte ohne gültigen Prüfcode, am Handy teilen, sonst herunterladen", async () => {
  apiMock.get.mockResolvedValue({ data: card(5 * 60 * 1000) });
  const user = userEvent.setup();
  render(<MemberCardPanel />);
  await screen.findByTestId("member-card");
  await user.click(screen.getByTestId("member-card-save-image"));
  await waitFor(() => expect(shareMock).toHaveBeenCalledWith(expect.any(Blob), "mitgliedskarte.png"));
  const node = toBlobMock.mock.calls.at(-1)[0];
  expect(node).toBe(screen.getByTestId("member-card-image"));
  expect(node).toHaveTextContent("Prüfcode braucht Netz");
  expect(node.textContent).not.toContain("abc123");
  expect(node.querySelector("[data-testid=qr]")).toBeNull();
});

test("ohne Netz: die zuletzt geladene Karte mit Stand und „Prüfcode braucht Netz“", async () => {
  saveOfflineCard("u-paula", card(60 * 1000), new Date("2026-10-07T16:05:00Z"));
  apiMock.get.mockRejectedValue(new Error("Network Error"));
  render(<MemberCardPanel />);
  expect(await screen.findByTestId("member-card-offline")).toHaveTextContent("Stand: Mi 7. Oktober · 18:05");
  expect(screen.getByTestId("member-card-art-offline")).toHaveTextContent("Prüfcode braucht Netz");
  expect(screen.queryByTestId("qr")).toBeNull();
});

test("ohne Netz und ohne gespeicherte Karte ein Hinweis; ohne gültige Karte bleibt die Stelle leer", async () => {
  apiMock.get.mockRejectedValue(new Error("Network Error"));
  const { unmount } = render(<MemberCardPanel />);
  expect(await screen.findByTestId("member-card-error")).toHaveTextContent("Die Karte konnte gerade nicht geladen werden.");
  unmount();
  apiMock.get.mockResolvedValue({ data: { status: "none", club_name: "THE LION SQUAD" } });
  const { container } = render(<MemberCardPanel />);
  await vi.waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
  expect(container).toBeEmptyDOMElement();
});

test("erneuert den Code von selbst, bevor er abläuft", async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true });
  try {
    apiMock.get.mockResolvedValue({ data: card(90 * 1000) });
    render(<MemberCardPanel />);
    expect(await screen.findByTestId("member-card")).toBeInTheDocument();
    expect(apiMock.get).toHaveBeenCalledTimes(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(31 * 1000); });
    expect(apiMock.get).toHaveBeenCalledTimes(2);
  } finally {
    vi.useRealTimers();
  }
});

test("Google Wallet (#2692): Knopf nur, wenn eingerichtet; er öffnet Googles Speichern-Seite, Fehler stehen darunter", async () => {
  apiMock.get.mockResolvedValue({ data: card(5 * 60 * 1000) });
  const { unmount } = render(<MemberCardPanel />);
  await screen.findByTestId("member-card");
  expect(screen.queryByTestId("member-card-google-wallet")).toBeNull();
  unmount();

  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  apiMock.get.mockResolvedValue({ data: { ...card(5 * 60 * 1000), google_wallet: true } });
  apiMock.post.mockResolvedValueOnce({ data: { save_url: "https://pay.google.com/gp/v/save/jwt" } });
  const user = userEvent.setup();
  render(<MemberCardPanel />);
  await user.click(await screen.findByTestId("member-card-google-wallet"));
  expect(apiMock.post).toHaveBeenCalledWith("/account/member-card/google-wallet");
  expect(assign).toHaveBeenCalledWith("https://pay.google.com/gp/v/save/jwt");

  apiMock.post.mockRejectedValueOnce({ response: { data: { detail: "Google Wallet ist gerade nicht erreichbar. Bitte später noch einmal." } } });
  await user.click(screen.getByTestId("member-card-google-wallet"));
  expect(await screen.findByTestId("member-card-google-wallet-error")).toHaveTextContent("nicht erreichbar");
  vi.unstubAllGlobals();
});

test("Apple Wallet (#3243): Knopf nur, wenn eingerichtet und auf einem Apple-Gerät; er ist ein Link auf die .pkpass-Datei", async () => {
  const iphone = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1";
  const android = "Mozilla/5.0 (Linux; Android 15; Pixel 9) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Mobile Safari/537.36";
  const agent = vi.spyOn(window.navigator, "userAgent", "get").mockReturnValue(iphone);
  apiMock.get.mockResolvedValue({ data: card(5 * 60 * 1000) });
  let view = render(<MemberCardPanel />);
  await screen.findByTestId("member-card");
  expect(screen.queryByTestId("member-card-apple-wallet")).toBeNull();
  view.unmount();

  apiMock.get.mockResolvedValue({ data: { ...card(5 * 60 * 1000), apple_wallet: true } });
  agent.mockReturnValue(android);
  view = render(<MemberCardPanel />);
  await screen.findByTestId("member-card");
  expect(screen.queryByTestId("member-card-apple-wallet")).toBeNull();
  view.unmount();

  agent.mockReturnValue(iphone);
  render(<MemberCardPanel />);
  const link = await screen.findByTestId("member-card-apple-wallet");
  expect(link.tagName).toBe("A");
  expect(link).toHaveAttribute("href", "/api/account/member-card/apple-wallet");
  expect(link).toHaveTextContent("Zu Apple Wallet hinzufügen");
  expect(screen.queryByTestId("member-card-google-wallet")).toBeNull();
  agent.mockRestore();
});

test("Apple Wallet (#3243): vor dem Öffnen frischt der api-Client die Anmeldung auf", async () => {
  const agent = vi.spyOn(window.navigator, "userAgent", "get").mockReturnValue("Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) Safari/605.1.15");
  const assign = vi.fn();
  vi.stubGlobal("location", { ...window.location, assign });
  apiMock.get.mockResolvedValue({ data: { ...card(5 * 60 * 1000), apple_wallet: true } });
  render(<MemberCardPanel />);
  const user = userEvent.setup();
  await user.click(await screen.findByTestId("member-card-apple-wallet"));
  await waitFor(() => expect(assign).toHaveBeenCalledWith("/api/account/member-card/apple-wallet"));
  expect(apiMock.get).toHaveBeenCalledWith("/auth/me");

  assign.mockClear();
  apiMock.get.mockRejectedValueOnce({ response: { status: 401 } });
  await user.click(screen.getByTestId("member-card-apple-wallet"));
  expect(await screen.findByTestId("member-card-google-wallet-error")).toHaveTextContent("Apple Wallet ist gerade nicht erreichbar");
  expect(assign).not.toHaveBeenCalled();
  vi.unstubAllGlobals();
  agent.mockRestore();
});
