import React from "react";
import { render, screen } from "@testing-library/react-native";
import { Avatar } from "./Avatar";

// Platzhalter (#1319): dieselben Beispiele wie im Web (components/tls/Avatar.test.jsx).

jest.mock("../lib/api", () => ({ resolveMediaUrl: (url?: string | null) => url || "" }));

const HIDDEN = { includeHiddenElements: true };
// Die Buchstaben sind Schmuck (der Name steht daneben) und für Vorlese-Programme verborgen.
const tone = (id = "a-initials") => screen.getByTestId(id, HIDDEN).props.nativeID;

test("ohne Foto zwei Buchstaben in der Farbe des Kontos", async () => {
  await render(<Avatar id="u1" name="Neon Falke" size={24} testID="a" />);
  expect(screen.getByText("NF", HIDDEN)).toBeTruthy();
  expect(tone()).toBe("avatar-tone-tuerkis");
  expect(screen.queryByTestId("a-crown")).toBeNull();
});

test("dieselbe Person hat nach dem Umbenennen dieselbe Farbe", async () => {
  const first = await render(<Avatar id="u2" name="Kiwi" size={40} testID="a" />);
  expect(tone()).toBe("avatar-tone-sand");
  expect(screen.getByText("KI", HIDDEN)).toBeTruthy();
  await first.unmount();
  await render(<Avatar id="u2" name="Ganz Neu" size={40} testID="a" />);
  expect(tone()).toBe("avatar-tone-sand");
  expect(screen.getByText("GN", HIDDEN)).toBeTruthy();
  expect(screen.queryByText("KI", HIDDEN)).toBeNull();
});

test("Vereinsmitglieder tragen die kleine Krone, andere nicht", async () => {
  const member = await render(<Avatar id="u3" name="Morgenrot" size={48} member testID="a" />);
  expect(screen.getByLabelText("Vereinsmitglied")).toBeTruthy();
  expect(screen.getByTestId("a-crown")).toBeTruthy();
  await member.unmount();
  await render(<Avatar id="u3" name="Morgenrot" size={48} testID="a" />);
  expect(screen.queryByTestId("a-crown")).toBeNull();
});

test("mit Foto zeigt die App das Bild statt der Buchstaben", async () => {
  await render(<Avatar id="u4" name="Luna" uri="https://example.invalid/a.webp" size={40} testID="a" />);
  expect(screen.queryByText("LU", HIDDEN)).toBeNull();
  expect(screen.getByTestId("media-image")).toBeTruthy();
});
