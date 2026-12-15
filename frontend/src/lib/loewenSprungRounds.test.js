import { END_PATH, MESSAGE_TYPE, START_PATH, createRoundReporter, isRoundMessage } from "./loewenSprungRounds";

// Löwen-Sprung, Teil 2 (#3018): die 404-Seite meldet Runden aus dem Spielrahmen an den Server.

const frame = {};
const origin = "https://verein.example";
const message = (data, extra = {}) => ({ source: frame, origin, data, ...extra });

test("nur Nachrichten aus dem eigenen Rahmen und von der eigenen Herkunft zählen", () => {
  expect(isRoundMessage(message({ type: MESSAGE_TYPE, event: "start" }), frame, origin)).toBe(true);
  expect(isRoundMessage(message({ type: MESSAGE_TYPE }, { origin: "https://fremd.example" }), frame, origin)).toBe(false);
  expect(isRoundMessage(message({ type: MESSAGE_TYPE }, { source: {} }), frame, origin)).toBe(false);
  expect(isRoundMessage(message({ type: "anderes" }), frame, origin)).toBe(false);
  expect(isRoundMessage(message("loewen-sprung"), frame, origin)).toBe(false);
  expect(isRoundMessage(message({ type: MESSAGE_TYPE }), null, origin)).toBe(false);
});

function server({ token = "123.abc", threshold = 500, awarded = 1, failEnd = false } = {}) {
  return vi.fn(async (path) => {
    if (path === START_PATH) return { data: { token, threshold } };
    if (failEnd) throw Object.assign(new Error("nicht gewertet"), { response: { status: 422 } });
    return { data: { counted: true, newly_awarded: awarded } };
  });
}

test("Start holt ein Startzeichen, ein Ende ab der Schwelle geht mit ihm an den Server und feiert", async () => {
  const post = server();
  const onAwarded = vi.fn();
  const handle = createRoundReporter({ post, onAwarded });
  await handle({ event: "start" });
  await handle({ event: "ende", score: 612.4, coins: 3, seconds: 41.25 });
  expect(post).toHaveBeenNthCalledWith(1, START_PATH, {});
  expect(post).toHaveBeenNthCalledWith(2, END_PATH, { token: "123.abc", score: 612, coins: 3, seconds: 41.25 });
  expect(onAwarded).toHaveBeenCalledWith(1);
});

test("unter der Schwelle, ohne Start oder doppelt gemeldet: keine Anfrage", async () => {
  const post = server();
  const handle = createRoundReporter({ post });
  await handle({ event: "ende", score: 900, coins: 0, seconds: 60 });
  expect(post).not.toHaveBeenCalled();
  await handle({ event: "start" });
  await handle({ event: "ende", score: 120, coins: 0, seconds: 10 });
  await handle({ event: "ende", score: 900, coins: 0, seconds: 60 });
  expect(post).toHaveBeenCalledTimes(1);
  expect(post).toHaveBeenCalledWith(START_PATH, {});
});

test("Fehler bleiben still, nichts wird gefeiert", async () => {
  const onAwarded = vi.fn();
  const failing = createRoundReporter({ post: server({ failEnd: true }), onAwarded });
  await failing({ event: "start" });
  await expect(failing({ event: "ende", score: 700, coins: 0, seconds: 50 })).resolves.toBeNull();
  const noStart = createRoundReporter({ post: vi.fn(async () => { throw new Error("offline"); }), onAwarded });
  await noStart({ event: "start" });
  await expect(noStart({ event: "ende", score: 700, coins: 0, seconds: 50 })).resolves.toBeNull();
  const nothingNew = createRoundReporter({ post: server({ awarded: 0 }), onAwarded });
  await nothingNew({ event: "start" });
  await nothingNew({ event: "ende", score: 700, coins: 0, seconds: 50 });
  await nothingNew({ event: "ende", score: "viel", coins: 0, seconds: 50 });
  expect(onAwarded).not.toHaveBeenCalled();
});
