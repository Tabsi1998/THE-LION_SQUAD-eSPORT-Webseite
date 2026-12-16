import { LION_PATH as ART_LION_PATH } from "@/components/tls/LionArt";
import {
  BEST_KEY, COIN_POINTS, GROUND_Y, LION_PATH, MESSAGE_TYPE, createGame, loadBest, lionBox, mount, obstacleGap, overlaps,
  pause, press, release, roundMessage, saveBest, step,
} from "../../public/spiel/loewen-sprung.js";

// Löwen-Sprung (#3018): Spiellogik ohne Bildschirm, dazu ein kurzer Blick auf den Einbau im DOM.

function seeded(seed = 7) {
  let value = seed;
  return () => {
    value = (value * 16807) % 2147483647;
    return (value - 1) / 2147483646;
  };
}

function run(game, seconds, random, each) {
  for (let t = 0; t < seconds && game.phase === "laeuft"; t += 1 / 60) {
    each?.(game);
    step(game, 1 / 60, random);
  }
}

test("der Löwe im Spiel ist derselbe wie auf den Fehlerseiten", () => {
  expect(LION_PATH).toBe(ART_LION_PATH);
});

test("Start springt gleich, in der Luft gibt es keinen zweiten Sprung, danach landet er", () => {
  const game = createGame(640);
  expect(game.phase).toBe("bereit");
  expect(press(game)).toBe(true);
  expect(game.phase).toBe("laeuft");
  expect(game.lion.grounded).toBe(false);
  step(game, 1 / 60);
  expect(press(game)).toBe(false);
  run(game, 1.2, () => 0.99);
  expect(game.lion.grounded).toBe(true);
  expect(game.lion.y + 43).toBe(GROUND_Y);
});

test("kurz tippen springt flacher als halten", () => {
  const peak = (cut) => {
    const game = createGame(640);
    press(game);
    let top = game.lion.y;
    for (let i = 0; i < 60; i += 1) {
      if (cut && i === 3) release(game);
      step(game, 1 / 60, () => 0.99);
      top = Math.min(top, game.lion.y);
    }
    return GROUND_Y - top;
  };
  expect(peak(true)).toBeLessThan(peak(false) - 20);
});

test("zwischen zwei Hindernissen ist immer Platz für einen ganzen Sprung", () => {
  for (const speed of [250, 400, 560]) {
    const airborneDistance = speed * ((2 * 660) / 2000);
    expect(obstacleGap(speed, () => 0)).toBeGreaterThan(airborneDistance + 44);
  }
});

test("es wird schneller, aber nicht grenzenlos; ein langer Schritt (Tab zurück) springt nicht durch Hindernisse", () => {
  const game = createGame(640);
  press(game);
  const start = game.speed;
  step(game, 5);
  expect(game.time).toBeCloseTo(0.05);
  run(game, 30, () => 0.99, (g) => { g.obstacles.length = 0; });
  expect(game.speed).toBeGreaterThan(start);
  game.time = 10_000;
  step(game, 0.01, () => 0.99);
  expect(game.speed).toBe(560);
});

test("ein Hindernis beendet die Runde, der Bestwert bleibt für die nächste", () => {
  const game = createGame(640, 3);
  press(game);
  run(game, 1, () => 0.99, (g) => { g.obstacles.length = 0; });
  game.distance = 2500;
  const box = lionBox(game);
  game.obstacles.push({ kind: "bug", x: box.x, y: box.y, w: 20, h: 20 });
  step(game, 1 / 60);
  expect(game.phase).toBe("vorbei");
  expect(game.score).toBeGreaterThanOrEqual(100);
  expect(game.newBest).toBe(true);
  expect(game.best).toBe(game.score);
  expect(game.events).toContain("vorbei");
  const best = game.best;
  press(game);
  expect(game.phase).toBe("laeuft");
  expect(game.score).toBe(0);
  expect(game.best).toBe(best);
  expect(game.newBest).toBe(false);
});

test("eine Münze gibt Zusatzpunkte und zählt nur einmal", () => {
  const game = createGame(640);
  press(game);
  game.lion.vy = 0;
  game.lion.grounded = true;
  game.lion.y = GROUND_Y - 43;
  const box = lionBox(game);
  game.coinsOnTrack.push({ x: box.x + 5, y: box.y + 5, r: 8, taken: false });
  step(game, 1 / 60, () => 0.99);
  step(game, 1 / 60, () => 0.99);
  expect(game.coins).toBe(1);
  expect(game.score).toBe(Math.floor(game.distance / 25) + COIN_POINTS);
});

test("pausiert steht alles still, ein Druck spielt weiter", () => {
  const game = createGame(640);
  press(game);
  pause(game);
  const distance = game.distance;
  step(game, 0.05);
  expect(game.distance).toBe(distance);
  press(game);
  expect(game.phase).toBe("laeuft");
});

