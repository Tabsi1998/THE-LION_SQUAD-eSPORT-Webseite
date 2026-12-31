import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { cp, mkdir, mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";
import releaseVersion from "./release-version.cjs";

// Das Versionsschema der App (#205) und die Prüfungen, die vor einem Release
// laufen. Was hier kaputtgeht, merkt man sonst erst am Handy: eine APK, die
// sich nicht über die installierte App aktualisieren lässt.

const {
  APK_ARCHITECTURES,
  EXPECTED_SIGNER_SHA256,
  PREVIOUS_SIGNER_SHA256,
  aabName,
  apkName,
  changelogSection,
  highestBuild,
  releaseChannel,
  releaseName,
  releaseNotes,
  SERVER_UPLOAD_LIMIT_BYTES,
  gradleTasks,
  releaseTag,
  signerDigest,
  signerName,
  usesDebugCertificate,
  versionProblems,
} = releaseVersion;

// Ausgabe von apksigner für Build 56, dem letzten Release mit dem alten Schlüssel.
const BUILD_56_SIGNATURE = [
  "V2 Signer: certificate DN: CN=THE LION SQUAD - eSPORTS, OU=Verein, O=THE LION SQUAD - eSPORTS, L=Telfs, ST=Tirol, C=AT",
  "V2 Signer: certificate SHA-256 digest: 0c5562d7e2f7d1bc214a3cb4b2ff0020aa0d1e7df46073739a96b8c8bbf197a1",
  "V2 Signer: certificate SHA-1 digest: 84aca40e417cab18d3e218f25b58fcdb04cdc073",
].join("\n");

// Dieselbe Angabe im Format, das apksigner aus den Build-Tools 36 schreibt.
const CURRENT_SIGNATURE = [
  "Signer #1 certificate DN: CN=THE LION SQUAD - eSPORTS, OU=Verein, O=THE LION SQUAD - eSPORTS, L=Telfs, ST=Tirol, C=AT",
  `Signer #1 certificate SHA-256 digest: ${EXPECTED_SIGNER_SHA256}`,
  "Signer #1 certificate SHA-1 digest: e2200d0061bc96eff6f798e84e547dc50f882922",
].join("\n");

test("das Schema nimmt 0.2.0-beta, 1.2.3-beta und 1.2.3", () => {
  for (const version of ["0.2.0-beta", "0.10.1-beta", "1.2.3-beta", "1.2.3", "10.0.0"]) {
    assert.deepEqual(versionProblems(version), [], version);
  }
});

test("vor 1.0.0 gibt es nur Betas, und alte Zählerformen gelten nicht mehr", () => {
  assert.match(versionProblems("0.2.0")[0], /nur Betas/);
  for (const version of ["1.2.3-beta.1", "2.0.0-alpha.1", "v1.2.3", "1.2", "01.2.3", "1.2.3-rc", ""]) {
    assert.equal(versionProblems(version).length, 1, version);
  }
});

test("Kanal, Tag, Release-Name und APK-Name", () => {
  assert.equal(releaseChannel("0.2.0-beta"), "beta");
  assert.equal(releaseChannel("1.0.0"), "stable");
  assert.equal(releaseTag("0.2.0-beta", 57), "mobile-v0.2.0-beta-build57");
  assert.equal(releaseName("0.2.0-beta", 57), "LionsAPP v0.2.0-beta (Build 57)");
  assert.equal(apkName("1.0.0", 80, "abc1234"), "LionsAPP-v1.0.0-build80-abc1234.apk");
  assert.equal(aabName("1.0.0", 80, "abc1234"), "LionsAPP-v1.0.0-build80-abc1234.aab");
});

test("der Build-Zähler kommt aus allen App-Tags, alten und neuen", () => {
  const tags = [
    "archive/2026-09-07/old-system",
    "mobile-v2.0.0-beta.2-build56",
    "mobile-v1.5.0-beta.9-build54",
    "mobile-v1.0.0-beta.1",
  ];
  assert.equal(highestBuild(tags), 56);
  // Nach dem Neustart ist die Version kleiner, der Zähler trotzdem der höchste.
  assert.equal(highestBuild([...tags, "mobile-v0.2.0-beta-build57"]), 57);
  assert.equal(highestBuild([]), 0);
});

test("Signaturangaben werden in beiden Formaten von apksigner gelesen", () => {
  assert.equal(signerDigest(BUILD_56_SIGNATURE), PREVIOUS_SIGNER_SHA256);
  assert.equal(signerDigest(CURRENT_SIGNATURE), EXPECTED_SIGNER_SHA256);
  assert.match(signerName(CURRENT_SIGNATURE), /^CN=THE LION SQUAD - eSPORTS/);
  assert.equal(usesDebugCertificate(BUILD_56_SIGNATURE), false);
  assert.equal(usesDebugCertificate("Signer #1 certificate DN: C=US, O=Android, CN=Android Debug"), true);
  assert.equal(signerDigest("keine Signatur"), null);
});

test("seit Build 57 gilt der neue Schlüssel, eine APK mit dem alten fällt auf", () => {
  // Der Wechsel ist bewusst (#205). Wer ihn rückgängig macht, soll es hier merken.
  assert.notEqual(EXPECTED_SIGNER_SHA256, PREVIOUS_SIGNER_SHA256);
  assert.notEqual(signerDigest(BUILD_56_SIGNATURE), EXPECTED_SIGNER_SHA256);
});

test("der Changelog-Abschnitt gehört genau zu seiner Version", () => {
  const changelog = [
    "# Changelog",
    "",
    "## 1.2.3 - 2027-01-02",
    "",
    "- Release",
    "",
    "## 1.2.3-beta - 2026-12-01",
    "",
    "- Beta",
  ].join("\n");
  assert.equal(changelogSection(changelog, "1.2.3"), "- Release");
  assert.equal(changelogSection(changelog, "1.2.3-beta"), "- Beta");
  assert.equal(changelogSection(changelog, "9.9.9"), null);
});

test("die Release-Notizen nennen Build, Prüfsumme, Zertifikat und Änderungen", () => {
  const notes = releaseNotes({
    version: "0.2.0-beta",
    versionCode: 57,
    apk: "LionsAPP-v0.2.0-beta-build57-abc1234.apk",
    sha256: "f".repeat(64),
    signatureText: CURRENT_SIGNATURE,
    changelog: "## 0.2.0-beta - 2026-09-15\n\n- Sticker im Chat\n",
  });
  assert.match(notes, /\| Android-Build \| 57 \|/);
  assert.match(notes, new RegExp(EXPECTED_SIGNER_SHA256));
  assert.match(notes, /- Sticker im Chat/);
  assert.doesNotMatch(notes, /undefined|null/);
});

test("die Release-Notizen bringen den Versionshinweis für Google Play zum Kopieren, vor der Installation", () => {
  const playNotes = "Neu in 1.7.1:\n• Weiterkommen in vier Modi\n• Fast Lap: Versuche und Gäste";
  const notes = releaseNotes({
    version: "1.7.1",
    versionCode: 95,
    apk: "LionsAPP-v1.7.1-build95-abc1234.apk",
    sha256: "f".repeat(64),
    signatureText: CURRENT_SIGNATURE,
    changelog: "## 1.7.1 - 2026-10-19\n\n- Turnierbaum\n",
    playNotes,
  });
  const fence = "```";
  const block = `## Versionshinweis für Google Play (zum Kopieren, ${playNotes.length} von 500 Zeichen)\n\n${fence}text\n${playNotes}\n${fence}\n\n## Installation`;
  assert.ok(notes.includes(block), notes);
  assert.ok(notes.indexOf("## Änderungen") < notes.indexOf("## Versionshinweis für Google Play"));
});

test("die App im Repo erfüllt das Schema und zählt über Build 56 hinaus", async () => {
  const pkg = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
  const app = JSON.parse(await readFile(new URL("../app.json", import.meta.url), "utf8"));
  assert.deepEqual(versionProblems(pkg.version), []);
  // Build 56 war das letzte Release vor dem Neustart bei 0.x (mobile-v2.0.0-beta.2-build56).
  assert.ok(app.expo.android.versionCode > 56, `versionCode ${app.expo.android.versionCode}`);
});

// Töne der Saison-Deko (#772): expo-audio trägt ohne Optionen RECORD_AUDIO, die Mikrofon-Frage unter iOS und einen
// Dienst für Wiedergabe im Hintergrund ein (FOREGROUND_SERVICE_MEDIA_PLAYBACK). Die App spielt nur kurze Laute nach
// einem Antippen - Google Play verlangt für jede dieser Berechtigungen eine Erklärung, also kommen sie nicht hinein.
test("expo-audio ohne Mikrofon und ohne Wiedergabe im Hintergrund", async () => {
  const app = JSON.parse(await readFile(new URL("../app.json", import.meta.url), "utf8"));
  const entry = app.expo.plugins.find((plugin) => (Array.isArray(plugin) ? plugin[0] : plugin) === "expo-audio");
  assert.ok(Array.isArray(entry), "expo-audio braucht seine Optionen - ohne sie kommen Mikrofon und Hintergrund-Dienst hinein");
  assert.deepEqual(entry[1], { microphonePermission: false, recordAudioAndroid: false, enableBackgroundPlayback: false, enableBackgroundRecording: false });
  assert.ok(!app.expo.android.permissions.some((permission) => /RECORD_AUDIO|FOREGROUND_SERVICE/.test(permission)));
});

// Build 83: die APK mit allen vier Prozessor-Arten war 105 MB groß, Cloudflare vor dem Vereinsserver nimmt
// höchstens 100 MB je Anfrage (HTTP 413). Ohne die beiden Emulator-Arten waren es 59 MB.
test("die APK nur für ARM-Handys, das App-Bundle für Google Play mit allen Arten", () => {
  assert.deepEqual([...APK_ARCHITECTURES], ["armeabi-v7a", "arm64-v8a"]);
  const tasks = gradleTasks();
  assert.deepEqual(tasks.apk, ["assembleRelease", "--no-daemon", "-PreactNativeArchitectures=armeabi-v7a,arm64-v8a"]);
  assert.deepEqual(tasks.bundle, ["bundleRelease", "--no-daemon"]);
  assert.ok(!tasks.bundle.some((arg) => arg.startsWith("-PreactNativeArchitectures")));
  assert.equal(SERVER_UPLOAD_LIMIT_BYTES, 100 * 1024 * 1024);
});

test("der Preflight besteht für den Stand im Repo und lehnt einen falschen Tag ab", () => {
  const preflight = fileURLToPath(new URL("./release-preflight.cjs", import.meta.url));
  const onBranch = spawnSync(process.execPath, [preflight], {
    encoding: "utf8",
    env: { ...process.env, GITHUB_REF_TYPE: "branch", GITHUB_REF_NAME: "main" },
  });
  assert.equal(onBranch.status, 0, onBranch.stderr);

  const wrongTag = spawnSync(process.execPath, [preflight], {
    encoding: "utf8",
    env: { ...process.env, GITHUB_REF_TYPE: "tag", GITHUB_REF_NAME: "mobile-v9.9.9-build1" },
  });
  assert.equal(wrongTag.status, 1);
  assert.match(wrongTag.stderr, /mobile-v9\.9\.9-build1/);
});

// Versionshinweis für Google Play (19.10.2026): der Preflight läuft vor jedem Build und bricht ab, wenn PLAY_NOTES.md
// für die Version fehlt oder nicht passt. Geprüft an einer Kopie der App-Dateien, damit das Repo unberührt bleibt.
async function preflightWithPlayNotes(playNotes) {
  const mobile = fileURLToPath(new URL("..", import.meta.url));
  const dir = await mkdtemp(path.join(os.tmpdir(), "lionsapp-preflight-"));
  try {
    await mkdir(path.join(dir, "scripts"));
    await mkdir(path.join(dir, "src"));
    for (const file of ["package.json", "package-lock.json", "app.json", "CHANGELOG.md", "RELEASES.md", "src/whatsnew.json"]) {
      await cp(path.join(mobile, file), path.join(dir, file));
    }
    for (const file of ["release-preflight.cjs", "release-version.cjs", "whats-new.cjs", "play-notes.cjs", "play-publish.cjs", "native-modules.cjs"]) {
      await cp(path.join(mobile, "scripts", file), path.join(dir, "scripts", file));
    }
    if (playNotes !== null) await writeFile(path.join(dir, "PLAY_NOTES.md"), playNotes);
    return spawnSync(process.execPath, [path.join(dir, "scripts", "release-preflight.cjs")], {
      encoding: "utf8",
      env: { ...process.env, GITHUB_REF_TYPE: "branch", GITHUB_REF_NAME: "main" },
    });
  } finally {
    await rm(dir, { recursive: true, force: true });
  }
}

test("der Preflight bricht ab, wenn der Versionshinweis für Google Play fehlt oder zu lang ist", async () => {
  const pkg = JSON.parse(await readFile(new URL("../package.json", import.meta.url), "utf8"));
  const valid = `## ${pkg.version}\n\nNeu in ${pkg.version}:\n• Etwas Neues\n`;
  const ok = await preflightWithPlayNotes(valid);
  assert.equal(ok.status, 0, ok.stderr);

  const missing = await preflightWithPlayNotes(null);
  assert.equal(missing.status, 1);
  assert.ok(missing.stderr.includes(`PLAY_NOTES.md: Abschnitt „## ${pkg.version}“`), missing.stderr);

  const tooLong = await preflightWithPlayNotes(`## ${pkg.version}\n\nNeu in ${pkg.version}:\n• ${"x".repeat(500)}\n`);
  assert.equal(tooLong.status, 1);
  assert.match(tooLong.stderr, /höchstens 500/);
});
