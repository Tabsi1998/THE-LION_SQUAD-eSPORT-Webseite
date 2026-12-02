import React from "react";
import { Text } from "react-native";
import { act, fireEvent, render, screen } from "@testing-library/react-native";
import { AchievementGroupCard } from "../components/AchievementGroupCard";
import { Badge } from "./Badge";
import { CeremonyParticles } from "./ceremony/particles";
import { MAX_BURSTS, createBurstStore } from "./MedalBurstLayer";
import { MAX_MOVING_MEDALS, motionSlots, onScreen, reduceMotionStore, useMedalMotion } from "./medalMotion";
import { PinnedMedalCard } from "./PinnedMedalCard";
import { registerBadgeScene } from "./scenes";

// Fix-Runde nach dem Review (#2742): Akku (nur sichtbare, höchstens vier bewegte Medaillen, Listenzeilen still, Takt der
// Teilchen hält an), Grenzen für Ausbrüche, der Flammen-Name wird gemessen statt geschätzt, Szenen kommen überall an.

jest.mock("@expo/vector-icons", () => {
  const { Text: RNText } = require("react-native");
  return { Ionicons: ({ name }: { name: string }) => <RNText>{`icon:${name}`}</RNText> };
});

type FrameEntry = { callback: (info: { timeSincePreviousFrame: number }) => void; handle: { isActive: boolean } };
// Die Nachbildung von Reanimated (jest.setup.js) sammelt die Bild-Rückrufe, damit Tests Bilder von Hand weiterschalten.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const frames = require("react-native-reanimated").__frameCallbacks as Set<FrameEntry>;

beforeEach(() => {
  reduceMotionStore.set(null);
});

test("höchstens vier Medaillen bewegen sich zugleich; wird eine still, rückt die nächste nach", async () => {
  const view = await render(
    <>
      {Array.from({ length: 6 }, (_, i) => <Badge key={i} material="gold" art="crown" size={96} animate testID={`m${i}`} />)}
    </>,
  );
  expect(MAX_MOVING_MEDALS).toBe(4);
  expect(screen.getAllByTestId("medal-sheen")).toHaveLength(4);
  expect(motionSlots.moving()).toBe(4);
  await view.rerender(
    <>
      {Array.from({ length: 2 }, (_, i) => <Badge key={i} material="gold" art="crown" size={96} animate testID={`m${i}`} />)}
    </>,
  );
  expect(screen.getAllByTestId("medal-sheen")).toHaveLength(2);
  await view.unmount();
  expect(motionSlots.moving()).toBe(0);
});

test("eine Medaille außerhalb des Fensters bewegt sich nicht", async () => {
  expect(onScreen({ x: 0, y: 100, width: 60, height: 60 }, { width: 400, height: 800 })).toBe(true);
  expect(onScreen({ x: 0, y: 900, width: 60, height: 60 }, { width: 400, height: 800 })).toBe(false);
  expect(onScreen({ x: -80, y: 100, width: 60, height: 60 }, { width: 400, height: 800 })).toBe(false);
  const below = { current: { measureInWindow: (done: (x: number, y: number, w: number, h: number) => void) => done(0, 5000, 96, 96) } };
  function Probe() {
    const moving = useMedalMotion(true, { ref: below });
    return <Text testID="probe">{moving ? "bewegt" : "still"}</Text>;
  }
  await render(<Probe />);
  expect(screen.getByTestId("probe")).toHaveTextContent("still");
});

test("Listenzeilen stehen still: die kompakte Stufe bewegt sich nicht von selbst, nur beim Antippen", async () => {
  await render(<AchievementGroupCard group={{ code: "g", name: "Gruppe", tiers: [{ code: "t1", name: "Erster Sieg", material: "gold", earned: true, points: 5 }] }} open onToggle={() => {}} />);
  expect(screen.queryByTestId("medal-sheen")).toBeNull();
  expect(screen.getByTestId("achievement-celebrate-t1").props.accessibilityLabel).toBe("Erster Sieg feiern");
});

