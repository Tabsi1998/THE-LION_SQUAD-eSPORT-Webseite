import React from "react";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react-native";
import { EventStaffList } from "./EventStaffList";
import type { EventRegistration } from "../types";

// „Anmeldungen & Einlass“ (Nachprüfung #2676): am Einlass mit vielen Menschen zeichnet ein Tastendruck nur die eigene Zeile neu
// (gemerkte Zeilen, Entwurf in der Zeile, feste Aktionen), und ab mehr als 30 Anmeldungen steht ein Suchfeld nach Namen darüber.

jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
const mockRenders: Record<string, number> = {};
jest.mock("./FormInput", () => {
  const actual = jest.requireActual("./FormInput");
  const { createElement } = jest.requireActual("react");
  return {
    FormInput: (props: { testID?: string }) => {
      const key = String(props.testID || "");
      mockRenders[key] = (mockRenders[key] || 0) + 1;
      return createElement(actual.FormInput, props);
    },
  };
});

const people = (count: number): EventRegistration[] => Array.from({ length: count }, (_, index) => (
  { id: `r${index}`, display_name: `Person ${index}`, status: index ? "registered" : "checked_in", seat_count: 1, internal_note: "" }
));

// Feste Aktionen, wie der Screen sie liefert.
const actions = { onToggle: jest.fn(), onCheckIn: jest.fn(), onUndo: jest.fn(), onSaveNote: jest.fn(async () => true) };

function list(rows: EventRegistration[], extra: Partial<React.ComponentProps<typeof EventStaffList>> = {}) {
  return <EventStaffList rows={rows} expanded canCheckIn checkingIn="" undo={null} message="" {...actions} {...extra} />;
}

beforeEach(() => {
  jest.clearAllMocks();
  for (const key of Object.keys(mockRenders)) delete mockRenders[key];
});

test("150 Anmeldungen: ein Tastendruck in eine Notiz zeichnet nur diese Zeile neu", async () => {
  const rows = people(150);
  await render(list(rows));
  expect(mockRenders["event-internal-note-r5"]).toBe(1);
  for (const key of Object.keys(mockRenders)) delete mockRenders[key];
  await fireEvent.changeText(screen.getByTestId("event-internal-note-r5"), "k");
  expect(mockRenders).toEqual({ "event-internal-note-r5": 1 });
  // Auch ein neues Zeichnen der Liste mit denselben Zeilen lässt die gemerkten Zeilen stehen.
  for (const key of Object.keys(mockRenders)) delete mockRenders[key];
  await screen.rerender(list(rows, { message: "Notiz gespeichert." }));
  expect(Object.keys(mockRenders).filter((key) => key.startsWith("event-internal-note-"))).toEqual([]);
});

test("der Entwurf gehört der Zeile: speichern ruft die feste Aktion, danach ist er erledigt", async () => {
  await render(list(people(3)));
  expect(screen.queryByTestId("event-internal-note-save-r1")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("event-internal-note-r1"), "zahlt bar");
  await fireEvent.press(screen.getByTestId("event-internal-note-save-r1"));
  expect(actions.onSaveNote).toHaveBeenCalledWith("r1", "zahlt bar");
  await waitFor(() => expect(screen.queryByTestId("event-internal-note-save-r1")).toBeNull());
  // Scheitert das Speichern, bleibt der Entwurf stehen.
  actions.onSaveNote.mockResolvedValueOnce(false);
  await fireEvent.changeText(screen.getByTestId("event-internal-note-r2"), "kommt später");
  await fireEvent.press(screen.getByTestId("event-internal-note-save-r2"));
  await waitFor(() => expect(actions.onSaveNote).toHaveBeenLastCalledWith("r2", "kommt später"));
  expect(screen.getByTestId("event-internal-note-r2").props.value).toBe("kommt später");
  expect(screen.getByTestId("event-internal-note-save-r2")).toBeTruthy();
});

test("Suche nach Namen ab mehr als 30 Anmeldungen - jedes Wort zählt, ohne Treffer ein Satz", async () => {
  await render(list(people(30)));
  expect(screen.queryByTestId("event-staff-search")).toBeNull();
  await screen.rerender(list(people(31)));
  const search = screen.getByTestId("event-staff-search");
  // Wie im Web: Jedes Wort steht im Namen - „7“ trifft 7, 17 und 27.
  await fireEvent.changeText(search, "person 7");
  expect(screen.queryAllByTestId(/^event-staff-row-r\d+$/).map((node) => node.props.testID)).toEqual(["event-staff-row-r7", "event-staff-row-r17", "event-staff-row-r27"]);
  // Akzente und Großschreibung zählen nicht.
  await fireEvent.changeText(search, "PÉRSON 30");
  expect(screen.queryAllByTestId(/^event-staff-row-r\d+$/).map((node) => node.props.testID)).toEqual(["event-staff-row-r30"]);
  await fireEvent.changeText(search, "Lena");
  expect(screen.getByTestId("event-staff-search-empty")).toHaveTextContent("Niemand mit „Lena“ in dieser Liste.");
  await fireEvent.changeText(search, "");
  expect(screen.queryAllByTestId(/^event-staff-row-r\d+$/)).toHaveLength(31);
});

test("„Rückgängig“ an der Zeile - ist sie weggesucht oder die Liste zu, oben als Leiste", async () => {
  const rows = people(31);
  await render(list(rows, { undo: { id: "r3", name: "Person 3", previous: "registered" } }));
  expect(within(screen.getByTestId("event-staff-row-r3")).getByTestId("event-checkin-undo")).toHaveTextContent(/Person 3 ist da\./);
  expect(within(screen.getByTestId("event-staff-row-r3")).queryByTestId("event-checkin-r3")).toBeNull();
  await fireEvent.changeText(screen.getByTestId("event-staff-search"), "person 4");
  expect(screen.getAllByTestId("event-checkin-undo")).toHaveLength(1);
  expect(within(screen.getByTestId("event-staff-list")).getByTestId("event-checkin-undo")).toHaveTextContent(/Person 3 ist da\./);
  await fireEvent.press(screen.getByTestId("event-checkin-undo-button"));
  expect(actions.onUndo).toHaveBeenCalledTimes(1);
});
