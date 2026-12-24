import React from "react";
import { AccessibilityInfo, Text } from "react-native";
import { render, screen } from "@testing-library/react-native";
import * as Haptics from "expo-haptics";
import { resetVibration, setVibrationOn } from "../../lib/vibration";
import { LikePop, SavedCheck, Shake } from ".";

// Mikro-Rückmeldung (#1680): Haken nach dem Speichern, Like springt einmal, Fehler schüttelt - mit passender Vibration
// (Erfolg, leicht, Fehler), abschaltbar über den Schalter „Vibration“. Nie beim ersten Zeichnen; mit „Bewegung
// reduzieren“ keine Bewegung, die Vibration bleibt. Im Test ist jede Bewegung sofort am Ziel (jest.setup.js).

const reanimated = jest.requireMock("react-native-reanimated");

function reduceAtStart(value: boolean) {
  jest.spyOn(reanimated, "useReducedMotion").mockReturnValue(value);
  jest.spyOn(AccessibilityInfo, "isReduceMotionEnabled").mockReturnValue(new Promise<boolean>(() => undefined));
}

beforeEach(() => {
  resetVibration();
  (Haptics.notificationAsync as jest.Mock).mockClear();
  (Haptics.impactAsync as jest.Mock).mockClear();
});
afterEach(() => jest.restoreAllMocks());

describe("SavedCheck", () => {
  test("zeichnet sich nach dem Speichern (Kreis 240 ms, Haken 150 ms versetzt) mit Erfolgs-Vibration", async () => {
    reduceAtStart(false);
    const timing = jest.spyOn(reanimated, "withTiming");
    const delay = jest.spyOn(reanimated, "withDelay");
    await render(<SavedCheck haptic trigger="10:00" testID="ok" />);
    expect(timing).not.toHaveBeenCalled();
    expect(Haptics.notificationAsync).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Gespeichert")).toBeTruthy();
    await screen.rerender(<SavedCheck haptic trigger="10:01" testID="ok" />);
    expect(timing).toHaveBeenCalledWith(1, expect.objectContaining({ duration: 240 }));
    expect(delay).toHaveBeenCalledWith(150, expect.anything());
    expect(Haptics.notificationAsync).toHaveBeenCalledWith("success");
  });

  test("ohne `trigger` spielt das Einschalten von `saved`; aus zeigt nichts", async () => {
    reduceAtStart(false);
    const timing = jest.spyOn(reanimated, "withTiming");
    await render(<SavedCheck saved={false} testID="ok" />);
    expect(screen.queryByTestId("ok")).toBeNull();
    await screen.rerender(<SavedCheck saved label="Profil gespeichert" testID="ok" />);
    expect(screen.getByLabelText("Profil gespeichert")).toBeTruthy();
    expect(timing).toHaveBeenCalled();
  });

  test("`saved` aus: ein neuer `trigger` spielt nicht und vibriert nicht, die Live-Region steht trotzdem", async () => {
    reduceAtStart(false);
    const timing = jest.spyOn(reanimated, "withTiming");
    const { toJSON } = await render(<SavedCheck haptic saved={false} trigger="10:00" testID="ok" />);
    await screen.rerender(<SavedCheck haptic saved={false} trigger="10:01" testID="ok" />);
    expect(timing).not.toHaveBeenCalled();
    expect(Haptics.notificationAsync).not.toHaveBeenCalled();
    expect(screen.queryByTestId("ok")).toBeNull();
    expect(JSON.stringify(toJSON())).toContain("accessibilityLiveRegion");
  });

  test("„Bewegung reduzieren“: der Haken steht sofort, die Vibration bleibt", async () => {
    reduceAtStart(true);
    const timing = jest.spyOn(reanimated, "withTiming");
    await render(<SavedCheck haptic saved={false} testID="ok" />);
    await screen.rerender(<SavedCheck haptic saved testID="ok" />);
    expect(timing).not.toHaveBeenCalled();
    expect(screen.getByTestId("ok")).toBeTruthy();
    expect(Haptics.notificationAsync).toHaveBeenCalledWith("success");
  });
});

