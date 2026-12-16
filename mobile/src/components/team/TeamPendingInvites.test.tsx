import React from "react";
import { Alert } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { TeamPendingInvites } from "./TeamPendingInvites";

// Offene Einladungen zurückziehen (#2173 Teil 3, Web #2113): Liste, Rückfrage, DELETE mit kodierten Kennungen.

const mockGet = jest.fn();
const mockDelete = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), delete: (...args: unknown[]) => mockDelete(...args) },
  errorMessage: (_error: unknown, fallback: string) => fallback,
}));

const invite = { id: "inv-1", status: "pending", created_at: null, user: { id: "u-2", username: "testlöwe" }, inviter: { id: "u-1", username: "leitung" } };

const pressInAlert = (label: string) => jest.spyOn(Alert, "alert").mockImplementation((...args: unknown[]) => {
  const buttons = args[2] as Array<{ text: string; onPress?: () => void }> | undefined;
  buttons?.find((button) => button.text === label)?.onPress?.();
});

beforeEach(() => {
  mockGet.mockReset();
  mockDelete.mockReset();
  jest.restoreAllMocks();
});

test("ohne offene Einladung kein Abschnitt", async () => {
  mockGet.mockResolvedValue({ data: [] });
  await render(<TeamPendingInvites teamId="team-1" />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledWith("/teams/team-1/invites"));
  expect(screen.queryByTestId("team-pending-invites")).toBeNull();
});

test("Zurückziehen nach Rückfrage: DELETE, Zeile weg, Rückmeldung an die Seite", async () => {
  mockGet.mockResolvedValue({ data: [invite] });
  mockDelete.mockResolvedValue({ data: { ok: true } });
  const alert = pressInAlert("Zurückziehen");
  const onWithdrawn = jest.fn();
  await render(<TeamPendingInvites teamId="löwen team" onWithdrawn={onWithdrawn} />);
  await waitFor(() => expect(screen.getByText("Offene Einladungen (1)")).toBeTruthy());
  expect(screen.getByText("eingeladen von leitung")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("team-pending-invite-withdraw-inv-1"));
  await waitFor(() => expect(mockDelete).toHaveBeenCalledWith("/teams/l%C3%B6wen%20team/invites/inv-1"));
  expect(alert.mock.calls[0][0]).toBe("Einladung zurückziehen?");
  await waitFor(() => expect(screen.queryByTestId("team-pending-invites")).toBeNull());
  expect(onWithdrawn).toHaveBeenCalledWith("u-2");
});

test("„Behalten“ zieht nichts zurück", async () => {
  mockGet.mockResolvedValue({ data: [invite] });
  pressInAlert("Behalten");
  await render(<TeamPendingInvites teamId="team-1" />);
  await waitFor(() => expect(screen.getByTestId("team-pending-invite-inv-1")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-pending-invite-withdraw-inv-1"));
  expect(mockDelete).not.toHaveBeenCalled();
  expect(screen.getByTestId("team-pending-invite-inv-1")).toBeTruthy();
});

test("Fehler beim Zurückziehen: Hinweis und Liste neu geladen", async () => {
  mockGet.mockResolvedValue({ data: [invite] });
  mockDelete.mockRejectedValue(new Error("404"));
  pressInAlert("Zurückziehen");
  await render(<TeamPendingInvites teamId="team-1" />);
  await waitFor(() => expect(screen.getByTestId("team-pending-invite-inv-1")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("team-pending-invite-withdraw-inv-1"));
  await waitFor(() => expect(screen.getByText("Die Einladung konnte nicht zurückgezogen werden.")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledTimes(2);
});

test("Ladefehler zeigt Hinweis, kaputte Kennung fragt nicht", async () => {
  await render(<TeamPendingInvites teamId="a/b" />);
  await waitFor(() => expect(screen.getByTestId("team-pending-invites-error")).toBeTruthy());
  expect(mockGet).not.toHaveBeenCalled();
});

test("neue Einladung lädt die Liste neu", async () => {
  mockGet.mockResolvedValue({ data: [] });
  const view = await render(<TeamPendingInvites teamId="team-1" reloadKey={0} />);
  await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));
  mockGet.mockResolvedValue({ data: [invite] });
  await view.rerender(<TeamPendingInvites teamId="team-1" reloadKey={1} />);
  await waitFor(() => expect(screen.getByTestId("team-pending-invite-inv-1")).toBeTruthy());
});
