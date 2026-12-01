import { Navigate, useParams } from "react-router-dom";
import { gamePageUrl } from "@/lib/gameForm";

// Alte Adressen der Spielseite (aus App.jsx, #2650 nachgeladen): Links bleiben gültig.

// Die alte Map-Seite eines Spiels (#1616) ist seit #2249 der Reiter Maps der Spielseite.
export function GameMapsLegacyRedirect() {
  const { gameId } = useParams();
  return <Navigate to={gamePageUrl(gameId, "maps")} replace />;
}

// Ausrüstung (#2218): die vorläufige eigene Adresse führt auf den Reiter der Spielseite.
export function GameEquipmentLegacyRedirect() {
  const { gameId } = useParams();
  return <Navigate to={gamePageUrl(gameId, "ausruestung")} replace />;
}
