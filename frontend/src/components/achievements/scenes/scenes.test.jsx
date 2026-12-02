import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { act, render, screen } from "@testing-library/react";
import { Badge } from "../Badge";
import codes from "./sceneCodes.json";
import { hasScene, loadScene, loadScenesOf, peekScene, sceneIds } from "./index";
import { REACH, REDUCED_FLASH_MS, playAchievementBurst, playSceneBurst, playSceneTap } from "./sceneBurst";
import { LegendBanners } from "../ceremony/stages";
import { playAchievementTap } from "../tap";

// Erfolge neu, Stufe 3 (#2741): jede geheime Szene und jedes legendäre Wappen ist ein eigener Baustein (sets/<scene_id>.jsx),
// rendert, spielt beim Antippen seine eigene Animation in einer Ebene über der Seite (Legendär doppelt so weit) und
// bewegt sich bei „Bewegung reduzieren“ nicht - dort gibt es nur ein kurzes Aufleuchten über die Deckkraft.

const SECRET = Object.values(codes.secret);
const LEGEND = Object.values(codes.legendary);
const ALL = [...SECRET, ...LEGEND];
// Teil B: die Blechplaketten (Negativ und Fun) prüft plaques.test.jsx - hier zählen sie nur im Register mit.
const NEGATIVE = Object.values(codes.negative);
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

beforeAll(async () => {
  await Promise.all(ALL.map((id) => loadScene(id)));
});

afterEach(() => {
  window.matchMedia = original.matchMedia;
  globalThis.IntersectionObserver = original.observer;
  document.body.innerHTML = "";
});

describe("Szenen-Register", () => {
  it("kennt genau die Kennungen aus sceneCodes.json - je Szene eine eigene Datei", () => {
    expect(SECRET).toHaveLength(15);
    expect(LEGEND).toHaveLength(18);
    expect(NEGATIVE).toHaveLength(50);
    expect(sceneIds().sort()).toEqual([...ALL, ...NEGATIVE].sort());
    for (const id of ALL) expect(hasScene(id), id).toBe(true);
    expect(peekScene(SECRET[0]).kind).toBe("secret");
    expect(peekScene(LEGEND[0]).kind).toBe("legendary");
  });

  it("die Bausteine nennen weder Code noch Namen - und das Register keinen Rückfall über Code oder Motiv", async () => {
    const dir = path.join(process.cwd(), "src/components/achievements/scenes");
    const words = [...Object.keys(codes.secret), "Geisterstunde", "Eulenstunde", "Schneekönig", "Löwenbändiger", "Verlaufen"];
    for (const file of readdirSync(path.join(dir, "sets"))) {
      const text = readFileSync(path.join(dir, "sets", file), "utf8");
      for (const word of words) expect(text.includes(`"${word}"`) || text.includes(`'${word}'`), `${file}: ${word}`).toBe(false);
    }
    for (const file of ["index.js", "registry.js", "sceneBurst.js", "SceneArt.jsx", "parts.jsx", "glyphs.js", "geometry.jsx", "band.js"]) {
      const text = readFileSync(path.join(dir, file), "utf8");
      expect(text.includes("sceneCodes.json"), file).toBe(false);
      for (const code of Object.keys(codes.secret)) expect(text.includes(`"${code}"`), `${file}: ${code}`).toBe(false);
    }
    expect(hasScene("snow_king")).toBe(false);
    expect(hasScene("snow-king")).toBe(false);
    expect(await loadScene("snow_king")).toBeNull();
  });

  it("jede Szene hat ihr eigenes Antippen - keine zwei gleich", () => {
    const signatures = ALL.map((id) => {
      const { burst } = peekScene(id);
      expect(burst.fx.length, id).toBeGreaterThan(0);
      expect(burst.parts.length, id).toBeGreaterThan(0);
      return JSON.stringify([burst.parts, burst.colors, burst.fx.map((fx) => [fx.motion, fx.svg])]);
    });
    expect(new Set(signatures).size).toBe(signatures.length);
  });

  it("jedes Wappen hat Edelstein, Flammen, Kranz, Band und einen eigenen Lichtring", async () => {
    const crests = await loadScenesOf("legendary");
    expect(crests).toHaveLength(18);
    const looks = new Set();
    const rays = new Set();
    for (const crest of crests) {
      expect(crest.gem, crest.id).toHaveLength(8);
      expect(crest.prism, crest.id).toHaveLength(8);
      expect(crest.flames, crest.id).toHaveLength(3);
      expect(crest.metal, crest.id).toHaveLength(3);
      expect(["laurel", "oak", "palm", "stars", "fir", "ears", "vine", "catkin"], crest.id).toContain(crest.wreath);
      expect(crest.rays, crest.id).toHaveLength(2);
      looks.add(JSON.stringify([crest.gem, crest.flames, crest.wreath, crest.ribbon]));
      rays.add(crest.rays.join("/"));
    }
    expect(looks.size).toBe(18);
    expect(rays.size).toBeGreaterThanOrEqual(15);
  });
});

