import React from "react";
import { act, render, screen, waitFor } from "@testing-library/react-native";
import { NotificationsScreen } from "./NotificationsScreen";

// Benachrichtigungen (#1307): Vergangenes in der einen Schreibweise („vor 12 Min.“, „gestern“), und die Angabe altert mit,
// solange die Liste offen ist.

jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
const mockItems = [
  { id: "n-1", title: "Neue Nachricht", body: "", kind: "", read: false, created_at: "2026-10-07T11:50:00Z" },
  { id: "n-2", title: "Turnier startet", body: "", kind: "", read: true, created_at: "2026-10-06T08:00:00Z" },
  { id: "n-3", title: "Alte Meldung", body: "", kind: "", read: true, created_at: "2026-10-03T08:00:00Z" },
];
// Ein fester Kontext wie im echten Anbieter - sonst lädt die Liste bei jedem Zeichnen neu.
const mockContext = { items: mockItems, load: () => Promise.resolve(), markAllRead: jest.fn(), openNotification: jest.fn() };
jest.mock("../../notifications/NotificationContext", () => ({ useNotifications: () => mockContext }));

const navigation = { addListener: () => () => undefined } as never;
const route = { key: "Notifications", name: "Notifications" } as never;

afterEach(() => jest.useRealTimers());

test("Zeiten stehen als „vor 12 Min.“, „gestern“ und danach als Tag - und altern mit", async () => {
  jest.useFakeTimers({ now: new Date("2026-10-07T12:02:00Z") });
  await render(<NotificationsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getAllByText("vor 12 Min.").length).toBeGreaterThan(0));
  expect(screen.getByText("gestern")).toBeTruthy();
  expect(screen.getByText("Sa 3. Oktober")).toBeTruthy();
  await act(async () => {
    jest.advanceTimersByTime(60 * 1000);
  });
  expect(screen.getAllByText("vor 13 Min.").length).toBeGreaterThan(0);
  expect(screen.queryByText("vor 12 Min.")).toBeNull();
});
