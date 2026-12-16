// #917 und #2991: Config-Plugin für R8 im Release-Build.
const plugin = require("../../plugins/withReleaseOptimization.js");

const RELEASE_BLOCK = `        release {
            minifyEnabled enableMinifyInReleaseBuilds
            proguardFiles getDefaultProguardFile("proguard-android.txt"), "proguard-rules.pro"
        }
`;

test("Verkleinern, Resource Shrinking und optimiertes Resource Shrinking sind an", () => {
  const properties = [{ type: "property", key: "android.enableMinifyInReleaseBuilds", value: "false" }];
  const result = plugin.applySettings(properties);
  const value = (key: string) => result.find((item: { key: string }) => item.key === key)?.value;
  expect(value("android.enableMinifyInReleaseBuilds")).toBe("true");
  expect(value("android.enableShrinkResourcesInReleaseBuilds")).toBe("true");
  expect(value("android.r8.optimizedResourceShrinking")).toBe("true");
  expect(result.filter((item: { key: string }) => item.key === "android.enableMinifyInReleaseBuilds")).toHaveLength(1);
});

test("der Release-Build nimmt die ProGuard-Grundregeln mit Optimierung", () => {
  const result: string = plugin.useOptimizeRules(RELEASE_BLOCK);
  expect(result).toContain('getDefaultProguardFile("proguard-android-optimize.txt"), "proguard-rules.pro"');
  expect(result).not.toContain('"proguard-android.txt"');
  expect(plugin.useOptimizeRules(result)).toBe(result);
});

test("ändert Expo die Vorlage, bricht das Plugin laut ab", () => {
  expect(() => plugin.useOptimizeRules("release { minifyEnabled true }")).toThrow(/proguard-android\.txt/);
});
