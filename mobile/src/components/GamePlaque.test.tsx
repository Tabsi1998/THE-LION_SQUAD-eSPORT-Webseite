import React from "react";
import { StyleSheet } from "react-native";
import { render, screen } from "@testing-library/react-native";
import { GamePlaque, GamePlaquePill } from "./GamePlaque";
import { INK_DARK, INK_LIGHT } from "../lib/gamePlaque";

// Spiel-Plakette (#1317): Kürzel auf der Farbe des Spiels, der volle Name für Vorleseprogramme.

test("zeigt das Kürzel und sagt den vollen Namen", async () => {
  await render(<GamePlaque game={{ id: "mk8", name: "Mario Kart 8 Deluxe", short_name: "MK8", plaque_color: "#2E5E8C" }} size={34} testID="plaque" />);
  expect(screen.getByText("MK8")).toBeTruthy();
  expect(screen.getByLabelText("Mario Kart 8 Deluxe")).toBeTruthy();
  const style = StyleSheet.flatten(screen.getByTestId("plaque").props.style);
  expect(style).toMatchObject({ height: 34, minWidth: 34, borderRadius: 6 });
  expect(StyleSheet.flatten(screen.getByText("MK8").props.style).color).toBe(INK_LIGHT);
});

test("ohne Kürzel die Anfangsbuchstaben, auf heller Farbe dunkle Schrift", async () => {
  await render(<GamePlaque game={{ id: "rl", name: "Rocket League", plaque_color: "#FFD200" }} size={20} />);
  expect(StyleSheet.flatten(screen.getByText("RL").props.style).color).toBe(INK_DARK);
});

test("als Schmuck schweigt die Plakette, die Pille sagt den Namen", async () => {
  await render(<GamePlaquePill game={{ id: "valorant", name: "Valorant" }} testID="pill" />);
  expect(screen.getByText("Valorant")).toBeTruthy();
  expect(screen.getByTestId("pill").props.accessibilityLabel).toBe("Valorant");
  expect(screen.queryByRole("image")).toBeNull();
});

test("ohne Spiel keine Plakette", async () => {
  await render(<GamePlaque game={null} testID="plaque" />);
  expect(screen.queryByTestId("plaque")).toBeNull();
});
