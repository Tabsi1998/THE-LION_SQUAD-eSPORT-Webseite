// Spielplattformen (#1282): eine Liste für Profil und Turnier. Das Profil speichert den Wert (`PS5`), ein Turnier den
// Namen („PlayStation 5“) oder Freitext unter „Andere“. Der Server hält dieselbe Liste in `services/gaming_platforms.py`
// (Wächter `test_gaming_platforms_unit.py`) und liest alte Schreibweisen („Swich 2“, „Nintendo Switch“) als Namen.
export const PLATFORMS = [
  { value: "PC", label: "PC" },
  { value: "PS5", label: "PlayStation 5" },
  { value: "PS4", label: "PlayStation 4" },
  { value: "Xbox", label: "Xbox Series" },
  { value: "Xbox_One", label: "Xbox One" },
  { value: "Switch2", label: "Switch 2" },
  { value: "Switch", label: "Switch" },
  { value: "Mobile", label: "Mobile" },
  { value: "Steam_Deck", label: "Steam Deck" },
  { value: "VR", label: "VR" },
];

// Freitext unter „Andere“ - so lang darf er am Server sein.
export const PLATFORM_MAX_LENGTH = 60;
export const OTHER_PLATFORM = "__andere";

const squash = (text) => String(text || "").toLowerCase().replace(/[\W_]+/g, "");

/** Der Name aus der Liste, wenn der Text genau ein Eintrag ist (Name oder Wert, ohne Groß/klein) - sonst null. */
export function listPlatform(text) {
  const key = squash(text);
  if (!key) return null;
  const hit = PLATFORMS.find((platform) => squash(platform.label) === key || squash(platform.value) === key);
  return hit ? hit.label : null;
}

/** Auswahl im Formular: leer, ein Name aus der Liste oder „Andere“ (Freitext). */
export function platformChoice(value) {
  const text = String(value || "").trim();
  if (!text) return "";
  return listPlatform(text) || OTHER_PLATFORM;
}

export const PLATFORM_OPTIONS = [
  ["", "Keine Angabe"],
  ...PLATFORMS.map((platform) => [platform.label, platform.label]),
  [OTHER_PLATFORM, "Andere …"],
];
