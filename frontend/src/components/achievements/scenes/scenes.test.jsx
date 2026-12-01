import { render, screen } from "@testing-library/react";
import { Badge } from "../Badge";
import codes from "./sceneCodes.json";
import { LEGEND_SCENE_CODES, SECRET_SCENE_CODES, sceneFor, scenesOf } from "./index";
import { REACH, playAchievementBurst, playSceneBurst } from "./sceneBurst";
import { SECRET_SCENES } from "./secretScenes";
import { LEGEND_CRESTS } from "./legendCrests";

// Erfolge neu, Stufe 3 (#2741): jede geheime Szene und jedes legendäre Wappen rendert, spielt beim Antippen seine eigene
// Animation in einer Ebene über der Seite (Legendär doppelt so weit) und bewegt sich bei „Bewegung reduzieren“ gar nicht.

const original = { matchMedia: window.matchMedia, observer: globalThis.IntersectionObserver };

function fakeWindow({ reduce = false } = {}) {
  const timers = [];
  return {
    matchMedia: (query) => ({ matches: reduce && String(query).includes("reduce"), media: query }),
    setTimeout: (fn, ms) => { timers.push({ fn, ms }); return timers.length; },
    timers,
  };
}

function preferReducedMotion(reduce) {
  window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
}

function medalTarget() {
  const button = document.createElement("button");
  button.innerHTML = '<svg viewBox="0 0 100 100"></svg>';
  document.body.appendChild(button);
  return button;
}

const rng = (() => { let n = 0; return () => { n = (n * 9301 + 49297) % 233280; return n / 233280; }; })();

afterEach(() => {
  window.matchMedia = original.matchMedia;
  globalThis.IntersectionObserver = original.observer;
  document.body.innerHTML = "";
});

