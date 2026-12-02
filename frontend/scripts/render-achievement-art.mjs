// Erfolge neu, Stufe 5 (#2743): rendert die Medaillen, Wappen und Szenen fürs Teilen-Bild zu WebP - mit denselben
// Bausteinen und derselben CSS wie das Web (src/components/achievements/shareArt/markup.jsx), im Chromium von Playwright.
// Ausgabe: backend/assets/achievement_art/ (nur im Backend-Image, nie öffentlich) samt manifest.json. Gerendert wird nur,
// was sich geändert hat (Fingerabdruck im Manifest); übrig gebliebene Bilder fallen weg. Als WebP kodiert Pillow
// (scripts/achievement-art-webp.py): quality=92 mit alpha_quality=100, Motive verlustfrei.
//
//   cd frontend && PYTHON=<backend-venv>/python yarn render:achievement-art
//   (braucht einmal: npx playwright install chromium; Python mit Pillow aus backend/requirements.txt)
//
// Danach prüft achievementArt.test.jsx (Vitest), dass Manifest und Bausteine zusammenpassen. Ablauf: docs/entwicklung/erfolge-teilen-bild.md.
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, statSync, writeFileSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";
import { createServer } from "vite";

const frontend = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const out = path.resolve(frontend, "../backend/assets/achievement_art");
const manifestPath = path.join(out, "manifest.json");
const fontPath = path.resolve(frontend, "../backend/static/fonts/rajdhani-latin-700.woff2");

// WebP kodiert Pillow (wie im Backend): das verlustfreie WebP von Chromium wäre für die Motive zehnmal größer.
const python = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3");
const encoder = path.join(frontend, "scripts/achievement-art-webp.py");

function encodeWebp(list) {
  if (!list.length) return;
  const listPath = path.join(staging, "jobs.json");
  writeFileSync(listPath, JSON.stringify(list));
  const done = spawnSync(python, [encoder, listPath], { stdio: "inherit" });
  if (done.status !== 0) {
    throw new Error(`WebP-Kodierung fehlgeschlagen (${python}) - Python mit Pillow nötig, etwa PYTHON=<backend-venv>/python`);
  }
}

const staging = mkdtempSync(path.join(tmpdir(), "tls-achievement-art-"));
const started = Date.now();
const server = await createServer({
  root: frontend, configFile: path.join(frontend, "vite.config.mjs"), logLevel: "warn",
  server: { middlewareMode: true, hmr: false, ws: false }, appType: "custom", optimizeDeps: { noDiscovery: true, include: [] },
});
let browser;
try {
  const art = await server.ssrLoadModule("/src/components/achievements/shareArt/markup.jsx");
  const { jobs, manifest } = await art.artPlan();
  // Ohne vorherige Prüfung lesen (CodeQL js/file-system-race): fehlt das Manifest, ist alles neu zu rendern.
  const readPrevious = () => {
    try {
      return JSON.parse(readFileSync(manifestPath, "utf8"));
    } catch (error) {
      if (error?.code === "ENOENT") return { files: {} };
      throw error;
    }
  };
  const previous = readPrevious();
  const todo = jobs.filter((job) => previous.files?.[job.file] !== job.hash || !existsSync(path.join(out, job.file)));
  const encodeList = [];

  if (todo.length) {
    browser = await chromium.launch();
    const page = await browser.newPage({ viewport: { width: manifest.canvas_px, height: manifest.canvas_px }, deviceScaleFactor: 1 });
    const font = readFileSync(fontPath).toString("base64");
    await page.setContent(`<!doctype html><html><head><style>
      @font-face { font-family: "Rajdhani"; font-weight: 700; src: url(data:font/woff2;base64,${font}) format("woff2"); }
      html, body { margin: 0; background: transparent; }
      #stage { width: ${manifest.canvas_px}px; height: ${manifest.canvas_px}px; display: grid; place-items: center; }
      #stage svg { display: block; }
      .art-hide { visibility: hidden !important; }
      .art-flat { filter: none !important; }
      .art-white, .art-white * { color: #ffffff !important; }
      ${art.normalizedCss()}
    </style></head><body><div id="stage"></div></body></html>`);
    await page.evaluate(() => document.fonts.ready);
    const stage = page.locator("#stage");
    for (const job of todo) {
      await page.evaluate(({ markup, layer }) => {
        const root = document.getElementById("stage");
        root.innerHTML = markup;
        const svg = root.querySelector("svg");
        const all = [...svg.querySelectorAll("*")].filter((el) => !el.closest("defs"));
        const hideExcept = (keep) => {
          for (const el of all) if (!keep.some((k) => k === el || k.contains(el) || el.contains(k))) el.classList.add("art-hide");
        };
        const motif = svg.querySelector(".tls-badge__motif");
        const before = (el) => motif.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_PRECEDING;
        if (layer === "under") {
          for (const el of all) if (el === motif || (!el.contains(motif) && !motif.contains(el) && !before(el))) el.classList.add("art-hide");
        } else if (layer === "over") {
          svg.classList.add("art-flat");
          for (const el of all) if (el === motif || (!el.contains(motif) && !motif.contains(el) && before(el))) el.classList.add("art-hide");
        } else if (layer === "motif") {
          svg.classList.add("art-flat");
          hideExcept([motif]);
          // Holz bis Platin: weiß als Maske, der Server färbt ein. Der Diamant behält seine Gravur (zwei Farben).
          if (svg.dataset.shape !== "gem") motif.classList.add("art-white");
        } else if (layer === "nomark") {
          svg.querySelector("[data-mark]").classList.add("art-hide");
        } else if (layer === "mark") {
          svg.classList.add("art-flat");
          hideExcept([svg.querySelector("[data-mark]")]);
        }
      }, job);
      const src = path.join(staging, `${encodeList.length}.png`);
      await stage.screenshot({ path: src, omitBackground: true, type: "png" });
      const dst = path.join(out, job.file);
      mkdirSync(path.dirname(dst), { recursive: true });
      encodeList.push({ src, dst, quality: job.quality });
    }
  }
  encodeWebp(encodeList);

  // Bilder, die der Plan nicht mehr kennt, fallen weg.
  const wanted = new Set(jobs.map((job) => job.file.split("/").join(path.sep)));
  const walk = (dir) => readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    return statSync(full).isDirectory() ? walk(full) : [full];
  });
  let removed = 0;
  if (existsSync(out)) {
    for (const file of walk(out)) {
      const rel = path.relative(out, file);
      if (/\.(png|webp)$/.test(rel) && !wanted.has(rel)) { rmSync(file); removed += 1; }
    }
  }
  mkdirSync(out, { recursive: true });
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  const bytes = walk(out).reduce((sum, file) => sum + statSync(file).size, 0);
  console.log(`Erfolgs-Medaillen: ${jobs.length} Bilder, ${todo.length} neu gerendert, ${removed} entfernt, `
    + `${(bytes / 1024 / 1024).toFixed(2)} MB, ${((Date.now() - started) / 1000).toFixed(1)} s`);
} finally {
  await browser?.close();
  await server.close();
  rmSync(staging, { recursive: true, force: true });
}
