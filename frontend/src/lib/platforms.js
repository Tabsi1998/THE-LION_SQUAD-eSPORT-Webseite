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

// Mehrere Plattformen (Crossplay, #2679): Turniere und Fast Laps tragen `platforms` als Liste, der Server liest alte
// Texte („PC / PS5 / Xbox“) schon als Liste. Kurznamen, wenn mehrere in einer Zeile stehen - wie `SHORT` am Server.
export const PLATFORM_SHORT = {
  "PlayStation 5": "PS5",
  "PlayStation 4": "PS4",
};

const LABELS = PLATFORMS.map((platform) => platform.label);
const clean = (text) => String(text ?? "").replace(/\s+/g, " ").trim();

/** Eine gewählte Liste wie am Server: Namen aus der Liste in deren Reihenfolge, Freitext danach, ohne Leeres und Doppeltes. */
export function cleanPlatforms(values) {
  const known = new Set();
  const other = [];
  for (const value of values || []) {
    const text = clean(value);
    if (!text) continue;
    const listed = listPlatform(text);
    if (listed) known.add(listed);
    else if (!other.some((item) => item.toLowerCase() === text.toLowerCase())) other.push(text);
  }
  return [...LABELS.filter((label) => known.has(label)), ...other];
}

/** Die Plattformen eines Turniers oder einer Fast Lap: `platforms` vom Server, sonst der Text `platform` als ein Eintrag. */
export function platformsOf(source) {
  const listed = Array.isArray(source?.platforms) ? cleanPlatforms(source.platforms) : [];
  if (listed.length) return listed;
  const text = clean(source?.platform);
  return text ? [text] : [];
}

/** Mehr als eine Plattform heißt Crossplay. */
export function isCrossplay(platforms) {
  return (platforms || []).length > 1;
}

/** Anzeige: eine Plattform mit vollem Namen („PlayStation 5“), mehrere kurz mit Mittelpunkt („PC · PS5 · Xbox Series“). */
export function platformLine(platforms) {
  const items = platforms || [];
  if (items.length < 2) return items[0] || "";
  return items.map((item) => PLATFORM_SHORT[item] || item).join(" · ");
}
