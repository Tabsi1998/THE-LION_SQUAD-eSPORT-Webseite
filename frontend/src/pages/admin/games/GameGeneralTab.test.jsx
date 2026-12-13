import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { PlaqueField, inheritedServerText, roleNameDefault, serverOptionLabel } from "./GameGeneralTab";

// Reiter Allgemein (#2249) - die Texte für Discord-Server (#626) und Discord-Rolle (#629).
const SERVERS = [
  { guild_id: "1", name: "LION", role: "main", enabled: true, left: false },
  { guild_id: "2", name: "Rocket League", role: "sub", enabled: true, left: false },
  { guild_id: "3", name: "Alt", role: "sub", enabled: false, left: false },
  { guild_id: "4", name: "Weg", role: "sub", enabled: false, left: true },
];

test("Discord-Server: erben in Worten, ausgeschaltet und verlassen gekennzeichnet", () => {
  const games = [{ id: "p", name: "Rocket League", discord_guild_id: "2" }, { id: "q", name: "EA FC", discord_guild_id: "3" }];
  expect(inheritedServerText({ kind: "edition", parent_game_id: "p" }, games, SERVERS)).toBe("geerbt von Rocket League: Rocket League");
  expect(inheritedServerText({ kind: "edition", parent_game_id: "q" }, games, SERVERS)).toBe("Hauptserver: LION");
  expect(inheritedServerText({ kind: "standalone", parent_game_id: "p" }, games, SERVERS)).toBe("Hauptserver: LION");
  expect(serverOptionLabel(SERVERS[0])).toBe("LION (Hauptserver)");
  expect(serverOptionLabel(SERVERS[2])).toBe("Alt – ausgeschaltet");
  expect(serverOptionLabel(SERVERS[3])).toBe("Weg – Bot nicht mehr dort");
});

test("Discord-Rolle: Vorgabe aus Kurzname, sonst Name", () => {
  expect(roleNameDefault({ name: "Call of Duty", short_name: "CoD" })).toBe("CoD-Spieler");
  expect(roleNameDefault({ name: "Rocket League", short_name: "" })).toBe("Rocket League-Spieler");
  expect(roleNameDefault({})).toBe("Spiel-Spieler");
});

// Spiel-Plakette (#1317): Farbe wählen, Vorschau in allen Größen, Hinweis bei heller Farbe, „Automatisch“ leert.
function PlaqueHarness({ initial = "" }) {
  const [form, setForm] = useState({ name: "Mario Kart 8", short_name: "MK8", plaque_color: initial });
  return <PlaqueField gameId="g-mk" form={form} onChange={(value) => setForm({ ...form, plaque_color: value })} />;
}

test("Plakette: Farbe ändern ändert die Vorschau in allen Größen", () => {
  render(<PlaqueHarness />);
  const auto = screen.getByTestId("game-edit-plaque-preview-34").getAttribute("data-color");
  expect(["20", "24", "34", "44"].map((size) => screen.getByTestId(`game-edit-plaque-preview-${size}`).textContent)).toEqual(["MK8", "MK8", "MK8", "MK8"]);
  expect(screen.queryByTestId("game-edit-plaque-auto")).toBeNull();

  fireEvent.change(screen.getByTestId("game-edit-plaque-color"), { target: { value: "#E60012" } });
  expect(screen.getByTestId("game-edit-plaque-preview-20")).toHaveAttribute("data-color", "#E60012");
  expect(screen.getByTestId("game-edit-plaque-preview-44")).toHaveAttribute("data-color", "#E60012");
  expect(screen.queryByTestId("game-edit-plaque-dark")).toBeNull();

  fireEvent.click(screen.getByTestId("game-edit-plaque-auto"));
  expect(screen.getByTestId("game-edit-plaque-preview-34")).toHaveAttribute("data-color", auto);
});

test("Plakette: helle Farbe schreibt dunkel, mit Hinweis; Unsinn wird angemahnt", () => {
  render(<PlaqueHarness initial="#FFD200" />);
  expect(screen.getByTestId("game-edit-plaque-preview-24")).toHaveAttribute("data-ink", "dark");
  expect(screen.getByTestId("game-edit-plaque-dark")).toHaveTextContent("dunkel");
  fireEvent.change(screen.getByTestId("game-edit-plaque-color"), { target: { value: "rot" } });
  expect(screen.getByTestId("game-edit-plaque-invalid")).toBeInTheDocument();
});
