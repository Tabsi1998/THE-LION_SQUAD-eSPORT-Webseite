/*
 * iOS-Build in der Expo-Cloud und Upload nach TestFlight (#3071), als Schritt von release-local.cjs.
 *
 * Ein iOS-Build braucht macOS mit Xcode; gebaut wird darum mit EAS Build. Das Skript stößt den Build nur an
 * (--no-wait) und meldet ihn mit --auto-submit gleich für TestFlight an: Ist der Build fertig, lädt EAS ihn nach
 * App Store Connect. Für alle veröffentlichen bleibt beim Betreiber.
 *
 * Öffentliche Beta (#3079): eas.json weist jeden Build der externen TestFlight-Gruppe „Öffentliche Beta“ zu (öffentlicher
 * Link für alle). Externe Gruppen verlangen einen Hinweis „Was testen“ - dafür geht der Versionshinweis aus
 * PLAY_NOTES.md mit.
 *
 * Alles Geheime liegt im Release-Ordner (.lionsapp-release) und geht nur als Umgebungsvariable an eas-cli:
 *   expo-token                    Zugang zur Expo-Organisation (oder EXPO_TOKEN)
 *   AuthKey_<Key-ID>.p8           App-Store-Connect-API-Schlüssel; Key-, Issuer- und Team-ID stehen in eas.json
 *   GoogleService-Info.plist      nur, damit eas-cli die App-Konfiguration lokal lesen kann; in der Cloud kommt sie
 *                                 aus der Datei-Variable GOOGLE_SERVICES_INFO_PLIST
 * Fehlt etwas, wird iOS übersprungen - Android ist davon nie betroffen.
 */
const fs = require("fs");
const path = require("path");

// Hauptversion fest, damit ein neues eas-cli das Release nicht unbemerkt anders baut.
const EAS_CLI = "eas-cli@28";
const PROFILE = "production";

function readTrimmed(file) {
  try {
    return fs.readFileSync(file, "utf8").trim();
  } catch (error) {
    if (error.code === "ENOENT" || error.code === "ENOTDIR") return "";
    throw error;
  }
}

/**
 * Prüft, ob der iOS-Schritt laufen kann, und stellt die Umgebung für eas-cli zusammen.
 * Gibt nie den Inhalt einer Datei aus; `problems` nennt nur, was fehlt.
 */
function iosSetup({ releaseDir, easJson, env = process.env }) {
  const problems = [];
  const submit = easJson?.submit?.[PROFILE]?.ios || {};
  const { ascAppId, appleTeamId, ascApiKeyId, ascApiKeyIssuerId } = submit;
  if (!ascAppId || !appleTeamId || !ascApiKeyId || !ascApiKeyIssuerId) {
    problems.push(`eas.json: submit.${PROFILE}.ios braucht ascAppId, appleTeamId, ascApiKeyId und ascApiKeyIssuerId.`);
  }
  const token = String(env.EXPO_TOKEN || "").trim() || readTrimmed(path.join(releaseDir, "expo-token"));
  if (!token) problems.push(`Expo-Zugang fehlt: ${path.join(releaseDir, "expo-token")} oder EXPO_TOKEN.`);
  const keyPath = path.join(releaseDir, `AuthKey_${ascApiKeyId || "<Key-ID>"}.p8`);
  if (!ascApiKeyId || !fs.existsSync(keyPath)) problems.push(`App-Store-Connect-Schlüssel fehlt: ${keyPath}.`);
  const plist = path.join(releaseDir, "GoogleService-Info.plist");
  if (!fs.existsSync(plist)) problems.push(`Firebase für iOS fehlt: ${plist}.`);

  return {
    ready: problems.length === 0,
    problems,
    env: problems.length
      ? {}
      : {
          EXPO_TOKEN: token,
          EXPO_ASC_API_KEY_PATH: keyPath,
          EXPO_ASC_KEY_ID: ascApiKeyId,
          EXPO_ASC_ISSUER_ID: ascApiKeyIssuerId,
          EXPO_APPLE_TEAM_ID: appleTeamId,
          EXPO_APPLE_TEAM_TYPE: "COMPANY_OR_ORGANIZATION",
          GOOGLE_SERVICES_INFO_PLIST: plist,
          EXPO_NO_TELEMETRY: "1",
        },
  };
}

/**
 * „Was testen“ als eine Zeile: Unter Windows läuft der Aufruf über cmd.exe, das den Befehl an einem Zeilenumbruch
 * abschneidet und an doppelten Anführungszeichen die Quotierung verliert. Darum Zeilen mit Leerzeichen verbinden und
 * "…" durch deutsche Anführungszeichen ersetzen.
 */
function oneLine(text) {
  const lines = String(text || "").split(/\r?\n|\r/).map((line) => line.trim()).filter(Boolean);
  let open = true;
  return lines.join(" ").replace(/"/g, () => ((open = !open) ? "“" : "„"));
}

/**
 * „Was testen“ in einer Zeile, zum Einfügen in App Store Connect (#3079). EAS nimmt den Text nur im Enterprise-Plan
 * an (`changelog`), sonst lehnt es das Einreichen ab (#3154) - darum gibt das Skript ihn nur aus.
 */
function whatToTestLine(text) {
  return oneLine(text);
}

/** Der Aufruf für npx: Build anstoßen, nicht warten, danach automatisch nach TestFlight. */
function easBuildArgs() {
  return ["--yes", EAS_CLI, "build", "--platform", "ios", "--profile", PROFILE, "--non-interactive", "--no-wait", "--auto-submit"];
}

module.exports = { EAS_CLI, PROFILE, easBuildArgs, iosSetup, whatToTestLine };
