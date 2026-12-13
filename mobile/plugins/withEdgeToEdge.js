// Play-Hinweise zur randlosen Anzeige (#2990, Folge von #917).
//
// 1. Die App läuft schon randlos: React Native 0.86 schaltet es mit `edgeToEdgeEnabled` selbst ein, aber mit
//    eigenem Code. Google erkennt nur den androidx-Aufruf `enableEdgeToEdge()` und meldet sonst, die randlose
//    Anzeige komme womöglich nicht bei allen an. Das Plugin ruft ihn in `MainActivity.onCreate` vor
//    `super.onCreate` auf; React Native setzt danach seine Leistenfarben wie bisher, das Bild bleibt gleich.
// 2. `Window.setStatusBarColor` gibt es ab Android 15 nicht mehr. Material Components (über react-native-screens
//    und Expo in 1.13.0) ruft es in `BottomSheetDialog.onCreate` auf; ab 1.14.0 nur noch unter Android 15.
//    Gradle nimmt bei mehreren Angaben die höchste Version, deshalb reicht die Abhängigkeit in der App.
//
// Beides wirkt bei `expo prebuild`; der erzeugte Ordner android/ wird nie von Hand geändert.
const { withAppBuildGradle, withMainActivity } = require("expo/config-plugins");
const { mergeContents } = require("@expo/config-plugins/build/utils/generateCode");

const MATERIAL_VERSION = "1.14.0";
const MATERIAL_DEPENDENCY = `implementation("com.google.android.material:material:${MATERIAL_VERSION}")`;
const EDGE_TO_EDGE_IMPORT = "import androidx.activity.enableEdgeToEdge";

function addEdgeToEdgeCall(source) {
  let src = source;
  if (!src.includes(EDGE_TO_EDGE_IMPORT)) {
    src = src.replace(/^(package [^\n]+\n)/, `$1${EDGE_TO_EDGE_IMPORT}\n`);
    if (!src.includes(EDGE_TO_EDGE_IMPORT)) throw new Error("withEdgeToEdge: package-Zeile in MainActivity.kt fehlt");
  }
  if (!/super\.onCreate\(/.test(src)) throw new Error("withEdgeToEdge: super.onCreate in MainActivity.kt nicht gefunden");
  const merged = mergeContents({
    tag: "lionsapp-edge-to-edge",
    src,
    newSrc: "    enableEdgeToEdge()",
    anchor: /super\.onCreate\(/,
    offset: 0,
    comment: "//",
  });
  return merged.contents;
}

function addMaterialDependency(source) {
  if (!/^dependencies\s*\{/m.test(source)) {
    throw new Error("withEdgeToEdge: dependencies-Block in app/build.gradle nicht gefunden");
  }
  const merged = mergeContents({
    tag: "lionsapp-material",
    src: source,
    newSrc: `    ${MATERIAL_DEPENDENCY}`,
    anchor: /^dependencies\s*\{/m,
    offset: 1,
    comment: "//",
  });
  return merged.contents;
}

function withEdgeToEdge(config) {
  config = withMainActivity(config, (modConfig) => {
    if (modConfig.modResults.language !== "kt") {
      throw new Error("withEdgeToEdge: MainActivity muss Kotlin sein");
    }
    modConfig.modResults.contents = addEdgeToEdgeCall(modConfig.modResults.contents);
    return modConfig;
  });
  return withAppBuildGradle(config, (modConfig) => {
    modConfig.modResults.contents = addMaterialDependency(modConfig.modResults.contents);
    return modConfig;
  });
}

module.exports = withEdgeToEdge;
module.exports.addEdgeToEdgeCall = addEdgeToEdgeCall;
module.exports.addMaterialDependency = addMaterialDependency;
module.exports.MATERIAL_VERSION = MATERIAL_VERSION;
