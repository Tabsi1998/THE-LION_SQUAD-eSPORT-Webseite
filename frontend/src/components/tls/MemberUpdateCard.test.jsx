import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { MEMBER_UPDATE_SEEN_KEY } from "@/lib/memberUpdates";

// „Was ist neu“ für Mitglieder (#3056): die Karte auf dem Dashboard kommt einmal je freigegebener Notiz.

const apiMock = { get: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));

const { MemberUpdateCard } = await import("./MemberUpdateCard");

const fresh = () => ({ id: "n1", title: "Die Website lädt sich selbst neu", text: "Du musst nichts mehr anklicken. Viel Spaß!", version: "1.140.0", image_url: null, published_at: new Date(Date.now() - 3600_000).toISOString() });

beforeEach(() => {
  window.localStorage.clear();
  apiMock.get.mockReset();
});

test("eine neue Notiz erscheint und verschwindet mit „Gelesen“ für immer", async () => {
  apiMock.get.mockResolvedValue({ data: { update: fresh() } });
  const user = userEvent.setup();
  const { unmount } = render(<MemoryRouter><MemberUpdateCard /></MemoryRouter>);
  const card = await screen.findByTestId("member-update-card");
  expect(apiMock.get).toHaveBeenCalledWith("/member-updates/latest");
  expect(card).toHaveTextContent("Was ist neu · Version 1.140.0");
  expect(screen.getByRole("heading", { name: "Die Website lädt sich selbst neu" })).toBeInTheDocument();
  expect(screen.getByTestId("member-update-more")).toHaveAttribute("href", "/neu");
  await user.click(screen.getByTestId("member-update-dismiss"));
  expect(screen.queryByTestId("member-update-card")).toBeNull();
  expect(window.localStorage.getItem(MEMBER_UPDATE_SEEN_KEY)).toBe("n1");
  unmount();

  render(<MemoryRouter><MemberUpdateCard /></MemoryRouter>);
  await waitFor(() => expect(apiMock.get).toHaveBeenCalledTimes(2));
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(screen.queryByTestId("member-update-card")).toBeNull();
});

test("ohne freigegebene Notiz oder wenn der Abruf scheitert, bleibt die Stelle leer", async () => {
  apiMock.get.mockResolvedValueOnce({ data: { update: null } });
  const { unmount } = render(<MemoryRouter><MemberUpdateCard /></MemoryRouter>);
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(screen.queryByTestId("member-update-card")).toBeNull();
  unmount();
  apiMock.get.mockRejectedValueOnce(new Error("offline"));
  render(<MemoryRouter><MemberUpdateCard /></MemoryRouter>);
  await new Promise((resolve) => setTimeout(resolve, 0));
  expect(screen.queryByTestId("member-update-card")).toBeNull();
});
