import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// Prüfkonto für die App-Stores (#3146): anlegen, Zugangsdaten einmal zeigen, sperren, löschen.

const apiMock = { get: vi.fn(), post: vi.fn(), delete: vi.fn() };
const toastMock = { success: vi.fn(), error: vi.fn() };

vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => String(detail || "Fehler") }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => async () => true }));
vi.mock("sonner", () => ({ toast: toastMock }));

const AppReviewAccountPanel = (await import("./AppReviewAccountPanel")).default;

const ACTIVE = { exists: true, lifetime_days: 60, username: "AppReview", created_at: "2026-12-16T10:00:00Z", expires_at: "2027-02-14T10:00:00Z", locked: false };

beforeEach(() => {
  vi.clearAllMocks();
});

test("ohne Superadmin-Recht bleibt der Block weg", async () => {
  apiMock.get.mockRejectedValue({ response: { status: 403 } });
  const { container } = render(<AppReviewAccountPanel />);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledWith("/admin/review-account"));
  expect(container).toBeEmptyDOMElement();
});

test("anlegen zeigt Kennung und Passwort genau dann", async () => {
  const user = userEvent.setup();
  apiMock.get.mockResolvedValue({ data: { exists: false, lifetime_days: 60 } });
  apiMock.post.mockResolvedValue({ data: { login: "app-review-1a2b3c4d@example.com", password: "abcde-fghij-kmnpq-rstuv", status: ACTIVE } });
  render(<AppReviewAccountPanel />);
  await user.click(await screen.findByTestId("review-account-create"));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/review-account");
  expect(await screen.findByTestId("review-account-login")).toHaveTextContent("app-review-1a2b3c4d@example.com");
  expect(screen.getByTestId("review-account-password")).toHaveTextContent("abcde-fghij-kmnpq-rstuv");
  expect(screen.getByTestId("review-account-status")).toHaveTextContent("aktiv bis");
});

test("ein bestehendes Konto zeigt keine Zugangsdaten, lässt sich sperren und löschen", async () => {
  const user = userEvent.setup();
  apiMock.get.mockResolvedValue({ data: ACTIVE });
  apiMock.post.mockResolvedValue({ data: { ...ACTIVE, locked: true, locked_reason: "manual" } });
  apiMock.delete.mockResolvedValue({ data: { exists: false, lifetime_days: 60 } });
  render(<AppReviewAccountPanel />);
  await user.click(await screen.findByTestId("review-account-lock"));
  expect(apiMock.post).toHaveBeenCalledWith("/admin/review-account/lock");
  expect(screen.queryByTestId("review-account-credentials")).toBeNull();
  await waitFor(() => expect(screen.getByTestId("review-account-status")).toHaveTextContent("gesperrt"));
  await user.click(screen.getByTestId("review-account-delete"));
  expect(apiMock.delete).toHaveBeenCalledWith("/admin/review-account");
  expect(await screen.findByTestId("review-account-create")).toBeInTheDocument();
});
