import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react-native";
import { RegisterScreen } from "./RegisterScreen";

// Das native Tastatur-Modul gibt es nur auf dem Gerät (#1021). Der Ersatz reicht die Props durch, damit der Test die
// Tastatur-Behandlung sieht.
jest.mock("react-native-keyboard-controller", () => {
  const { createElement } = jest.requireActual("react");
  const { View } = jest.requireActual("react-native");
  return { KeyboardAvoidingView: (props: object) => createElement(View, { ...props, testID: "keyboard-avoiding" }) };
});

// Konto anlegen (#2173, #2126): derselbe Benutzernamen-Hinweis und dieselbe Prüfung wie im Web - ein Name, den der Server
// ablehnt, geht gar nicht erst hinaus. Erfundene Daten.

const mockRegister = jest.fn();
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => ({ register: mockRegister }) }));
jest.mock("../../config", () => ({ API_BASE_URL: "https://example.test" }));

const navigation = { popTo: jest.fn() };
const route = { key: "Register-1", name: "Register" as const, params: undefined };

beforeEach(() => {
  jest.clearAllMocks();
  mockRegister.mockResolvedValue({ verification_required: true, email: "paula@example.test" });
});

async function fill(username: string) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  await render(<RegisterScreen navigation={navigation as any} route={route as any} />);
  await fireEvent.changeText(screen.getByLabelText("Benutzername"), username);
  await fireEvent.changeText(screen.getByLabelText("E-Mail"), "paula@example.test");
  await fireEvent.changeText(screen.getByLabelText("Passwort"), "ein-langes-passwort");
  for (const toggle of screen.getAllByRole("switch").slice(0, 2)) {
    await fireEvent(toggle, "valueChange", true);
  }
  await fireEvent.press(screen.getByText("Registrieren"));
}

test("der Hinweis zur Regel steht unter dem Feld", async () => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  await render(<RegisterScreen navigation={navigation as any} route={route as any} />);
  expect(screen.getByText(/^3 bis 32 Zeichen: Buchstaben ohne Umlaute/)).toBeTruthy();
});

test("ein Name mit Umlaut oder Leerzeichen geht nicht hinaus", async () => {
  await fill("Löwe 1");
  expect(await screen.findByText(/^Benutzername: 3 bis 32 Zeichen/)).toBeTruthy();
  expect(mockRegister).not.toHaveBeenCalled();
});

test("ein passender Name wird ohne Leerzeichen am Rand gesendet", async () => {
  await fill("  paula_42 ");
  await waitFor(() => expect(mockRegister).toHaveBeenCalledWith(expect.objectContaining({ username: "paula_42" })));
  expect(await screen.findByText(/Bestätigungslink wurde an paula@example.test gesendet/)).toBeTruthy();
});

test("die Tastatur schiebt die Fläche auch unter Android hoch (#1021)", async () => {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  await render(<RegisterScreen navigation={navigation as any} route={route as any} />);
  const area = screen.getByTestId("keyboard-avoiding");
  expect(area.props.behavior).toBe("padding");
  expect(area.props.automaticOffset).toBe(true);
});
