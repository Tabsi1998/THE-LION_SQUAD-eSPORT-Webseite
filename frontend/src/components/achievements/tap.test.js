import { LEGENDARY_TAP, canPlayTap, playAchievementTap, registerTapScene, tapAward, tapMaterial, tapSceneFor } from "./tap";
import { stageLabel } from "./stage";

// Eine Funktion für jedes Antippen (#2763): Standard ist die Animation je Material, Legendär reicht doppelt so weit, offene
// Stufen und ungefundene Geheime bleiben still, „Bewegung reduzieren“ leuchtet nur auf, eigene Szenen je Gruppe (Stufe 3)
// werden vorher gefragt.

const original = { matchMedia: window.matchMedia, animate: window.Element.prototype.animate };

function medal() {
  const holder = document.createElement("button");
  holder.innerHTML = '<svg class="tls-badge"></svg>';
  document.body.appendChild(holder);
  holder.querySelector("svg").getBoundingClientRect = () => ({ left: 100, top: 200, width: 80, height: 80 });
  return holder;
}

function prefer(reduce) {
  window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {} });
}

beforeEach(() => {
  window.Element.prototype.animate = vi.fn(() => ({ onfinish: null, cancel() {} }));
  prefer(false);
});

afterEach(() => {
  window.matchMedia = original.matchMedia;
  window.Element.prototype.animate = original.animate;
  document.body.innerHTML = "";
});

test("eine erreichte Medaille spielt die Animation ihres Materials", () => {
  const layer = playAchievementTap(medal(), { code: "matches_played_5", material: "gold", rank: 5 });
  expect(layer).not.toBeNull();
  expect(layer.parentElement).toBe(document.body);
  expect(layer.dataset.material).toBe("gold");
  expect(layer.dataset.reach).toBeUndefined();
});

test("Legendär reicht doppelt so weit und mit mehr Teilchen", () => {
  const normal = playAchievementTap(medal(), { material: "legendary", rank: 8 }, { rng: () => 0.5, reach: 1, more: 1 });
  const far = playAchievementTap(medal(), { material: "legendary", rank: 8 }, { rng: () => 0.5 });
  expect(far.dataset.reach).toBe(String(LEGENDARY_TAP.reach));
  expect(far.style.getPropertyValue("--reach")).toBe("2");
  expect(far.querySelectorAll(".tls-medal-burst__pt").length).toBeGreaterThan(normal.querySelectorAll(".tls-medal-burst__pt").length);
  // Die Teilchen fliegen weiter: das Ziel der ersten Bewegung liegt doppelt so weit draußen.
  const reachOf = (layer) => {
    const call = window.Element.prototype.animate.mock.calls.find((_, i) => window.Element.prototype.animate.mock.contexts[i].parentElement === layer);
    const match = /translate\(([-\d.]+)px, ([-\d.]+)px\)/.exec(call[0][1].transform);
    return Math.hypot(Number(match[1]), Number(match[2]));
  };
  expect(reachOf(far) / reachOf(normal)).toBeCloseTo(2, 1);
});

test("offene Stufen und ungefundene Geheime bleiben still", () => {
  expect(playAchievementTap(medal(), { material: "gold", earned: false })).toBeNull();
  expect(playAchievementTap(medal(), { material: "hidden", found: false })).toBeNull();
  expect(playAchievementTap(medal(), { material: "gold", locked: true })).toBeNull();
  expect(playAchievementTap(medal(), null)).toBeNull();
  expect(playAchievementTap(null, { material: "gold" })).toBeNull();
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
  expect(window.Element.prototype.animate).not.toHaveBeenCalled();
  expect(canPlayTap({ material: "hidden" })).toBe(true);
});

test("bei „Bewegung reduzieren“ nur ein kurzes Aufleuchten - auch eine Szene wird dann nicht gefragt", () => {
  prefer(true);
  const scene = vi.fn(() => ({ scene: true }));
  const off = registerTapScene("snow", scene);
  const holder = medal();
  expect(playAchievementTap(holder, { material: "hidden", group_code: "snow" })).toBeNull();
  expect(scene).not.toHaveBeenCalled();
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
  const [frames] = window.Element.prototype.animate.mock.calls[0];
  expect(frames.map((frame) => frame.filter)).toEqual(["brightness(1)", "brightness(1.6)", "brightness(1)"]);
  off();
});

