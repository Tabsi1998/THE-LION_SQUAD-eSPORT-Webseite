import React from "react";
import { render, screen } from "@testing-library/react-native";
import { StationCheckinScreen } from "./StationCheckinScreen";

// Selbst-Check-in an der Station per QR (#1654): der Screen meldet einmal „angetreten“, zeigt die Aufstellung mit Haken und
// vibriert leicht (über lib/vibration - nur mit Schalter „an“). Namen sind erfunden.

const mockGet = jest.fn();
const mockPost = jest.fn();
jest.mock("../../lib/api", () => ({
  api: { get: (...args: unknown[]) => mockGet(...args), post: (...args: unknown[]) => mockPost(...args) },
  errorMessage: (error: { message?: string }, fallback: string) => error?.message || fallback,
}));
const mockAuth = { user: { id: "u-1", username: "neonfalke" } as Record<string, unknown> | null };
jest.mock("../../auth/AuthContext", () => ({ useAuth: () => mockAuth }));
const mockOpenSignIn = jest.fn();
jest.mock("../../navigation/rootNavigation", () => ({ openSignIn: (...args: unknown[]) => mockOpenSignIn(...args), openDetail: jest.fn() }));
const mockImpact = jest.fn();
const mockNotify = jest.fn();
jest.mock("../../lib/vibration", () => ({ vibrateImpact: (...args: unknown[]) => mockImpact(...args), vibrateNotify: (...args: unknown[]) => mockNotify(...args) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));

const route = { key: "s", name: "StationCheckin", params: { id: "herbst-cup", station: "st-2", code: "abc" } } as never;
const navigation = {} as never;
const VIEW = {
  state: "called", mine: true, match_id: "m-1", station_text: "Station 2 · Switch 2", tournament: { id: "t-1", title: "Herbst-Cup" },
  lineup: [
    { registration_id: "r1", name: "NeonFalke", appeared: true, own: true },
    { registration_id: "r2", name: "PixelPanther", appeared: false },
  ],
};

beforeEach(() => {
  mockGet.mockReset();
  mockPost.mockReset();
  mockImpact.mockReset();
  mockNotify.mockReset();
  mockAuth.user = { id: "u-1", username: "neonfalke" };
});

test("Scan: einmal „angetreten“, Haken bei mir, leichte Vibration", async () => {
  mockPost.mockResolvedValue({ data: VIEW });
  await render(<StationCheckinScreen route={route} navigation={navigation} />);
  expect(await screen.findByText("Du bist angetreten. Es fehlt noch 1.")).toBeTruthy();
  expect(mockPost).toHaveBeenCalledTimes(1);
  expect(mockPost).toHaveBeenCalledWith("/tournaments/herbst-cup/station-checkin/st-2", { code: "abc" });
  expect(screen.getByLabelText("NeonFalke, angetreten")).toBeTruthy();
  expect(screen.getByLabelText("PixelPanther, noch nicht da")).toBeTruthy();
  expect(mockImpact).toHaveBeenCalledTimes(1);
});

test("Option aus: der Satz des Servers steht da", async () => {
  mockPost.mockRejectedValue({ message: "Selbst-Check-in ist bei diesem Turnier aus – bitte bei der Turnierleitung melden." });
  await render(<StationCheckinScreen route={route} navigation={navigation} />);
  expect(await screen.findByTestId("station-checkin-error")).toBeTruthy();
  expect(screen.getByText(/ist bei diesem Turnier aus/)).toBeTruthy();
});

test("ohne Konto: erst anmelden, kein Scan", async () => {
  mockAuth.user = null;
  await render(<StationCheckinScreen route={route} navigation={navigation} />);
  expect(screen.getByTestId("station-checkin-signin")).toBeTruthy();
  expect(mockPost).not.toHaveBeenCalled();
});
