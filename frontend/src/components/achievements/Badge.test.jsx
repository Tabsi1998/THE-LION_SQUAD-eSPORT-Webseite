import { act, render, screen } from "@testing-library/react";
import { Badge } from "./Badge";
import { BADGE_ART_KEYS, MOTIFS, ALIASES, resolveArt, hasMotif } from "./badgeArt";
import { MATERIAL_LOOKS, MATERIAL_ORDER, materialForLevel, rankNotches } from "./materials";
import { GEM_ENGRAVING } from "./Medal";
import { loadScene } from "./scenes";

// Szenen (#2741) kommen über ihre neutrale Kennung: Schneekönig (geheim) und Ehrenlöwe (legendär).
const SNOW = "sfaa43d";
const HONOR = "sbee44c";
beforeAll(async () => { await Promise.all([loadScene(SNOW), loadScene(HONOR)]); });

// Abzeichen (E8, #618): Material-Klasse und Kerben, Silhouette mit Fortschrittsring, Motiv aus dem
// Katalog-Schlüssel mit Verwandten, Lucide-Rückfall, Legendär mit Löwenkopf, Geheim mit Fragezeichen.

const original = { matchMedia: window.matchMedia, observer: globalThis.IntersectionObserver };

function preferReducedMotion(reduce) {
  window.matchMedia = (query) => ({ matches: reduce && String(query).includes("reduce"), media: query, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} });
}

// Ein runder Rahmen oder Ring: Kreise ab Radius 30 (Motive zeichnen nur kleine Kreise).
const frameCircles = (svg) => [...svg.querySelectorAll("circle")].filter((circle) => Number(circle.getAttribute("r")) >= 30);

afterEach(() => {
  window.matchMedia = original.matchMedia;
  globalThis.IntersectionObserver = original.observer;
});

