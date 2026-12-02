import React from "react";
import { render, screen } from "@testing-library/react-native";
import { Badge, arcPath } from "./Badge";
import { glintOpacity, partialOutline, rivetOpacity, sheenX } from "./Medal";
import { reduceMotionStore } from "./medalMotion";
import { registerBadgeScene } from "./scenes";

// Erfolge neu, Stufe 4 (#2742): die Medaillen der App wie im Web - je Material eigene Details, keine Kerben, die Stufe nur
// als Material im Namen, Diamant als Brillant; Bewegung nur mit `animate` und nie bei „Bewegung reduzieren“.

// Vor jedem Test: das Gerät hat noch nicht geantwortet (keine Medaille ist gerade gezeichnet).
beforeEach(() => {
  reduceMotionStore.set(null);
});

test("eine erreichte Medaille: nur das Material im Namen, keine Kerben, das Motiv", async () => {
  await render(<Badge material="gold" rank={5} art="crown" testID="b" />);
  expect(screen.getByTestId("b").props.accessibilityLabel).toBe("Gold");
  expect(screen.queryByTestId("badge-notches")).toBeNull();
  expect(screen.getByTestId("badge-motif")).toBeTruthy();
  expect(screen.getByTestId("medal-body")).toBeTruthy();
  expect(screen.queryByTestId("badge-progress")).toBeNull();
});

test("jedes Material trägt seine Details: Maserung, Bürstung mit Nieten, Patina, Glanz, Sterne, Bögen, Brillant", async () => {
  const has = async (material: string, ids: string[], missing: string[] = []) => {
    const view = await render(<Badge material={material} art="crown" size={96} animate testID="b" />);
    for (const id of ids) expect(screen.getByTestId(id)).toBeTruthy();
    for (const id of missing) expect(screen.queryByTestId(id)).toBeNull();
    await view.unmount();
  };
  await has("wood", ["medal-grain"], ["medal-sheen", "medal-glints", "medal-rivets"]);
  await has("iron", ["medal-brushed", "medal-rivets"], ["medal-sheen"]);
  await has("bronze", ["medal-patina", "medal-sheen"], ["medal-glints"]);
  await has("silver", ["medal-sheen"], ["medal-glints", "medal-arcs"]);
  await has("gold", ["medal-sheen", "medal-glints"], ["medal-arcs"]);
  await has("platinum", ["medal-sheen", "medal-glints", "medal-arcs"]);
  // Der Brillant hat keinen runden Rahmen: Facetten, Prisma, Tafel mit Gravur, Facettenblitze ab 64 px.
  await has("diamond", ["medal-gem-table", "medal-prism", "medal-gem-light", "medal-sheen", "medal-glints"], ["medal-arcs"]);
});

test("unter 64 px läuft nur der Glanz; ohne `animate` und bei „Bewegung reduzieren“ steht alles still", async () => {
  const small = await render(<Badge material="diamond" art="crown" size={48} animate testID="b" />);
  expect(screen.getByTestId("medal-sheen")).toBeTruthy();
  expect(screen.queryByTestId("medal-gem-light")).toBeNull();
  expect(screen.queryByTestId("medal-prism")).toBeNull();
  await small.unmount();

  const still = await render(<Badge material="gold" art="crown" size={96} testID="b" />);
  expect(screen.queryByTestId("medal-sheen")).toBeNull();
  // Die Sterne bleiben als ruhiges Funkeln stehen.
  expect(screen.getByTestId("medal-glints")).toBeTruthy();
  await still.unmount();

  reduceMotionStore.set(true);
  await render(<Badge material="platinum" art="crown" size={96} animate testID="b" />);
  expect(screen.queryByTestId("medal-sheen")).toBeNull();
});

test("nicht erreicht: graue Silhouette mit Fortschrittsbogen, ohne Fortschritt kein Bogen; der Brillant rund um den Stein", async () => {
  const { rerender } = await render(<Badge material="iron" rank={2} art="crossed-swords" earned={false} percent={40} testID="b" />);
  expect(screen.getByTestId("b").props.accessibilityLabel).toBe("Eisen, noch nicht erreicht");
  expect(screen.getByTestId("badge-progress").props.d).toBe(arcPath(50, 50, 49, 0, 0.4 * 359.9));
  expect(screen.queryByTestId("medal-rivets")).toBeNull();
  await rerender(<Badge material="iron" rank={2} art="crossed-swords" earned={false} percent={0} testID="b" />);
  expect(screen.queryByTestId("badge-progress")).toBeNull();
  await rerender(<Badge material="diamond" art="crossed-swords" earned={false} percent={50} testID="b" />);
  expect(screen.getByTestId("badge-progress").props.d).toBe(partialOutline("6,34 30,12 70,12 94,34 50,94", 0.5));
});

test("Legendär trägt den Löwenkopf, keine Kerben; Teil B hängt Wappen je scene_id ein", async () => {
  const view = await render(<Badge material="legendary" rank={8} art="mvp" testID="b" scene="s-test" />);
  expect(screen.getByTestId("b").props.accessibilityLabel).toBe("Legendär");
  expect(screen.getByTestId("badge-lion-crest")).toBeTruthy();
  expect(screen.queryByTestId("badge-notches")).toBeNull();
  await view.unmount();

  const { Text } = jest.requireActual("react-native");
  const off = registerBadgeScene("legendary", "s-test", ({ sceneId }) => <Text testID="crest">{sceneId}</Text>);
  await render(<Badge material="legendary" art="mvp" testID="b" scene="s-test" />);
  expect(screen.getByTestId("crest")).toHaveTextContent("s-test");
  expect(screen.queryByTestId("badge-lion-crest")).toBeNull();
  off();
});

test("alte Stufen (nur Level) und Gruppen ohne Motiv bekommen trotzdem eine Medaille", async () => {
  await render(<Badge level={4} art="gibt-es-nicht" icon="auch-nicht" testID="b" />);
  expect(screen.getByTestId("b").props.accessibilityLabel).toBe("Platin");
  expect(screen.getByTestId("badge-motif")).toBeTruthy();
});

test("die Läufe folgen badge.css: Glanz mit Pause, Sterne blitzen kurz, Nieten leuchten bei 88 %", () => {
  expect(sheenX(0)).toBe(-70);
  expect(sheenX(0.5)).toBe(-70);
  expect(sheenX(0.9)).toBe(150);
  expect(glintOpacity(0.3)).toBe(0);
  expect(glintOpacity(0.75)).toBeCloseTo(1);
  expect(glintOpacity(1)).toBeCloseTo(0);
  expect(rivetOpacity(0.5)).toBe(0.55);
  expect(rivetOpacity(0.88)).toBeCloseTo(1);
});
