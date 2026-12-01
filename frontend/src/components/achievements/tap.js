import { motionAllowed } from "@/lib/motion";
import { lookFor } from "./materials";
import { playMedalBurst } from "./medalBurst";

// Erfolge neu (#2763): Antippen einer erreichten Medaille - überall dieselbe Funktion. Profil (angeheftet, „Zuletzt“),
// eigenes Panel „Angeheftet“, Dashboard-Kachel, Erfolg der Woche, Teilen-Seite und der Erfolge-Pfad rufen nur
// playAchievementTap(). Heute spielt sie die Animation je Material (playMedalBurst), Legendär reicht dabei doppelt so weit
// und mit mehr Teilchen wie burst() in der abgenommenen Demo. Bei „Bewegung reduzieren“ leuchtet die Medaille nur kurz auf.
//
// Einhängepunkt für eigene Klick-Szenen (Stufe 3, #2741): registerTapScene(gruppenCode, szene). Vor dem Standard-Burst
// wird die Szene der Gruppe gefragt; gibt sie etwas zurück (z. B. ihre Ebene), hat sie übernommen - gibt sie null zurück,
// läuft der Standard. Bei „Bewegung reduzieren“ wird keine Szene gefragt, dann gilt immer das kurze Aufleuchten.

/** Legendär beim Antippen: Teilchen fliegen doppelt so weit, 1,6-mal so viele (Demo: reach 1,8 statt 0,9, more 1,6). */
export const LEGENDARY_TAP = Object.freeze({ reach: 2, more: 1.6 });

const scenes = new Map();

/**
 * Eine eigene Klick-Szene für eine Erfolgs-Gruppe anmelden. `scene(target, award, { material, win, doc })` spielt sie
 * und gibt etwas zurück, wenn sie übernommen hat (sonst null). Gibt eine Funktion zum Abmelden zurück.
 */
export function registerTapScene(groupCode, scene) {
  const key = String(groupCode || "").trim();
  if (!key || typeof scene !== "function") throw new TypeError("registerTapScene braucht einen Gruppen-Code und eine Funktion.");
  scenes.set(key, scene);
  return () => {
    if (scenes.get(key) === scene) scenes.delete(key);
  };
}

/** Die angemeldete Szene der Gruppe dieser Vergabe - oder null. */
export function tapSceneFor(award) {
  const key = award?.group_code ? String(award.group_code) : "";
  return (key && scenes.get(key)) || null;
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
 * Die Medaille feiern. `target` ist das Abzeichen (<svg>) oder ein Element, das es enthält, `award` die Vergabe bzw.
 * Stufe (Material, Level, Gruppen-Code, `earned`). Gibt die Ebene der Animation zurück, bzw. was die Szene zurückgibt;
 * null, wenn nichts entstand (still, reduzierte Bewegung, Doppelklick).
 */
export function playAchievementTap(target, award, options = {}) {
  if (!target || !canPlayTap(award)) return null;
  const material = tapMaterial(award);
  const win = options.win === undefined ? (typeof window === "undefined" ? null : window) : options.win;
  if (motionAllowed(win)) {
    const scene = tapSceneFor(award);
    if (scene) {
      const played = scene(target, award, { ...options, material, win });
      if (played) return played;
    }
  }
  return playMedalBurst(target, material, material === "legendary" ? { ...LEGENDARY_TAP, ...options } : options);
}
