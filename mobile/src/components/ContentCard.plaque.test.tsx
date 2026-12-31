import React from "react";
import { StyleSheet } from "react-native";
import { act, configure, render, screen } from "@testing-library/react-native";

// Die Plakette neben einem Namen ist Schmuck und für Vorleseprogramme versteckt - der Test sucht sie trotzdem.
configure({ defaultIncludeHiddenElements: true });
import { ContentCard, cardSentence } from "./ContentCard";

// Spiel-Plakette (#1317): ohne Banner steht die große Plakette an der Stelle des Bildes; mit Banner die kleine in der
// Zeile der Art. Lädt das Banner nicht, steht nur die große - die Karte zeigt das Spiel nie doppelt.

// Der Mock misst sofort (wie MediaImage nach onLayout) und meldet wie dieses, ob der Rückfall steht.
const mockImages: Array<{ fail: () => void }> = [];
jest.mock("./MediaImage", () => {
  const { useEffect, useState } = jest.requireActual("react");
  return {
    MediaImage: (props: { uri?: string | null; fallback?: React.ReactNode; onFallbackChange?: (showing: boolean) => void }) => {
      const [failed, setFailed] = useState(false);
      const showing = !props.uri || failed;
      useEffect(() => {
        props.onFallbackChange?.(showing);
      }, [showing]);
      mockImages.push({ fail: () => setFailed(true) });
      return showing ? props.fallback : null;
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
    mockImages[mockImages.length - 1].fail();
  });
  expect(screen.getAllByTestId("content-game-plaque")).toHaveLength(1);
  expect(plaqueHeight()).toBe(44);
  expect(screen.getAllByText("RL")).toHaveLength(1);
});

test("ohne Spiel keine Plakette", async () => {
  await render(<ContentCard kind="event" title="Herbst-LAN" />);
  expect(screen.queryByTestId("content-game-plaque")).toBeNull();
});

test("Vorleseprogramme hören das Spiel im Satz der Karte, auch wenn die Plakette schweigt", async () => {
  await render(<ContentCard kind="tournament" title="Rocket Cup" game={GAME} onPress={() => undefined} />);
  expect(screen.getByTestId("content-card").props.accessibilityLabel).toBe("Turnier, Rocket Cup, Rocket League");
  expect(cardSentence({ kind: "tournament", title: "Rocket Cup", game: "" })).toBe("Turnier, Rocket Cup");
});