test("das Spiel ist schaffbar: wer rechtzeitig springt, kommt über zwei Minuten", () => {
  for (const seed of [1, 7, 42, 2026]) {
    const game = createGame(640);
    const random = seeded(seed);
    press(game);
    run(game, 120, random, (g) => {
      const box = lionBox(g);
      const next = g.obstacles.find((item) => item.x + item.w > box.x);
      if (next && g.lion.grounded && next.x - (box.x + box.w) < g.speed * 0.16) press(g);
    });
    expect(game.phase).toBe("laeuft");
    expect(game.score).toBeGreaterThan(500);
  }
});

test("Bestwert in localStorage, ohne Speicher still 0", () => {
  const store = new Map();
  const storage = { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) };
  expect(loadBest(storage)).toBe(0);
  saveBest(storage, 812.7);
  expect(store.get(BEST_KEY)).toBe("812");
  expect(loadBest(storage)).toBe(812);
  store.set(BEST_KEY, "quatsch");
  expect(loadBest(storage)).toBe(0);
  const broken = { getItem: () => { throw new Error("gesperrt"); }, setItem: () => { throw new Error("gesperrt"); } };
  expect(loadBest(broken)).toBe(0);
  expect(() => saveBest(broken, 5)).not.toThrow();
  expect(loadBest(null)).toBe(0);
});

test("eingebaut: Ton aus, Leertaste startet, Tab-Wechsel pausiert, Aufräumen löst alles", () => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  const root = document.createElement("div");
  document.body.appendChild(root);
  const store = new Map();
  const storage = { getItem: (key) => store.get(key) ?? null, setItem: (key, value) => store.set(key, value) };
  const handle = mount(root, { storage });
  const [pauseBtn, soundBtn] = root.querySelectorAll("button");
  expect(soundBtn).toHaveAttribute("aria-pressed", "false");
  expect(soundBtn).toHaveTextContent("Ton: aus");
  const stage = root.querySelector("[role='application']");
  expect(stage).toHaveAttribute("tabindex", "0");

  const space = new window.KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true });
  stage.dispatchEvent(space);
  expect(space.defaultPrevented).toBe(true);
  expect(handle.game.phase).toBe("laeuft");

  Object.defineProperty(document, "hidden", { configurable: true, get: () => true });
  document.dispatchEvent(new Event("visibilitychange"));
  expect(handle.game.phase).toBe("pause");
  expect(pauseBtn).toHaveTextContent("Weiter");
  delete document.hidden;

  soundBtn.click();
  expect(soundBtn).toHaveAttribute("aria-pressed", "true");

  // Tasten auf den eigenen Knöpfen gehören den Knöpfen.
  const onButton = new window.KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true });
  soundBtn.dispatchEvent(onButton);
  expect(onButton.defaultPrevented).toBe(false);

  handle.destroy();
  expect(root.children).toHaveLength(0);
  const after = new window.KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true });
  root.dispatchEvent(after);
  expect(after.defaultPrevented).toBe(false);
  root.remove();
});

// Teil 2 (#3018): Rundenstart und -ende gehen an die Seite drumherum - der Start nach einer Pause ist keine neue Runde.
test("Start und Ende einer Runde werden gemeldet, Weiter nach der Pause nicht", () => {
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
  const root = document.createElement("div");
  document.body.appendChild(root);
  const report = vi.fn();
  const handle = mount(root, { storage: null, report });
  const stage = root.querySelector("[role='application']");
  const space = () => stage.dispatchEvent(new window.KeyboardEvent("keydown", { key: " ", bubbles: true, cancelable: true }));
  space();
  expect(report).toHaveBeenCalledTimes(1);
  expect(report).toHaveBeenLastCalledWith({ type: MESSAGE_TYPE, event: "start" });
  stage.dispatchEvent(new window.KeyboardEvent("keydown", { key: "p", bubbles: true, cancelable: true }));
  expect(handle.game.phase).toBe("pause");
  root.querySelector("button").click();
  expect(handle.game.phase).toBe("laeuft");
  expect(report).toHaveBeenCalledTimes(1);
  handle.destroy();
  root.remove();
});

test("die Meldung zum Ende trägt Punkte, Münzen und Spieldauer", () => {
  const game = createGame(640);
  press(game);
  expect(game.events).toContain("start");
  run(game, 30, seeded(3));
  expect(game.phase).toBe("vorbei");
  expect(roundMessage("vorbei", game)).toEqual({ type: MESSAGE_TYPE, event: "ende", score: game.score, coins: game.coins, seconds: Math.round(game.time * 1000) / 1000 });
  expect(roundMessage("sprung", game)).toBeNull();
  game.events.length = 0;
  press(game);
  expect(game.events).toEqual(["start"]);
});

test("Treffer-Rechteck: berühren zählt, daneben nicht", () => {
  expect(overlaps({ x: 0, y: 0, w: 10, h: 10 }, { x: 9, y: 9, w: 5, h: 5 })).toBe(true);
  expect(overlaps({ x: 0, y: 0, w: 10, h: 10 }, { x: 10, y: 0, w: 5, h: 5 })).toBe(false);
});
