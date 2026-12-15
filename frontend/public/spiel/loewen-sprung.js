// Löwen-Sprung (#3018): ein kleines, eigenes Spiel für die 404-Seite - ohne Abhängigkeiten, damit dieselbe Datei auch
// auf einer statischen Ausfallseite läuft, wenn der Server nicht erreichbar ist. Der Vereinslöwe läuft von selbst;
// Tippen, Leertaste oder Pfeil hoch lassen ihn springen. Kabel, Controller und Bugs kommen immer schneller, Münzen
// geben Zusatzpunkte. Bestwert in localStorage, Ton aus als Standard, Pause beim Tab-Wechsel.
//
// Aufbau: oben die reine Spiellogik (ohne DOM, getestet in frontend/src/lib/loewenSprung.test.js), unten `mount`, das
// Zeichnen, Eingabe und Ton an ein Element hängt. Jedes Element mit `data-loewen-sprung` bekommt beim Laden ein Spiel.

/** Der Vereinslöwe (gleiche Zeichnung wie LionArt.jsx, ein Test hält beide gleich), 173 × 220. */
export const LION_PATH = "M82.6 0.0 86.5 -0.1 95 1.9 101.5 4.4 108 7.9 116 13.4 125.3 21.5 133.2 30.0 140 39.0 153 40.9 156.5 42.5 163.3 47.0 165.2 49.5 166.2 54.0 169.6 60.5 170.2 69.5 172.5 75.5 172.7 80.5 171.1 89.5 167.7 99.0 165 103.1 160.9 105.0 156.9 124.0 157.2 136.0 155.1 147.0 158.6 152.5 160.6 157.0 161.7 161.5 161.9 166.0 160.1 175.0 154.8 185.5 136 199.6 119.5 207.7 99 215.1 76.5 219.6 91.8 204.0 79 198.2 69 191.8 68.8 192.5 74.6 205.5 74 205.7 58 195.6 51.5 190.3 40.5 185.6 33.8 180.0 27.9 172.5 21.5 161.5 15.9 157.5 12 152.0 9.9 146.5 8.9 141.0 8.3 123.5 3.5 123.2 1.4 121.5 -0.1 115.5 -0.2 108.0 2.2 93.0 1.3 88.5 1.5 83.0 7.5 65.5 8.4 59.5 10.8 54.5 22.1 37.0 26.3 26.0 29 21.7 32.5 17.8 37.5 13.9 48 8.3 55.5 5.9 62 4.7 69 4.9 78.5 6.2 79.4 2.5ZM85.5 5.9 90 10.0 93.7 14.5 96.7 20.5 97 23.4 89 17.4 81.5 13.4 72.5 10.4 65.5 9.5 58.5 9.9 52 11.4 43 14.9 36 19.0 48 18.0 55 18.4 63.5 20.3 71.3 24.0 56 24.4 49 25.8 43.5 27.9 38 30.8 33.7 34.0 24.3 44.5 24.5 45.0 37.5 39.4 44.5 37.9 47.1 38.0 36 42.8 27.5 48.4 20 55.6 13.9 64.5 8.5 77.7 17.2 68.5 23.7 63.5 14.8 75.5 9.4 87.0 7.3 94.5 6.4 100.5 6.1 114.5 6.5 115.6 9.9 105.0 15.3 94.0 20.5 86.7 26.5 80.7 18.9 97.5 16.4 106.0 14.9 114.0 14.2 132.0 14.9 140.0 16.5 148.8 17 149.0 17.9 136.0 19.8 123.0 21.9 115.0 24.1 109.5 21.7 128.0 22.4 144.5 25.9 158.0 29.3 165.5 32.8 171.0 38.7 178.5 35.4 168.5 34.4 162.0 34.2 152.5 35 144.7 37.9 159.0 42.9 170.5 50 180.3 61 190.6 61.5 190.5 56.4 179.5 52.8 169.0 51.3 161.0 51 156.0 51.5 155.6 54.9 166.0 59.4 174.0 66.5 182.3 75 189.2 85.5 195.1 95 198.5 87.4 191.5 80.9 184.0 76 176.0 74.4 172.0 74.5 170.5 85 178.6 94 183.4 98 186.6 100.7 191.0 101.6 194.5 101.6 198.5 100.1 202.5 94 210.0 94.5 210.2 105 207.1 116.5 201.1 126 193.6 134 184.4 132.7 190.0 129 197.5 129 198.1 129.5 197.8 136 192.3 140.1 187.5 144.2 180.5 146 174.3 147.6 178.0 148 185.6 151.1 181.0 154.7 172.5 156 164.0 155.5 159.5 154.2 155.5 152 152.1 148.6 148.5 151.2 138.5 151.5 126.9 150.9 126.5 144.1 142.5 142.5 142.8 140.9 139.0 139.3 132.5 138.8 124.0 139.4 118.0 140.8 112.0 143.8 104.5 147.4 97.5 152.4 90.0 160.5 81.4 161.5 89.5 161.5 98.0 165.6 89.5 166.7 85.5 167.1 80.5 166.1 74.5 164.2 71.5 164.8 67.0 164.5 63.0 163.2 60.0 160.1 56.0 160.4 53.0 159.5 51.2 157 50.5 154.5 47.9 151 46.3 146 45.3 137 44.6 124.5 28.7 117.8 22.0 111 16.4 99 9.4 93 7.3ZM96.7 12.5 99.5 13.3 105 16.3 114.5 23.5 124.5 33.7 132.7 44.5 110 46.9 90.5 51.4 83.5 53.9 78 56.8 74.9 59.5 73.4 62.5 73.4 66.0 74.3 69.5 85.2 95.0 96.1 123.0 101.9 144.0 104.5 150.0 107.2 154.0 111.5 158.1 117 161.1 121.5 161.9 127.5 161.8 142 159.6 145.1 157.5 147 151.9 149.3 154.0 151.2 157.0 152.7 163.0 152.2 169.0 150.5 174.4 147.1 169.5 143 166.6 142 176.5 138 184.6 139 167.9 132.2 181.0 125.5 189.4 115 198.1 103.5 204.1 105.1 197.0 104.6 192.5 102.6 187.0 98.4 182.5 88 176.6 82.5 172.7 75.7 167.0 70.5 161.4 70.3 167.5 71.8 174.0 74.4 180.0 79.2 187.5 79 187.9 69 180.5 61.8 172.0 57.4 163.5 54.4 153.0 53.7 144.5 54.5 132.5 49.4 145.5 47.8 154.5 48.4 166.0 51.6 176.5 47.4 171.5 43.3 164.0 40.9 157.5 39.4 151.5 38.5 143.5 39.3 130.0 43.5 113.8 37.3 125.5 33.4 136.0 31.3 145.5 30.9 160.0 30.5 160.4 29.9 159.0 27.4 152.0 25.8 145.0 25 129.5 25.9 119.5 27.4 111.0 29.9 102.0 33.7 91.5 30.3 94.5 25.9 100.0 21.4 107.5 18 115.8 17.8 114.0 20.9 101.0 25.8 89.5 32.9 78.0 41.1 68.5 33.5 71.9 24.5 78.2 17.5 85.2 11 94.0 12.4 88.5 15.8 80.5 23.5 69.1 34 58.8 46.6 50.5 40.5 51.8 33.5 54.3 27 57.4 20 61.7 20.3 60.5 24 56.1 32.5 48.8 41.5 43.8 51 40.4 64.4 38.0 59 36.0 52.5 34.8 46.5 34.6 37.5 35.9 37.2 35.5 46 30.4 52.5 28.4 58.5 27.4 71.5 27.9 83.7 31.0 78.5 25.4 70.5 19.9 62 16.4 52.9 14.5 57 13.3 64.5 12.8 70.5 13.4 77.5 15.3 84 18.3 89.5 21.8 95.4 26.5 102 33.1 100.6 22.0ZM57 45.5 54.3 47.0 51.9 50.0 50.5 54.0 50.8 57.5 52.5 60.5 55.5 63.1 63 66.3 58 62.7 55.4 59.5 54.6 56.0 55.4 52.5 58 49.3 61.5 47.9 65.5 48.3 70.8 50.0 63.5 45.9 60 45.2ZM124.9 48.5 141.5 48.2 151 49.8 153.1 51.0 152.7 51.5 140 54.4 133.1 57.5 142 56.4 146.5 56.5 151.4 58.5 154 60.5 154.5 61.5 153.5 68.8 147 69.0 139.5 71.0 132.5 74.8 127 79.5 119.3 89.0 113.8 100.5 111.4 110.5 111 119.0 112.4 129.5 115.5 137.0 120.5 143.5 127 148.1 134 150.6 143.5 151.5 142.7 155.0 141.5 156.3 130.5 158.2 122.5 158.7 118.5 158.1 114.2 156.0 109.9 152.0 106.9 147.5 103.9 139.5 98.2 119.0 77.3 68.0 76.6 64.0 77.2 62.0 80 59.5 90.5 54.8 106.5 50.9ZM156.5 53.5 157.5 53.5 157.6 54.0 156 58.2 150.7 55.0ZM120 55.4 105.5 57.9 104.7 58.5 105 59.1 110 61.1 113.5 61.2 123 56.1 123.2 55.5 122.5 55.1ZM158.2 58.5 160.7 61.0 162 64.0 162.1 68.0 161.7 70.5 161 71.1 156.7 69.5 156.9 63.0ZM148.6 71.5 153 71.5 157.3 72.5 156.5 75.1 156 75.2 154.5 72.9 152.5 74.3 151 73.4 149 75.7 146.5 75.3 145 77.7 143.3 75.5 142.7 73.0ZM140.3 73.5 141.6 73.5 141.7 77.0 141.5 84.0 140.5 89.1 137.3 75.5 137.5 74.9ZM160.8 73.5 163.2 74.5 164.1 77.5 164.7 83.0 164 88.1 162.6 79.5ZM60 81.9 54.8 90.0 52.5 98.5 52.4 107.5 53.4 113.0 54.5 115.4 55.4 109.5 57.4 103.5 64.5 90.0 63.5 90.3 60.4 93.5 55 101.8 56.4 92.0ZM70.5 106.5 70.4 117.5 72.3 132.5 75.3 143.5 79.8 153.5 85.3 161.5 92 168.0 100.5 173.1 106.5 175.1 108 175.1 99.3 167.0 93.8 158.5 88.8 147.0 84.5 130.9 84 137.5 85.4 147.5 87.8 154.5 92.7 164.0 87.9 159.5 83.3 152.5 79.4 144.0 75.9 133.5 72.8 120.5ZM125.9 124.5 128.9 126.0 133 130.0 129.5 136.5 128 145.6 123 142.2 118.9 137.5 115.8 131.5 114.3 126.0 114.5 125.4 116 125.5 121 127.5 123.8 130.0 126.5 134.3ZM135 132.5 138.6 138.0 140 142.5 139.5 143.0 134.5 143.0 134 142.5 134 137.0ZM131.9 135.5 132.5 147.3 130.5 146.5 130.3 145.0 130.4 141.0ZM149.4 136.0 149 140.0 147.1 146.0 146.4 147.5 144.5 148.1ZM134.2 146.0 135.5 145.6 143.9 146.0 142 148.2 140 148.7 135.1 148.0Z";

