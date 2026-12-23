import { useEffect, useRef } from "react";
import { AppState } from "react-native";

// Live-Abstimmung am Event-Abend (#1670): solange eine wartet oder läuft, holt die App den Stand alle 5 s - wie das Web
// (components/tls/EventPolls.jsx, LIVE_POLL_MS). So sieht man das Öffnen ohne Neuladen. Im Hintergrund fragt sie nicht,
// beim Zurückkommen sofort einmal.

export const LIVE_POLL_MS = 5000;

const awake = () => AppState.currentState !== "background" && AppState.currentState !== "inactive";

export function useLivePolls(onPoll: () => void, enabled: boolean) {
  const pollRef = useRef(onPoll);
  useEffect(() => {
    pollRef.current = onPoll;
  }, [onPoll]);
  useEffect(() => {
    if (!enabled) return undefined;
    const tick = setInterval(() => {
      if (awake()) pollRef.current();
    }, LIVE_POLL_MS);
    const subscription = AppState.addEventListener?.("change", (next) => {
      if (next === "active") pollRef.current();
    });
    return () => {
      clearInterval(tick);
      subscription?.remove?.();
    };
  }, [enabled]);
}
