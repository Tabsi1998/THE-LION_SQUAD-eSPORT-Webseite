import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventDetailScreen } from "./EventDetailScreen";

// Unter-Events (#2663) in der App, wie im Web: am Haupt-Event der Kasten „Dazu gehört“ mit Schild, Titel, Zeit und Ort - ein
// Tippen öffnet das Unter-Event (mit dem Zugang aus dem Speziallink, wenn es nur über ihn sichtbar ist). Fehlen die Felder
// (älterer Server), sieht die Seite aus wie bisher. Erfundene Namen.

const mockGet = jest.fn();
jest.mock("../../lib/api", () => ({
  api: {
    get: (...args: unknown[]) => mockGet(...args),
    post: jest.fn(async () => ({ data: {} })),
    put: jest.fn(async () => ({ data: {} })),
    patch: jest.fn(async () => ({ data: {} })),
    delete: jest.fn(async () => ({ data: {} })),
  },
  errorMessage: (error: unknown, fallback: string) => (error instanceof Error ? error.message : fallback),
}));
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u-1", username: "testperson" } }) }));
jest.mock("../../live", () => ({ isGuestUser: () => false }));
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: jest.fn() }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../../lib/calendarHint", () => ({ offerCalendarHint: jest.fn() }));
jest.mock("../../components/MediaImage", () => ({ MediaImage: () => null }));
jest.mock("../../components/AddToCalendarButton", () => ({ AddToCalendarButton: () => null }));
jest.mock("../../components/RichText", () => ({ RichText: () => null }));

const mockPush = jest.fn();
const mockNavigate = jest.fn();
const navigation = { navigate: mockNavigate, push: mockPush, setOptions: jest.fn(), getParent: () => ({ navigate: jest.fn() }) } as never;
const routeWith = (id: string, access?: string) => ({ key: "e", name: "EventDetail", params: access ? { id, access } : { id } }) as never;

const MESSE = {
  id: "e1", slug: "gaming-messe", name: "Gaming-Messe", status: "published", visibility: "public",
  start_date: "2099-12-05T09:00:00Z", has_registration: false, registrations: [], participant_view: "none",
};

const LAN = {
  id: "s1", slug: "private-lan", name: "Private LAN-Party", visibility: "members", status: "published",
  start_date: "2099-12-05T17:00:00Z", end_date: "2099-12-06T02:00:00Z", location: "Messehalle", city: "Wels", is_online: false,
};
const STAFF = { id: "s2", slug: "aufbau-team", name: "Aufbau-Team", visibility: "internal", status: "published", start_date: null, location: null, city: null, is_online: true };
const OPEN = { id: "s3", slug: "abend-turnier", name: "Abend-Turnier", visibility: "public", status: "published", start_date: "2099-12-05T19:00:00Z", location: "Halle 2", city: null };

function answer(data: Record<string, unknown>) {
  mockGet.mockImplementation(async (path: string) => {
    if (path.endsWith("/notices")) return { data: { items: [] } };
    if (path.endsWith("/friends")) return { data: { friends: [] } };
    return { data: { ...MESSE, ...data } };
  });
}

beforeEach(() => jest.clearAllMocks());

test("„Dazu gehört“: Schild in Gold nur bei nicht öffentlichen, Titel, Zeit und Ort - jede Zeile ein Link mit Satz", async () => {
  answer({ sub_events: [LAN, STAFF, OPEN] });
  await render(<EventDetailScreen navigation={navigation} route={routeWith("gaming-messe")} />);
  await waitFor(() => expect(screen.getByTestId("event-sub-events")).toBeTruthy());
  const box = screen.getByTestId("event-sub-events");
  expect(within(box).getByRole("header")).toHaveTextContent("Dazu gehört");

  const lan = screen.getByTestId("event-sub-event-private-lan");
  expect(lan).toHaveProp("accessibilityRole", "link");
  expect(lan).toHaveProp("accessibilityLabel", expect.stringMatching(/^Private LAN-Party, Nur Vereinsmitglieder, Samstag 5\. Dezember 2099, 18:00, Messehalle, Wels$/));
  expect(screen.getByTestId("event-sub-event-private-lan-visibility")).toHaveTextContent("Nur Vereinsmitglieder");
  expect(screen.getByTestId("event-sub-event-private-lan-when")).toHaveTextContent("Sa 5. Dezember 2099 · 18:00");
  expect(screen.getByTestId("event-sub-event-private-lan-place")).toHaveTextContent("Messehalle, Wels");

  expect(screen.getByTestId("event-sub-event-aufbau-team-visibility")).toHaveTextContent("Nur intern");
  expect(screen.getByTestId("event-sub-event-aufbau-team-place")).toHaveTextContent("Online");
  expect(screen.queryByTestId("event-sub-event-aufbau-team-when")).toBeNull();
  // Öffentlich: kein Schild.
  expect(screen.queryByTestId("event-sub-event-abend-turnier-visibility")).toBeNull();
  expect(screen.getByTestId("event-sub-event-abend-turnier")).toHaveProp("accessibilityLabel", expect.stringMatching(/^Abend-Turnier, Samstag 5\. Dezember 2099, 20:00, Halle 2$/));
});