export const BRAND = "#23AAE1";
export const BEST_KEY = "loewen-sprung:bestwert";
export const WORLD_HEIGHT = 220;
export const GROUND_Y = 190;
export const COIN_POINTS = 25;

const LION = { x: 48, w: 34, h: 43 };
const GRAVITY = 2000;
const JUMP_SPEED = 660;
const JUMP_CUT = 260;
const START_SPEED = 250;
const MAX_SPEED = 560;
const ACCELERATION = 7;
const OBSTACLES = {
  kabel: { w: 44, h: 16 },
  controller: { w: 34, h: 24 },
  bug: { w: 26, h: 22 },
};
const OBSTACLE_KINDS = Object.keys(OBSTACLES);

/** Neues Spiel. `width` ist die sichtbare Breite in Spiel-Einheiten (Höhe immer WORLD_HEIGHT). */
export function createGame(width = 640, best = 0) {
  return {
    width,
    phase: "bereit", // bereit | laeuft | pause | vorbei
    time: 0,
    speed: START_SPEED,
    distance: 0,
    score: 0,
    coins: 0,
    best: Math.max(0, Math.floor(Number(best) || 0)),
    newBest: false,
    lion: { y: GROUND_Y - LION.h, vy: 0, grounded: true },
    obstacles: [],
    coinsOnTrack: [],
    nextObstacle: width * 0.8,
    nextCoin: width * 1.3,
    events: [],
  };
}