describe("Badge", () => {
  it("rendert Material und Motiv, ohne Striche am Rand (Rang nur im Namen)", () => {
    render(<Badge material="gold" rank={5} art="crossed-swords" testId="b" />);
    const svg = screen.getByTestId("b");
    expect(svg).toHaveAttribute("data-material", "gold");
    expect(svg).toHaveAttribute("data-rank", "5");
    expect(svg).toHaveAttribute("data-shape", "coin");
    // Keine Rang-Kerben mehr am Rand - Fabian: „in der Demo nicht“ (01.12.2026).
    expect(svg.querySelector("[data-notches]")).toBeNull();
    expect(svg.querySelector("[data-motif='crossed-swords']")).not.toBeNull();
    expect(svg.querySelector("[data-texture]")).toBeNull();
    // Gold: Glanz und funkelnde Sterne (#2739).
    expect(svg.querySelector(".tls-badge__sheen[data-sheen='gold']")).not.toBeNull();
    expect(svg.querySelectorAll("[data-glints] .tls-badge__glint")).toHaveLength(3);
    expect(svg).toHaveAttribute("aria-label", "Gold V");
    expect(svg.classList.contains("tls-badge--animate")).toBe(false);
  });

  it("zeigt die Silhouette mit Fortschrittsbogen statt Material", () => {
    render(<Badge material="gold" rank={5} art="stopwatch" earned={false} percent={40} testId="b" />);
    const svg = screen.getByTestId("b");
    expect(svg).toHaveAttribute("data-locked", "true");
    expect(svg.querySelector("[data-progress='40']")).toHaveAttribute("stroke-dasharray", "40 100");
    expect(svg.querySelector(".tls-badge__sheen")).toBeNull();
    expect(svg.querySelector("[data-glints]")).toBeNull();
    expect(svg.classList.contains("tls-badge--locked")).toBe(true);
    // Offene Stufen bewegen sich nie, auch mit „animate“ nicht.
    render(<Badge material="gold" art="stopwatch" earned={false} animate testId="c" />);
    expect(screen.getByTestId("c").classList.contains("tls-badge--animate")).toBe(false);
  });

  it("jedes Material hat seine eigenen Details (#2739)", () => {
    const details = {
      wood: "[data-texture='grain']",
      iron: "[data-texture='brushed']",
      bronze: "[data-texture='patina']",
      silver: ".tls-badge__sheen[data-sheen='normal']",
      gold: "[data-glints]",
      platinum: "[data-arcs] .tls-badge__orbit",
    };
    for (const [material, selector] of Object.entries(details)) {
      const { container, unmount } = render(<Badge material={material} art="crossed-swords" />);
      expect(container.querySelector(selector), material).not.toBeNull();
      expect(container.querySelector("svg").classList.contains("tls-badge--medal"), material).toBe(true);
      unmount();
    }
    const { container } = render(<Badge material="iron" art="crossed-swords" />);
    expect(container.querySelectorAll(".tls-badge__rivet")).toHaveLength(8);
    expect(container.querySelector(".tls-badge__sheen[data-sheen='slow']")).toBeNull();
    const bronze = render(<Badge material="bronze" art="crossed-swords" />);
    expect(bronze.container.querySelector(".tls-badge__sheen[data-sheen='slow']")).not.toBeNull();
  });

  it("der Diamant ist ein Brillant ohne runden Rahmen - auch Fortschritt und Kerben folgen der Form (#2739)", () => {
    const { rerender } = render(<Badge material="diamond" rank={7} art="stopwatch" size="xl" testId="b" />);
    let svg = screen.getByTestId("b");
    expect(svg).toHaveAttribute("data-shape", "gem");
    expect(frameCircles(svg)).toHaveLength(0);
    expect(svg.querySelector("[data-notches]")).toBeNull();
    expect(svg.querySelector("[data-facets]").querySelectorAll(":scope > polygon").length).toBeGreaterThanOrEqual(12);
    expect(svg.querySelectorAll(".tls-badge__prism")).toHaveLength(2);
    // Facettenblitze in drei Gruppen, kein Blur-Filter für den Schein (Review #2739).
    expect(svg.querySelectorAll(".tls-badge__facet")).toHaveLength(3);
    expect([...svg.querySelectorAll(".tls-badge__facet")].reduce((sum, group) => sum + group.querySelectorAll("polygon").length, 0)).toBe(12);
    expect(svg.querySelector("filter")).toBeNull();
    expect(svg.querySelector("[data-gem-motif] [data-motif='stopwatch']")).not.toBeNull();
    expect(svg).toHaveAttribute("data-rank", "7");

    rerender(<Badge material="diamond" rank={7} art="stopwatch" earned={false} percent={40} testId="b" />);
    svg = screen.getByTestId("b");
    expect(svg).toHaveAttribute("data-shape", "gem");
    expect(frameCircles(svg)).toHaveLength(0);
    expect(svg.querySelector("[data-facets]")).toBeNull();
    expect(svg.querySelector(".tls-badge__sheen")).toBeNull();
    const ring = svg.querySelector("[data-progress='40']");
    expect(ring.tagName.toLowerCase()).toBe("polygon");
    expect(ring).toHaveAttribute("stroke-dasharray", "40 100");
  });

  it("im Diamant ist jedes Motiv eine dunkle Gravur auf der Tafel - auch gefüllte wie die Krone (Review #2739)", () => {
    for (const art of ["crown", "lightning", "spark", "streak", "crossed-swords"]) {
      const { container, unmount } = render(<Badge material="diamond" art={art} size="xl" />);
      const svg = container.querySelector("svg");
      expect(svg.querySelector("[data-gem-table]"), art).not.toBeNull();
      const engraving = svg.querySelector("[data-gem-motif] [data-engraving]");
      expect(engraving, art).toHaveAttribute("color", GEM_ENGRAVING);
      const motif = engraving.querySelector(`[data-motif='${art}']`);
      expect(motif, art).toHaveAttribute("color", GEM_ENGRAVING);
      // Gefüllte Flächen nehmen currentColor - also die dunkle Gravur, nicht Weiß auf hellen Facetten.
      for (const filled of motif.querySelectorAll("[fill='currentColor']")) expect(filled.closest("[color]")).toHaveAttribute("color", GEM_ENGRAVING);
      unmount();
    }
  });

  it("kleine Diamanten (bis 56 px) zeigen kein Prisma und keine Facettenblitze hinter dem Motiv (Review #2739)", () => {
    for (const [size, small] of [["sm", true], ["md", true], ["lg", true], ["xl", false], [64, false]]) {
      const { container, unmount } = render(<Badge material="diamond" art="crown" size={size} />);
      expect(container.querySelectorAll(".tls-badge__prism").length, String(size)).toBe(small ? 0 : 2);
      expect(container.querySelectorAll(".tls-badge__facet").length > 0, String(size)).toBe(!small);
      unmount();
    }
  });

  it("unter 64 px bewegt sich nur der Glanz - die Klasse fehlt ab 64 px und bei Legendär (Review #2739)", () => {
    for (const [size, small] of [["xs", true], ["sm", true], ["md", true], ["lg", true], [63, true], [64, false], ["xl", false]]) {
      const { container, unmount } = render(<Badge material="diamond" art="crown" size={size} />);
      expect(container.querySelector("svg").classList.contains("tls-badge--small"), String(size)).toBe(small);
      unmount();
    }
    // Legendär ohne eigenes Wappen (altes Abzeichen) kennt die Klasse nicht, ein Wappen (#2741) schon.
    const { container } = render(<Badge material="legendary" art="crossed-swords" size="sm" />);
    expect(container.querySelector("svg").classList.contains("tls-badge--small")).toBe(false);
    const crest = render(<Badge material="legendary" scene={HONOR} size="sm" />);
    expect(crest.container.querySelector("svg").classList.contains("tls-badge--small")).toBe(true);
    // Ein Diamant hat höchstens drei funkelnde Sterne.
    const gem = render(<Badge material="diamond" art="crown" size="xl" />);
    expect(gem.container.querySelectorAll(".tls-badge__glint")).toHaveLength(3);
  });

  it("leitet das Material aus dem alten Level ab und zeichnet die Lichtbögen bei Platin", () => {
    expect(materialForLevel(1)).toBe("bronze");
    expect(materialForLevel(4)).toBe("platinum");
    expect(materialForLevel(5)).toBe("legendary");
    expect(materialForLevel(5, { negative: true })).toBe("hidden");
    render(<Badge level={4} art="gauge" testId="b" />);
    expect(screen.getByTestId("b")).toHaveAttribute("data-material", "platinum");
    expect(screen.getByTestId("b").querySelector("[data-arcs]")).not.toBeNull();
    expect(rankNotches(0, "diamond")).toBe(7);
    expect(rankNotches(3, "gold")).toBe(3);
    expect(rankNotches(0, "legendary")).toBe(0);
  });

  it("Legendär ohne Wappen trägt den Löwenkopf im Rand und Flammen, Geheim ohne Szene den Schleier", () => {
    const { rerender } = render(<Badge material="legendary" art="crossed-swords" animate testId="b" />);
    let svg = screen.getByTestId("b");
    expect(svg.querySelector("[data-lion-crest]")).not.toBeNull();
    expect(svg.querySelector(".tls-badge__flames")).not.toBeNull();
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
    rerender(<Badge material="hidden" art="secret" animate testId="b" />);
    svg = screen.getByTestId("b");
    expect(svg.querySelector("[data-texture='veil']")).not.toBeNull();
  });

  it("ein gefundener Geheimer trägt nie ein Fragezeichen - in Listen nicht und bewegt (Erfolg der Woche) auch nicht", () => {
    const { rerender } = render(<Badge material="hidden" scene={SNOW} testId="b" />);
    let svg = screen.getByTestId("b");
    expect(svg.querySelector("text")).toBeNull();
    // Seit #2741 die Szene aus der Demo (Schneegestöber, Eiskristall, Krone) statt des Motivs - ohne Siegel-Fragezeichen.
    expect(svg).toHaveAttribute("data-scene", SNOW);
    expect(svg.querySelector("[data-seal-mark]")).toBeNull();
    expect(svg).toHaveAttribute("data-material", "hidden");
    rerender(<Badge material="hidden" scene={SNOW} animate testId="b" />);
    svg = screen.getByTestId("b");
    expect(svg.querySelector("text")).toBeNull();
    expect(svg.textContent).not.toContain("?");
  });

  it("fällt bei unbekanntem Motiv auf das Lucide-Symbol zurück, kennt aber Verwandte", () => {
    expect(resolveArt("swords")).toBe("crossed-swords");
    expect(resolveArt("")).toBe("negative");
    expect(resolveArt("gibt-es-nicht")).toBeNull();
    expect(hasMotif("trophy")).toBe(true);
    render(<Badge material="silver" art="gibt-es-nicht" icon="trophy" testId="b" />);
    const svg = screen.getByTestId("b");
    expect(svg.querySelector("[data-motif]")).not.toBeNull();
    render(<Badge material="silver" art="wirklich-unbekannt" icon="wirklich-unbekannt" testId="c" />);
    expect(screen.getByTestId("c").querySelector("foreignObject")).not.toBeNull();
  });

  it("jedes Motiv zeichnet mindestens eine Form, Verwandte zeigen auf echte Motive", () => {
    expect(BADGE_ART_KEYS.length).toBeGreaterThanOrEqual(140);
    for (const key of BADGE_ART_KEYS) {
      const { container, unmount } = render(<svg><Badge material="bronze" art={key} /></svg>);
      const motif = container.querySelector(`[data-motif='${key}']`);
      expect(motif, key).not.toBeNull();
      expect(motif.querySelectorAll("path, circle, rect, ellipse, polygon, line").length, key).toBeGreaterThan(0);
      unmount();
    }
    for (const [alias, target] of Object.entries(ALIASES)) expect(MOTIFS[target], `${alias} → ${target}`).toBeTruthy();
    expect(MATERIAL_ORDER).toEqual(["wood", "iron", "bronze", "silver", "gold", "platinum", "diamond", "legendary", "hidden"]);
    for (const key of MATERIAL_ORDER) expect(MATERIAL_LOOKS[key].rim).toMatch(/^#/);
  });

  // Steht zuletzt: der gemeinsame Beobachter (useInView) entsteht beim ersten Abzeichen, das ihn braucht, und bleibt.
  it("bewegt sich nur, solange es zu sehen ist - und nie bei „Bewegung reduzieren“ (#2739)", () => {
    let notify = null;
    const targets = [];
    globalThis.IntersectionObserver = class {
      constructor(callback) { notify = callback; }
      observe(target) { targets.push(target); }
      unobserve() {}
      disconnect() {}
    };
    const { unmount } = render(<Badge material="gold" art="crossed-swords" animate testId="v" />);
    const svg = screen.getByTestId("v");
    expect(targets).toContain(svg);
    expect(svg.classList.contains("tls-badge--animate")).toBe(false);
    act(() => notify([{ target: svg, isIntersecting: true }]));
    expect(svg.classList.contains("tls-badge--animate")).toBe(true);
    act(() => notify([{ target: svg, isIntersecting: false }]));
    expect(svg.classList.contains("tls-badge--animate")).toBe(false);
    unmount();

    preferReducedMotion(true);
    targets.length = 0;
    render(<Badge material="diamond" art="crossed-swords" animate testId="r" />);
    const reduced = screen.getByTestId("r");
    expect(targets).not.toContain(reduced);
    act(() => notify?.([{ target: reduced, isIntersecting: true }]));
    expect(reduced.classList.contains("tls-badge--animate")).toBe(false);
  });
});
