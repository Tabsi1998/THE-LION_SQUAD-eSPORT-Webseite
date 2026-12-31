import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

// Keyboardbild-Modul (#1013): Die Kotlin-Klasse lag nur auf einem Rechner, weil `android/` in .gitignore auch
// modules/*/android traf. Ein sauberer Checkout baute die APK dann ohne Modul.

const require = createRequire(import.meta.url);
const { nativeModuleProblems } = require("./native-modules.cjs");
const mobile = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function fixture(files) {
  const root = mkdtempSync(path.join(tmpdir(), "native-modules-"));
  for (const [file, content] of Object.entries(files)) {
    mkdirSync(path.dirname(path.join(root, file)), { recursive: true });
    writeFileSync(path.join(root, file), content);
  }
  return root;
}

const config = JSON.stringify({ platforms: ["android"], android: { modules: ["at.example.demo.DemoModule"] } });

test("die eigenen Module der App haben ihre Kotlin-Klasse und build.gradle", () => {
  assert.deepEqual(nativeModuleProblems(mobile), []);
});

test("das Keyboardbild-Modul meldet sich unter dem Namen, den JS lädt", () => {
  const kotlin = readFileSync(
    path.join(mobile, "modules/keyboard-image-input/android/src/main/java/at/lionsquad/app/keyboardimage/KeyboardImageInputModule.kt"),
    "utf8",
  );
  const js = readFileSync(path.join(mobile, "modules/keyboard-image-input/index.ts"), "utf8");
  assert.match(js, /requireOptionalNativeModule<Native>\("KeyboardImageInput"\)/);
  assert.match(kotlin, /Name\("KeyboardImageInput"\)/);
  assert.match(kotlin, /Events\(EVENT, EVENT_REJECTED\)/);
  for (const [constant, event] of [["EVENT", "onKeyboardImage"], ["EVENT_REJECTED", "onKeyboardImageRejected"]]) {
    assert.match(kotlin, new RegExp(`${constant} = "${event}"`));
    assert.match(js, new RegExp(`addListener\\("${event}"`));
  }
  for (const fn of ["attach", "detach"]) assert.match(kotlin, new RegExp(`AsyncFunction\\("${fn}"\\)`));
});

test(".gitignore ignoriert nur die erzeugten Ordner im App-Stamm, nicht den Modulcode", () => {
  const ignored = (file) => {
    try {
      execFileSync("git", ["check-ignore", "-q", file], { cwd: mobile });
      return true;
    } catch {
      return false;
    }
  };
  assert.equal(ignored("modules/keyboard-image-input/android/build.gradle"), false);
  assert.equal(ignored("android/app/build.gradle"), true);
  assert.equal(ignored("ios/Podfile"), true);
});

test("fehlende Klasse oder build.gradle fällt auf", () => {
  const root = fixture({ "modules/demo/expo-module.config.json": config });
  try {
    const problems = nativeModuleProblems(root);
    assert.equal(problems.length, 2);
    assert.match(problems[0], /build\.gradle is missing/);
    assert.match(problems[1], /DemoModule\.kt is missing/);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test("falsches Paket oder falscher Klassenname fällt auf, eine passende Klasse nicht", () => {
  const source = "modules/demo/android/src/main/java/at/example/demo/DemoModule.kt";
  const ok = fixture({
    "modules/demo/expo-module.config.json": config,
    "modules/demo/android/build.gradle": "",
    [source]: "package at.example.demo\n\nclass DemoModule : Module() {}\n",
  });
  const wrong = fixture({
    "modules/demo/expo-module.config.json": config,
    "modules/demo/android/build.gradle": "",
    [source]: "package at.example.other\n\nclass OtherModule : Module() {}\n",
  });
  const similar = fixture({
    "modules/demo/expo-module.config.json": config,
    "modules/demo/android/build.gradle": "",
    [source]: "package at.example.demo.sub\n\nclass DemoModuleX : Module() {}\n",
  });
  try {
    assert.deepEqual(nativeModuleProblems(ok), []);
    assert.equal(nativeModuleProblems(wrong).length, 2);
    assert.equal(nativeModuleProblems(similar).length, 2, "nur genau gleiche Namen zählen, keine Präfixe");
  } finally {
    rmSync(ok, { recursive: true, force: true });
    rmSync(wrong, { recursive: true, force: true });
    rmSync(similar, { recursive: true, force: true });
  }
});