/** Sprung (oder Start bzw. Neustart). Gibt zurück, ob etwas passiert ist. */
export function press(game) {
  if (game.phase === "bereit" || game.phase === "pause") {
    // „start“ nur für eine neue Runde, nicht nach einer Pause.
    if (game.phase === "bereit") game.events.push("start");
    game.phase = "laeuft";
    if (game.lion.grounded) jumpNow(game);
    return true;
  }
  if (game.phase === "vorbei") {
    const fresh = createGame(game.width, game.best);
    Object.assign(game, fresh);
    game.phase = "laeuft";
    game.events.push("start");
    return true;
  }
  if (!game.lion.grounded) return false;
  jumpNow(game);
  return true;
}

function jumpNow(game) {
  game.lion.vy = -JUMP_SPEED;
  game.lion.grounded = false;
  game.events.push("sprung");
}

/** Loslassen: wer kurz tippt, springt flacher. */
export function release(game) {
  if (game.lion.vy < -JUMP_CUT) game.lion.vy = -JUMP_CUT;
}

export function pause(game) {
  if (game.phase === "laeuft") game.phase = "pause";
}

export function lionBox(game) {
  // Etwas kleiner als die Zeichnung - wer knapp drüber springt, soll nicht an der Mähne hängen bleiben.
  return { x: LION.x + 6, y: game.lion.y + 6, w: LION.w - 12, h: LION.h - 10 };
}