test("der Takt der Teilchen hält an, sobald alle verglüht sind", async () => {
  frames.clear();
  await render(<CeremonyParticles kind="glint" count={3} width={400} height={800} origin={{ x: 200, y: 300 }} burst={1} seed={() => 0.5} />);
  const entry = [...frames][0];
  expect(entry.handle.isActive).toBe(true);
  await act(async () => {
    for (let i = 0; i < 60; i += 1) [...frames].forEach((item) => item.callback({ timeSincePreviousFrame: 50 }));
  });
  expect([...frames].every((item) => item.handle.isActive === false)).toBe(true);
});

test("höchstens drei Ausbrüche zugleich - der älteste macht Platz; die Teilchen bleiben unter der Grenze", () => {
  jest.useFakeTimers();
  const store = createBurstStore();
  for (let i = 0; i < 5; i += 1) store.start({ x: i, y: 0, kind: "glint", count: 20, reach: 1, lifetime: 1000 });
  expect(MAX_BURSTS).toBe(3);
  expect(store.get().map((burst) => burst.x)).toEqual([2, 3, 4]);
  const ceremony = createBurstStore({ max: 2, particleCap: 60 });
  ceremony.start({ x: 0, y: 0, kind: "glint", count: 40, reach: 1, lifetime: 1000 });
  ceremony.start({ x: 1, y: 0, kind: "glint", count: 40, reach: 1, lifetime: 1000 });
  expect(ceremony.get().reduce((sum, burst) => sum + burst.count, 0)).toBeLessThanOrEqual(60);
  jest.advanceTimersByTime(1000);
  expect(store.get()).toEqual([]);
  jest.useRealTimers();
});

test("der Flammen-Name wird gemessen: passt er nicht in eine Zeile, bricht er um statt abgeschnitten zu werden", async () => {
  const award = { code: "l", name: "Gründungsmitglied des Vereins seit dem ersten Tag", material: "legendary" };
  await render(<PinnedMedalCard award={award} testID="pin" />);
  await fireEvent(screen.getByTestId("pinned-flame-name"), "layout", { nativeEvent: { layout: { x: 0, y: 0, width: 180, height: 20 } } });
  await fireEvent(screen.getByTestId("pinned-flame-twin", { includeHiddenElements: true }), "textLayout", { nativeEvent: { lines: [{ width: 170 }, { width: 120 }] } });
  expect(screen.queryByTestId("pinned-flame-gradient")).toBeNull();
  expect(screen.getByTestId("pinned-flame-text")).toHaveTextContent(award.name);
  // Passt er in eine Zeile, trägt er den Flammen-Verlauf.
  await fireEvent(screen.getByTestId("pinned-flame-twin", { includeHiddenElements: true }), "textLayout", { nativeEvent: { lines: [{ width: 150 }] } });
  expect(screen.getByTestId("pinned-flame-gradient")).toBeTruthy();
});

test("Szenen und Wappen (Teil B) kommen an jeder Stelle an: angeheftet, Pfad, Liste", async () => {
  const off = registerBadgeScene("legendary", "crest-1", ({ sceneId, awardYear }) => <Text testID="crest">{`${sceneId} ${awardYear || ""}`}</Text>);
  const pin = await render(<PinnedMedalCard award={{ code: "l", name: "Legende", material: "legendary", scene_id: "crest-1", earned_at: "2026-12-31T23:30:00Z" }} testID="pin" />);
  // Silvester nach Wiener Uhr ist schon das neue Jahr.
  expect(screen.getByTestId("crest")).toHaveTextContent("crest-1 2027");
  await pin.unmount();
  await render(<AchievementGroupCard group={{ code: "g", name: "Gruppe", scene_id: "crest-1", tiers: [{ code: "a", name: "A", material: "gold", earned: true }, { code: "b", name: "B", material: "legendary", earned: true }] }} open onToggle={() => {}} />);
  expect(screen.getAllByTestId("crest").length).toBeGreaterThan(0);
  off();
});
