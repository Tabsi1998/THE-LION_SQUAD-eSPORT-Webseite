import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { Badge } from "../Badge";
import { ALIASES, BADGE_ART_KEYS, resolveArt } from "../badgeArt";
import { MATERIAL_LOOKS, MEDAL_TONES } from "../materials";
import { loadScene, sceneIds } from "../scenes/registry";
import { ACHIEVEMENT_ICON_NAMES } from "@/components/tls/AchievementIcon";

// Erfolge neu, Stufe 5 (#2743): die Medaillen fürs Teilen-Bild. Der Server zeichnet das Bild mit Pillow und kann kein SVG -
// darum rendert scripts/render-achievement-art.mjs jede Medaille, jedes Wappen und jede Szene einmal mit genau diesen
// Bausteinen (Badge.jsx, dieselbe CSS wie im Web) im Browser zu WebP. Die Bilder liegen nur im Backend
// (backend/assets/achievement_art, nie unter einer öffentlichen Adresse); diese Datei importiert die Website nicht, sie
// landet also in keinem Bündel. Holz bis Diamant kommen in Ebenen (unter dem Motiv, Motiv, darüber), weil jedes Motiv auf
// jedes Material passt; Szenen und Wappen kommen ganz. Das Band eines Wappens mit Jahreszahl schreibt der Server selbst.
//
// Wächter: achievementArt.test.jsx vergleicht diesen Plan mit backend/assets/achievement_art/manifest.json - ändert sich
// eine Medaille, ein Motiv, eine Szene oder die CSS, schlägt er an, bis die Bilder neu gerendert sind.

/** Erhöhen, wenn sich am Rendern selbst etwas ändert (Ebenen, Größe, Schrift) - dann ist jedes Bild neu. */
export const RENDER_VERSION = 2;
/** WebP (#2743): Medaillen, Wappen und Szenen verlustbehaftet mit voller Alpha-Qualität, die weißen Motive verlustfrei. */
export const WEBP_QUALITY = 0.92;
/** Medaille in Pixeln; die Leinwand drumherum hat Platz für Schein, Flammen und Strahlen. */
export const MEDAL_PX = 420;
export const CANVAS_PX = 560;

export const COIN_MATERIALS = ["wood", "iron", "bronze", "silver", "gold", "platinum"];
export const MEDAL_MATERIALS = [...COIN_MATERIALS, "diamond"];
// Ein Motiv, das sicher existiert - in den Ebenen unter und über dem Motiv ist es ohnehin ausgeblendet.
const BASE_ART = BADGE_ART_KEYS[0];
// Kein Motiv und kein Alias - damit zeichnet die Medaille das Lucide-Symbol der Stufe.
const NO_ART = "__icon__";
const YEAR_PROBE = "1111";
const AWARD_YEAR_PROBE = "2222";

/** Die CSS der Medaillen wie im Web. Node liest sie direkt - Vitest liefert CSS-Importe (auch ?raw) leer. */
export function normalizedCss() {
  const read = (file) => readFileSync(new URL(file, import.meta.url), "utf8");
  return `${read("../badge.css")}\n${read("../scenes/scenes.css")}`.replace(/\r\n/g, "\n");
}

function digest(...parts) {
  const hash = createHash("sha256");
  for (const part of parts) hash.update(String(part)).update("\u0000");
  return hash.digest("hex").slice(0, 24);
}

function medal(props) {
  return renderToStaticMarkup(<Badge size={MEDAL_PX} {...props} />);
}

/** Die Attribute des <text> im Band (Lage, Größe, Abstand, Farbe) - der Server schreibt die Jahreszahl damit selbst. */
function markText(markup) {
  const tag = markup.match(/<text\b[^>]*>/);
  if (!tag) return null;
  const attr = (name) => tag[0].match(new RegExp(`\\s${name}="([^"]*)"`))?.[1];
  const number = (name, fallback) => (attr(name) != null ? Number(attr(name)) : fallback);
  return {
    x: number("x", 50), y: number("y", 50), size: number("font-size", 6), spacing: number("letter-spacing", 0),
    fill: attr("fill") || "#ffffff", anchor: attr("text-anchor") || "middle",
  };
}

/** Hängt die Jahreszahl im Band vom Jahr der Saison (`year`) oder vom Jahr der Vergabe (`award_year`) ab? */
function markOf(crest) {
  const { Mark } = crest;
  const probe = renderToStaticMarkup(<svg><Mark year={YEAR_PROBE} awardYear={AWARD_YEAR_PROBE} /></svg>);
  const kind = probe.includes(YEAR_PROBE) ? "year" : probe.includes(AWARD_YEAR_PROBE) ? "award_year" : null;
  return kind ? { kind, ...markText(probe) } : null;
}