export function overlaps(a, b) {
  return a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y;
}

/** Abstand bis zum nächsten Hindernis: immer weiter als ein Sprung reicht, sonst gäbe es unschaffbare Stellen. */
export function obstacleGap(speed, random) {
  const airborne = (2 * JUMP_SPEED) / GRAVITY;
  const minimum = speed * airborne + 90;
  return minimum + random() * (180 + speed * 0.4);
}

/** Ein Schritt um `dt` Sekunden. `random` liefert Zahlen in [0, 1). */
export function step(game, dt, random = Math.random) {
  if (game.phase !== "laeuft") return game;
  const seconds = Math.min(Math.max(Number(dt) || 0, 0), 0.05);
  game.time += seconds;
  game.speed = Math.min(MAX_SPEED, START_SPEED + game.time * ACCELERATION);
  const move = game.speed * seconds;
  game.distance += move;

  const lion = game.lion;
  if (!lion.grounded) {
    lion.vy += GRAVITY * seconds;
    lion.y += lion.vy * seconds;
    if (lion.y >= GROUND_Y - LION.h) {
      lion.y = GROUND_Y - LION.h;
      lion.vy = 0;
      lion.grounded = true;
    }
  }

  for (const item of game.obstacles) item.x -= move;
  for (const coin of game.coinsOnTrack) coin.x -= move;
  game.obstacles = game.obstacles.filter((item) => item.x + item.w > -10);
  game.coinsOnTrack = game.coinsOnTrack.filter((coin) => !coin.taken && coin.x + coin.r > -10);

  game.nextObstacle -= move;
  if (game.nextObstacle <= 0) {
    const kind = OBSTACLE_KINDS[Math.floor(random() * OBSTACLE_KINDS.length) % OBSTACLE_KINDS.length];
    const size = OBSTACLES[kind];
    game.obstacles.push({ kind, x: game.width + 10, y: GROUND_Y - size.h, w: size.w, h: size.h });
    game.nextObstacle = obstacleGap(game.speed, random);
  }
  game.nextCoin -= move;
  if (game.nextCoin <= 0) {
    // Münzen schweben in Sprunghöhe, aber nie über einem Hindernis, das gerade kommt.
    const x = game.width + 30;
    const blocked = game.obstacles.some((item) => Math.abs(item.x - x) < 70);
    if (!blocked) game.coinsOnTrack.push({ x, y: GROUND_Y - 70 - random() * 45, r: 8, taken: false });
    game.nextCoin = 260 + random() * 420;
  }

  const box = lionBox(game);
  for (const coin of game.coinsOnTrack) {
    if (!coin.taken && overlaps(box, { x: coin.x - coin.r, y: coin.y - coin.r, w: coin.r * 2, h: coin.r * 2 })) {
      coin.taken = true;
      game.coins += 1;
      game.events.push("muenze");
    }
  }
  game.score = Math.floor(game.distance / 25) + game.coins * COIN_POINTS;

  if (game.obstacles.some((item) => overlaps(box, item))) {
    game.phase = "vorbei";
    if (game.score > game.best) {
      game.best = game.score;
      game.newBest = true;
    }
    game.events.push("vorbei");
  }
  return game;
}

/**
 * Was das Spiel der Seite drumherum meldet (#3018, Teil 2): Rundenstart und Rundenende mit Punkten, Münzen und Spieldauer
 * (Sekunden ohne Pausen). Die 404-Seite schickt das für angemeldete Mitglieder an den Server, der für den Erfolg prüft.
 */
export const MESSAGE_TYPE = "loewen-sprung";

export function roundMessage(kind, game) {
  if (kind === "start") return { type: MESSAGE_TYPE, event: "start" };
  if (kind === "vorbei") return { type: MESSAGE_TYPE, event: "ende", score: game.score, coins: game.coins, seconds: Math.round(game.time * 1000) / 1000 };
  return null;
}

/** Nur eingebettet und nur an die eigene Herkunft - eigenständig (Ausfallseite) hört niemand zu. */
function reportToParent(win, message) {
  try {
    if (!message || !win.parent || win.parent === win) return;
    win.parent.postMessage(message, win.location.origin);
  } catch {
    // Fremder Rahmen oder kein Zugriff: dann eben keine Meldung.
  }
}

