import assert from "node:assert/strict";
import test from "node:test";
import { ALLOWED, findSecrets, secretCatalog, secretNegatives } from "./check-secret-bundle.mjs";

// Selbsttest des Bundle-Wächters (#2741): Er kennt alle geheimen Erfolge aus dem Katalog und findet Code und Namen.

test("liest alle geheimen Erfolge samt weiblicher Form aus dem Katalog", () => {
  const secrets = secretCatalog();
  // 15 geheime Gruppen, dazu (Teil B) die geheimen Negativ-Erfolge: 2 Gruppen, 10 Fun-Awards, 16 Patzer.
  assert.equal(secrets.length, 15 + 2 + 10 + 16);
  const owl = secrets.find((s) => s.code === "night_owl");
  assert.deepEqual(owl.names, ["Eulenstunde"]);
  assert.deepEqual(secrets.find((s) => s.code === "snow_king").names, ["Schneekönig", "Schneekönigin"]);
});

test("kennt die geheimen Negativ-Erfolge samt Gruppen und weiblicher Form (Teil B)", () => {
  const female = { neg_mute_master: "Mute-Meisterin", neg_lobby_tourist: "Lobby-Touristin" };
  const negatives = secretNegatives(undefined, female);
  const codes = negatives.map((s) => s.code);
  assert.equal(new Set(codes).size, codes.length);
  assert.ok(codes.includes("neg_fun") && codes.includes("neg_secret_fun"));
  assert.equal(codes.filter((c) => !["neg_fun", "neg_secret_fun"].includes(c)).length, 26);
  assert.deepEqual(negatives.find((s) => s.code === "neg_mute_master").names, ["Mute-Meister", "Mute-Meisterin"]);
  assert.deepEqual(negatives.find((s) => s.code === "neg_lobby_tourist").names, ["Lobby-Tourist", "Lobby-Touristin"]);
  assert.deepEqual(negatives.find((s) => s.code === "neg_setup_jenga").names, ["Setup-Jenga"]);
  // Die offenen Negativ-Gruppen (Anwesenheit, Fairplay …) sind nicht geheim und stehen nicht in der Liste.
  assert.ok(!codes.includes("neg_afk") && !codes.includes("neg_attendance"));
});

test("findet Codes als Zeichenkette und Namen als ganzes Wort", () => {
  const secrets = [{ code: "snow_king", names: ["Schneekönig", "Schneekönigin"] }, { code: "echo", names: ["Echo"] }];
  assert.deepEqual(findSecrets('const a="snow_king";', secrets).map((h) => h.kind), ["Code"]);
  assert.deepEqual(findSecrets("`Fünfzig Flocken – Schneekönig!`", secrets).map((h) => h.word), ["Schneekönig"]);
  assert.deepEqual(findSecrets('x("Echolot")', secrets), []);
  assert.deepEqual(findSecrets("snow_kingdom echoes", secrets), []);
  assert.deepEqual(findSecrets('{scene:"sfaa43d"}', secrets), []);
});

test("jede Ausnahme hat eine Begründung", () => {
  for (const [word, reason] of Object.entries(ALLOWED)) assert.ok(reason.length > 40, word);
});

test("die Tastenfolge braucht keine Ausnahme mehr (#3012)", () => {
  assert.equal(Object.hasOwn(ALLOWED, "konami"), false);
});
