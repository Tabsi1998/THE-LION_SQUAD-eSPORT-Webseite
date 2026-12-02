import { motionAllowed } from "@/lib/motion";
import { lookFor } from "./materials";
import { playMedalBurst } from "./medalBurst";

// Erfolge neu (#2763): Antippen einer erreichten Medaille - überall dieselbe Funktion. Profil (angeheftet, „Zuletzt“),
// eigenes Panel „Angeheftet“, Dashboard-Kachel, Glocke, Vitrine, Teilen-Seite und der Erfolge-Pfad rufen nur
// playAchievementTap(). Heute spielt sie die Animation je Material (playMedalBurst), Legendär reicht dabei doppelt so weit
// und mit mehr Teilchen wie burst() in der abgenommenen Demo. Bei „Bewegung reduzieren“ leuchtet die Medaille nur kurz auf.
//
// Einhängepunkt für eigene Klick-Szenen (Stufe 3, #2741): registerTapScene(schlüssel, szene). Der Schlüssel ist ein
// Gruppen-Code (Text oder { group }) oder ein Material ({ material: "legendary" }). Gefragt wird in der Kette
// Gruppe → Material → Standard: gibt eine Szene etwas zurück (z. B. ihre Ebene), hat sie übernommen; gibt sie null zurück
// oder wirft sie einen Fehler, ist die nächste dran. Bei „Bewegung reduzieren“ wird keine Szene gefragt, dann gilt immer
// das kurze Aufleuchten. Eine Medaille, deren Szene noch läuft, startet beim Doppeltippen keine zweite.

/** Legendär beim Antippen: Teilchen fliegen doppelt so weit, 1,6-mal so viele (Demo: reach 1,8 statt 0,9, more 1,6). */
export const LEGENDARY_TAP = Object.freeze({ reach: 2, more: 1.6 });

/** So lange gilt eine Szene als laufend, wenn sie selbst keine Dauer (`lifetime` in ms) nennt. */
export const SCENE_GUARD_MS = 1500;

const scenes = { group: new Map(), material: new Map() };
// Medaillen, deren Szene gerade läuft (Doppeltippen) - wie `running` in medalBurst.js.
const busy = new WeakSet();

function sceneKey(key) {
  if (typeof key === "string") return { kind: "group", name: key.trim() };
  if (key && typeof key === "object") {
    if (key.group) return { kind: "group", name: String(key.group).trim() };
    if (key.material) return { kind: "material", name: String(key.material).trim() };
  }
  return { kind: "group", name: "" };
}

/**
 * Eine eigene Klick-Szene anmelden - je Gruppe (`"snow_king"` oder `{ group: "snow_king" }`) oder je Material
 * (`{ material: "legendary" }`). `scene(target, award, { material, win })` spielt sie und gibt etwas zurück, wenn sie
 * übernommen hat (gern mit `lifetime` in ms), sonst null. Gibt eine Funktion zum Abmelden zurück.
 */
export function registerTapScene(key, scene) {
  const { kind, name } = sceneKey(key);
  if (!name || typeof scene !== "function") throw new TypeError("registerTapScene braucht eine Gruppe oder ein Material und eine Funktion.");
  scenes[kind].set(name, scene);
  return () => {
    if (scenes[kind].get(name) === scene) scenes[kind].delete(name);
  };
}

/** Die angemeldete Szene der Gruppe dieser Vergabe - oder null. */
export function tapSceneFor(award) {
  const key = award?.group_code ? String(award.group_code) : "";
  return (key && scenes.group.get(key)) || null;
}

/**
 * Stufe und Gruppe aus dem Erfolge-Pfad als Vergabe für playAchievementTap: Gruppen-Code für die Szene, und wie
 * tierMaterial() leiten Altdaten ohne Material es aus dem Level ab (Sonderauszeichnung, Geheim).
 */
export function tapAward(tier, group) {
  return {
    ...tier,
    group_code: tier?.group_code || group?.code,
    special: Boolean(group?.is_special || group?.category === "special"),
    negative: Boolean(group?.is_negative),
  };
}

/** Das Material der Medaille - wie das Abzeichen es zeichnet. */
export function tapMaterial(award) {
  return lookFor(award?.material, award?.level, { special: Boolean(award?.special), negative: Boolean(award?.negative ?? award?.is_negative) }).key;
}

/** Darf diese Medaille feiern? Nur erreichte Stufen - offene Stufen und ungefundene Geheime bleiben still. */
export function canPlayTap(award) {
  if (!award) return false;
  if (award.earned === false || award.locked === true) return false;
  if (award.found === false) return false;
  return true;
}

/**
 * Die Beschriftung der Antipp-Fläche: „<Name> feiern“ - bei Negativ- und Fun-Plaketten (#2741, Teil B) „<Name> antippen“,
 * denn ein Missgeschick feiert man nicht.
 */
export function tapLabel(award, name = award?.name || "Medaille") {
  return award?.negative || award?.is_negative ? `${name} antippen` : `${name} feiern`;
}

function medalOf(target) {
  return target.matches?.("svg") ? target : target.querySelector?.("svg") || target;
}

function tryScene(scene, target, award, context) {
  if (!scene) return null;
  try {
    return scene(target, award, context) || null;
  } catch (error) {
    // Eine kaputte Szene darf das Antippen nicht verschlucken - dann eben der Standard.
    console.error("Erfolge: Klick-Szene fehlgeschlagen, Standard läuft.", error);
    return null;
  }
}

/**
 * Die Medaille feiern. `target` ist das Abzeichen (<svg>) oder ein Element, das es enthält, `award` die Vergabe bzw.
 * Stufe (Material, Level, Gruppen-Code, `earned`). Gibt die Ebene der Animation zurück, bzw. was die Szene zurückgibt;
 * null, wenn nichts entstand (still, reduzierte Bewegung, Doppeltippen).
 */
export function playAchievementTap(target, award, options = {}) {
  if (!target || !canPlayTap(award)) return null;
  const material = tapMaterial(award);
  const win = options.win === undefined ? (typeof window === "undefined" ? null : window) : options.win;
  if (motionAllowed(win)) {
    const medal = medalOf(target);
    if (busy.has(medal)) return null;
    const context = { ...options, material, win };
    const played = tryScene(tapSceneFor(award), target, award, context)
      || tryScene(scenes.material.get(material), target, award, context);
    if (played) {
      busy.add(medal);
      const lifetime = Number(played.lifetime ?? played.dataset?.lifetime) || SCENE_GUARD_MS;
      (win?.setTimeout || setTimeout)(() => busy.delete(medal), lifetime);
      return played;
    }
  }
  return playMedalBurst(target, material, material === "legendary" ? { ...LEGENDARY_TAP, ...options } : options);
}
