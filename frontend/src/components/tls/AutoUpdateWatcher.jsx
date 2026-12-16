import { useEffect, useRef } from "react";
import { useLocation } from "react-router-dom";
import { autoUpdate } from "@/lib/autoUpdate";

// Seitenwechsel als sicherer Moment für eine neue Website-Version (#3024, lib/autoUpdate.js). Nur ein anderer Pfad
// zählt - ein Reiter per ?tab= oder ein Sprung per # ist dieselbe Seite, dort kann noch etwas offen sein.
export function AutoUpdateWatcher() {
  const { pathname } = useLocation();
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      return;
    }
    autoUpdate.noteNavigation();
  }, [pathname]);
  return null;
}
