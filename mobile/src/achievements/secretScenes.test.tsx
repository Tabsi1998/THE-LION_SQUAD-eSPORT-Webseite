import fs from "fs";
import path from "path";
import React from "react";
import { act, fireEvent, render, screen } from "@testing-library/react-native";
import { Badge } from "./Badge";
import { HiddenSummaryCard, SEAL_AWAKE_MS } from "./profile/AchievementPanels";
import { PublicAchievementsTab } from "./profile/PublicAchievements";
import { hasSecretScene, secretSceneIds } from "./SceneArt";
import { SEAL, SECRETS, SCENE_MOTIONS, SCENE_PARTS, type SceneNode } from "./sceneArt.generated";

// Erfolge neu, Stufe 4 Teil B2 (#2742): die Szenen der geheimen Erfolge und das Siegel der ungefundenen kommen aus dem Web
// (scripts/scene-art.js) - wie Stufe 3 (#2741). Ungefundene zeigen nur Tipp und Finder-Anteil, fremde Profile nur die Zahl.

jest.mock("@expo/vector-icons", () => {
  const { Text: RNText } = require("react-native");
  return { Ionicons: ({ name }: { name: string }) => <RNText>{`icon:${name}`}</RNText> };
});

const SCENES = path.resolve(__dirname, "../../../frontend/src/components/achievements/scenes");
const codes = JSON.parse(fs.readFileSync(path.join(SCENES, "sceneCodes.json"), "utf8")) as Record<string, Record<string, string>>;

function walk(nodes: SceneNode[], out: Array<[string, Record<string, any>]> = []): Array<[string, Record<string, any>]> {
  for (const node of nodes) {
    if (typeof node === "string") continue;
    if (node[0] === "@") {
      walk([SCENE_PARTS[node[1] as number]], out);
      continue;
    }
    out.push([node[0], node[1] as Record<string, any>]);
    walk((node[2] as SceneNode[]) || [], out);
  }
  return out;
}

test("jede geheime Szene des Webs ist in der App - nur unter ihrer neutralen Kennung", () => {
  expect(secretSceneIds().sort()).toEqual(Object.values(codes.secret).sort());
  expect(secretSceneIds().length).toBeGreaterThanOrEqual(15);
  for (const id of secretSceneIds()) {
    expect(id).toMatch(/^s[0-9a-f]{6}$/);
    for (const [tag, attrs] of walk(SECRETS[id].medal)) {
      expect(attrs.filter).toBeUndefined();
      expect(attrs.pathLength).toBeUndefined();
      if (tag === "move") expect(SCENE_MOTIONS[attrs.kind]).toBeTruthy();
    }
  }
  // Das Siegel hat eine eigene Form ohne Szene und ohne Text, der etwas verraten könnte.
  expect(walk(SEAL).some(([tag]) => tag === "text")).toBe(false);
});

test("Badge: gefunden die eigene Szene, ungefunden das Siegel - nie die Szene", async () => {
  const id = secretSceneIds()[0];
  const found = await render(<Badge material="hidden" scene={id} size={96} />);
  expect(screen.getByTestId(`secret-scene-${id}`)).toBeTruthy();
  await found.unmount();
  const open = await render(<Badge material="hidden" scene={id} earned={false} size={64} />);
  expect(screen.getByTestId("badge-seal")).toBeTruthy();
  expect(screen.queryByTestId(`secret-scene-${id}`)).toBeNull();
  await open.unmount();
  // Unbekannte Kennung: bleibt das bisherige Emblem; legendäre Wappen sind keine geheimen Szenen.
  await render(<Badge material="hidden" scene="s000000" size={96} />);
  expect(screen.queryByTestId("badge-seal")).toBeNull();
  expect(hasSecretScene("s000000")).toBe(false);
  expect(hasSecretScene(Object.values(codes.legendary)[0])).toBe(false);
});

test("Geheim-Karte: Siegel mit „???“, Tipp und Finder-Anteil; antippen weckt es ein paar Sekunden", async () => {
  jest.useFakeTimers();
  try {
    await render(
      <HiddenSummaryCard hidden={{ total: 15, earned: 13, sealed: [{ hint: "Wann schläft die Stadt?", found_percent: 4.25 }, { hint: null, found_percent: 0 }] }} />,
    );
    expect(screen.getByTestId("achievement-hidden-count")).toHaveTextContent("13 von 15 gefunden");
    expect(screen.getAllByTestId("achievement-seal")).toHaveLength(2);
    expect(screen.getAllByText("???")).toHaveLength(2);
    expect(screen.getByTestId("achievement-seal-hint")).toHaveTextContent("Wann schläft die Stadt?");
    const rarity = screen.getAllByTestId("achievement-seal-rarity");
    expect(rarity[0]).toHaveTextContent("4,3 % haben ihn gefunden");
    expect(rarity[1]).toHaveTextContent("Noch niemand hat ihn gefunden");
    const wake = screen.getAllByTestId("achievement-seal-wake")[0];
    expect(wake.props.accessibilityLabel).toBe("Siegel antippen");
    await fireEvent.press(wake);
    await act(async () => {
      jest.advanceTimersByTime(SEAL_AWAKE_MS + 10);
    });
    // Das Siegel ist Schmuck neben dem Knopf (decorative) - für Vorleser zählt der Knopf „Siegel antippen“.
    expect(screen.getAllByTestId("badge-seal", { includeHiddenElements: true })).toHaveLength(2);
  } finally {
    jest.useRealTimers();
  }
});

test("ohne offene Siegel bleibt die Karte wie bisher", async () => {
  await render(<HiddenSummaryCard hidden={{ total: 15, earned: 15 }} />);
  expect(screen.queryByTestId("achievement-seals")).toBeNull();
  expect(screen.getByTestId("achievement-hidden-summary")).toHaveTextContent("Alle gefunden.", { exact: false });
});

test("fremdes Profil: nur „x von y geheimen gefunden“, auch bei null gefundenen", async () => {
  await render(<PublicAchievementsTab data={{ groups: [], hidden: { total: 15, earned: 0 } }} displayName="Ben" />);
  expect(screen.getByTestId("profile-hidden-found")).toHaveTextContent("0 von 15 geheimen gefunden", { exact: false });
  expect(screen.queryByTestId("achievement-seal")).toBeNull();
});
