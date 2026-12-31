// #2647: Die Firebase-Datei für iOS kommt in der Expo-Cloud über eine Datei-Variable, sonst gilt der Pfad aus app.json.
const appConfig = require("../../app.config.js") as (input: { config: Record<string, any> }) => Record<string, any>;
const { expo } = require("../../app.json");

const saved = process.env.GOOGLE_SERVICES_INFO_PLIST;
afterEach(() => {
  if (saved === undefined) delete process.env.GOOGLE_SERVICES_INFO_PLIST;
  else process.env.GOOGLE_SERVICES_INFO_PLIST = saved;
});

test("ohne Variable bleibt app.json unverändert", () => {
  delete process.env.GOOGLE_SERVICES_INFO_PLIST;
  expect(appConfig({ config: expo })).toBe(expo);
  expect(expo.ios.googleServicesFile).toBe("./GoogleService-Info.plist");
});

test("mit Variable zeigt nur der iOS-Pfad auf die Datei der Expo-Cloud", () => {
  process.env.GOOGLE_SERVICES_INFO_PLIST = " /home/expo/workingdir/GoogleService-Info.plist ";
  const result = appConfig({ config: expo });
  expect(result.ios.googleServicesFile).toBe("/home/expo/workingdir/GoogleService-Info.plist");
  expect(result.ios.bundleIdentifier).toBe("at.lionsquad.app");
  expect(result.android).toBe(expo.android);
  expect(expo.ios.googleServicesFile).toBe("./GoogleService-Info.plist");
});

test("iOS: Universal Links, Passkeys, Exportangabe und Datenschutz-Manifest stehen in app.json", () => {
  expect(expo.ios.associatedDomains).toEqual(expect.arrayContaining(["applinks:lionsquad.at", "webcredentials:lionsquad.at"]));
  expect(expo.ios.infoPlist.ITSAppUsesNonExemptEncryption).toBe(false);
  expect(expo.ios.privacyManifests.NSPrivacyTracking).toBe(false);
  for (const entry of expo.ios.privacyManifests.NSPrivacyAccessedAPITypes) expect(entry.NSPrivacyAccessedAPITypeReasons.length).toBeGreaterThan(0);
  for (const entry of expo.ios.privacyManifests.NSPrivacyCollectedDataTypes) expect(entry.NSPrivacyCollectedDataTypeTracking).toBe(false);
  // Geburtsdatum (#3109): in beiden Stores angegeben, also auch im Manifest – Apple „Sonstige Daten“, mit Identität verknüpft.
  const other = expo.ios.privacyManifests.NSPrivacyCollectedDataTypes.find((entry: { NSPrivacyCollectedDataType: string }) => entry.NSPrivacyCollectedDataType === "NSPrivacyCollectedDataTypeOtherDataTypes");
  expect(other).toEqual({
    NSPrivacyCollectedDataType: "NSPrivacyCollectedDataTypeOtherDataTypes",
    NSPrivacyCollectedDataTypeLinked: true,
    NSPrivacyCollectedDataTypeTracking: false,
    NSPrivacyCollectedDataTypePurposes: ["NSPrivacyCollectedDataTypePurposeAppFunctionality"],
  });
});

// #1014: Ohne diese Angaben zeigt Android 13 keine Push-Frage oder die APK hat kein FCM. Die Push-Datei selbst liegt nie
// im Repo - release-local.cjs legt sie beim Bauen dazu und prüft dabei das Paket at.lionsquad.app.
test("Android: Paket, Firebase-Datei, Push-Erlaubnis und expo-notifications stehen in app.json", () => {
  expect(expo.android.package).toBe("at.lionsquad.app");
  expect(expo.android.googleServicesFile).toBe("./google-services.json");
  expect(expo.android.permissions).toContain("android.permission.POST_NOTIFICATIONS");
  const plugins = expo.plugins.map((plugin: string | [string, unknown]) => (Array.isArray(plugin) ? plugin[0] : plugin));
  expect(plugins).toEqual(expect.arrayContaining(["expo-notifications", "@react-native-firebase/app"]));
});