test("Antippen öffnet das Unter-Event obendrauf - ohne Zugang, wenn es keinen Speziallink braucht", async () => {
  answer({ sub_events: [LAN] });
  await render(<EventDetailScreen navigation={navigation} route={routeWith("gaming-messe", "tok-123")} />);
  await waitFor(() => expect(screen.getByTestId("event-sub-event-private-lan")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-sub-event-private-lan"));
  expect(mockPush).toHaveBeenCalledWith("EventDetail", { id: "private-lan" });
});

test("Unter-Event nur über den Speziallink sichtbar: der Zugang geht mit", async () => {
  answer({ sub_events: [{ ...LAN, access_link: { kind: "view", expires_at: null } }] });
  await render(<EventDetailScreen navigation={navigation} route={routeWith("gaming-messe", "tok-123")} />);
  await waitFor(() => expect(screen.getByTestId("event-sub-event-private-lan")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-sub-event-private-lan"));
  expect(mockPush).toHaveBeenCalledWith("EventDetail", { id: "private-lan", access: "tok-123" });
});

test("ältere Server-Antwort ohne die Felder: kein Kasten, kein „Teil von“", async () => {
  answer({});
  await render(<EventDetailScreen navigation={navigation} route={routeWith("gaming-messe")} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
  expect(screen.queryByTestId("event-sub-events")).toBeNull();
  expect(screen.queryByTestId("event-part-of")).toBeNull();
});

const PARENT = { id: "e1", slug: "gaming-messe", name: "Gaming-Messe" };

test("am Unter-Event: „Teil von …“ unter dem Titel, ein Link mit Satz - Tippen öffnet das Haupt-Event", async () => {
  answer({ ...LAN, has_registration: false, parent_event: PARENT });
  await render(<EventDetailScreen navigation={navigation} route={routeWith("private-lan")} />);
  await waitFor(() => expect(screen.getByTestId("event-part-of")).toBeTruthy());
  const link = screen.getByTestId("event-part-of");
  expect(link).toHaveProp("accessibilityRole", "link");
  expect(link).toHaveProp("accessibilityLabel", "Teil von Gaming-Messe");
  expect(screen.getByTestId("event-part-of-link")).toHaveTextContent("Gaming-Messe");
  await fireEvent.press(link);
  expect(mockPush).toHaveBeenCalledWith("EventDetail", { id: "gaming-messe" });
});

test("kam man gerade vom Haupt-Event: „Teil von“ geht zurück statt es ein zweites Mal zu öffnen", async () => {
  const goBack = jest.fn();
  const stacked = {
    navigate: mockNavigate, push: mockPush, goBack, setOptions: jest.fn(), getParent: () => ({ navigate: jest.fn() }),
    getState: () => ({ index: 1, routes: [{ key: "a", name: "EventDetail", params: { id: "gaming-messe" } }, { key: "b", name: "EventDetail", params: { id: "private-lan" } }] }),
  } as never;
  answer({ ...LAN, has_registration: false, parent_event: PARENT });
  await render(<EventDetailScreen navigation={stacked} route={routeWith("private-lan")} />);
  await waitFor(() => expect(screen.getByTestId("event-part-of")).toBeTruthy());
  await fireEvent.press(screen.getByTestId("event-part-of"));
  expect(goBack).toHaveBeenCalledTimes(1);
  expect(mockPush).not.toHaveBeenCalled();
});

test("Haupt-Event nicht sichtbar: kein Rückverweis", async () => {
  answer({ ...LAN, has_registration: false, parent_event: null });
  await render(<EventDetailScreen navigation={navigation} route={routeWith("private-lan")} />);
  await waitFor(() => expect(screen.getByTestId("event-facts")).toBeTruthy());
  expect(screen.queryByTestId("event-part-of")).toBeNull();
});