describe("Szenen-Register", () => {
  it("kennt jede Szene und jedes Wappen aus sceneCodes.json - und keine darüber hinaus", () => {
    expect(SECRET_SCENE_CODES).toHaveLength(15);
    expect(LEGEND_SCENE_CODES).toHaveLength(18);
    expect(Object.keys(SECRET_SCENES).sort()).toEqual([...codes.secret].sort());
    expect(Object.keys(LEGEND_CRESTS).sort()).toEqual([...codes.legendary].sort());
    expect(scenesOf("secret").map((s) => s.code)).toEqual(codes.secret);
    expect(scenesOf("legendary").map((s) => s.code)).toEqual(codes.legendary);
  });

  it("findet die Szene über den Code oder - passend zum Material - über das Motiv", () => {
    expect(sceneFor("snow_king").kind).toBe("secret");
    expect(sceneFor("snow-king", "hidden").code).toBe("snow_king");
    expect(sceneFor("snow-king", "legendary")).toBeNull();
    expect(sceneFor("snow_king", "legendary")).toBeNull();
    expect(sceneFor("honor-lion", "legendary").code).toBe("ehrenloewe");
    expect(sceneFor("crossed-swords", "legendary")).toBeNull();
    expect(sceneFor("")).toBeNull();
  });

  it("jede Szene hat ihr eigenes Antippen - keine zwei gleich", () => {
    const signatures = [...scenesOf("secret"), ...scenesOf("legendary")].map((scene) => JSON.stringify([scene.burst.parts, scene.burst.colors, scene.burst.fx.map((fx) => [fx.motion, fx.svg])]));
    expect(new Set(signatures).size).toBe(signatures.length);
    for (const scene of [...scenesOf("secret"), ...scenesOf("legendary")]) {
      expect(scene.burst.fx.length, scene.code).toBeGreaterThan(0);
      expect(scene.burst.parts.length, scene.code).toBeGreaterThan(0);
    }
  });

  it("jedes Wappen hat Edelstein, Prisma, Flammen, Kranz, Band und Lichtschein - kein Wappen gleicht einem anderen", () => {
    const looks = new Set();
    for (const [code, crest] of Object.entries(LEGEND_CRESTS)) {
      expect(crest.gem, code).toHaveLength(8);
      expect(crest.prism, code).toHaveLength(8);
      expect(crest.flames, code).toHaveLength(3);
      expect(crest.metal, code).toHaveLength(3);
      expect(["laurel", "oak", "palm", "stars", "fir", "ears", "vine", "catkin"], code).toContain(crest.wreath);
      expect(crest.ray, code).toMatch(/^#/);
      looks.add(JSON.stringify([crest.gem, crest.flames, crest.wreath, crest.ribbon]));
    }
    expect(looks.size).toBe(Object.keys(LEGEND_CRESTS).length);
  });
});

describe("Medaillen-Szenen", () => {
  it.each(codes.secret)("geheime Szene %s rendert im Glas, bewegt sich nur sichtbar und nie bei „Bewegung reduzieren“", (code) => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    const scene = SECRET_SCENES[code];
    const { unmount } = render(<Badge material="hidden" art={scene.art} scene={code} size="xl" animate testId="m" />);
    const svg = screen.getByTestId("m");
    expect(svg).toHaveAttribute("data-scene", code);
    expect(svg).toHaveAttribute("data-shape", "secret");
    expect(svg.querySelector("[data-scene-body]").children.length).toBeGreaterThan(0);
    expect(svg.querySelectorAll(".tls-sc").length).toBeGreaterThan(3);
    expect(svg.querySelector("[data-notches]")).toBeNull();
    expect(svg.querySelector("[data-seal-mark]")).toBeNull();
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
    unmount();
    preferReducedMotion(true);
    render(<Badge material="hidden" art={scene.art} scene={code} size="xl" animate testId="r" />);
    expect(screen.getByTestId("r").classList.contains("tls-badge--animate")).toBe(false);
  });

  it.each(codes.legendary)("Wappen %s rendert mit Flammen, Kranz, Edelstein und Band - ohne „Legendär“ und ohne Kerben", (code) => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    const crest = LEGEND_CRESTS[code];
    render(<Badge material="legendary" art={crest.art} scene={code} size="xl" animate year="2027" testId="m" />);
    const svg = screen.getByTestId("m");
    expect(svg).toHaveAttribute("data-scene", code);
    expect(svg).toHaveAttribute("data-shape", "legendary");
    expect(svg.querySelectorAll("[data-flames] .tls-sc-tongue")).toHaveLength(36);
    expect(svg.querySelector(`[data-wreath='${crest.wreath}']`).children.length).toBeGreaterThan(8);
    expect(svg.querySelectorAll("[data-gem] > polygon").length).toBeGreaterThanOrEqual(10);
    expect(svg.querySelector("[data-emblem]").children.length).toBeGreaterThan(0);
    expect(svg.querySelector("[data-mark]").children.length).toBeGreaterThan(0);
    expect(svg.querySelector("[data-light]")).not.toBeNull();
    expect(svg.textContent).not.toMatch(/legend/i);
    expect(svg.querySelector("[data-notches]")).toBeNull();
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
  });

  it("Silvester trägt das Jahr der Vergabe im Band, ohne Jahr die Mitternacht", () => {
    const { container, rerender } = render(<Badge material="legendary" scene="new_year" art="fireworks" year="2027" />);
    expect(container.querySelector("[data-mark]").textContent).toBe("2027");
    rerender(<Badge material="legendary" scene="new_year" art="fireworks" />);
    expect(container.querySelector("[data-mark]").textContent).toBe("00:00");
  });

  it("ein ungefundener Geheimer ist ein Siegel - ohne Szene, ohne Code, ohne Namen", () => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    render(<Badge material="hidden" earned={false} size="xl" animate title="Geheimer Erfolg" testId="s" />);
    const svg = screen.getByTestId("s");
    expect(svg).toHaveAttribute("data-shape", "seal");
    expect(svg).not.toHaveAttribute("data-scene");
    expect(svg.querySelector("[data-seal-mark]")).not.toBeNull();
    expect(svg).toHaveAttribute("aria-label", "Geheimer Erfolg");
    // Das Siegel lebt (Runen, pulsierendes Fragezeichen) - auch wenn es nicht „erreicht“ ist.
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
  });

  it("unter 64 px bewegt sich bei Szenen nur der Glanz", () => {
    const { container } = render(<Badge material="hidden" scene="konami" art="konami" size="lg" animate />);
    expect(container.querySelector("svg").classList.contains("tls-badge--small")).toBe(true);
  });
});

