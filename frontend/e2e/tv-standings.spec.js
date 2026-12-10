const { test, expect } = require("@playwright/test");
const { mockTvApi } = require("./fixtures/tvMock");

// Folie „Tabelle“ am TV mit langen Namen (#2719): Namen brechen um statt „…“, lange eine Stufe kleiner - und nichts läuft
// aus der Tabelle oder aus dem Bild. Passt es nicht auf ein Bild, blättert die Folie. Bei 1920×1080 und 1280×720, normale
// und große Schrift - jede Seite der Folie, auch die letzte mit weniger Gruppen. Alle Namen erfunden, alle Antworten aus dem
// Test (page.route). Bild in SHOT_DIR, wenn gesetzt.

const SHOTS = process.env.SHOT_DIR || "";
const TV = "/display/bracket/t1?key=tv-schluessel&pixel_shift=0&reduce_motion=1&playlist=tree-2";
const LONG = [
  "Donaudampfschifffahrtsgesellschaftskapitäne Esports Akademie",
  "Die Unaufhaltsamen Nordlicht-Wölfe aus dem Waldviertel",
  "Kieselkatze",
  "HTL Probeberg Klasse 4B Informationstechnik",
  "Wolkenfuchs",
  "Steinbock Gaming Collective Österreich",
];
const nameAt = (index) => (index % 3 === 0 ? LONG[index % LONG.length] : `Spieler ${index + 1}`);
const row = (id, name, rank, extra = {}) => ({ registration_id: id, display_name: name, rank, played: 3, won: 2, drawn: 0, lost: 1, score_diff: 2, points: 6, ...extra });

function bracket(format, standings) {
  return {
    tournament: { id: "t1", slug: "probe", title: "Probe-Turnier", status: "live", format, team_mode: "team" },
    registrations: [], stages: [], matches_v2: [], standings, display_key: true,
  };
}

const LEAGUE = Array.from({ length: 16 }, (_, index) => row(`r${index}`, nameAt(index), index + 1, index === 3 ? { guest_badge: { label: "Gast" } } : {}));
const groupsOf = (count, size) => "abcdefgh".slice(0, count).split("").map((key, group) => ({
  group: { id: `g-${key}`, group_key: key },
  // Lange Namen teils als Gastteam: „· Gast“ fließt hinter dem Namen mit und muss in der Rechnung stecken.
  standings: Array.from({ length: size }, (_, index) => row(`r-${group}-${index}`, nameAt(group * size + index), index + 1, index === 3 ? { guest_badge: { label: "Gast" } } : {})),
}));
const GROUPS = groupsOf(8, 8);
// Die letzte Seite hat ein anderes Raster als die übrigen (3 + 1 Gruppen), und eine Gruppe, die allein nicht auf ein Bild passt.
// Grenzfälle der Breiten-Schätzung (#2849): Namen ganz in Großbuchstaben (bis 50 Zeichen) und Namen aus lauter breiten
// Zeichen (W, M) - einmal jeder vierte, einmal alle. Die Schätzung darf nie knapper sein als das Bild.
const CAPS = LONG.map((name) => name.toUpperCase().slice(0, 50));
const WIDE = ["WMWMWMWMWMWMWMWMWMWM", "MWMWMWMWMWMWMWMWMWMWMWMW WMWMW", "WWW MMM WWW MMM WWW MMM WWW", "MMMMMMMMMMMMMMMMMMMMMMMMMMMMMM"];
const leagueOf = (nameOf) => bracket("league", Array.from({ length: 16 }, (_, index) => row(`r${index}`, nameOf(index), index + 1)));
const CASES = [
  ["Liga", bracket("league", LEAGUE)], ["Gruppen", bracket("groups", GROUPS)], ["4×12", bracket("groups", groupsOf(4, 12))], ["1×30", bracket("groups", groupsOf(1, 30))],
  ["Großbuchstaben", leagueOf((index) => CAPS[index % CAPS.length])],
  ["breit jeder vierte", leagueOf((index) => (index % 4 === 0 ? WIDE[(index / 4) % WIDE.length] : `Spieler ${index + 1}`))],
  ["breit alle", leagueOf((index) => WIDE[index % WIDE.length])],
];