/**
 * Der ganze Plan: jedes Bild mit seiner Ebene, seinem Markup und einem Fingerabdruck, dazu das Manifest für den Server.
 * Gleiches Markup und gleiche CSS ergeben denselben Fingerabdruck - das Skript rendert nur, was sich geändert hat.
 */
export async function artPlan() {
  const ids = sceneIds().sort();
  // Nur Szenen (geheim) und Wappen (legendär): Plaketten (`negative`, Teil B) gibt es nie im Teilen-Bild - Negatives wird
  // nicht geteilt.
  const scenes = (await Promise.all(ids.map((id) => loadScene(id))))
    .filter((scene) => scene && (scene.kind === "secret" || scene.kind === "legendary"));
  const cssHash = digest(normalizedCss());
  const jobs = [];
  // Motive verlustfrei (der Server färbt die weißen ein - Artefakte würden mitgefärbt), alles andere mit WEBP_QUALITY.
  const add = (file, layer, markup) => jobs.push({
    file, layer, markup, quality: layer === "motif" ? 1 : WEBP_QUALITY, hash: digest(RENDER_VERSION, cssHash, layer, markup),
  });

  const materials = {};
  for (const material of MEDAL_MATERIALS) {
    const markup = medal({ material, art: BASE_ART });
    add(`medal/${material}-under.webp`, "under", markup);
    add(`medal/${material}-over.webp`, "over", markup);
    const tone = MEDAL_TONES[material];
    materials[material] = {
      under: `medal/${material}-under.webp`, over: `medal/${material}-over.webp`,
      // Holz bis Platin: das Motiv weiß gerendert, der Server färbt es in der hellen Farbe des Materials ein (multipliziert,
      // die dunklen Details bleiben); Diamant: die fertige Gravur.
      motif: material === "diamond" ? "gem" : "coin", motif_color: material === "diamond" ? null : tone.light,
      name: MATERIAL_LOOKS[material].name, text: tone.text,
    };
  }

  const motifKeys = [...BADGE_ART_KEYS].sort();
  for (const key of motifKeys) {
    add(`motif/coin/${key}.webp`, "motif", medal({ material: "gold", art: key }));
    add(`motif/gem/${key}.webp`, "motif", medal({ material: "diamond", art: key }));
  }
  const icons = ACHIEVEMENT_ICON_NAMES.filter((name) => !resolveArt(name)).sort();
  for (const name of [...icons, "_fallback"]) {
    const icon = name === "_fallback" ? "__none__" : name;
    add(`icon/coin/${name}.webp`, "motif", medal({ material: "gold", art: NO_ART, icon }));
    add(`icon/gem/${name}.webp`, "motif", medal({ material: "diamond", art: NO_ART, icon }));
  }

  const sceneManifest = {};
  for (const scene of scenes) {
    if (scene.kind === "secret") {
      add(`scene/${scene.id}.webp`, "full", medal({ material: "hidden", scene: scene.id }));
      sceneManifest[scene.id] = { kind: "secret", file: `scene/${scene.id}.webp`, accent: scene.acc };
      continue;
    }
    const markup = medal({ material: "legendary", scene: scene.id });
    const mark = markOf(scene);
    const entry = { kind: "legendary", file: `legend/${scene.id}.webp`, flames: scene.flames, ray: scene.ray, ribbon: scene.ribbon, mark };
    if (mark) {
      // Ohne Band-Inhalt - die Jahreszahl schreibt der Server; ohne Jahr gilt das Band, wie das Web es dann zeigt.
      add(entry.file, "nomark", markup);
      entry.mark_file = `legend/${scene.id}-mark.webp`;
      add(entry.mark_file, "mark", markup);
    } else {
      add(entry.file, "full", markup);
    }
    sceneManifest[scene.id] = entry;
  }

  const aliases = Object.fromEntries(Object.entries(ALIASES).filter(([, target]) => resolveArt(target)).sort(([a], [b]) => a.localeCompare(b)));
  const manifest = {
    version: RENDER_VERSION,
    medal_px: MEDAL_PX,
    canvas_px: CANVAS_PX,
    webp_quality: WEBP_QUALITY,
    css: cssHash,
    materials,
    secret: { name: MATERIAL_LOOKS.hidden.name, text: MEDAL_TONES.hidden.text },
    legendary: { text: MEDAL_TONES.legendary.text, flame: MEDAL_TONES.legendary.flame, ring: MEDAL_TONES.legendary.ring },
    motifs: { keys: motifKeys, aliases, icons },
    scenes: sceneManifest,
    files: Object.fromEntries(jobs.map((job) => [job.file, job.hash]).sort(([a], [b]) => a.localeCompare(b))),
  };
  return { jobs, manifest };
}