describe("Antippen", () => {
  it.each([...codes.secret, ...codes.legendary])("%s spielt die eigene Szene in einer Ebene über der Seite", (code) => {
    const win = fakeWindow();
    const target = medalTarget();
    const scene = sceneFor(code);
    const layer = playSceneBurst(target, code, { doc: document, win, rng });
    expect(layer).not.toBeNull();
    expect(layer.parentElement).toBe(document.body);
    expect(layer.dataset.scene).toBe(code);
    expect(layer.getAttribute("aria-hidden")).toBe("true");
    expect(layer.querySelectorAll(".tls-scene-fx")).toHaveLength(scene.burst.fx.length);
    for (const fx of layer.querySelectorAll(".tls-scene-fx")) expect(fx.querySelector("svg"), code).not.toBeNull();
    expect(layer.querySelectorAll(".tls-medal-burst__pt").length).toBeGreaterThanOrEqual(4);
    // Ein zweites Antippen, solange die Ebene lebt, startet keine zweite.
    expect(playSceneBurst(target, code, { doc: document, win, rng })).toBeNull();
    // Die Ebene räumt sich selbst ab.
    win.timers.at(-1).fn();
    expect(layer.isConnected).toBe(false);
    expect(Number(layer.dataset.lifetime)).toBeGreaterThan(1000);
  });

  it("Legendär reicht doppelt so weit wie Geheim", () => {
    expect(REACH.legendary).toBe(REACH.secret * 2);
    const secret = playSceneBurst(medalTarget(), "snow_king", { doc: document, win: fakeWindow(), rng });
    const legend = playSceneBurst(medalTarget(), "ehrenloewe", { doc: document, win: fakeWindow(), rng });
    expect(secret.dataset.kind).toBe("secret");
    expect(legend.dataset.kind).toBe("legendary");
    expect(secret.querySelector(".tls-scene-burst__fx").style.getPropertyValue("--k")).toBe("1");
    expect(legend.querySelector(".tls-scene-burst__fx").style.getPropertyValue("--k")).toBe("2");
    expect(legend.querySelector(".tls-medal-burst__glow").style.scale).toBe("2");
    expect(legend.querySelectorAll(".tls-medal-burst__pt").length).toBeGreaterThan(secret.querySelectorAll(".tls-medal-burst__pt").length);
  });

  it("bei „Bewegung reduzieren“ entsteht keine Ebene und nichts bewegt sich", () => {
    const target = medalTarget();
    const svg = target.querySelector("svg");
    svg.animate = vi.fn();
    expect(playSceneBurst(target, "konami", { doc: document, win: fakeWindow({ reduce: true }), rng })).toBeNull();
    expect(document.querySelector(".tls-scene-burst")).toBeNull();
    expect(svg.animate).not.toHaveBeenCalled();
  });

  it("ohne Szene fällt das Antippen auf die Animation des Materials zurück", () => {
    const layer = playAchievementBurst(medalTarget(), "gold", "matches_won", { doc: document, win: fakeWindow(), rng });
    expect(layer.classList.contains("tls-scene-burst")).toBe(false);
    expect(layer.dataset.material).toBe("gold");
    const scene = playAchievementBurst(medalTarget(), "legendary", "year_champion", { doc: document, win: fakeWindow(), rng });
    expect(scene.dataset.scene).toBe("year_champion");
    expect(playSceneBurst(medalTarget(), "gibt_es_nicht", { doc: document, win: fakeWindow(), rng })).toBeNull();
  });
});
