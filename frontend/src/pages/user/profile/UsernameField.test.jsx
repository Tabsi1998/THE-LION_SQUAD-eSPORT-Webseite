import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { ConfirmDialogProvider } from "@/components/tls/ConfirmDialog";

// Benutzername ändern in den Grunddaten (#2700, Runde 4): mit Rückfrage, höchstens alle 30 Tage, Fehler des Servers am Feld.

const apiMock = { put: vi.fn() };
vi.mock("@/lib/api", () => ({ api: apiMock, formatRequestError: (error, fallback) => error?.response?.data?.detail || fallback }));
vi.mock("sonner", () => ({ toast: { success: vi.fn() } }));

const { UsernameField, usernameLockedUntil } = await import("./UsernameField");

function renderField(user, onChanged = vi.fn()) {
  render(
    <MemoryRouter>
      <ConfirmDialogProvider>
        <UsernameField user={user} onChanged={onChanged} />
      </ConfirmDialogProvider>
    </MemoryRouter>,
  );
  return onChanged;
}

beforeEach(() => {
  apiMock.put.mockReset();
});

test("Ändern fragt nach dem neuen Namen und speichert ihn", async () => {
  apiMock.put.mockResolvedValue({ data: { username: "Nachtfalke" } });
  const onChanged = renderField({ id: "u1", username: "Morgenfalke", username_chosen: true });
  expect(screen.getByTestId("profile-username-current")).toHaveTextContent("Morgenfalke");
  expect(screen.getByTestId("profile-username-hint")).toHaveTextContent("höchstens alle 30 Tage");
  await userEvent.click(screen.getByTestId("profile-username-change"));
  const input = await screen.findByTestId("confirm-dialog-input");
  expect(input).toHaveValue("Morgenfalke");
  expect(screen.getByTestId("confirm-dialog")).toHaveTextContent("Dein alter Profil-Link führt 90 Tage zum neuen Namen");

  await userEvent.click(screen.getByTestId("confirm-dialog-confirm"));
  expect(screen.getByTestId("confirm-dialog-problem")).toHaveTextContent("Das ist schon dein Benutzername.");
  await userEvent.clear(input);
  await userEvent.type(input, "Nachtfalke");
  await userEvent.click(screen.getByTestId("confirm-dialog-confirm"));
  await waitFor(() => expect(apiMock.put).toHaveBeenCalledWith("/users/me/username", { username: "Nachtfalke" }));
  await waitFor(() => expect(onChanged).toHaveBeenCalled());
});

test("Fehler des Servers stehen am Feld", async () => {
  apiMock.put.mockImplementation(async () => {
    throw Object.assign(new Error("409"), { response: { status: 409, data: { detail: "Benutzername ist reserviert" } } });
  });
  renderField({ id: "u1", username: "Morgenfalke", username_chosen: true });
  await userEvent.click(screen.getByTestId("profile-username-change"));
  const input = await screen.findByTestId("confirm-dialog-input");
  await userEvent.clear(input);
  await userEvent.type(input, "Support");
  await userEvent.click(screen.getByTestId("confirm-dialog-confirm"));
  expect(await screen.findByTestId("profile-username-error")).toHaveTextContent("Benutzername ist reserviert");
});

test("innerhalb von 30 Tagen nach der letzten Änderung ist der Knopf aus", () => {
  const changed = new Date(Date.now() - 10 * 24 * 60 * 60 * 1000).toISOString();
  renderField({ id: "u1", username: "Morgenfalke", username_chosen: true, username_changed_at: changed });
  expect(screen.getByTestId("profile-username-change")).toBeDisabled();
  expect(screen.getByTestId("profile-username-hint")).toHaveTextContent("Wieder änderbar ab");
  expect(usernameLockedUntil(new Date(Date.now() - 31 * 24 * 60 * 60 * 1000).toISOString())).toBeNull();
  expect(usernameLockedUntil(null)).toBeNull();
});

test("ein automatisch vergebener Name wird zuerst gewählt", () => {
  renderField({ id: "u1", username: "Loewe4711", username_chosen: false });
  expect(screen.queryByTestId("profile-username-change")).toBeNull();
  expect(screen.getByTestId("profile-username-choose")).toHaveAttribute("href", "/benutzername?next=%2Fmein-bereich%2Fprofil");
});
