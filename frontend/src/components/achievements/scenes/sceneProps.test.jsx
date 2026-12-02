import { readdirSync, readFileSync, statSync } from "node:fs";
import path from "node:path";
import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { PinnedMedalCard } from "../PinnedMedalCard";
import { loadScene } from "./index";
import { sceneProps } from "./band";

// Nachprüfung #2741: Überall, wo ein Abzeichen eine Vergabe zeigt (angeheftet, Kachel, Glocke, Vitrine, Teilen, Profil,
// Verleihung), kommt die neutrale Kennung der Szene mit - sonst erscheinen legendäre Erfolge dort im alten Stil.

const HONOR = "sbee44c";
const SRC = path.join(process.cwd(), "src");
// Bewusst ohne Szene: offene Stufen (Silhouette). Die Negativ-Plaketten der Verwaltung zeigen ihre Szene seit Teil B.
const WITHOUT = new Set(["pages/user/profile/AchievementPanels.jsx"]);

function files(dir) {
  return readdirSync(dir).flatMap((name) => {
    const full = path.join(dir, name);
    if (statSync(full).isDirectory()) return files(full);
    return /\.jsx$/.test(name) && !/\.test\.jsx$/.test(name) ? [full] : [];
  });
}

beforeAll(async () => { await loadScene(HONOR); });

test("jedes Abzeichen, das eine Vergabe zeigt, bekommt die Szene mit", () => {
  const missing = [];
  for (const file of files(SRC)) {
    const rel = path.relative(SRC, file).split(path.sep).join("/");
    if (WITHOUT.has(rel)) continue;
    const text = readFileSync(file, "utf8");
    for (const hit of text.matchAll(/<Badge\b[^>]*?material=\{[\w?.]+\.material[^>]*\/>/gs)) {
      if (/earned=\{false\}/.test(hit[0])) continue;
      if (!/sceneProps\(|scene=\{/.test(hit[0])) missing.push(`${rel}: ${hit[0].slice(0, 80)}`);
    }
  }
  expect(missing).toEqual([]);
});

test("sceneProps: Kennung, Jahr der Saison und Jahr der Vergabe (Wiener Uhr)", () => {
  expect(sceneProps({ scene_id: HONOR, band_year: "2025", earned_at: "2026-12-31T23:00:30Z" })).toEqual({ scene: HONOR, year: "2025", awardYear: "2027", negative: false });
  expect(sceneProps(null)).toEqual({ scene: undefined, year: undefined, awardYear: undefined, negative: false });
});

test("ein angehefteter Ehrenlöwe zeigt sein Wappen", () => {
  const award = { code: "ehrenloewe_1", name: "Ehrenlöwe", material: "legendary", level: 5, rank: 8, scene_id: HONOR, earned_at: "2026-10-19T18:00:00Z" };
  const { container } = render(<MemoryRouter><PinnedMedalCard award={award} testId="pin" /></MemoryRouter>);
  expect(container.querySelector(`svg[data-scene='${HONOR}']`)).not.toBeNull();
});
