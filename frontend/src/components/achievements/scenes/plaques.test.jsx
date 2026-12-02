import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { act, render, screen } from "@testing-library/react";
import { Badge } from "../Badge";
import { MedalTap } from "../MedalTap";
import { playAchievementTap, tapLabel } from "../tap";
import codes from "./sceneCodes.json";
import { sceneProps } from "./band";
import { hasScene, loadScene, loadScenesOf, peekScene } from "./index";
import { PLAQUE_SHAKES, REACH, TAP_MOMENT_SLOW, playAchievementBurst, playSceneBurst, playSceneTap, tapMomentEnd, tapScene } from "./sceneBurst";
import { MOTION } from "@/lib/motion";
import { secretNegatives } from "../../../../scripts/check-secret-bundle.mjs";

// Erfolge neu, Stufe 3, Teil B (#2741): jede der 50 Negativ- und Fun-Stufen ist eine Blechplakette mit eigener Szene
// (sets/<scene_id>.jsx) und eigener Antipp-Animation. Sie rendert, bewegt sich nur sichtbar und nie bei „Bewegung
// reduzieren“, wackelt beim Antippen und spielt ihren eigenen Moment - jede anders, auch bei gleichen Themen.

const NEGATIVE = codes.negative;
const IDS = Object.values(NEGATIVE);
const DIR = path.join(process.cwd(), "src/components/achievements/scenes");
const CSS = readFileSync(path.join(DIR, "scenes.css"), "utf8");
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

