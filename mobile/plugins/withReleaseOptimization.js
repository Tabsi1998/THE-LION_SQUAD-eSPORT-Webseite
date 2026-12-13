// Play-Hinweis „DEX-Codeoptimierung“ (#917): Google wertet ab, wenn der Release-Build nicht verkleinert und
// verschleiert ist (unter 25 % kann es Sichtbarkeit und Veröffentlichung kosten, Frist Februar 2027). Expos
// Android-Vorlage liest dafür zwei Gradle-Schalter; dieses Plugin setzt sie bei `expo prebuild`. R8 wirft
// ungenutzten Code hinaus und kürzt Namen, „shrinkResources“ ungenutzte Ressourcen. Debug-Builds bleiben gleich.
//
// Seit #2991 auch die zwei Hinweise „Optimierung ist nicht aktiviert“ und „Optimiertes Resource Shrinking ist
// nicht aktiviert“: Die Vorlage nimmt `proguard-android.txt`, das R8s Optimierung abschaltet (`-dontoptimize`);
// `proguard-android-optimize.txt` lässt sie an. `android.r8.optimizedResourceShrinking` wirft Ressourcen auch
// danach hinaus, ob der Code sie wirklich erreicht – unter AGP 8 noch nicht Standard, ab AGP 9 schon.
//
// Die Zuordnung der gekürzten Namen (mapping.txt) legt das Release-Skript neben das Bundle und lädt sie mit ihm
// zu Google, damit Abstürze in der Play Console lesbar bleiben; Crashlytics bekommt sie über sein Gradle-Plugin.
const { withAppBuildGradle, withGradleProperties } = require("expo/config-plugins");

const SETTINGS = {
  "android.enableMinifyInReleaseBuilds": "true",
  "android.enableShrinkResourcesInReleaseBuilds": "true",
  "android.r8.optimizedResourceShrinking": "true",
};

const PLAIN_RULES = 'getDefaultProguardFile("proguard-android.txt")';
const OPTIMIZE_RULES = 'getDefaultProguardFile("proguard-android-optimize.txt")';

function applySettings(properties) {
  for (const [key, value] of Object.entries(SETTINGS)) {
    const existing = properties.find((item) => item.type === "property" && item.key === key);
    if (existing) existing.value = value;
    else properties.push({ type: "property", key, value });
  }
  return properties;
}

function useOptimizeRules(buildGradle) {
  if (buildGradle.includes(OPTIMIZE_RULES)) return buildGradle;
  if (!buildGradle.includes(PLAIN_RULES)) {
    throw new Error("withReleaseOptimization: proguard-android.txt in app/build.gradle nicht gefunden");
  }
  return buildGradle.split(PLAIN_RULES).join(OPTIMIZE_RULES);
}

function withReleaseOptimization(config) {
  config = withGradleProperties(config, (modConfig) => {
    modConfig.modResults = applySettings(modConfig.modResults);
    return modConfig;
  });
  return withAppBuildGradle(config, (modConfig) => {
    modConfig.modResults.contents = useOptimizeRules(modConfig.modResults.contents);
    return modConfig;
  });
}

module.exports = withReleaseOptimization;
module.exports.applySettings = applySettings;
module.exports.useOptimizeRules = useOptimizeRules;
module.exports.SETTINGS = SETTINGS;
