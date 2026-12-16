import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { createRequire } from "node:module";
import os from "node:os";
import path from "node:path";
import test from "node:test";

// iOS-Schritt des Release-Skripts (#3071): wann er läuft, was eas-cli bekommt - und dass nichts Geheimes in den
// Meldungen steht.

const require = createRequire(import.meta.url);
const { easBuildArgs, iosSetup } = require("./ios-testflight.cjs");
const easJson = JSON.parse(await readFile(new URL("../eas.json", import.meta.url), "utf8"));
const keyId = easJson.submit.production.ios.ascApiKeyId;

async function releaseDirWith(files) {
  const dir = await mkdtemp(path.join(os.tmpdir(), "lionsapp-ios-"));
  for (const [name, content] of Object.entries(files)) await writeFile(path.join(dir, name), content);
  return dir;
}

test("eas.json nennt App, Team und Schlüssel für eas submit; die Schlüsseldatei kommt aus der Umgebung", () => {
  const submit = easJson.submit.production.ios;
  assert.equal(submit.bundleIdentifier, "at.lionsquad.app");
  assert.match(submit.ascAppId, /^\d+$/);
  assert.match(submit.appleTeamId, /^[A-Z0-9]{10}$/);
  assert.match(submit.ascApiKeyId, /^[A-Z0-9]{10}$/);
  assert.match(submit.ascApiKeyIssuerId, /^[0-9a-f-]{36}$/);
  // Nie ein Pfad dieses Rechners im Repo - eas-json setzt die Variable beim Aufruf ein.
  assert.equal(submit.ascApiKeyPath, "$EXPO_ASC_API_KEY_PATH");
  // Version und Build setzt das Release-Skript, nicht EAS (gleiche Nummern wie Android).
  assert.equal(easJson.cli.appVersionSource, "local");
  assert.equal(easJson.build.production.autoIncrement, false);
});

test("mit Token, Schlüssel und Firebase-Datei ist iOS bereit, die Umgebung zeigt auf den Release-Ordner", async () => {
  const dir = await releaseDirWith({ "expo-token": "tok-123\n", [`AuthKey_${keyId}.p8`]: "KEY", "GoogleService-Info.plist": "<plist/>" });
  try {
    const state = iosSetup({ releaseDir: dir, easJson, env: {} });
    assert.equal(state.ready, true);
    assert.deepEqual(state.problems, []);
    assert.equal(state.env.EXPO_TOKEN, "tok-123");
    assert.equal(state.env.EXPO_ASC_API_KEY_PATH, path.join(dir, `AuthKey_${keyId}.p8`));
    assert.equal(state.env.EXPO_ASC_KEY_ID, keyId);
    assert.equal(state.env.EXPO_APPLE_TEAM_ID, easJson.submit.production.ios.appleTeamId);
    assert.equal(state.env.GOOGLE_SERVICES_INFO_PLIST, path.join(dir, "GoogleService-Info.plist"));
    // Der Schlüssel selbst geht nie in die Umgebung, nur sein Pfad.
    assert.ok(!Object.values(state.env).includes("KEY"));
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("EXPO_TOKEN aus der Umgebung geht vor der Datei", async () => {
  const dir = await releaseDirWith({ [`AuthKey_${keyId}.p8`]: "KEY", "GoogleService-Info.plist": "<plist/>" });
  try {
    const state = iosSetup({ releaseDir: dir, easJson, env: { EXPO_TOKEN: " aus-env " } });
    assert.equal(state.ready, true);
    assert.equal(state.env.EXPO_TOKEN, "aus-env");
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("fehlt etwas, wird iOS übersprungen und die Meldung nennt nur Dateinamen, keinen Inhalt", async () => {
  const dir = await releaseDirWith({ "expo-token": "geheimes-token" });
  try {
    const state = iosSetup({ releaseDir: dir, easJson, env: {} });
    assert.equal(state.ready, false);
    assert.deepEqual(state.env, {});
    const text = state.problems.join(" ");
    assert.match(text, new RegExp(`AuthKey_${keyId}\\.p8`));
    assert.match(text, /GoogleService-Info\.plist/);
    assert.doesNotMatch(text, /geheimes-token/);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("ohne Angaben in eas.json kein iOS", async () => {
  const dir = await releaseDirWith({ "expo-token": "t", "GoogleService-Info.plist": "<plist/>" });
  try {
    const state = iosSetup({ releaseDir: dir, easJson: { submit: { production: { ios: {} } } }, env: {} });
    assert.equal(state.ready, false);
    assert.match(state.problems.join(" "), /ascAppId/);
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
});

test("der Build wird nur angestoßen, nicht abgewartet, und geht danach von selbst nach TestFlight", () => {
  const args = easBuildArgs();
  assert.match(args[1], /^eas-cli@\d+$/);
  for (const flag of ["--non-interactive", "--no-wait", "--auto-submit"]) assert.ok(args.includes(flag), flag);
  assert.deepEqual(args.slice(args.indexOf("--platform"), args.indexOf("--platform") + 2), ["--platform", "ios"]);
  assert.deepEqual(args.slice(args.indexOf("--profile"), args.indexOf("--profile") + 2), ["--profile", "production"]);
  assert.ok(!args.includes("--what-to-test"), "ohne Text kein leerer Hinweis");
});

test("öffentliche Beta (#3079): jeder Build geht in die externe Gruppe, mit dem Versionshinweis als „Was testen“", () => {
  assert.deepEqual(easJson.submit.production.ios.groups, ["Öffentliche Beta"]);
  const notes = "Neu in 1.8.1:\n• Etwas Neues";
  const args = easBuildArgs(`  ${notes}\n`);
  assert.deepEqual(args.slice(-2), ["--what-to-test", "Neu in 1.8.1: • Etwas Neues"]);
  assert.ok(!easBuildArgs("   ").includes("--what-to-test"));
});

test("„Was testen“ ist eine Zeile ohne doppelte Anführungszeichen - cmd.exe bricht sonst den Befehl ab (Windows)", () => {
  const text = easBuildArgs('Neu in 1.8.1:\r\n• Liga "Pro" ansehen\n\n• Fehler behoben  \n').at(-1);
  assert.equal(text, "Neu in 1.8.1: • Liga „Pro“ ansehen • Fehler behoben");
  assert.doesNotMatch(text, /[\r\n"]/);
});