/** Jede Seite der Folie: kein Name abgeschnitten, keine Zeile außerhalb ihrer Tabelle oder des Bilds. */
function inspect(page) {
  return page.evaluate(() => {
    const view = { width: window.innerWidth, height: window.innerHeight };
    const slide = document.querySelector("[data-testid='tv-standings-slide']");
    if (!slide) return { problems: [], page: "", names: 0, missing: true };
    const problems = [];
    // Die Folie hat eine feste Höhe zwischen Kopf- und Fußleiste; eine Tabelle, die darüber hinaus wächst, liefe in die Leiste.
    const area = slide.getBoundingClientRect();
    for (const block of slide.querySelectorAll(".tv-standings__block")) {
      const frame = block.getBoundingClientRect();
      if (frame.bottom > view.height + 1 || frame.right > view.width + 1) problems.push(`Tabelle außerhalb des Bilds: ${block.dataset.testid}`);
      if (frame.bottom > area.bottom + 1) problems.push(`Tabelle unter der Folie: ${block.dataset.testid} (${Math.round(frame.bottom - area.bottom)} px)`);
      for (const cell of block.querySelectorAll("td.tv-standings__name")) {
        const text = cell.querySelector(".tv-standings__nametext");
        const rect = cell.getBoundingClientRect();
        if (rect.bottom > frame.bottom + 1) problems.push(`Zeile unter der Tabelle: ${cell.textContent}`);
        if (cell.scrollWidth > cell.clientWidth + 1 || text.scrollWidth > text.clientWidth + 1) problems.push(`Name abgeschnitten: ${cell.textContent}`);
        if (getComputedStyle(text).textOverflow === "ellipsis") problems.push(`„…“ am Namen: ${cell.textContent}`);
      }
    }
    return { problems, page: slide.dataset.page || "", names: slide.querySelectorAll("td.tv-standings__name").length };
  });
}

for (const [label, viewport] of [["1920", { width: 1920, height: 1080 }], ["1280", { width: 1280, height: 720 }]]) {
  for (const size of ["", "&text_size=large"]) {
    for (const [kind, data] of CASES) {
      test(`${kind} ${label}${size ? " groß" : ""}: lange Namen ganz, nichts außerhalb des Bilds - auf jeder Seite`, async ({ page }) => {
        test.setTimeout(120_000);
        await page.setViewportSize(viewport);
        await page.clock.install({ time: new Date("2026-11-15T20:00:00+01:00") });
        await mockTvApi(page, { bracket: data });
        // Die Test-Uhr steht: Folien wechseln nur, wenn der Test sie vorspult - auf einem langsamen Rechner geht so keine
        // Seite verloren. Eine Seite steht etwa 12 Sekunden, der Test sieht jede Sekunde nach.
        await page.clock.pauseAt(new Date("2026-11-15T20:00:01+01:00"));
        await page.goto(`${TV}${size}`);
        const tv = page.getByTestId("bracket-tv");
        for (let step = 0; step < 80 && (await tv.getAttribute("data-slide", { timeout: 100 }).catch(() => null)) !== "table"; step += 1) {
          await page.clock.runFor(250);
          await page.waitForTimeout(100);
        }
        await expect(tv).toHaveAttribute("data-slide", "table");
        const seen = new Map();
        let total = 1;
        for (let step = 0; step < 240 && seen.size < total; step += 1) {
          const result = await inspect(page);
          const [current, count] = (result.page || "1/1").split("/").map(Number);
          if (!result.missing) total = count;
          if (!result.missing && !seen.has(current)) {
            seen.set(current, result);
            if (SHOTS) await page.screenshot({ path: `${SHOTS}/tv-standings-${kind}-${label}${size ? "-gross" : ""}-${current}.png` });
          }
          await page.clock.runFor(1000);
          await page.waitForTimeout(100);
        }
        expect(seen.size).toBe(total);
        for (const [current, result] of seen) {
          expect(result.names, `Seite ${current}`).toBeGreaterThan(0);
          expect(result.problems, `Seite ${current}/${total}`).toEqual([]);
        }
      });
    }
  }
}
