import assert from "node:assert/strict";
import test from "node:test";
import { ALLOWED, findSecrets, secretCatalog } from "./check-secret-bundle.mjs";

// Selbsttest des Bundle-Wächters (#2741): Er kennt alle geheimen Erfolge aus dem Katalog und findet Code und Namen.

test("liest alle geheimen Erfolge samt weiblicher Form aus dem Katalog", () => {
  const secrets = secretCatalog();
  assert.equal(secrets.length, 15);
  const owl = secrets.find((s) => s.code === "night_owl");
  assert.deepEqual(owl.names, ["Eulenstunde"]);
  assert.deepEqual(secrets.find((s) => s.code === "snow_king").names, ["Schneekönig", "Schneekönigin"]);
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
