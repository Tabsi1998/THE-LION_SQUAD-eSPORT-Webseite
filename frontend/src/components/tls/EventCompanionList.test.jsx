import { fireEvent, render, screen, waitFor } from "@testing-library/react";

// Deine Begleitung (#2615): Link erstellen, per Mail schicken nur auf Knopfdruck, neuer Link mit Rückfrage. Erfundene Daten.

const apiMock = { post: vi.fn(), delete: vi.fn() };
const confirmMock = vi.fn();
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));
vi.mock("@/components/tls/ConfirmDialog", () => ({ useConfirm: () => confirmMock }));

const { EventCompanionList } = await import("./EventCompanionList");

const EVENT = { id: "e-1" };
const OWN = { companions: [
  { id: "c1", name: "Gast Anna", email: "anna@gast-test.at", has_link: false, account_linked: false },
  { id: "c2", name: "Gast Ben", email: null, has_link: true, account_linked: false },
  { id: "c3", name: "Gast Carla", email: null, has_link: true, account_linked: true },
] };

beforeEach(() => {
  apiMock.post.mockReset();
  apiMock.delete.mockReset();
  confirmMock.mockReset();
});

test("ohne Namen (Altbestand) nichts", () => {
  const { container } = render(<EventCompanionList event={EVENT} own={{ companion_count: 2 }} />);
  expect(container).toBeEmptyDOMElement();
});

test("Link erstellen zeigt den Link einmal; die Mail geht nur über ihren Knopf", async () => {
  apiMock.post.mockResolvedValue({ data: { url: "/events/silvester?access=abc", absolute_url: "https://lionsquad.test/events/silvester?access=abc" } });
  const onChanged = vi.fn();
  render(<EventCompanionList event={EVENT} own={OWN} onChanged={onChanged} />);
  expect(screen.getByTestId("event-companion-c1-state")).toHaveTextContent("Noch kein Link");
  expect(screen.getByTestId("event-companion-c3-state")).toHaveTextContent("Konto verknüpft");
  // Mit Konto bleiben die Link-Knöpfe da (Review 3) - dazu „Verknüpfung lösen“.
  expect(screen.getByTestId("event-companion-c3-link")).toBeInTheDocument();
  expect(screen.getByTestId("event-companion-c3-unlink")).toBeInTheDocument();
  expect(screen.queryByTestId("event-companion-c1-unlink")).toBeNull();
  expect(screen.queryByTestId("event-companion-c2-mail")).toBeNull();
  fireEvent.click(screen.getByTestId("event-companion-c1-link"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e-1/registrations/me/companions/c1/link", { send_mail: false }));
  expect(await screen.findByTestId("event-companion-c1-url")).toHaveValue("https://lionsquad.test/events/silvester?access=abc");
  expect(confirmMock).not.toHaveBeenCalled();
  expect(onChanged).toHaveBeenCalledTimes(1);
  fireEvent.click(screen.getByTestId("event-companion-c1-mail"));
  await waitFor(() => expect(apiMock.post).toHaveBeenLastCalledWith("/events/e-1/registrations/me/companions/c1/link", { send_mail: true }));
});

test("ein neuer Link fragt vorher - abgebrochen geht nichts hinaus", async () => {
  confirmMock.mockResolvedValue(false);
  render(<EventCompanionList event={EVENT} own={OWN} />);
  fireEvent.click(screen.getByTestId("event-companion-c2-link"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
  expect(apiMock.post).not.toHaveBeenCalled();
});

test("ein Fehler steht an der Begleitung", async () => {
  apiMock.post.mockRejectedValue(Object.assign(new Error("Fehler"), { response: { status: 429, data: { detail: "Die Mail ist gerade erst hinausgegangen – bitte in ein paar Minuten noch einmal." } } }));
  render(<EventCompanionList event={EVENT} own={OWN} />);
  fireEvent.click(screen.getByTestId("event-companion-c1-mail"));
  expect(await screen.findByText(/gerade erst hinausgegangen/)).toBeInTheDocument();
});

test("mit Konto: neuer Link fragt nach dem Lösen und schickt unlink_account; „Verknüpfung lösen“ geht an den Server", async () => {
  apiMock.post.mockResolvedValue({ data: { url: "/events/x?access=neu" } });
  apiMock.delete.mockResolvedValue({ data: {} });
  confirmMock.mockResolvedValue(true);
  const onChanged = vi.fn();
  render(<EventCompanionList event={EVENT} own={OWN} onChanged={onChanged} />);
  fireEvent.click(screen.getByTestId("event-companion-c3-link"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e-1/registrations/me/companions/c3/link", { send_mail: false, unlink_account: true }));
  expect(confirmMock.mock.calls[0][0].title).toBe("Verknüpfung lösen?");
  fireEvent.click(screen.getByTestId("event-companion-c3-unlink"));
  await waitFor(() => expect(apiMock.delete).toHaveBeenCalledWith("/events/e-1/registrations/me/companions/c3/account"));
});

test("mit Konto und abgebrochen: kein neuer Link", async () => {
  confirmMock.mockResolvedValue(false);
  render(<EventCompanionList event={EVENT} own={OWN} />);
  fireEvent.click(screen.getByTestId("event-companion-c3-link"));
  await waitFor(() => expect(confirmMock).toHaveBeenCalledTimes(1));
  expect(apiMock.post).not.toHaveBeenCalled();
});