test("eine eigene Szene der Gruppe wird vor dem Standard gefragt; gibt sie nichts zurück, läuft der Standard", () => {
  const holder = medal();
  const scene = vi.fn(() => ({ played: "eule" }));
  const off = registerTapScene("owl", scene);
  const award = { material: "hidden", group_code: "owl", name: "Nachteule" };
  expect(tapSceneFor(award)).toBe(scene);
  expect(playAchievementTap(holder, award)).toEqual({ played: "eule" });
  expect(scene).toHaveBeenCalledWith(holder, award, expect.objectContaining({ material: "hidden" }));
  expect(document.querySelector(".tls-medal-burst")).toBeNull();

  scene.mockReturnValueOnce(null);
  const layer = playAchievementTap(medal(), award);
  expect(layer.className).toBe("tls-medal-burst");

  off();
  expect(tapSceneFor(award)).toBeNull();
  expect(() => registerTapScene("", () => null)).toThrow(TypeError);
});

test("Stufe und Gruppe aus dem Pfad: Gruppen-Code, Material wie das Abzeichen (Altdaten aus dem Level)", () => {
  const award = tapAward({ code: "x_5", level: 5, earned: true }, { code: "x", is_negative: true });
  expect(award.group_code).toBe("x");
  expect(tapMaterial(award)).toBe("hidden");
  expect(tapMaterial(tapAward({ level: 5 }, { code: "y", category: "special" }))).toBe("legendary");
  expect(tapMaterial({ material: "diamond" })).toBe("diamond");
});

test("die Stufe als Wort: nur das Material, ohne Zahl (Fabian, 02.12.2026)", () => {
  expect(stageLabel({ material: "gold", material_name: "Gold", rank: 5 })).toBe("Gold");
  expect(stageLabel({ material: "wood", rank: 1 })).toBe("Holz");
  expect(stageLabel({ material: "diamond", material_name: "Diamant", rank: 7 })).toBe("Diamant");
  expect(stageLabel({ material: "legendary", material_name: "Legendär", rank: 8 })).toBe("Legendär");
  expect(stageLabel({ material: "hidden", rank: 9 })).toBe("Geheim");
  expect(stageLabel({ material_name: "Eisen" })).toBe("Eisen");
});

test("wirft eine Szene einen Fehler, läuft der Standard (Review #2763)", () => {
  const off = registerTapScene("broken", () => { throw new Error("kaputt"); });
  const spy = vi.spyOn(console, "error").mockImplementation(() => {});
  const layer = playAchievementTap(medal(), { material: "gold", group_code: "broken" });
  expect(layer?.className).toBe("tls-medal-burst");
  spy.mockRestore();
  off();
});

test("Doppeltippen startet auch eine Szene nicht zweimal - nach ihrer Dauer wieder (Review #2763)", () => {
  vi.useFakeTimers();
  try {
    const holder = medal();
    const scene = vi.fn(() => ({ lifetime: 900 }));
    const off = registerTapScene("owl", scene);
    const award = { material: "hidden", group_code: "owl" };
    expect(playAchievementTap(holder, award)).toEqual({ lifetime: 900 });
    expect(playAchievementTap(holder, award)).toBeNull();
    expect(scene).toHaveBeenCalledTimes(1);
    // Eine andere Medaille darf gleichzeitig.
    expect(playAchievementTap(medal(), award)).not.toBeNull();
    vi.advanceTimersByTime(901);
    expect(playAchievementTap(holder, award)).not.toBeNull();
    expect(scene).toHaveBeenCalledTimes(3);
    off();
  } finally {
    vi.useRealTimers();
  }
});

test("Rückfall-Kette Gruppe → Material → Standard; Szenen lassen sich auch je Material anmelden (Review #2763)", () => {
  const byMaterial = vi.fn(() => ({ scene: "flammen" }));
  const byGroup = vi.fn(() => null);
  const offMaterial = registerTapScene({ material: "legendary" }, byMaterial);
  const offGroup = registerTapScene({ group: "club_founder" }, byGroup);
  const award = { material: "legendary", group_code: "club_founder" };
  expect(playAchievementTap(medal(), award)).toEqual({ scene: "flammen" });
  expect(byGroup).toHaveBeenCalledTimes(1);
  expect(byMaterial).toHaveBeenCalledTimes(1);
  // Andere Gruppe, gleiches Material: die Material-Szene.
  expect(playAchievementTap(medal(), { material: "legendary", group_code: "other" })).toEqual({ scene: "flammen" });
  byMaterial.mockReturnValueOnce(null);
  expect(playAchievementTap(medal(), award)?.className).toBe("tls-medal-burst");
  offMaterial();
  offGroup();
  expect(() => registerTapScene({}, () => null)).toThrow(TypeError);
});