/** Bestwert lesen und schreiben - ohne Speicher (privates Fenster, gesperrt) bleibt es still bei 0. */
export function loadBest(storage) {
  try {
    const value = Math.floor(Number(storage?.getItem(BEST_KEY)));
    return Number.isFinite(value) && value > 0 ? value : 0;
  } catch {
    return 0;
  }
}

export function saveBest(storage, value) {
  try {
    storage?.setItem(BEST_KEY, String(Math.max(0, Math.floor(value))));
  } catch {
    // Kein Speicher: der Bestwert gilt dann nur bis zum Neuladen.
  }
}

/* ---------------------------------------------------------------------------------------------------------------- */
/* Darstellung                                                                                                        */

const COLORS = {
  sky: "#1B1D22",
  grid: "rgba(35, 170, 225, 0.07)",
  ground: "#2C2C33",
  line: "rgba(35, 170, 225, 0.55)",
  lion: "#F2F2F2",
  obstacle: "#E8EAEE",
  bug: "#FF5C7A",
  coin: "#F5C542",
  text: "#F2F2F2",
  quiet: "rgba(242, 242, 242, 0.62)",
};

// Ältere Browser kennen roundRect noch nicht - dann eben eckig.
function roundRect(ctx, x, y, w, h, r) {
  if (typeof ctx.roundRect === "function") ctx.roundRect(x, y, w, h, r);
  else ctx.rect(x, y, w, h);
}

