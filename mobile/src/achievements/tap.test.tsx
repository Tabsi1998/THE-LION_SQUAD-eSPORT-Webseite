import React from "react";
import { Text } from "react-native";
import { act, fireEvent, render, screen } from "@testing-library/react-native";
import { Badge } from "./Badge";
import { MEASURE_WAIT_MS, MOVES, MedalTap, track } from "./MedalTap";
import { MedalBurstLayer, burstStore } from "./MedalBurstLayer";
import { reduceMotionStore } from "./medalMotion";
import { canPlayTap, registerTapScene, tapAward, tapHaptic, tapLabel, tapPlan } from "./tap";

// Erfolge neu, Stufe 4 (#2742): Antippen einer Medaille wie im Web (#2768) - Animation je Material, Legendär doppelt so
// weit, ein Stoß je Antippen, bei „Bewegung reduzieren“ nur Aufleuchten; offene Stufen bleiben still.

// eslint-disable-next-line @typescript-eslint/no-require-imports
const Haptics = require("expo-haptics");

beforeEach(() => {
  jest.useFakeTimers();
  reduceMotionStore.set(null);
  burstStore.reset();
  Haptics.impactAsync.mockClear();
  Haptics.notificationAsync.mockClear();
});
afterEach(() => jest.useRealTimers());

test("nur erreichte Medaillen feiern; Plaketten werden angetippt, nicht gefeiert", () => {
  expect(canPlayTap({ material: "gold" })).toBe(true);
  expect(canPlayTap({ material: "gold", earned: false })).toBe(false);
  expect(canPlayTap({ material: "hidden", found: false })).toBe(false);
  expect(canPlayTap(null)).toBe(false);
  expect(tapLabel({ name: "Seriensieger" })).toBe("Seriensieger feiern");
  expect(tapLabel({ name: "Eigentor", is_negative: true })).toBe("Eigentor antippen");
  expect(tapAward({ code: "t", material: "gold" }, { code: "wins", is_negative: false })).toMatchObject({ group_code: "wins", negative: false });
});

test("je Material eine eigene Bewegung, Legendär fliegt doppelt so weit und mit mehr Teilchen", () => {
  expect(tapPlan("wood").move).toBe("drop");
  expect(tapPlan("iron").move).toBe("clang");
  expect(tapPlan("gold").move).toBe("rise");
  expect(tapPlan("diamond").move).toBe("spin");
  expect(tapPlan("diamond").kind).toBe("prism");
  const legendary = tapPlan("legendary");
  const hidden = tapPlan("hidden");
  expect(legendary.reach).toBe(2);
  expect(hidden.reach).toBe(1);
  expect(legendary.count).toBeGreaterThan(hidden.count);
  // Am Handy nie mehr als 48 Teilchen je Antippen.
  expect(tapPlan("diamond").count).toBeLessThanOrEqual(48);
  // Der Stoß wird mit dem Material kräftiger.
  expect(["wood", "silver", "diamond", "legendary"].map(tapHaptic)).toEqual(["light", "medium", "heavy", "success"]);
});

test("die Bewegungen folgen MOVES im Web: Schritte und Dauern je Abschnitt", () => {
  const clang = track(MOVES.clang, "r", 1000);
  expect(clang.from).toBe(0);
  expect(clang.steps.map((step) => step.to)).toEqual([-9, 7, -4, 2, 0]);
  expect(clang.steps.map((step) => step.ms)).toEqual([200, 200, 200, 200, 200]);
  expect(track(MOVES.spin, "ry", 1000).steps[0]).toEqual({ to: 360, ms: 550 });
  expect(track(MOVES.lift, "r", 1000).steps).toEqual([]);
});

test("Antippen: ein Stoß, Teilchen in der Ebene über allem; Doppeltippen startet keine zweite", async () => {
  await render(
    <>
      <MedalTap award={{ name: "Gold-Stufe", material: "gold" }} testID="tap">
        <Badge material="gold" art="crown" size={64} />
      </MedalTap>
      <MedalBurstLayer />
    </>,
  );
  const button = screen.getByTestId("tap");
  expect(button.props.accessibilityLabel).toBe("Gold-Stufe feiern");
  await fireEvent.press(button);
  await act(async () => { jest.advanceTimersByTime(MEASURE_WAIT_MS); });
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(1);
  expect(Haptics.impactAsync).toHaveBeenCalledWith("medium");
  await fireEvent.press(button);
  await act(async () => { jest.advanceTimersByTime(MEASURE_WAIT_MS); });
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(1);
  await act(async () => { jest.advanceTimersByTime(tapPlan("gold").lifetime); });
  await fireEvent.press(button);
  await act(async () => { jest.advanceTimersByTime(MEASURE_WAIT_MS); });
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(2);
});

test("die Ebene zeigt Teilchen an der Stelle der Medaille und räumt sich selbst ab", async () => {
  await render(<MedalBurstLayer />);
  expect(screen.queryByTestId("medal-burst-layer")).toBeNull();
  await act(async () => { burstStore.start({ x: 100, y: 200, kind: "flame", count: 6, reach: 2, lifetime: 1800 }); });
  expect(screen.getByTestId("medal-burst-layer")).toBeTruthy();
  await act(async () => { jest.advanceTimersByTime(1800); });
  expect(screen.queryByTestId("medal-burst-layer")).toBeNull();
});

test("Bewegung reduzieren: nur Aufleuchten und der Stoß, keine Teilchen", async () => {
  reduceMotionStore.set(true);
  const start = jest.spyOn(burstStore, "start");
  await render(<MedalTap award={{ name: "Diamant", material: "diamond" }} testID="tap"><Badge material="diamond" art="crown" /></MedalTap>);
  await fireEvent.press(screen.getByTestId("tap"));
  await act(async () => { jest.advanceTimersByTime(1000); });
  expect(Haptics.impactAsync).toHaveBeenCalledWith("heavy");
  expect(start).not.toHaveBeenCalled();
  start.mockRestore();
});

test("offene Stufen bleiben still; eine eigene Szene (Teil B) übernimmt vor dem Standard", async () => {
  const view = await render(<MedalTap award={{ name: "Offen", material: "gold", earned: false }} testID="tap"><Text>x</Text></MedalTap>);
  expect(screen.getByTestId("tap").props.accessibilityRole).toBeUndefined();
  await view.unmount();

  const scene = jest.fn(() => ({ lifetime: 500 }));
  const off = registerTapScene({ group: "snow_king" }, scene);
  await render(<MedalTap award={{ name: "Schneekönig", material: "legendary", group_code: "snow_king" }} testID="tap"><Text>x</Text></MedalTap>);
  await fireEvent.press(screen.getByTestId("tap"));
  await act(async () => { jest.advanceTimersByTime(MEASURE_WAIT_MS); });
  expect(scene).toHaveBeenCalledWith(expect.objectContaining({ group_code: "snow_king" }), expect.objectContaining({ material: "legendary" }));
  off();
});