describe("Leistung (Nachprüfung #2741)", () => {
  const css = (rel) => readFileSync(path.join(process.cwd(), "src/components", rel), "utf8");
  const rule = (text, selector) => {
    const start = text.indexOf(`${selector} {`);
    return start < 0 ? "" : text.slice(start, text.indexOf("}", start));
  };

  it("kein drop-shadow an fliegenden Bildern und um die bewegte Medaille der Banner-Karte - ein stiller Verlauf statt dessen", () => {
    const scenes = css("achievements/scenes/scenes.css");
    expect(rule(scenes, ".tls-scene-fx")).not.toMatch(/drop-shadow|filter/);
    expect(rule(scenes, ".tls-scene-fx::before")).toMatch(/radial-gradient/);
    const legend = css("tls/achievement-legend.css");
    expect(rule(legend, ".tls-legend__medal")).not.toMatch(/drop-shadow|filter/);
    expect(rule(legend, ".tls-legend__medal::before")).toMatch(/radial-gradient/);
  });

  it("der umlaufende Rand dreht höchstens das Anderthalbfache der Kartenbreite", () => {
    const width = rule(css("tls/achievement-legend.css"), ".tls-legend__spin").match(/width:\s*(\d+)%/);
    expect(Number(width[1])).toBeLessThanOrEqual(150);
  });

  it("kein mix-blend-mode an Szenen und Wappen", () => {
    for (const id of ALL) {
      const kind = peekScene(id).kind === "secret" ? "hidden" : "legendary";
      const { container, unmount } = render(<Badge material={kind} scene={id} size="xl" />);
      expect(container.innerHTML, id).not.toMatch(/mix-blend-mode/);
      unmount();
    }
  });
});