function luminance(hex) {
  const value = hex.replace("#", "");
  const full = value.length === 3 ? [...value].map((c) => c + c).join("") : value;
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(full.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contrast = (a, b) => {
  const [x, y] = [luminance(a), luminance(b)].sort((m, n) => n - m);
  return (x + 0.05) / (y + 0.05);
};

beforeAll(async () => {
  await Promise.all(IDS.map((id) => loadScene(id)));
});

afterEach(() => {
  window.matchMedia = original.matchMedia;
  globalThis.IntersectionObserver = original.observer;
  document.body.innerHTML = "";
});

describe("Blechplaketten im Register", () => {
  it("50 Plaketten, je eine eigene Datei mit neutraler Kennung und der Art „negative“", async () => {
    expect(IDS).toHaveLength(50);
    expect(new Set(IDS).size).toBe(50);
    for (const id of IDS) {
      expect(hasScene(id), id).toBe(true);
      expect(peekScene(id).kind, id).toBe("negative");
      expect(id).toMatch(/^s[0-9a-f]{6}$/);
    }
    expect((await loadScenesOf("negative")).map((s) => s.id).sort()).toEqual([...IDS].sort());
  });

  it("die Bausteine nennen keinen Code und keinen Namen - auch nicht die der geheimen Fun-Awards und Patzer", () => {
    const secrets = secretNegatives();
    expect(secrets.length).toBe(28);
    const words = [...Object.keys(NEGATIVE), ...secrets.flatMap((s) => [s.code, ...s.names])];
    for (const file of readdirSync(path.join(DIR, "sets"))) {
      const text = readFileSync(path.join(DIR, "sets", file), "utf8");
      for (const word of words) expect(text.includes(`"${word}"`) || text.includes(`>${word}<`) || text.includes(`'${word}'`), `${file}: ${word}`).toBe(false);
    }
    for (const file of ["plaqueParts.jsx", "glyphs.js", "SceneArt.jsx", "sceneBurst.js", "index.js", "registry.js"]) {
      const text = readFileSync(path.join(DIR, file), "utf8");
      for (const code of Object.keys(NEGATIVE)) expect(text.includes(code), `${file}: ${code}`).toBe(false);
    }
    expect(hasScene("neg_afk")).toBe(false);
  });
});

describe("Plakette und Szene", () => {
  it.each(IDS)("Plakette %s rendert ihre Szene, bewegt sich nur sichtbar und nie bei „Bewegung reduzieren“", (id) => {
    globalThis.IntersectionObserver = undefined;
    preferReducedMotion(false);
    const { container, unmount } = render(<Badge material="bronze" negative scene={id} size="xl" animate title="Missgeschick" testId="p" />);
    const svg = screen.getByTestId("p");
    expect(svg).toHaveAttribute("data-shape", "plaque");
    expect(svg).toHaveAttribute("data-scene", id);
    expect(svg.classList.contains("tls-badge--plaque")).toBe(true);
    expect(svg.classList.contains("tls-badge--medal")).toBe(false);
    expect(svg.querySelector("[data-plaque]")).not.toBeNull();
    expect(svg.querySelector("[data-scene-body]").children.length).toBeGreaterThan(1);
    // Eigene Bewegung in Ruhe und ein eigener Moment beim Antippen.
    expect(svg.querySelectorAll(".tls-sc").length, id).toBeGreaterThan(0);
    expect(svg.querySelectorAll(".tls-tp").length, id).toBeGreaterThan(0);
    // Kein Weichzeichner, kein Schatten-Filter, kein Mischmodus - die ganze Plakette wackelt beim Antippen.
    expect(container.innerHTML, id).not.toMatch(/filter=|mix-blend-mode|drop-shadow/);
    // Keine Rang-Kerben (aria-label ohne römische Zahl, kein data-rank).
    expect(svg).not.toHaveAttribute("data-rank");
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
    unmount();
    preferReducedMotion(true);
    render(<Badge material="bronze" negative scene={id} size="xl" animate testId="r" />);
    expect(screen.getByTestId("r").classList.contains("tls-badge--animate")).toBe(false);
    expect(screen.getByTestId("r")).toHaveAttribute("aria-label", "Plakette");
  });

  it("jede Plakette hat ihre eigene Szene - kein Bild doppelt", () => {
    const pictures = IDS.map((id) => {
      const { container, unmount } = render(<Badge material="bronze" negative scene={id} size="xl" />);
      const html = container.querySelector("[data-scene-body]").innerHTML.replace(/url\(#[^)]*\)/g, "url()").replace(/ id="[^"]*"/g, "");
      unmount();
      return html;
    });
    expect(new Set(pictures).size).toBe(50);
  });

  it("Plaketten nur erreicht: als Silhouette, auf einer legendären oder geheimen Kennung nie", () => {
    const { container } = render(<Badge material="bronze" negative scene={IDS[0]} earned={false} size="xl" />);
    expect(container.querySelector("svg")).not.toHaveAttribute("data-shape", "plaque");
    // Alte Vergaben mit Level 5 (Material Geheim) zeigen ihre Plakette auch.
    const old = render(<Badge material="hidden" negative scene={IDS[1]} size="xl" />);
    expect(old.container.querySelector("svg")).toHaveAttribute("data-shape", "plaque");
    // Eine geheime Szene wird auf Bronze nie zur Plakette.
    const secret = render(<Badge material="bronze" scene={codes.secret.snow_king} size="xl" />);
    expect(secret.container.querySelector("svg")).toHaveAttribute("data-shape", "coin");
  });

  it("geladen und gezeigt wird eine Szene nur, wenn die Medaille sie braucht (Nachprüfung)", async () => {
    // Eine Gold-Stufe einer legendären Gruppe trägt die Kennung der Gruppe - sie zeigt kein Wappen (ob der Baustein lädt,
    // prüft sceneLoad.test.jsx mit leerem Register).
    const crest = codes.legendary.ehrenloewe;
    await act(async () => { render(<Badge material="gold" scene={crest} size="xl" testId="gold" />); });
    expect(screen.getByTestId("gold")).toHaveAttribute("data-shape", "coin");
    // Ohne `negative` bleibt Bronze eine Medaille - auch mit der Kennung einer Plakette.
    render(<Badge material="bronze" scene={IDS[2]} size="xl" testId="plain" />);
    expect(screen.getByTestId("plain")).toHaveAttribute("data-shape", "coin");
    // sceneProps reicht `negative` von der Vergabe weiter.
    expect(sceneProps({ scene_id: IDS[2], is_negative: true }).negative).toBe(true);
    expect(sceneProps({ scene_id: crest }).negative).toBe(false);
  });

  it("die Antipp-Fläche einer Plakette heißt „… antippen“, nicht „… feiern“", () => {
    expect(tapLabel({ name: "Wandmagnet", negative: true })).toBe("Wandmagnet antippen");
    expect(tapLabel({ name: "Gold-Sammler" })).toBe("Gold-Sammler feiern");
    render(<MedalTap award={{ name: "Ping", is_negative: true, earned: true }} testId="tap"><span /></MedalTap>);
    expect(screen.getByTestId("tap")).toHaveAttribute("aria-label", "Ping antippen");
  });

  it("die Plakette trägt keinen drop-shadow - der Schatten ist ein stiller Pfad", () => {
    expect(CSS).toMatch(/\.tls-badge--plaque\.tls-badge--earned \{ filter: none; \}/);
  });
});

describe("Antippen", () => {
  it.each(IDS)("%s wackelt und spielt den eigenen Moment in einer Ebene über der Seite", (id) => {
    const win = fakeWindow();
    const target = medalTarget();
    const svg = target.querySelector("svg");
    svg.animate = vi.fn();
    const scene = peekScene(id);
    const layer = playSceneBurst(target, id, { doc: document, win, rng });
    expect(layer.parentElement).toBe(document.body);
    expect(layer.dataset.kind).toBe("negative");
    expect(layer.dataset.scene).toBe(id);
    expect(PLAQUE_SHAKES).toContain(layer.dataset.shake);
    expect(layer.dataset.shake).toBe(scene.burst.shake || "wobble");
    // Das Wackeln: nur transform.
    const [frames] = svg.animate.mock.calls[0];
    expect(frames.every((frame) => Object.keys(frame).every((key) => ["transform", "offset"].includes(key)))).toBe(true);
    expect(svg.hasAttribute("data-tapped")).toBe(true);
    expect(layer.querySelectorAll(".tls-scene-fx")).toHaveLength(scene.burst.fx.length);
    for (const fx of layer.querySelectorAll(".tls-scene-fx")) expect(fx.querySelector("svg"), id).not.toBeNull();
    expect(layer.querySelectorAll(".tls-medal-burst__pt").length).toBeGreaterThanOrEqual(4);
    expect(playSceneBurst(target, id, { doc: document, win, rng })).toBeNull();
    win.timers.at(-1).fn();
    expect(layer.isConnected).toBe(false);
    expect(svg.hasAttribute("data-tapped")).toBe(false);
  });

  it.each(IDS)("%s: die Markierung bleibt, bis der längste Moment samt Verzögerung durch ist", (id) => {
    const { container, unmount } = render(<Badge material="bronze" negative scene={id} size="xl" />);
    const svg = container.querySelector("svg");
    svg.animate = vi.fn();
    const delays = [...svg.querySelectorAll(".tls-tp")].map((el) => Number(el.style.getPropertyValue("--tw")) || 0);
    const end = MOTION.slow * TAP_MOMENT_SLOW + MOTION.fast * Math.max(0, ...delays);
    expect(tapMomentEnd(svg)).toBe(end);
    const win = fakeWindow();
    const layer = playSceneBurst(svg, id, { doc: document, win, rng });
    expect(Number(layer.dataset.lifetime), id).toBeGreaterThanOrEqual(end);
    expect(win.timers.at(-1).ms).toBeGreaterThanOrEqual(end);
    win.timers.at(-1).fn();
    unmount();
  });

  it("kein Moment ist länger als TAP_MOMENT_SLOW × --tls-motion-slow", () => {
    const rules = [...CSS.matchAll(/\[data-tapped\] \.tls-tp-[a-z-]+ \{ animation: [a-z-]+ calc\(var\(--tls-motion-slow\) \* ([\d.]+)\)/g)];
    expect(rules.length).toBeGreaterThan(15);
    for (const [, factor] of rules) expect(Number(factor)).toBeLessThanOrEqual(TAP_MOMENT_SLOW);
    expect(rules.some(([, factor]) => Number(factor) === TAP_MOMENT_SLOW)).toBe(true);
  });

  it("jede Plakette hat ihr eigenes Antippen - keine zwei gleich", () => {
    const signatures = IDS.map((id) => {
      const { burst } = peekScene(id);
      expect(burst.fx.length, id).toBeGreaterThan(0);
      expect(burst.parts.length, id).toBeGreaterThan(0);
      return JSON.stringify([burst.shake, burst.parts, burst.colors, burst.fx.map((fx) => [fx.motion, fx.svg])]);
    });
    expect(new Set(signatures).size).toBe(50);
    expect(REACH.negative).toBe(REACH.secret);
  });

  it("gleiche Themen, deutlich verschiedene Szenen (Auffälligkeit 7 - nicht zusammengelegt)", () => {
    const pairs = [
      ["neg_snack_break", "neg_snack_meta"], ["neg_warmup_master", "neg_warmup_worldchamp"], ["neg_capslock_captain", "neg_capslock_strategy"],
      ["neg_setup_curse", "neg_setup_jenga", "neg_cable_chaos"], ["neg_screenshot_missing", "neg_photo_finish_fail", "neg_ghost_lap"],
      ["neg_patchday_victim", "neg_last_second_update"], ["neg_rulebook_speedrun", "neg_rule_question_loop"], ["neg_mute_master", "neg_stream_muted"],
      ["neg_wrong_lobby", "neg_lobby_tourist"], ["neg_no_show", "neg_ghost", "neg_team_no_show"], ["neg_afk", "neg_late_checkin", "neg_team_late"],
    ];
    for (const group of pairs) {
      const scenes = group.map((code) => peekScene(NEGATIVE[code]));
      expect(new Set(scenes.map((s) => s.acc + JSON.stringify(s.burst.parts))).size, group.join("/")).toBe(group.length);
      expect(new Set(scenes.map((s) => s.burst.fx.map((fx) => fx.motion).join("+") + s.burst.fx.length)).size, group.join("/")).toBeGreaterThan(1);
    }
  });

  it("bei „Bewegung reduzieren“ keine Ebene und kein Moment - nur kurzes Aufleuchten über die Deckkraft", () => {
    const target = medalTarget();
    const svg = target.querySelector("svg");
    svg.animate = vi.fn();
    expect(playSceneTap(target, IDS[3], { win: fakeWindow({ reduce: true }) })).toBe(true);
    expect(document.querySelector(".tls-scene-burst")).toBeNull();
    expect(svg.hasAttribute("data-tapped")).toBe(false);
    const [frames, timing] = svg.animate.mock.calls[0];
    expect(frames.every((frame) => Object.keys(frame).every((key) => ["opacity", "offset"].includes(key)))).toBe(true);
    expect(timing.duration).toBeLessThanOrEqual(200);
  });

  it("„Medaille überall antippen“ spielt die Plakette bei jedem Material - über scene_id, nie über einen Code", () => {
    const win = fakeWindow();
    const bronze = playAchievementTap(medalTarget(), { material: "bronze", level: 1, earned: true, group_code: "irgendwas", scene_id: IDS[4], negative: true }, { win });
    expect(bronze.dataset.kind).toBe("negative");
    const old = playAchievementTap(medalTarget(), { material: "hidden", level: 5, earned: true, scene_id: IDS[5] }, { win });
    expect(old.dataset.scene).toBe(IDS[5]);
    // Bronze ohne Szene bleibt die Animation des Materials, eine geheime Szene auf Bronze ebenso.
    const plain = playAchievementTap(medalTarget(), { material: "bronze", level: 1, earned: true }, { win });
    expect(plain.classList.contains("tls-scene-burst")).toBe(false);
    expect(tapScene(medalTarget(), { scene_id: codes.secret.snow_king }, { material: "bronze", win })).toBeNull();
    expect(playAchievementBurst(medalTarget(), "bronze", IDS[6], { doc: document, win, rng }).dataset.kind).toBe("negative");
  });
});

describe("Bewegungen und Farben", () => {
  const sources = readdirSync(path.join(DIR, "sets")).filter((file) => IDS.includes(file.replace(".jsx", ""))).map((file) => readFileSync(path.join(DIR, "sets", file), "utf8"));

  it("jede verwendete Bewegung steht in scenes.css - und ist bei „Bewegung reduzieren“ abgeschaltet", () => {
    const reduced = CSS.slice(CSS.lastIndexOf("@media (prefers-reduced-motion: reduce)"));
    const moves = new Set(sources.flatMap((text) => [...text.matchAll(/<Move[^>]*kind="([a-z-]+)"/g)].map((m) => m[1])));
    const taps = new Set(sources.flatMap((text) => [...text.matchAll(/<Tap[^>]*kind="([a-z-]+)"/g)].map((m) => m[1])));
    const fx = new Set(IDS.flatMap((id) => peekScene(id).burst.fx.map((item) => item.motion)));
    for (const kind of moves) {
      expect(CSS, kind).toContain(`.tls-badge--animate .tls-sc-${kind} {`);
      expect(reduced, kind).toContain(`.tls-badge--animate .tls-sc-${kind}`);
    }
    for (const kind of taps) {
      expect(CSS, kind).toContain(`[data-tapped] .tls-tp-${kind} {`);
      expect(reduced, kind).toContain(`[data-tapped] .tls-tp-${kind}`);
    }
    for (const motion of fx) expect(CSS, motion).toContain(`.tls-scene-fx--${motion} {`);
    expect(reduced).toContain(".tls-scene-fx { display: none; }");
  });

  it("Bewegt wird nur über transform und opacity", () => {
    const frames = [...CSS.matchAll(/@keyframes (tls-(?:sc|tp|scene)-[a-z-]+) \{([\s\S]*?)\}\s*\}/g)];
    expect(frames.length).toBeGreaterThan(40);
    for (const [, name, body] of frames) {
      const props = [...body.matchAll(/([a-z-]+)\s*:/g)].map((m) => m[1]);
      expect(props.every((prop) => ["transform", "opacity"].includes(prop)), name).toBe(true);
    }
  });

  it("Sprechblasen sind lesbar (mindestens 4,5 : 1) und keine Plakette trägt eine feste Vereinsfarbe", () => {
    for (const id of IDS) {
      for (const item of peekScene(id).burst.fx) {
        const bubble = item.svg.match(/^<svg[^>]*><path d="M3 1[^"]*" fill="(#[0-9a-fA-F]{3,6})"/);
        const text = item.svg.match(/<text[^>]*fill="(#[0-9a-fA-F]{3,6})"/);
        if (bubble && text) expect(contrast(bubble[1], text[1]), `${id}: ${item.svg.slice(0, 60)}`).toBeGreaterThanOrEqual(4.5);
      }
    }
    for (const text of sources) expect(text).not.toMatch(/#(?:23AAE1|FFD700|FF3B30|00FF88)\b/i);
  });
});
