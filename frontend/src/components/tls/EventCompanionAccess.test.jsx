import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";

// Die Sicht einer Begleitperson (#2615): nur der eigene Eintrag, Konto verknüpfen mit dem Link. Erfundene Daten.

const apiMock = { post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback }));
vi.mock("sonner", () => ({ toast: { success: vi.fn(), error: vi.fn() } }));

const { EventCompanionAccess } = await import("./EventCompanionAccess");

const ACCESS = { name: "Gast Anna", registrant_name: "Paula", status: "registered", account_linked: false, is_you: false, can_link_account: false };
const renderAccess = ({ event, ...props }) => render(<MemoryRouter><EventCompanionAccess event={{ id: "e-1", ...event }} {...props} /></MemoryRouter>);

beforeEach(() => apiMock.post.mockReset());

test("ohne Begleit-Zugang nichts", () => {
  const { container } = renderAccess({ event: {} });
  expect(container.querySelector("[data-testid='event-companion-access']")).toBeNull();
});

test("ohne Konto: Name, mit wem, Hinweis zum Link und ein Weg zum Anmelden", () => {
  renderAccess({ event: { companion_access: ACCESS }, user: null, accessToken: "abc" });
  expect(screen.getByTestId("event-companion-status")).toHaveTextContent("Du bist als Begleitung dabei");
  expect(screen.getByTestId("event-companion-name")).toHaveTextContent("Gast Anna · mit Paula");
  expect(screen.getByText(/Gib ihn nicht weiter/)).toBeInTheDocument();
  expect(screen.getByRole("link", { name: "Anmelden" })).toBeInTheDocument();
  // Abstimmen nur mit eigenem Konto (Entscheidung 29.11.2026) - der Weg dahin steht da, das Token nicht im Login-Link.
  expect(screen.getByTestId("event-companion-vote-hint")).toHaveTextContent("Zum Abstimmen melde dich an und verknüpfe deinen Link mit deinem Konto.");
  expect(screen.getByRole("link", { name: "Anmelden" }).getAttribute("href")).not.toContain("access");
  expect(screen.queryByTestId("event-companion-claim")).toBeNull();
});

test("Warteliste wird genannt", () => {
  renderAccess({ event: { companion_access: { ...ACCESS, status: "waitlist" } } });
  expect(screen.getByTestId("event-companion-status")).toHaveTextContent("Warteliste");
});

test("mit Konto verknüpfen schickt den Link mit und lädt neu", async () => {
  apiMock.post.mockResolvedValue({ data: {} });
  const onChanged = vi.fn();
  renderAccess({ event: { companion_access: { ...ACCESS, can_link_account: true } }, user: { id: "u-anna" }, accessToken: "abc", onChanged });
  fireEvent.click(screen.getByTestId("event-companion-claim"));
  await waitFor(() => expect(apiMock.post).toHaveBeenCalledWith("/events/e-1/companion/account", null, { params: { access: "abc" } }));
  await waitFor(() => expect(onChanged).toHaveBeenCalledTimes(1));
});