describe("Medaillen-Szenen", () => {
  it.each(SECRET)("geheime Szene %s rendert im Glas, bewegt sich nur sichtbar und nie bei „Bewegung reduzieren“", (id) => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    const { unmount } = render(<Badge material="hidden" scene={id} size="xl" animate testId="m" />);
    const svg = screen.getByTestId("m");
    expect(svg).toHaveAttribute("data-scene", id);
    expect(svg).toHaveAttribute("data-shape", "secret");
    expect(svg.querySelector("[data-scene-body]").children.length).toBeGreaterThan(0);
    expect(svg.querySelectorAll(".tls-sc").length).toBeGreaterThan(3);
    expect(svg.querySelector("[data-seal-mark]")).toBeNull();
    // Kein Weichzeichner in einer bewegten Gruppe.
    for (const moving of svg.querySelectorAll(".tls-sc")) expect(moving.querySelector("[filter]"), id).toBeNull();
    // … und keine Bewegung innerhalb einer Gruppe mit Weichzeichner (Nachprüfung #2741).
    expect(svg.querySelectorAll("[filter] .tls-sc"), id).toHaveLength(0);
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
    unmount();
    preferReducedMotion(true);
    render(<Badge material="hidden" scene={id} size="xl" animate testId="r" />);
    expect(screen.getByTestId("r").classList.contains("tls-badge--animate")).toBe(false);
  });

  it.each(LEGEND)("Wappen %s rendert mit Flammen, Kranz, Edelstein, Band und Lichtschein - ohne „Legendär“", (id) => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    const crest = peekScene(id);
    render(<Badge material="legendary" scene={id} size="xl" animate year="2026" awardYear="2027" testId="m" />);
    const svg = screen.getByTestId("m");
    expect(svg).toHaveAttribute("data-scene", id);
    expect(svg).toHaveAttribute("data-shape", "legendary");
    expect(svg.querySelectorAll("[data-flames] .tls-sc-tongue")).toHaveLength(36);
    expect(svg.querySelector(`[data-wreath='${crest.wreath}']`).children.length).toBeGreaterThan(8);
    expect(svg.querySelectorAll("[data-gem] > polygon").length).toBeGreaterThanOrEqual(10);
    expect(svg.querySelector("[data-emblem]").children.length).toBeGreaterThan(0);
    expect(svg.querySelector("[data-mark]").children.length).toBeGreaterThan(0);
    expect(svg.querySelector("[data-light]")).toHaveAttribute("data-rays", String(crest.rays[0]));
    expect(svg.textContent).not.toMatch(/legend|MVP|NR\. 1/i);
    for (const moving of svg.querySelectorAll(".tls-sc")) expect(moving.querySelector("[filter]"), id).toBeNull();
    // … und keine Bewegung innerhalb einer Gruppe mit Weichzeichner (Nachprüfung #2741).
    expect(svg.querySelectorAll("[filter] .tls-sc"), id).toHaveLength(0);
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
  });

  it("das Band zeigt bei Jahressieger und Saison-MVP die Saison, bei Silvester das Jahr der Vergabe", () => {
    const yearOnly = LEGEND.filter((id) => peekScene(id).Mark.name === "BandYear");
    expect(yearOnly).toHaveLength(2);
    for (const id of yearOnly) {
      const { container, rerender, unmount } = render(<Badge material="legendary" scene={id} year="2025" awardYear="2027" />);
      expect(container.querySelector("[data-mark]").textContent).toBe("2025");
      rerender(<Badge material="legendary" scene={id} awardYear="2027" />);
      expect(container.querySelector("[data-mark]").textContent).toBe("");
      expect(container.querySelector("[data-band-star]")).not.toBeNull();
      unmount();
    }
    const newYear = LEGEND.find((id) => String(peekScene(id).Mark).includes("awardYear"));
    const { container } = render(<Badge material="legendary" scene={newYear} year="2025" awardYear="2027" />);
    expect(container.querySelector("[data-mark]").textContent).toBe("2027");
  });

  it("ohne Kennung kein Wappen und keine Szene - auch nicht über das Motiv", () => {
    const { container } = render(<Badge material="legendary" art="honor-lion" size="xl" />);
    expect(container.querySelector("svg")).not.toHaveAttribute("data-scene");
    expect(container.querySelector("[data-lion-crest]")).not.toBeNull();
    const secret = render(<Badge material="hidden" art="snow-king" size="xl" />);
    expect(secret.container.querySelector("svg")).not.toHaveAttribute("data-scene");
    // Eine geheime Szene passt nie auf eine legendäre Medaille.
    const wrong = render(<Badge material="legendary" scene={SECRET[0]} size="xl" />);
    expect(wrong.container.querySelector("svg")).not.toHaveAttribute("data-scene");
  });

  it("ein ungefundener Geheimer ist ein Siegel - still, bis man es überfährt oder antippt", () => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    render(<Badge material="hidden" earned={false} size="xl" animate title="Geheimer Erfolg" testId="s" />);
    const svg = screen.getByTestId("s");
    expect(svg).toHaveAttribute("data-shape", "seal");
    expect(svg).not.toHaveAttribute("data-scene");
    expect(svg.querySelector("[data-seal-mark]")).not.toBeNull();
    expect(svg).toHaveAttribute("aria-label", "Geheimer Erfolg");
    expect(svg.classList.contains("tls-badge--seal")).toBe(true);
    expect(svg.classList.contains("tls-badge--animate")).toBe(false);
  });

  it("unter 64 px bewegt sich bei Szenen nur der Glanz", () => {
    const { container } = render(<Badge material="hidden" scene={SECRET[0]} size="lg" animate />);
    expect(container.querySelector("svg").classList.contains("tls-badge--small")).toBe(true);
  });

  it("die Verleihung zeigt das eigene Wappen auf den Bannern - ohne Wappen den Vereinslöwen", () => {
    const { container, unmount } = render(<LegendBanners tier={{ scene_id: LEGEND[0] }} />);
    const crests = container.querySelectorAll("[data-testid='ceremony-crest']");
    expect(crests).toHaveLength(2);
    for (const crest of crests) {
      expect(crest).toHaveAttribute("data-scene", LEGEND[0]);
      expect(crest.querySelector("[data-crest-emblem]")).not.toBeNull();
    }
    unmount();
    const plain = render(<LegendBanners />);
    expect(plain.container.querySelector("[data-crest-emblem]")).toBeNull();
  });
});

