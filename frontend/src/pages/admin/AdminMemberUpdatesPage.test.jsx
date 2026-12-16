import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

// „Was ist neu“ für Mitglieder (#3056): Entwurf anlegen, Satzzahl sehen, freigeben, zurückziehen.

const apiMock = { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() };
const confirmMock = vi.fn(async () => true);
vi.mock("@/lib/api", () => ({ api: apiMock, formatApiError: (detail) => detail || "Fehler" }));
vi.mock("@/components/tls/AdminLayout", () => ({ AdminLayout: ({ children }) => <div>{children}</div> }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));
vi.mock("@/components/tls/ImageUpload", () => ({ ImageUpload: () => <div data-testid="image-upload-stub" /> }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { default: AdminMemberUpdatesPage } = await import("./AdminMemberUpdatesPage");

const DRAFT = { id: "n1", title: "Die Website lädt sich selbst neu", text: "Du musst nichts mehr anklicken. Viel Spaß!", version: "1.140.0", status: "draft", image_url: null, published_at: null };

beforeEach(() => {
  vi.clearAllMocks();
  apiMock.get.mockResolvedValue({ data: { items: [DRAFT] } });
  apiMock.post.mockResolvedValue({ data: {} });
});

test("ein Entwurf lässt sich freigeben - erst nach Rückfrage", async () => {
  const user = userEvent.setup();
  render(<AdminMemberUpdatesPage />);
  const row = await screen.findByTestId("member-updates-row-n1");
  expect(within(row).getByTestId("member-updates-status-n1")).toHaveTextContent("Entwurf");
  expect(row).toHaveTextContent("Version 1.140.0");
  await user.click(within(row).getByTestId("member-updates-publish-n1"));
  expect(confirmMock).toHaveBeenCalled();
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/member-updates/n1/publish"));
});

test("eine freigegebene Notiz lässt sich zurückziehen", async () => {
  apiMock.get.mockResolvedValue({ data: { items: [{ ...DRAFT, status: "published", published_at: "2026-12-14T09:00:00Z" }] } });
  const user = userEvent.setup();
  render(<AdminMemberUpdatesPage />);
  expect(await screen.findByTestId("member-updates-status-n1")).toHaveTextContent("Freigegeben");
  await user.click(screen.getByTestId("member-updates-unpublish-n1"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/member-updates/n1/unpublish"));
});

test("neue Notiz: der Hinweis zählt die Sätze, Speichern legt einen Entwurf an", async () => {
  apiMock.get.mockResolvedValue({ data: { items: [] } });
  const user = userEvent.setup();
  render(<AdminMemberUpdatesPage />);
  expect(await screen.findByTestId("member-updates-empty")).toBeInTheDocument();
  await user.click(screen.getByTestId("member-updates-new"));
  await user.type(screen.getByTestId("member-update-title"), "Neu");
  await user.type(screen.getByTestId("member-update-text"), "Nur ein Satz");
  expect(screen.getByTestId("member-update-hint")).toHaveTextContent("1 Satz · 12/700 Zeichen – mindestens 2 Sätze.");
  await user.type(screen.getByTestId("member-update-text"), ". Und noch einer.");
  expect(screen.getByTestId("member-update-hint")).toHaveTextContent("2 Sätze");
  await user.click(screen.getByTestId("member-update-save"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/admin/member-updates", expect.objectContaining({ title: "Neu", text: "Nur ein Satz. Und noch einer." })));
});