function drawObstacle(ctx, item, time) {
  const { x, y, w, h } = item;
  ctx.save();
  if (item.kind === "kabel") {
    // Aufgerolltes Kabel mit Stecker.
    ctx.strokeStyle = COLORS.obstacle;
    ctx.lineWidth = 3;
    ctx.beginPath();
    ctx.ellipse(x + 16, y + h / 2 + 1, 14, h / 2 - 1, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.ellipse(x + 16, y + h / 2 + 1, 8, h / 2 - 5, 0, 0, Math.PI * 2);
    ctx.stroke();
    ctx.beginPath();
    ctx.moveTo(x + 30, y + h - 2);
    ctx.lineTo(x + w - 6, y + h - 2);
    ctx.stroke();
    ctx.fillStyle = BRAND;
    ctx.fillRect(x + w - 8, y + h - 7, 8, 8);
  } else if (item.kind === "controller") {
    // Eigener, schlichter Controller: Körper mit zwei Griffen, Kreuz und zwei Knöpfen.
    ctx.fillStyle = COLORS.obstacle;
    ctx.beginPath();
    roundRect(ctx, x, y + 4, w, h - 10, 6);
    roundRect(ctx, x + 1, y + 8, 9, h - 8, 4);
    roundRect(ctx, x + w - 10, y + 8, 9, h - 8, 4);
    ctx.fill();
    ctx.fillStyle = COLORS.sky;
    ctx.fillRect(x + 6, y + 10, 8, 2);
    ctx.fillRect(x + 9, y + 7, 2, 8);
    ctx.fillStyle = BRAND;
    ctx.beginPath();
    ctx.arc(x + w - 10, y + 9, 2, 0, Math.PI * 2);
    ctx.arc(x + w - 6, y + 13, 2, 0, Math.PI * 2);
    ctx.fill();
  } else {
    // Ein Bug: Käfer mit Beinchen, die beim Laufen zappeln.
    const wiggle = Math.sin(time * 18) * 2;
    ctx.strokeStyle = COLORS.bug;
    ctx.lineWidth = 2;
    ctx.beginPath();
    for (let i = 0; i < 3; i += 1) {
      const ly = y + 8 + i * 5;
      ctx.moveTo(x + 6, ly);
      ctx.lineTo(x, ly + (i % 2 ? wiggle : -wiggle));
      ctx.moveTo(x + w - 6, ly);
      ctx.lineTo(x + w, ly + (i % 2 ? -wiggle : wiggle));
    }
    ctx.moveTo(x + 10, y + 3);
    ctx.lineTo(x + 7, y);
    ctx.moveTo(x + w - 10, y + 3);
    ctx.lineTo(x + w - 7, y);
    ctx.stroke();
    ctx.fillStyle = COLORS.bug;
    ctx.beginPath();
    ctx.ellipse(x + w / 2, y + h / 2 + 2, w / 2 - 5, h / 2 - 2, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = COLORS.sky;
    ctx.beginPath();
    ctx.moveTo(x + w / 2, y + 5);
    ctx.lineTo(x + w / 2, y + h);
    ctx.stroke();
  }
  ctx.restore();
}

function drawCoin(ctx, coin, time, still) {
  const squeeze = still ? 1 : Math.abs(Math.cos(time * 5));
  ctx.save();
  ctx.fillStyle = COLORS.coin;
  ctx.beginPath();
  ctx.ellipse(coin.x, coin.y, Math.max(2, coin.r * squeeze), coin.r, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "rgba(0, 0, 0, 0.25)";
  ctx.beginPath();
  ctx.ellipse(coin.x, coin.y, Math.max(1, coin.r * 0.45 * squeeze), coin.r * 0.45, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawLion(ctx, lionPath, game, still) {
  const bob = !still && game.phase === "laeuft" && game.lion.grounded ? Math.abs(Math.sin(game.time * 16)) * 2 : 0;
  const tilt = game.lion.grounded || still ? 0 : Math.max(-0.25, Math.min(0.25, game.lion.vy / 2600));
  ctx.save();
  ctx.translate(LION.x + LION.w / 2, game.lion.y + LION.h / 2 - bob);
  ctx.rotate(tilt);
  ctx.scale(LION.w / 173, LION.h / 220);
  ctx.translate(-86.5, -110);
  ctx.fillStyle = COLORS.lion;
  ctx.fill(lionPath, "evenodd");
  ctx.restore();
  // Schatten am Boden: zeigt auch mitten im Sprung, wo der Löwe landet.
  ctx.fillStyle = "rgba(0, 0, 0, 0.35)";
  const lift = Math.max(0, GROUND_Y - LION.h - game.lion.y);
  ctx.beginPath();
  ctx.ellipse(LION.x + LION.w / 2, GROUND_Y + 2, Math.max(6, 15 - lift / 10), 3, 0, 0, Math.PI * 2);
  ctx.fill();
}

function drawWorld(ctx, game, lionPath, still) {
  const { width } = game;
  ctx.fillStyle = COLORS.sky;
  ctx.fillRect(0, 0, width, WORLD_HEIGHT);
  // Raster wie im Hintergrund der Website; bei reduzierter Bewegung steht es still.
  ctx.strokeStyle = COLORS.grid;
  ctx.lineWidth = 1;
  const offset = still ? 0 : (game.distance * 0.3) % 32;
  ctx.beginPath();
  for (let x = -offset; x < width; x += 32) {
    ctx.moveTo(x, 0);
    ctx.lineTo(x, GROUND_Y);
  }
  for (let y = 14; y < GROUND_Y; y += 32) {
    ctx.moveTo(0, y);
    ctx.lineTo(width, y);
  }
  ctx.stroke();
  ctx.fillStyle = COLORS.ground;
  ctx.fillRect(0, GROUND_Y, width, WORLD_HEIGHT - GROUND_Y);
  ctx.fillStyle = COLORS.line;
  ctx.fillRect(0, GROUND_Y, width, 2);
  // Fugen im Boden zeigen das Tempo.
  ctx.fillStyle = "rgba(255, 255, 255, 0.08)";
  const seam = game.distance % 48;
  for (let x = -seam; x < width; x += 48) ctx.fillRect(x, GROUND_Y + 12, 18, 2);

  for (const coin of game.coinsOnTrack) if (!coin.taken) drawCoin(ctx, coin, game.time, still);
  for (const item of game.obstacles) drawObstacle(ctx, item, still ? 0 : game.time);
  drawLion(ctx, lionPath, game, still);

  ctx.textBaseline = "top";
  ctx.textAlign = "right";
  ctx.font = "700 15px system-ui, -apple-system, 'Segoe UI', sans-serif";
  ctx.fillStyle = COLORS.text;
  ctx.fillText(String(game.score).padStart(5, "0"), width - 12, 10);
  ctx.font = "600 11px system-ui, -apple-system, 'Segoe UI', sans-serif";
  ctx.fillStyle = COLORS.quiet;
  ctx.fillText(`BEST ${String(game.best).padStart(5, "0")}`, width - 12, 30);

  if (game.phase !== "laeuft") {
    ctx.fillStyle = "rgba(10, 10, 10, 0.55)";
    ctx.fillRect(0, 0, width, WORLD_HEIGHT);
    ctx.textAlign = "center";
    ctx.fillStyle = COLORS.text;
    ctx.font = "800 20px system-ui, -apple-system, 'Segoe UI', sans-serif";
    const title = { bereit: "Löwen-Sprung", pause: "Pause", vorbei: game.newBest ? "Neuer Bestwert!" : "Erwischt!" }[game.phase];
    ctx.fillText(title, width / 2, 62);
    ctx.font = "600 13px system-ui, -apple-system, 'Segoe UI', sans-serif";
    ctx.fillStyle = COLORS.quiet;
    const hint = game.phase === "vorbei" ? `${game.score} Punkte · Tippen oder Leertaste für die nächste Runde` : "Tippen, Leertaste oder Pfeil hoch zum Springen";
    ctx.fillText(hint, width / 2, 94);
    if (game.phase === "bereit") ctx.fillText("Münzen geben Extrapunkte", width / 2, 116);
  }
}

/* ---------------------------------------------------------------------------------------------------------------- */
/* Ton (aus als Standard)                                                                                             */

function createSound() {
  let context = null;
  return {
    on: false,
    play(kind) {
      if (!this.on) return;
      try {
        const Ctx = window.AudioContext || window.webkitAudioContext;
        if (!Ctx) return;
        context = context || new Ctx();
        const osc = context.createOscillator();
        const gain = context.createGain();
        const now = context.currentTime;
        const tone = { sprung: [520, 760, 0.12], muenze: [880, 1320, 0.1], vorbei: [300, 120, 0.3] }[kind];
        if (!tone) return;
        osc.type = kind === "vorbei" ? "sawtooth" : "square";
        osc.frequency.setValueAtTime(tone[0], now);
        osc.frequency.exponentialRampToValueAtTime(tone[1], now + tone[2]);
        gain.gain.setValueAtTime(0.06, now);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + tone[2]);
        osc.connect(gain).connect(context.destination);
        osc.start(now);
        osc.stop(now + tone[2]);
      } catch {
        // Ohne Ton geht es auch.
      }
    },
  };
}

/* ---------------------------------------------------------------------------------------------------------------- */
/* Einbau                                                                                                             */

const JUMP_KEYS = new Set([" ", "Spacebar", "ArrowUp", "w", "W"]);

/**
 * Hängt das Spiel an `root`. Optionen: `storage` (Standard localStorage), `keyTarget` (wo Tasten gehört werden,
 * Standard `root` - die eigenständige Seite nimmt `document`), `report` (bekommt Rundenstart und -ende, Standard: an die
 * Seite drumherum, wenn eingebettet). Gibt `destroy()` zurück.
 */
export function mount(root, options = {}) {
  const doc = root.ownerDocument;
  const win = doc.defaultView;
  let storage = options.storage;
  if (storage === undefined) {
    try { storage = win.localStorage; } catch { storage = null; }
  }
  const keyTarget = options.keyTarget || root;
  const report = options.report || ((message) => reportToParent(win, message));
  const motionQuery = win.matchMedia ? win.matchMedia("(prefers-reduced-motion: reduce)") : null;

  root.classList.add("loewen-sprung");
  root.innerHTML = "";
  const stage = doc.createElement("div");
  stage.className = "loewen-sprung__stage";
  stage.tabIndex = 0;
  stage.setAttribute("role", "application");
  stage.setAttribute("aria-roledescription", "Spiel");
  stage.setAttribute("aria-label", "Löwen-Sprung. Leertaste oder Pfeil hoch zum Springen, P für Pause.");
  const canvas = doc.createElement("canvas");
  canvas.setAttribute("aria-hidden", "true");
  stage.appendChild(canvas);
  const bar = doc.createElement("div");
  bar.className = "loewen-sprung__bar";
  const soundBtn = doc.createElement("button");
  soundBtn.type = "button";
  soundBtn.className = "loewen-sprung__btn";
  soundBtn.setAttribute("aria-pressed", "false");
  soundBtn.textContent = "Ton: aus";
  const pauseBtn = doc.createElement("button");
  pauseBtn.type = "button";
  pauseBtn.className = "loewen-sprung__btn";
  pauseBtn.textContent = "Pause";
  pauseBtn.disabled = true;
  const live = doc.createElement("p");
  live.className = "loewen-sprung__live";
  live.setAttribute("aria-live", "polite");
  bar.append(pauseBtn, soundBtn, live);
  root.append(stage, bar);

  const ctx = canvas.getContext("2d");
  const lionPath = typeof win.Path2D === "function" ? new win.Path2D(LION_PATH) : null;
  const sound = createSound();
  const game = createGame(640, loadBest(storage));
  let frame = 0;
  let last = 0;
  let scale = 1;
  let destroyed = false;

  const still = () => Boolean(motionQuery?.matches);

  function resize() {
    const rect = stage.getBoundingClientRect();
    const cssWidth = Math.max(1, rect.width || 640);
    const cssHeight = Math.max(1, rect.height || WORLD_HEIGHT);
    const ratio = Math.min(win.devicePixelRatio || 1, 2);
    scale = cssHeight / WORLD_HEIGHT;
    game.width = Math.max(320, cssWidth / scale);
    canvas.width = Math.round(cssWidth * ratio);
    canvas.height = Math.round(cssHeight * ratio);
    canvas.style.width = `${cssWidth}px`;
    canvas.style.height = `${cssHeight}px`;
    draw();
  }

  function draw() {
    if (!ctx || !lionPath) return;
    const ratio = canvas.height / WORLD_HEIGHT;
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    drawWorld(ctx, game, lionPath, still());
  }

  function flushEvents() {
    for (const kind of game.events) {
      sound.play(kind);
      const message = roundMessage(kind, game);
      if (message) report(message);
      if (kind === "vorbei") {
        if (game.newBest) saveBest(storage, game.best);
        live.textContent = `Vorbei: ${game.score} Punkte${game.newBest ? ", neuer Bestwert" : `, Bestwert ${game.best}`}.`;
        pauseBtn.disabled = true;
      }
    }
    game.events.length = 0;
  }

  function loop(now) {
    frame = 0;
    if (destroyed) return;
    const dt = last ? (now - last) / 1000 : 0;
    last = now;
    step(game, dt);
    flushEvents();
    draw();
    if (game.phase === "laeuft") frame = win.requestAnimationFrame(loop);
    else last = 0;
  }

  function run() {
    if (!frame && game.phase === "laeuft") {
      last = 0;
      frame = win.requestAnimationFrame(loop);
    }
  }

  function doPress() {
    const wasOver = game.phase === "vorbei";
    if (!press(game)) return;
    if (wasOver || game.phase === "laeuft") {
      live.textContent = "";
      pauseBtn.disabled = false;
      pauseBtn.textContent = "Pause";
    }
    flushEvents();
    run();
    draw();
  }

  function doPause() {
    if (game.phase !== "laeuft") return;
    pause(game);
    pauseBtn.textContent = "Weiter";
    live.textContent = "Pause.";
    draw();
  }

  const onKeyDown = (event) => {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.target && event.target !== stage && event.target.closest?.("button, a, input, textarea, select")) return;
    if (JUMP_KEYS.has(event.key)) {
      event.preventDefault();
      if (!event.repeat) doPress();
    } else if (event.key === "p" || event.key === "P" || event.key === "Escape") {
      if (game.phase === "laeuft") {
        event.preventDefault();
        doPause();
      }
    }
  };
  const onKeyUp = (event) => {
    if (JUMP_KEYS.has(event.key)) release(game);
  };
  const onPointerDown = (event) => {
    if (event.button !== undefined && event.button !== 0) return;
    event.preventDefault();
    stage.focus({ preventScroll: true });
    doPress();
  };
  const onPointerUp = () => release(game);
  const onVisibility = () => {
    if (doc.hidden) doPause();
  };
  const onBlur = () => doPause();

  pauseBtn.addEventListener("click", () => {
    if (game.phase === "laeuft") doPause();
    else if (game.phase === "pause") {
      doPress();
      stage.focus({ preventScroll: true });
    }
  });
  soundBtn.addEventListener("click", () => {
    sound.on = !sound.on;
    soundBtn.textContent = sound.on ? "Ton: an" : "Ton: aus";
    soundBtn.setAttribute("aria-pressed", String(sound.on));
  });
  keyTarget.addEventListener("keydown", onKeyDown);
  keyTarget.addEventListener("keyup", onKeyUp);
  stage.addEventListener("pointerdown", onPointerDown);
  stage.addEventListener("pointerup", onPointerUp);
  stage.addEventListener("pointercancel", onPointerUp);
  doc.addEventListener("visibilitychange", onVisibility);
  win.addEventListener("blur", onBlur);
  const observer = typeof win.ResizeObserver === "function" ? new win.ResizeObserver(resize) : null;
  if (observer) observer.observe(stage);
  else win.addEventListener("resize", resize);
  motionQuery?.addEventListener?.("change", draw);
  resize();

  return {
    game,
    destroy() {
      destroyed = true;
      if (frame) win.cancelAnimationFrame(frame);
      keyTarget.removeEventListener("keydown", onKeyDown);
      keyTarget.removeEventListener("keyup", onKeyUp);
      doc.removeEventListener("visibilitychange", onVisibility);
      win.removeEventListener("blur", onBlur);
      if (observer) observer.disconnect();
      else win.removeEventListener("resize", resize);
      motionQuery?.removeEventListener?.("change", draw);
      root.innerHTML = "";
    },
  };
}

if (typeof document !== "undefined") {
  // Eingebettet (404-Seite der Website): nur das Spiel, ohne Rahmen der eigenständigen Seite.
  if (new URLSearchParams(document.location.search).has("eingebettet")) document.documentElement.classList.add("eingebettet");
  for (const root of document.querySelectorAll("[data-loewen-sprung]")) {
    mount(root, root.hasAttribute("data-ganze-seite") ? { keyTarget: document } : {});
  }
}