describe("useReplay", () => {
  test("StrictMode: beim ersten Zeichnen spielt nichts, auch wenn der Effekt doppelt läuft", async () => {
    reduceAtStart(false);
    await render(<React.StrictMode><SavedCheck haptic trigger="10:00" testID="ok" /></React.StrictMode>);
    expect(Haptics.notificationAsync).not.toHaveBeenCalled();
  });
});

describe("LikePop", () => {
  test("federt einmal auf 118 % beim Einschalten, mit leichtem Stoß; nicht beim Zurücknehmen", async () => {
    reduceAtStart(false);
    const timing = jest.spyOn(reanimated, "withTiming");
    await render(<LikePop haptic active={false} testID="like"><Text>♥</Text></LikePop>);
    expect(timing).not.toHaveBeenCalled();
    await screen.rerender(<LikePop haptic active testID="like"><Text>♥</Text></LikePop>);
    expect(timing.mock.calls.map(([to, config]) => [to, (config as { duration: number }).duration])).toEqual([[1.18, 168], [1, 252]]);
    expect(Haptics.impactAsync).toHaveBeenCalledWith("light");
    timing.mockClear();
    await screen.rerender(<LikePop haptic active={false} testID="like"><Text>♥</Text></LikePop>);
    expect(timing).not.toHaveBeenCalled();
    expect(Haptics.impactAsync).toHaveBeenCalledTimes(1);
  });

  test("schon gelikt beim Laden: kein Sprung; „Bewegung reduzieren“: nur der Stoß", async () => {
    reduceAtStart(true);
    const timing = jest.spyOn(reanimated, "withTiming");
    await render(<LikePop haptic active testID="like"><Text>♥</Text></LikePop>);
    expect(Haptics.impactAsync).not.toHaveBeenCalled();
    await screen.rerender(<LikePop haptic active={false} testID="like"><Text>♥</Text></LikePop>);
    await screen.rerender(<LikePop haptic active testID="like"><Text>♥</Text></LikePop>);
    expect(timing).not.toHaveBeenCalled();
    expect(Haptics.impactAsync).toHaveBeenCalledWith("light");
  });
});

describe("Shake", () => {
  test("schüttelt bei einem neuen Fehler (±4 px, 420 ms) mit Fehler-Vibration; ohne Fehler nichts", async () => {
    reduceAtStart(false);
    const timing = jest.spyOn(reanimated, "withTiming");
    await render(<Shake haptic trigger={null} testID="feld"><Text>Name</Text></Shake>);
    await screen.rerender(<Shake haptic trigger="" testID="feld"><Text>Name</Text></Shake>);
    expect(timing).not.toHaveBeenCalled();
    await screen.rerender(<Shake haptic trigger="Pflichtfeld" testID="feld"><Text>Name</Text></Shake>);
    expect(timing.mock.calls.map(([to]) => to)).toEqual([-4, 4, -4, 4, 0]);
    expect(timing.mock.calls.reduce((sum, [, config]) => sum + (config as { duration: number }).duration, 0)).toBe(420);
    expect(Haptics.notificationAsync).toHaveBeenCalledWith("error");
  });

  test("„Bewegung reduzieren“: kein Schütteln, die Vibration bleibt", async () => {
    reduceAtStart(true);
    const timing = jest.spyOn(reanimated, "withTiming");
    await render(<Shake haptic testID="feld" />);
    await screen.rerender(<Shake haptic trigger="Fehler" testID="feld" />);
    expect(timing).not.toHaveBeenCalled();
    expect(Haptics.notificationAsync).toHaveBeenCalledWith("error");
  });

  test("Schalter „Vibration“ aus: es schüttelt, aber es vibriert nicht", async () => {
    reduceAtStart(false);
    await setVibrationOn(false);
    await render(<Shake haptic testID="feld" />);
    await screen.rerender(<Shake haptic trigger="Fehler" testID="feld" />);
    expect(Haptics.notificationAsync).not.toHaveBeenCalled();
  });
});
