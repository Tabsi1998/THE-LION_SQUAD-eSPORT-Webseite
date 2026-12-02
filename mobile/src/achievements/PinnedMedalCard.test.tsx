import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { PinnedMedalCard } from "./PinnedMedalCard";

// Angeheftete Erfolge (#2742, wie im Web #2768): Medaille zum Antippen, Stufe nur als Material, Name, Datum. Legendär:
// eigener Rahmen mit Lichtpunkt, Glut, Name in Flammen - ohne Schriftzug „Legendär“.

test("eine angeheftete Stufe: Material ohne Zahl, Name, Tag mit Jahr, die Medaille feiert beim Antippen", async () => {
  await render(<PinnedMedalCard award={{ code: "g5", name: "Seriensieger V", material: "gold", earned_at: "2026-10-31T10:00:00Z" }} testID="pin" />);
  expect(screen.getByTestId("pin-stage")).toHaveTextContent("Gold");
  expect(screen.getByTestId("pin-date")).toHaveTextContent("Sa 31. Oktober 2026");
  expect(screen.getByTestId("pin-medal").props.accessibilityLabel).toBe("Seriensieger V feiern");
  expect(screen.queryByTestId("pinned-ring")).toBeNull();
});

test("Legendär hebt sich ab: Rahmen mit Lichtpunkt, Glut, Name in Flammen, kein Schriftzug „Legendär“", async () => {
  await render(<PinnedMedalCard award={{ code: "l1", name: "Gründungsmitglied", material: "legendary" }} testID="pin" />);
  expect(screen.queryByTestId("pin-stage")).toBeNull();
  expect(screen.queryByText("Legendär")).toBeNull();
  expect(screen.getByTestId("pin-fire")).toBeTruthy();
  expect(screen.getByTestId("pinned-flame-name").props.accessibilityLabel).toBe("Gründungsmitglied");
  // Der Rahmen braucht die Größe der Karte.
  await fireEvent(screen.getByTestId("pin"), "layout", { nativeEvent: { layout: { x: 0, y: 0, width: 320, height: 88 } } });
  expect(screen.getByTestId("pinned-ring")).toBeTruthy();
});
