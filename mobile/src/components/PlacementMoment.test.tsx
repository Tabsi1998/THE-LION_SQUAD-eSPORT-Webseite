import { act, fireEvent, render, screen } from "@testing-library/react-native";
import * as Haptics from "expo-haptics";
import React from "react";
import { CeremonyHost } from "../achievements/ceremony/CeremonyHost";
import { createCeremonyQueue } from "../achievements/ceremony/queue";
import { placementFor } from "../lib/placementMoment";
import { resetVibration, setVibrationOn } from "../lib/vibration";
import { PlacementMoment } from "./PlacementMoment";

// Sieger-Moment (#1180): Karte für Platz 1 bis 3 in Gold, Silber, Bronze mit „Teilen“ und „Turnierbaum“; Platz 1 vibriert
// wie ein Turniersieg, 2 und 3 einmal leise - mit Schalter „Vibration“ aus gar nicht. Läuft über die Zeremonie-Warteschlange.

const mockOpenDetail = jest.fn();
const mockOpenRouteId = jest.fn((_screen: string, _ids: unknown[]): string | null => null);
jest.mock("../navigation/rootNavigation", () => ({
  openDetail: (...args: unknown[]) => mockOpenDetail(...args),
  openRouteId: (screen: string, ids: unknown[]) => mockOpenRouteId(screen, ids),
}));
const mockShare = jest.fn(async () => true);
jest.mock("../lib/share", () => ({ sharePage: (...args: unknown[]) => mockShare(...(args as [])) }));
jest.mock("@expo/vector-icons", () => ({ Ionicons: () => null }));
jest.mock("../auth/AuthContext", () => ({ useAuth: () => ({ user: { id: "u1" } }) }));

const T = { id: "t-1", slug: "fc-cup", title: "FC 26 Cup", status: "results_published", team_mode: "solo" };
const ROWS = [
  { registration_id: "r1", display_name: "Neonfalke", rank: 1 },
  { registration_id: "r2", display_name: "Kiwikomet", rank: 2 },
  { registration_id: "r3", display_name: "Rudel Rot", team_id: "tm", rank: 3 },
];

beforeEach(async () => {
  jest.useFakeTimers();
  jest.clearAllMocks();
  resetVibration();
  await setVibrationOn(true);
});
afterEach(() => jest.useRealTimers());

test("Platz 1: goldene Karte „Champion“, Turnier und Name - Vibration wie ein Turniersieg", async () => {
  await render(<PlacementMoment placement={placementFor(T, ROWS, ["r1"])!} onClose={jest.fn()} />);
  expect(screen.getByTestId("placement-moment-card-gold")).toBeTruthy();
  expect(screen.getByTestId("placement-moment-title")).toHaveTextContent("Champion");
  expect(screen.getByTestId("placement-moment-label")).toHaveTextContent("Platz 1");
  expect(screen.getByTestId("placement-moment-name")).toHaveTextContent("Neonfalke");
  expect(screen.getByText("FC 26 Cup")).toBeTruthy();
  expect(screen.getByTestId("placement-moment").props.accessibilityLabel).toBe("Champion: FC 26 Cup");
  await act(async () => { jest.advanceTimersByTime(500); });
  expect(Haptics.notificationAsync).toHaveBeenCalledWith("success");
  expect(Haptics.impactAsync).toHaveBeenCalledTimes(2);
});

test("Platz 2 Silber, Platz 3 Bronze mit Team - einmal leise", async () => {
  await render(<PlacementMoment placement={placementFor(T, ROWS, ["r2"])!} onClose={jest.fn()} />);
  expect(screen.getByTestId("placement-moment-card-silver")).toBeTruthy();
  expect(screen.getByTestId("placement-moment-title")).toHaveTextContent("Zweiter Platz");
  expect(Haptics.notificationAsync).toHaveBeenCalledTimes(1);
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
  await render(<PlacementMoment placement={placementFor(T, ROWS, ["r3"])!} onClose={jest.fn()} reduced />);
  expect(screen.getByTestId("placement-moment-card-bronze")).toBeTruthy();
  expect(screen.getByTestId("placement-moment-name")).toHaveTextContent("Rudel Rot · mit deinem Team");
});

test("Schalter „Vibration“ aus: die Karte kommt, aber still", async () => {
  await setVibrationOn(false);
  await render(<PlacementMoment placement={placementFor(T, ROWS, ["r1"])!} onClose={jest.fn()} />);
  await act(async () => { jest.advanceTimersByTime(500); });
  expect(Haptics.notificationAsync).not.toHaveBeenCalled();
  expect(Haptics.impactAsync).not.toHaveBeenCalled();
});

test("Teilen, Turnierbaum und Schließen", async () => {
  const onClose = jest.fn();
  await render(<PlacementMoment placement={placementFor(T, ROWS, ["r1"])!} onClose={onClose} />);
  await fireEvent.press(screen.getByTestId("placement-moment-share"));
  expect(mockShare).toHaveBeenCalledWith({ kind: "tournament", id: "fc-cup", title: "FC 26 Cup", detail: "Platz 1 · Champion" });
  await fireEvent.press(screen.getByTestId("placement-moment-bracket"));
  expect(onClose).toHaveBeenCalledTimes(1);
  expect(mockOpenDetail).toHaveBeenCalledWith("TournamentDetail", expect.objectContaining({ id: "fc-cup", tab: "bracket" }));
  await fireEvent.press(screen.getByTestId("placement-moment-close"));
  expect(onClose).toHaveBeenCalledTimes(2);
});

test("Turnierbaum: ist die Seite schon mit der UUID offen, geht es dorthin zurück statt eine zweite aufzulegen", async () => {
  mockOpenRouteId.mockReturnValueOnce("t-1");
  await render(<PlacementMoment placement={placementFor(T, ROWS, ["r1"])!} onClose={jest.fn()} />);
  await fireEvent.press(screen.getByTestId("placement-moment-bracket"));
  expect(mockOpenRouteId).toHaveBeenCalledWith("TournamentDetail", ["t-1", "fc-cup"]);
  expect(mockOpenDetail).toHaveBeenCalledWith("TournamentDetail", expect.objectContaining({ id: "t-1", tab: "bracket" }));
});

test("über die Warteschlange: CeremonyHost zeigt den Platz, danach den wartenden Erfolg", async () => {
  const queue = createCeremonyQueue();
  await render(<CeremonyHost queue={queue} />);
  await act(async () => { queue.enqueue({ placement: placementFor(T, ROWS, ["r1"])! }); });
  expect(screen.getByTestId("placement-moment-card-gold")).toBeTruthy();
  await act(async () => { queue.enqueue({ tiers: [{ code: "champion", name: "Champion", material: "gold" } as never] }); });
  // Der Erfolg wartet, solange der Platz steht.
  expect(screen.queryByTestId("ceremony-card")).toBeNull();
  await fireEvent.press(screen.getByTestId("placement-moment-close"));
  expect(screen.queryByTestId("placement-moment-card-gold")).toBeNull();
  expect(screen.getByTestId("ceremony-card")).toBeTruthy();
});
