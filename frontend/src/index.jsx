// Seiten mit Schlüssel in der Adresse: zuerst „no-referrer“ (#1662), vor jedem anderen Modul und Abruf.
import "@/lib/referrerGuard";
import React from "react";
import ReactDOM from "react-dom/client";
import "@/fonts.css";
import "@/index.css";
import App from "@/App";
import { startWebClientLogging } from "@/lib/clientLog";
import { chunkReloadPending, requestChunkReload } from "@/lib/chunkReload";
import { autoUpdate } from "@/lib/autoUpdate";
import { startVitals } from "@/lib/vitals";
import { mountStartSplash, shouldShowStartSplash } from "@/lib/startSplash";
import { toast } from "sonner";
import { register as registerServiceWorker } from "@/serviceWorkerRegistration";
import { captureOnsiteToken } from "@/lib/onsiteToken";

// Vor-Ort-Zugang (#1592): der Code aus dem QR-Code verlässt die Adresse, bevor Statistik und Fehlerprotokoll starten.
captureOnsiteToken();

// Erster Start der installierten Website (#1324): der Löwe steht, bevor React die erste Seite zeigt.
if (shouldShowStartSplash()) mountStartSplash();
const root = ReactDOM.createRoot(document.getElementById("root"));
// Neue Website-Version ohne Klick (#3024): die Seite lädt sich in einem sicheren Moment selbst neu (lib/autoUpdate.js).
// Nur wenn das nicht hilft (gleich danach wieder „neu“, alter Stand im Zwischenspeicher), kommt einmal ein leiser Hinweis.
const stuckHint = () => {
  toast("Die neue Website-Version hat sich noch nicht geladen.", {
    id: "tls-site-update",
    description: "Schließe den Tab später einmal und öffne die Seite neu.",
  });
};
autoUpdate.start({ onStuck: stuckHint });

// Veralteter Baustein nach einem Deploy (#2080): Die Seiten (lazyPage in App.jsx) laden dann selbst einmal neu - der
// Wrapper fängt den Fehler erst nach diesem Ereignis, darum wartet die Prüfung einen Takt. Lädt die Seite schon neu,
// ist nichts zu tun; sonst (Baustein innerhalb einer Seite) lädt sie im nächsten sicheren Moment einmal neu (#3024).
window.addEventListener("vite:preloadError", () => {
  window.setTimeout(() => {
    if (chunkReloadPending()) return;
    autoUpdate.updateAvailable(() => {
      if (!requestChunkReload()) stuckHint();
    });
  }, 0);
});
startWebClientLogging();
startVitals();
root.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);

// Nur neu laden, ohne vorher den wartenden Service Worker zu aktivieren: Die neu geladene Seite kommt ohnehin frisch vom
// Server und übernimmt ihn danach still (announceWaiting). skipWaiting direkt vor dem Neuladen blieb in Chrome hängen,
// wenn die Seite gerade noch Bausteine über den alten Worker lud - Aktivierung und Navigation warteten aufeinander.
registerServiceWorker({
  onUpdate: () => autoUpdate.updateAvailable(() => window.location.reload()),
});
