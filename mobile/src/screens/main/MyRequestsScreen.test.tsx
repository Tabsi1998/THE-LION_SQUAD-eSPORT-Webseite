import React from "react";
import { Linking } from "react-native";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { MyRequestsScreen, roomText, statusLabel } from "./MyRequestsScreen";

// Meine Anfragen (#2252): Stand, Verlauf und der Weg ins offene Ticket im Discord. „Noch keine Anfragen“ nur nach einer
// erfolgreichen, leeren Antwort. Erfundene Daten.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({ api: { get: (...args: unknown[]) => mockGet(...args) } }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const navigation = { navigate: jest.fn() } as never;
const route = { key: "own-requests", name: "MyRequests" } as never;

const OPEN = {
  id: "c-1", topic_label: "Support", subject: "Anmeldung klappt nicht", message: "Hallo Team", status: "answered", created_at: "2026-12-20T10:00:00Z",
  replies: [{ text: "Schau bitte nach", at: "2026-12-20T11:00:00Z", team: true, author: "Team Support" }, { text: "Danke!", at: "2026-12-20T12:00:00Z", team: false, author: "Du" }],
  ticket: { state: "open", url: "https://discord.com/channels/1/2", claimed_by_name: "Alex", deleted_at: null },
};
const CLOSED = { id: "c-2", topic_label: "Verein und Mitgliedschaft", subject: "", message: "Frage", status: "closed", created_at: "2026-12-01T10:00:00Z", replies: [], ticket: null };

beforeEach(() => {
  jest.clearAllMocks();
});

test("Stand, Verlauf und „Im Discord öffnen“ für das offene Ticket", async () => {
  mockGet.mockResolvedValue({ data: { items: [OPEN, CLOSED] } });
  const openURL = jest.spyOn(Linking, "openURL").mockResolvedValue(true);
  await render(<MyRequestsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("my-request-c-1")).toBeTruthy());
  expect(mockGet).toHaveBeenCalledWith("/tickets/mine");
  expect(screen.getByTestId("my-request-status-c-1")).toHaveTextContent(/Beantwortet · Support/);
  expect(screen.getByTestId("my-request-status-c-2")).toHaveTextContent(/Geschlossen/);
  expect(screen.getByTestId("my-request-reply-c-1-0")).toHaveTextContent(/Team Support/);
  expect(screen.getByTestId("my-request-reply-c-1-1")).toHaveTextContent(/Du/);
  expect(screen.getByTestId("my-request-room-c-1")).toHaveTextContent(/übernommen von Alex/);
  expect(screen.queryByTestId("my-request-open-c-2")).toBeNull();
  await fireEvent.press(screen.getByTestId("my-request-open-c-1"));
  expect(openURL).toHaveBeenCalledWith("https://discord.com/channels/1/2");
  openURL.mockRestore();
});

test("leer heißt „Noch keine Anfragen“, ein Ladefehler nicht", async () => {
  mockGet.mockResolvedValueOnce({ data: { items: [] } });
  const view = await render(<MyRequestsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("my-requests-empty")).toBeTruthy());
  await view.unmount();
  mockGet.mockRejectedValueOnce(new Error("boom"));
  await render(<MyRequestsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("my-requests-error")).toBeTruthy());
  expect(screen.queryByTestId("my-requests-empty")).toBeNull();
  mockGet.mockResolvedValueOnce({ data: { items: [CLOSED] } });
  await fireEvent.press(screen.getByTestId("my-requests-error-retry"));
  await waitFor(() => expect(screen.getByTestId("my-request-c-2")).toBeTruthy());
  expect(screen.queryByTestId("my-requests-error")).toBeNull();
});

test("ein geschlossenes Ticket mit Link bekommt keinen Knopf in den Discord", async () => {
  const closedRoom = { ...CLOSED, ticket: { state: "closed", url: "https://discord.com/channels/1/3", claimed_by_name: "", deleted_at: null } };
  mockGet.mockResolvedValue({ data: { items: [closedRoom] } });
  await render(<MyRequestsScreen navigation={navigation} route={route} />);
  await waitFor(() => expect(screen.getByTestId("my-request-room-c-2")).toHaveTextContent(/geschlossen/));
  expect(screen.queryByTestId("my-request-open-c-2")).toBeNull();
});

test("Texte: Stand und Raum wie im Web", () => {
  expect(statusLabel("in_progress")).toBe("In Bearbeitung");
  expect(statusLabel("unbekannt")).toBe("Eingegangen");
  expect(roomText(null)).toBeNull();
  expect(roomText({ state: "open" })).toBe("Ticket im Discord");
  expect(roomText({ state: "closed" })).toMatch(/Direktnachricht/);
  expect(roomText({ state: "closed", deleted_at: "2026-12-01" })).toBeNull();
  expect(roomText({ state: "failed" })).toBeNull();
});

test("der Titel steht nur in der Kopfzeile, nicht noch einmal über der Liste", async () => {
  mockGet.mockResolvedValue({ data: { items: [] } });
  await render(<MyRequestsScreen navigation={navigation} route={route} />);
  expect(await screen.findByText(/Deine Anfragen an das Team/)).toBeTruthy();
  expect(screen.queryByText("Meine Anfragen")).toBeNull();
});
