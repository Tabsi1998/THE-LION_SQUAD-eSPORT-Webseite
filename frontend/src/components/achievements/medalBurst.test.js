import { CHOREOGRAPHY, playMedalBurst } from "./medalBurst";

// Antippen einer Medaille (#2739): eine eigene, feste Ebene unter <body>, je Material eigene Teile, Strahlen nur als
// Prisma beim Diamant, bei „Bewegung reduzieren“ nur ein kurzes Aufleuchten. Die Ebene räumt sich selbst ab.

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
  vi.useRealTimers();
  window.matchMedia = original.matchMedia;
  window.Element.prototype.animate = original.animate;
  document.body.innerHTML = "";
});

test("legt eine feste Ebene über die Seite, mittig auf der Medaille, und räumt sie wieder ab", () => {
  vi.useFakeTimers();
  const layer = playMedalBurst(medal(), "gold");
  expect(layer.parentElement).toBe(document.body);
  expect(layer.className).toBe("tls-medal-burst");
  expect(layer).toHaveAttribute("aria-hidden", "true");
  expect(layer.dataset.material).toBe("gold");
  expect(layer.style.left).toBe("140px");
  expect(layer.style.top).toBe("240px");
  // Gold: Münzen, Sterne, Konfetti, eine Welle, Blitz und Schein - aber keine Strahlen.
  expect(layer.querySelectorAll(".tls-medal-burst__pt--coin").length).toBeGreaterThan(0);
  expect(layer.querySelectorAll(".tls-medal-burst__wave")).toHaveLength(1);
  expect(layer.querySelector(".tls-medal-burst__prism")).toBeNull();
  vi.advanceTimersByTime(CHOREOGRAPHY.gold.length * 1000 + 1000);
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
});

test("nur der Diamant bricht das Licht als Prisma; jedes Material hat seine Bewegung", () => {
  const diamond = playMedalBurst(medal(), "diamond");
  expect(diamond.querySelectorAll(".tls-medal-burst__prism")).toHaveLength(2);
  expect(diamond.querySelectorAll(".tls-medal-burst__pt--shard").length).toBeGreaterThan(0);
  for (const material of ["wood", "iron", "bronze", "silver", "gold", "platinum"]) {
    expect(playMedalBurst(medal(), material).querySelector(".tls-medal-burst__prism"), material).toBeNull();
  }
  const wood = playMedalBurst(medal(), "wood");
  expect(wood.querySelectorAll(".tls-medal-burst__pt--chip").length).toBeGreaterThan(0);
  expect(new Set(Object.values(CHOREOGRAPHY).map((step) => step.move)).size).toBeGreaterThanOrEqual(5);
});

test("die Ebene lebt so lange wie ihr längstes Teilchen - die Glut bei Bronze wird nicht abgeschnitten (Review #2739)", () => {
  vi.useFakeTimers();
  // Größte Zufallszahl: längste Glut (420 ms × 5,1) plus Verzögerung - länger als die Choreografie (1,3 s).
  const layer = playMedalBurst(medal(), "bronze", { rng: () => 0.999 });
  const longest = Math.round(420 * (1.7 + 0.999 * 1.7 + 1.7) + 0.999 * 150);
  expect(Number(layer.dataset.lifetime)).toBeGreaterThan(longest);
  vi.advanceTimersByTime(longest);
  expect(layer.isConnected).toBe(true);
  vi.advanceTimersByTime(Number(layer.dataset.lifetime) - longest + 1);
  expect(layer.isConnected).toBe(false);
});

test("ein Doppelklick startet keine zweite Ebene derselben Medaille - danach wieder (Review #2739)", () => {
  vi.useFakeTimers();
  const holder = medal();
  const first = playMedalBurst(holder, "gold");
  expect(first).not.toBeNull();
  expect(playMedalBurst(holder, "gold")).toBeNull();
  expect(document.querySelectorAll(".tls-medal-burst")).toHaveLength(1);
  // Eine andere Medaille darf gleichzeitig.
  expect(playMedalBurst(medal(), "silver")).not.toBeNull();
  vi.advanceTimersByTime(Number(first.dataset.lifetime) + 1);
  expect(playMedalBurst(holder, "gold")).not.toBeNull();
});

test("bei „Bewegung reduzieren“ keine Ebene und keine Teilchen - nur ein kurzes Aufleuchten", () => {
  prefer(true);
  const holder = medal();
  expect(playMedalBurst(holder, "diamond")).toBeNull();
  expect(document.querySelector(".tls-medal-burst")).toBeNull();
  const svg = holder.querySelector("svg");
  expect(window.Element.prototype.animate).toHaveBeenCalledTimes(1);
  const [frames] = window.Element.prototype.animate.mock.calls[0];
  expect(frames.map((frame) => frame.filter)).toEqual(["brightness(1)", "brightness(1.6)", "brightness(1)"]);
  expect(window.Element.prototype.animate.mock.contexts[0]).toBe(svg);
});
