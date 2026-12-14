// #2990: Config-Plugin für die Play-Hinweise zur randlosen Anzeige.
const plugin = require("../../plugins/withEdgeToEdge.js");
const { expo } = require("../../app.json");

const MAIN_ACTIVITY = `package at.lionsquad.app
import expo.modules.splashscreen.SplashScreenManager

import com.facebook.react.ReactActivity

class MainActivity : ReactActivity() {
  override fun onCreate(savedInstanceState: Bundle?) {
    SplashScreenManager.registerOnActivity(this)
    super.onCreate(null)
  }
}
`;

const BUILD_GRADLE = `android {
    namespace 'at.lionsquad.app'
}

dependencies {
    implementation("com.facebook.react:react-android")
}
`;

test("enableEdgeToEdge steht vor super.onCreate, der Import nach der package-Zeile", () => {
  const result: string = plugin.addEdgeToEdgeCall(MAIN_ACTIVITY);
  const lines = result.split("\n");
  expect(lines[1]).toBe("import androidx.activity.enableEdgeToEdge");
  const call = lines.findIndex((line) => line.trim() === "enableEdgeToEdge()");
  const superCall = lines.findIndex((line) => line.includes("super.onCreate("));
  expect(call).toBeGreaterThan(lines.findIndex((line) => line.includes("SplashScreenManager.registerOnActivity")));
  expect(call).toBeLessThan(superCall);
});

test("zweimal angewendet bleibt MainActivity gleich", () => {
  const once: string = plugin.addEdgeToEdgeCall(MAIN_ACTIVITY);
  expect(plugin.addEdgeToEdgeCall(once)).toBe(once);
  expect(once.match(/enableEdgeToEdge\(\)/g)).toHaveLength(1);
});

test("ohne super.onCreate bricht das Plugin laut ab statt still nichts zu tun", () => {
  expect(() => plugin.addEdgeToEdgeCall("package at.lionsquad.app\nclass MainActivity\n")).toThrow(/super\.onCreate/);
});

test("Material Components kommt mindestens in 1.14.0 in die App", () => {
  const result: string = plugin.addMaterialDependency(BUILD_GRADLE);
  expect(plugin.MATERIAL_VERSION).toBe("1.14.0");
  expect(result).toMatch(/dependencies \{\n[^\n]*\n {4}implementation\("com\.google\.android\.material:material:1\.14\.0"\)/);
  expect(plugin.addMaterialDependency(result)).toBe(result);
});

test("app.json bindet das Plugin ein", () => {
  expect(expo.plugins).toContain("./plugins/withEdgeToEdge.js");
});
