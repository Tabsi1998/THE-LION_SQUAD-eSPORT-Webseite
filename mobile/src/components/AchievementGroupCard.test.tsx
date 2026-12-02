import React from "react";
import { fireEvent, render, screen } from "@testing-library/react-native";
import { AchievementGroupCard } from "./AchievementGroupCard";
import type { AchievementGroup } from "../lib/achievements";

// Erfolgsgruppe im Profil (#218, Erfolge II E13 #623): zugeklappt das Abzeichen der höchsten Stufe mit
// Material und der Weg zur nächsten, aufgeklappt jede Stufe mit Abzeichen, Material und Status.

jest.mock("@expo/vector-icons", () => {
  const { Text } = require("react-native");
  return { Ionicons: ({ name }: { name: string }) => <Text>{`icon:${name}`}</Text> };
});

const group: AchievementGroup = {
  code: "wins", name: "Turniersiege", category: "tournament", icon: "trophy", art: "champion", accent_color: "#FFD700",
  description: "Gewinne Turniere.",
  tiers: [
    { code: "t1", name: "Erster Sieg", level: 1, material: "wood", rank: 1, earned: true, points: 50 },
    { code: "t2", name: "Seriensieger", level: 1, material: "iron", rank: 2, earned: false, current: 3, target: 10, percent: 30, points: 150, how_to: "Gewinne zehn Turniere." },
  ],
};

test("zugeklappt: Abzeichen der höchsten Stufe, ihr Material und der Weg zur nächsten", async () => {
  await render(<AchievementGroupCard group={group} open={false} onToggle={() => {}} />);
  expect(screen.getByTestId("achievement-badge-wins").props.accessibilityLabel).toBe("Holz");
  expect(screen.getByText("Holz")).toBeTruthy();
  expect(screen.getByText("3 von 10 · nächste Stufe: Seriensieger")).toBeTruthy();
  expect(screen.queryByText("Erster Sieg")).toBeNull();
  expect(screen.getByTestId("achievement-group-wins").props.accessibilityLabel).toBe("Turniersiege, 3 von 10, Stufe Holz");
});

test("aufgeklappt (mehrere Stufen): der Pfad mit nächster Stufe, Medaillen auf der Linie, Detail und Verlauf", async () => {
  const onToggle = jest.fn();
  await render(<AchievementGroupCard group={group} open onToggle={onToggle} />);
  expect(screen.getByTestId("achievement-path-wins")).toBeTruthy();
  expect(screen.getByTestId("achievement-next-wins")).toHaveTextContent("Nächste Stufe: Eisen · Seriensieger · noch 7", { exact: false });
  expect(screen.getByTestId("achievement-tier-t1").props.accessibilityLabel).toBe("Holz, Erster Sieg, erreicht, Datum unbekannt");
  expect(screen.getByTestId("achievement-tier-t2").props.accessibilityLabel).toBe("Eisen, Seriensieger, ab 10, offen");
  // Vorgewählt ist die letzte erreichte Stufe; Antippen der offenen zeigt ihr Detail mit „So schaffst du es“.
  expect(screen.getByTestId("achievement-detail-t1")).toBeTruthy();
  await fireEvent.press(screen.getByTestId("achievement-tier-t2"));
  expect(screen.getByTestId("achievement-detail-t2")).toHaveTextContent("So schaffst du es: Gewinne zehn Turniere.", { exact: false });
  expect(screen.getByTestId("achievement-detail-t2")).toHaveTextContent("+150 Pkt.", { exact: false });
  expect(screen.getByTestId("achievement-history-wins")).toHaveTextContent("Verlauf", { exact: false });
  await fireEvent.press(screen.getByTestId("achievement-group-wins"));
  expect(onToggle).toHaveBeenCalledTimes(1);
});

test("alte Stufen ohne Material zeigen den Namen zum Level", async () => {
  const legacy = { ...group, tiers: [{ code: "t1", name: "Erster Sieg", level: 1, earned: true, points: 50 }, { code: "t2", name: "Seriensieger", level: 2, earned: false, current: 3, target: 10, percent: 30 }] };
  await render(<AchievementGroupCard group={legacy} open onToggle={() => {}} />);
  expect(screen.getByTestId("achievement-tier-t1").props.accessibilityLabel).toMatch(/^Bronze, /);
  expect(screen.getByTestId("achievement-tier-t2").props.accessibilityLabel).toMatch(/^Silber, /);
});

test("eine Stufe bleibt eine kompakte Zeile; ihre erreichte Medaille lässt sich antippen", async () => {
  await render(<AchievementGroupCard group={{ ...group, tiers: [group.tiers![0]] }} open onToggle={() => {}} />);
  expect(screen.queryByTestId("achievement-path-wins")).toBeNull();
  expect(screen.getByText("Holz · Freigeschaltet")).toBeTruthy();
  expect(screen.getByTestId("achievement-celebrate-t1").props.accessibilityLabel).toBe("Erster Sieg feiern");
});

test("noch nichts erreicht: Silhouette der nächsten Stufe mit Ring, kein Material genannt", async () => {
  await render(<AchievementGroupCard group={{ ...group, tiers: [{ code: "t2", name: "Seriensieger", material: "iron", rank: 2, earned: false, current: 2, target: 10, percent: 20 }] }} open={false} onToggle={() => {}} />);
  expect(screen.getByTestId("achievement-badge-wins").props.accessibilityLabel).toBe("Eisen, noch nicht erreicht");
  expect(screen.queryByText("Eisen")).toBeNull();
  expect(screen.getByText("2 von 10 · nächste Stufe: Seriensieger")).toBeTruthy();
});
