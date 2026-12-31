const fs = require("fs");
const path = require("path");

// Eigene Expo-Module (#1013): expo-module.config.json nennt Kotlin-Klassen, die Autolinking beim Prebuild
// einbindet. Fehlt die Klasse oder build.gradle, baut der Release still ohne Modul - requireOptionalNativeModule
// liefert dann null, und die Funktion fehlt in der APK, obwohl JS-Export und Tests grün sind.
// Grenze: Gesucht wird nur <Klasse>.kt unter android/src/main/java. Eine .java-Klasse oder src/main/kotlin
// würde als fehlend gemeldet - für die eigenen Module reicht das, bei Bedarf hier erweitern. Ob der Code
// kompiliert, prüft das nicht; das zeigt erst der Gradle-Build.
function nativeModuleProblems(root) {
  const problems = [];
  const modulesDir = path.join(root, "modules");
  if (!fs.existsSync(modulesDir)) return problems;
  for (const name of fs.readdirSync(modulesDir).sort()) {
    const configPath = path.join(modulesDir, name, "expo-module.config.json");
    if (!fs.existsSync(configPath)) continue;
    const config = JSON.parse(fs.readFileSync(configPath, "utf8"));
    const classes = config.android?.modules || [];
    if (!(config.platforms || []).includes("android") || classes.length === 0) continue;
    const androidDir = path.join(modulesDir, name, "android");
    if (!fs.existsSync(path.join(androidDir, "build.gradle"))) {
      problems.push(`modules/${name}/android/build.gradle is missing - autolinking would skip the native module`);
    }
    for (const fullName of classes) {
      const parts = fullName.split(".");
      const className = parts.pop();
      const packageName = parts.join(".");
      const relative = path.join("android", "src", "main", "java", ...parts, `${className}.kt`);
      const source = path.join(modulesDir, name, relative);
      if (!fs.existsSync(source)) {
        problems.push(`modules/${name}/${relative.split(path.sep).join("/")} is missing for ${fullName}`);
        continue;
      }
      const text = fs.readFileSync(source, "utf8");
      // Namen aus der Konfiguration nicht in einen RegExp einbauen, sondern die deklarierten Namen auslesen
      // und vergleichen - so kann kein Zeichen aus der Konfiguration das Muster verändern.
      const declaredPackages = [...text.matchAll(/^package ([\w.]+)\s*$/gm)].map((match) => match[1]);
      if (!declaredPackages.includes(packageName)) {
        problems.push(`${fullName}: source file does not declare package ${packageName}`);
      }
      const moduleClasses = [...text.matchAll(/\bclass (\w+)\s*:\s*Module\(\)/g)].map((match) => match[1]);
      if (!moduleClasses.includes(className)) {
        problems.push(`${fullName}: source file does not declare class ${className} : Module()`);
      }
    }
  }
  return problems;
}

module.exports = { nativeModuleProblems };
