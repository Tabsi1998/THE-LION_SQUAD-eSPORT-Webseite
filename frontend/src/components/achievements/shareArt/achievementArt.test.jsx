import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { artPlan } from "./markup";

// Erfolge neu, Stufe 5 (#2743): Wächter für die Medaillen im Teilen-Bild. Der Server zeichnet mit den Bildern unter
// backend/assets/achievement_art - sie müssen zu den Bausteinen hier passen. Ändert sich eine Medaille, ein Motiv, eine
// Szene, ein Wappen oder die CSS, ändert sich der Fingerabdruck: dann neu rendern und Bilder samt Manifest einchecken.
// Ablauf: docs/entwicklung/erfolge-teilen-bild.md.

const ART = path.resolve(process.cwd(), "../backend/assets/achievement_art");
const HINT = "Medaillen fürs Teilen-Bild veraltet - im Ordner frontend `PYTHON=<backend-venv>/python yarn render:achievement-art` "
  + "ausführen (docs/entwicklung/erfolge-teilen-bild.md)";

describe("Medaillen fürs Teilen-Bild (#2743)", () => {
  it("das Manifest im Backend passt zu den Bausteinen", async () => {
    const committed = JSON.parse(readFileSync(path.join(ART, "manifest.json"), "utf8"));
    const { manifest } = await artPlan();
    expect(committed, HINT).toEqual(manifest);
  });

  it("jedes Bild aus dem Plan liegt im Backend", async () => {
    const { jobs } = await artPlan();
    const missing = jobs.filter((job) => !existsSync(path.join(ART, job.file))).map((job) => job.file);
    expect(missing, HINT).toEqual([]);
  });

  it("jede Szene und jedes Wappen hat sein Bild - nur nach der neutralen Kennung benannt", async () => {
    const { manifest } = await artPlan();
    const scenes = Object.entries(manifest.scenes);
    expect(scenes.filter(([, s]) => s.kind === "secret")).toHaveLength(15);
    expect(scenes.filter(([, s]) => s.kind === "legendary")).toHaveLength(18);
    for (const [id, scene] of scenes) {
      expect(id).toMatch(/^s[0-9a-f]{6}$/);
      expect(scene.file).toMatch(new RegExp(`^(scene|legend)/${id}\\.webp$`));
    }
  });
});