describe("Antippen", () => {
  it.each(ALL)("%s spielt die eigene Szene in einer Ebene über der Seite", (id) => {
    const win = fakeWindow();
    const target = medalTarget();
    const scene = peekScene(id);
    const layer = playSceneBurst(target, id, { doc: document, win, rng });
    expect(layer).not.toBeNull();
    expect(layer.parentElement).toBe(document.body);
    expect(layer.dataset.scene).toBe(id);
    expect(layer.getAttribute("aria-hidden")).toBe("true");
    expect(layer.querySelectorAll(".tls-scene-fx")).toHaveLength(scene.burst.fx.length);
    for (const fx of layer.querySelectorAll(".tls-scene-fx")) expect(fx.querySelector("svg"), id).not.toBeNull();
    expect(layer.querySelectorAll(".tls-medal-burst__pt").length).toBeGreaterThanOrEqual(4);
    expect(playSceneBurst(target, id, { doc: document, win, rng })).toBeNull();
    win.timers.at(-1).fn();
    expect(layer.isConnected).toBe(false);
    expect(Number(layer.dataset.lifetime)).toBeGreaterThan(1000);
  });

  it("Legendär reicht doppelt so weit wie Geheim", () => {
    expect(REACH.legendary).toBe(REACH.secret * 2);
    const secret = playSceneBurst(medalTarget(), SECRET[0], { doc: document, win: fakeWindow(), rng });
    const legend = playSceneBurst(medalTarget(), LEGEND[0], { doc: document, win: fakeWindow(), rng });
    expect(secret.dataset.kind).toBe("secret");
    expect(legend.dataset.kind).toBe("legendary");
    expect(secret.querySelector(".tls-scene-burst__fx").style.getPropertyValue("--k")).toBe("1");
    expect(legend.querySelector(".tls-scene-burst__fx").style.getPropertyValue("--k")).toBe("2");
    expect(legend.querySelector(".tls-medal-burst__glow").style.scale).toBe("2");
    expect(legend.querySelectorAll(".tls-medal-burst__pt").length).toBeGreaterThan(secret.querySelectorAll(".tls-medal-burst__pt").length);
  });

  it("playSceneTap: true für eine geladene Szene, false ohne - der Einhängepunkt für „Medaille überall antippen“", () => {
    expect(playSceneTap(medalTarget(), SECRET[1], { win: fakeWindow() })).toBe(true);
    expect(document.querySelector(`.tls-scene-burst[data-scene='${SECRET[1]}']`)).not.toBeNull();
    expect(playSceneTap(medalTarget(), "sffffff", { win: fakeWindow() })).toBe(false);
    expect(playSceneTap(medalTarget(), null, { win: fakeWindow() })).toBe(false);
  });

  it("bei „Bewegung reduzieren“ keine Ebene - nur ein kurzes Aufleuchten über die Deckkraft", () => {
    expect(REDUCED_FLASH_MS).toBeLessThanOrEqual(200);
    const target = medalTarget();
    const svg = target.querySelector("svg");
    svg.animate = vi.fn();
    expect(playSceneTap(target, SECRET[2], { win: fakeWindow({ reduce: true }) })).toBe(true);
    expect(document.querySelector(".tls-scene-burst")).toBeNull();
    expect(svg.animate).toHaveBeenCalledTimes(1);
    const [frames, timing] = svg.animate.mock.calls[0];
    expect(frames.every((frame) => Object.keys(frame).every((key) => ["opacity", "offset"].includes(key)))).toBe(true);
    expect(timing.duration).toBeLessThanOrEqual(200);
    // Auch das Antippen einer gewöhnlichen Medaille leuchtet nur kurz auf.
    svg.animate.mockClear();
    expect(playAchievementBurst(target, "gold", null, { win: fakeWindow({ reduce: true }) })).toBeNull();
    expect(svg.animate.mock.calls[0][1].duration).toBeLessThanOrEqual(200);
  });

  it("ohne Szene fällt das Antippen auf die Animation des Materials zurück", () => {
    const layer = playAchievementBurst(medalTarget(), "gold", null, { doc: document, win: fakeWindow(), rng });
    expect(layer.classList.contains("tls-scene-burst")).toBe(false);
    expect(layer.dataset.material).toBe("gold");
    const scene = playAchievementBurst(medalTarget(), "legendary", LEGEND.at(-1), { doc: document, win: fakeWindow(), rng });
    expect(scene.dataset.scene).toBe(LEGEND.at(-1));
  });

  it("„Medaille überall antippen“ (tap.js) spielt bei Geheim und Legendär die eigene Szene - über scene_id, nie über den Code", () => {
    const win = fakeWindow();
    const legend = playAchievementTap(medalTarget(), { material: "legendary", level: 5, earned: true, group_code: "irgendwas", scene_id: LEGEND[2] }, { win });
    expect(legend.dataset.scene).toBe(LEGEND[2]);
    expect(legend.dataset.kind).toBe("legendary");
    const secret = playAchievementTap(medalTarget(), { material: "hidden", level: 5, earned: true, scene_id: SECRET[4] }, { win });
    expect(secret.dataset.scene).toBe(SECRET[4]);
    // Ohne Kennung oder mit falscher Art: die Animation des Materials.
    const plain = playAchievementTap(medalTarget(), { material: "legendary", level: 5, earned: true }, { win });
    expect(plain.classList.contains("tls-scene-burst")).toBe(false);
    const wrong = playAchievementTap(medalTarget(), { material: "legendary", level: 5, earned: true, scene_id: SECRET[5] }, { win });
    expect(wrong.classList.contains("tls-scene-burst")).toBe(false);
  });

  it("die Medaille zeigt ihre Szene, sobald der Baustein geladen ist", async () => {
    globalThis.IntersectionObserver = undefined;
    await act(async () => { render(<Badge material="hidden" scene={SECRET[3]} size="xl" testId="late" />); });
    expect(screen.getByTestId("late")).toHaveAttribute("data-scene", SECRET[3]);
  });
});
