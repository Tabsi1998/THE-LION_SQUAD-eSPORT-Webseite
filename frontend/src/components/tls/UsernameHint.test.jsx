import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";

// „Benutzername wählen?“ (#2700): nur, wenn der Server `username_hint` meldet - mit dem Weg zur Wahl; Schließen merkt der
// Server, der Hinweis ist dann weg.

const apiMock = { post: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock }));
const authState = { user: null, setUser: vi.fn() };
vi.mock("@/context/AuthContext", () => ({ useOptionalAuth: () => authState }));

const { UsernameHint } = await import("./UsernameHint");

function renderHint() {
  return render(<MemoryRouter><UsernameHint /></MemoryRouter>);
}

beforeEach(() => {
  apiMock.post.mockReset();
  authState.setUser.mockReset();
});

test("steht nur mit username_hint da - mit dem Weg zur Wahl", () => {
  authState.user = { id: "u1", username: "Maxi_Klar", username_hint: false };
  const view = renderHint();
  expect(screen.queryByTestId("username-hint")).toBeNull();
  view.unmount();
  authState.user = { id: "u1", username: "Maxi_Klar", username_hint: true };
  renderHint();
  const hint = screen.getByTestId("username-hint");
  expect(hint).toHaveTextContent("Benutzername wählen?");
  expect(hint).toHaveTextContent("Maxi_Klar");
  expect(hint).toHaveTextContent("„Spieler“");
  expect(screen.getByTestId("username-hint-choose")).toHaveAttribute("href", "/benutzername?next=%2Fmein-bereich");
});

test("Schließen merkt der Server und nimmt den Hinweis weg", async () => {
  authState.user = { id: "u1", username: "Maxi_Klar", username_hint: true };
  apiMock.post.mockResolvedValue({ data: { username_chosen: false, username_choice_required: false, username_hint: false } });
  renderHint();
  await userEvent.click(screen.getByTestId("username-hint-close"));
  expect(screen.queryByTestId("username-hint")).toBeNull();
  expect(apiMock.post).toHaveBeenCalledWith("/users/me/username/hint/close");
  await waitFor(() => expect(authState.setUser).toHaveBeenCalled());
  expect(authState.setUser.mock.calls[0][0]({ id: "u1", username_hint: true }).username_hint).toBe(false);
});
