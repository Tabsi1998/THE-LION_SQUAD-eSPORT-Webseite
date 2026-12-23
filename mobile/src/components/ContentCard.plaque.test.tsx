import React from "react";
import { StyleSheet } from "react-native";
import { act, configure, render, screen } from "@testing-library/react-native";

// Die Plakette neben einem Namen ist Schmuck und für Vorleseprogramme versteckt - der Test sucht sie trotzdem.
configure({ defaultIncludeHiddenElements: true });
import { ContentCard } from "./ContentCard";

// Spiel-Plakette (#1317): ohne Banner steht die große Plakette an der Stelle des Bildes; mit Banner die kleine in der
// Zeile der Art. Lädt das Banner nicht, steht nur die große - die Karte zeigt das Spiel nie doppelt.

const mockImages: Array<{ onFailedChange?: (failed: boolean) => void }> = [];
jest.mock("./MediaImage", () => {
  const { useState } = jest.requireActual("react");
  return {
    MediaImage: (props: { uri?: string | null; fallback?: React.ReactNode; onFailedChange?: (failed: boolean) => void }) => {
      const [failed, setFailed] = useState(false);
      mockImages.push({
        onFailedChange: (value: boolean) => {
          setFailed(value);
          props.onFailedChange?.(value);
        },
      });
      return props.uri && !failed ? null : props.fallback;
    },
  };
});
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../seasons/anchors", () => ({ SeasonPerch: () => null }));

const plaqueHeight = () => StyleSheet.flatten(screen.getByTestId("content-game-plaque").props.style).height;

const GAME = { id: "rl", name: "Rocket League", short_name: "RL", plaque_color: "#2E5E8C" };

beforeEach(() => {
  mockImages.length = 0;
});

test("ohne Banner die große Plakette statt eines Covers", async () => {
  await render(<ContentCard kind="tournament" title="Rocket Cup" game={GAME} />);
  expect(screen.getAllByTestId("content-game-plaque")).toHaveLength(1);
  expect(plaqueHeight()).toBe(44);
  expect(screen.getByText("RL")).toBeTruthy();
});

test("mit Banner die kleine Plakette - lädt es nicht, bleibt nur die große", async () => {
  await render(<ContentCard kind="tournament" title="Rocket Cup" image="/uploads/banner.jpg" game={GAME} />);
  expect(plaqueHeight()).toBe(20);
  await act(async () => {
    mockImages[mockImages.length - 1].onFailedChange?.(true);
  });
  expect(screen.getAllByTestId("content-game-plaque")).toHaveLength(1);
  expect(plaqueHeight()).toBe(44);
  expect(screen.getAllByText("RL")).toHaveLength(1);
});

test("ohne Spiel keine Plakette", async () => {
  await render(<ContentCard kind="event" title="Herbst-LAN" />);
  expect(screen.queryByTestId("content-game-plaque")).toBeNull();
});
