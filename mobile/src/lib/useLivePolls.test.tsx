import { act, renderHook } from "@testing-library/react-native";
import { AppState } from "react-native";
import { LIVE_POLL_MS, useLivePolls } from "./useLivePolls";

// Live-Abstimmung (#1670): die App lädt alle 5 s nach, solange eine wartet oder läuft - im Hintergrund nie.

let appStateListener: ((state: string) => void) | null = null;
const remove = jest.fn();

beforeEach(() => {
  jest.useFakeTimers({ now: new Date("2026-11-15T19:00:00Z") });
  appStateListener = null;
  remove.mockClear();
  jest.spyOn(AppState, "addEventListener").mockImplementation(((_type: string, handler: (state: string) => void) => {
    appStateListener = handler;
    return { remove };
  }) as never);
  Object.defineProperty(AppState, "currentState", { configurable: true, value: "active" });
});

afterEach(() => {
  jest.useRealTimers();
  jest.restoreAllMocks();
});

test("eingeschaltet: alle 5 Sekunden, ausgeschaltet: gar nicht", async () => {
  const poll = jest.fn();
  const { rerender } = await renderHook(({ enabled }: { enabled: boolean }) => useLivePolls(poll, enabled), { initialProps: { enabled: true } });
  await act(async () => { jest.advanceTimersByTime(LIVE_POLL_MS * 2 + 100); });
  expect(poll).toHaveBeenCalledTimes(2);
  poll.mockClear();
  await rerender({ enabled: false });
  expect(remove).toHaveBeenCalled();
  await act(async () => { jest.advanceTimersByTime(LIVE_POLL_MS * 3); });
  expect(poll).not.toHaveBeenCalled();
});

test("im Hintergrund kein Abruf, beim Zurückkommen sofort einmal", async () => {
  const poll = jest.fn();
  await renderHook(() => useLivePolls(poll, true));
  Object.defineProperty(AppState, "currentState", { configurable: true, value: "background" });
  await act(async () => { jest.advanceTimersByTime(LIVE_POLL_MS * 2); });
  expect(poll).not.toHaveBeenCalled();
  Object.defineProperty(AppState, "currentState", { configurable: true, value: "active" });
  await act(async () => { appStateListener?.("active"); });
  expect(poll).toHaveBeenCalledTimes(1);
});
