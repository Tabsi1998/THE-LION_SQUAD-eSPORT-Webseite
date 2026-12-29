const { test, expect } = require("@playwright/test");
const { mockHallApi } = require("./fixtures/tvMock");

// TV „Wer ist gerade wo“ (#2635, Stufe 4, Teil 5): je Bereich, wer gerade Dienst hat, Pause macht oder als Nächstes kommt. Auf der
// TV-Bühne läuft nichts aus dem Bild und nichts wird gekürzt - auch im schlimmsten Fall (sechs Bereiche mit langen Namen, langen
// Orten und vollen Listen). Mehr als sechs Bereiche blättern. Ohne gültigen Schlüssel „gilt nicht mehr“, Schalter aus: ein Satz.
// Mit TV_DUTY_SHOTS=<Ordner> legen die Tests Bildschirmfotos ab. Alle Namen sind erfunden; alle Antworten kommen aus dem Test.

const fs = require("node:fs");
const path = require("node:path");

const LINK = "/display/event/herbstfest/dienst?key=tv-schluessel&pixel_shift=0";
const SIZES = [{ width: 1280, height: 720 }, { width: 1920, height: 1080 }];
const SHOTS = process.env.TV_DUTY_SHOTS || "";

let D;
test.beforeAll(async () => {
  D = await import("./fixtures/tvDuty.mjs");
});

async function serve(page, answer) {
  await mockHallApi(page, {});
  await page.route(/\/api\/events\/herbstfest\/display\/dienst(\?.*)?$/, (route) => {
    const { status = 200, body } = answer(new URL(route.request().url()).searchParams.get("key"));
    return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  });
}

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`) });
}

/** Was aus dem Bild läuft, was über seine Karte hinausragt und welcher Text gekürzt oder abgeschnitten ist. */
const ROWS = ".tv-duty__title, .tv-duty__where, .tv-duty__label, .tv-duty__person, .tv-duty__more, .tv-duty__empty, .tv-duty__contact";

function measure(page) {
  return page.evaluate((ROWS) => {
    const out = [];
    const view = { w: window.innerWidth, h: window.innerHeight };
    for (const card of document.querySelectorAll(".tv-duty__area")) {
      const r = card.getBoundingClientRect();
      if (r.right > view.w + 1 || r.bottom > view.h + 1) out.push(`Karte aus dem Bild: ${card.textContent.slice(0, 30)}`);
      if (card.scrollHeight > card.clientHeight + 1) out.push(`Karte zu voll: ${card.textContent.slice(0, 30)}`);
      const body = card.querySelector(".tv-duty__body");
      if (body && body.scrollHeight > body.clientHeight + 1) out.push(`Namen zu viele: ${card.textContent.slice(0, 30)}`);
      // Was übereinander liegt: Jede Zeile der Karte beginnt erst unter der vorigen und endet in der Karte (TAB-353).
      const rows = [...card.querySelectorAll(ROWS)].map((row) => ({ row, r: row.getBoundingClientRect() }));
      rows.forEach(({ row, r: box }, index) => {
        if (box.bottom > r.bottom + 1) out.push(`unter der Karte: ${row.textContent.slice(0, 30)}`);
        const before = rows[index - 1];
        if (before && box.top < before.r.bottom - 1) out.push(`überdeckt: ${row.textContent.slice(0, 30)}`);
      });
      for (const element of card.querySelectorAll("*")) {
        const style = getComputedStyle(element);
        if (style.textOverflow === "ellipsis" || element.scrollWidth > element.clientWidth + 1) out.push(`gekürzt: ${element.textContent.slice(0, 30)}`);
      }
    }
    const main = document.querySelector("[data-testid='tv-main']");
    if (main && main.scrollHeight > main.clientHeight + 1) out.push("Inhalt höher als die Bühne");
    const footer = document.querySelector("[data-testid='tv-footer']");
    const grid = document.querySelector("[data-testid='tv-duty-grid']");
    if (footer && grid && grid.getBoundingClientRect().bottom > footer.getBoundingClientRect().top + 1) out.push("Raster unter der Fußleiste");
    return out;
  }, ROWS);
}

/** Wartet, bis die Tafel fertig gemessen hat (Schriften geladen, Stufe gewählt). */
async function settled(page) {
  await page.evaluate(() => document.fonts.ready);
  await expect(page.getByTestId("tv-duty-grid")).toHaveAttribute("data-settled", "true");
}

// Kombinationen aus TAB-353: Bereiche × volle Listen × kurze/lange Namen, je Bildgröße. Vorher überdeckten Namen die Zeile
// „Ansprechperson“ schon mit kurzen Namen (6 Bereiche, je 3 in „Jetzt“, „Pause“ und „Als Nächstes“).
const AREAS = [1, 2, 3, 4, 5, 6, 8, 12];
const LISTS = [[1, 1, 1], [3, 3, 3], [5, 5, 5], [5, 0, 0], [0, 5, 0], [0, 0, 5], [4, 2, 3]];
const GRID_SIZES = [{ width: 1280, height: 720 }, { width: 1366, height: 768 }, { width: 1920, height: 1080 }];

test.describe("TV „Wer ist gerade wo“", () => {
  test.skip(({ isMobile }) => Boolean(isMobile), "TV nur am Desktop - die Größen setzt der Test selbst");

  test("drei Bereiche: Jetzt, Pause, Als Nächstes, Ort und Ansprechperson", async ({ page }) => {
    await serve(page, (key) => (key === "tv-schluessel" ? { body: D.dutyBoard() } : { status: 403, body: { detail: "nein" } }));
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.goto(LINK);
    const bar = page.getByTestId("tv-duty-area-a-bar");
    await expect(bar).toContainText("Anna Beispiel");
    await expect(page.getByTestId("tv-duty-break-a-bar")).toContainText("Cleo Probe");
    await expect(page.getByTestId("tv-duty-next-a-kassa")).toContainText("Fritz Später");
    await expect(bar).toContainText("Ansprechperson: Dora Kontakt");
    await settled(page);
    expect(await measure(page)).toEqual([]);
    await shot(page, "01-drei-bereiche-1920");
  });

  for (const size of SIZES) {
    test(`schlimmster Fall bei ${size.width}×${size.height}: nichts läuft aus dem Bild, nichts wird gekürzt`, async ({ page }) => {
      await serve(page, () => ({ body: D.dutyBoard({ worst: true, areas: 6 }) }));
      await page.setViewportSize(size);
      await page.goto(LINK);
      await settled(page);
      await expect(page.getByTestId("tv-duty-now-a-0")).toContainText(/\+ \d+ weitere/);
      // Jeder Bereich kommt auf einem der Bilder vor - die Tafel teilt bei Bedarf auf mehr Seiten.
      const pages = Number(((await page.getByTestId("tv-duty-page").allTextContents())[0] || "Seite 1/1").split("/")[1]);
      const perPage = await page.getByTestId("tv-duty-grid").locator(".tv-duty__area").count();
      expect(perPage * pages).toBeGreaterThanOrEqual(6);
      expect(await measure(page)).toEqual([]);
      await shot(page, `02-schlimmster-fall-${size.width}`);
    });
  }

  test("acht Bereiche blättern - auch dort passt jede Karte", async ({ page }) => {
    await serve(page, () => ({ body: D.dutyBoard({ worst: true, areas: 8 }) }));
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.goto(LINK);
    await settled(page);
    await expect(page.getByTestId("tv-duty-page")).toHaveText(/^Seite 1\/\d+$/);
    expect(await measure(page)).toEqual([]);
    await shot(page, "03-acht-bereiche");
  });

  for (const size of GRID_SIZES) {
    test(`Kombinationen bei ${size.width}×${size.height}: kein Name überdeckt, niemand fehlt ohne Zahl`, async ({ page }) => {
      test.setTimeout(240000);
      // Eine Seite für alle Kombinationen: Die Uhr läuft im Test, die Tafel holt die nächste Antwort über ihr eigenes Nachladen.
      let board = null;
      await serve(page, () => ({ body: board }));
      await page.clock.install({ time: new Date("2026-12-12T13:10:00Z") });
      await page.setViewportSize(size);
      const problems = [];
      let first = true;
      for (const areas of AREAS) {
        for (const [now, breaks, next] of LISTS) {
          for (const long of [false, true]) {
            const label = `${areas} Bereiche, ${now}/${breaks}/${next}${long ? ", lang" : ""}`;
            board = { ...D.dutyGrid({ areas, now, breaks, next, long }), next_change_at: null };
            board.event = { ...board.event, name: label };
            if (first) await page.goto(LINK);
            else await page.clock.runFor(31000);
            first = false;
            await expect(page.getByTestId("tv-header")).toContainText(label);
            await settled(page);
            const found = await measure(page);
            if (found.length) problems.push(`${label}: ${found[0]}`);
            // Wer nicht mehr Platz hat, steht als Zahl da - nie fehlt jemand ohne Hinweis.
            // In einem Zug lesen: Ab sieben Bereichen blättert die Tafel in echter Zeit weiter - einzeln gelesen läge
            // die Karte sonst schon auf der anderen Seite, bevor ihre Namen gezählt sind.
            const counts = await page.evaluate(() => {
              const card = document.querySelector(".tv-duty__area");
              const id = card.dataset.testid.replace("tv-duty-area-", "");
              return Object.fromEntries(["now", "break", "next"].map((tone) => {
                const group = card.querySelector(`[data-testid="tv-duty-${tone}-${id}"]`);
                const shown = group ? group.querySelectorAll(".tv-duty__person").length : 0;
                const more = Number((group?.querySelector(".tv-duty__more")?.textContent || "+ 0").match(/\d+/)[0]);
                return [tone, { shown, more }];
              }));
            });
            for (const [tone, count] of [["now", now], ["break", breaks], ["next", next]]) {
              if (!count) continue;
              const { shown, more } = counts[tone];
              if (shown + more !== count) problems.push(`${label}, ${tone}: ${shown} + ${more} statt ${count}`);
            }
          }
        }
      }
      expect(problems).toEqual([]);
    });
  }

  test("falscher Schlüssel: „gilt nicht mehr“; Schalter aus: der Satz vom Server", async ({ page }) => {
    await serve(page, (key) => (key === "tv-schluessel"
      ? { status: 404, body: { detail: "Die TV-Ansicht des Dienstplans ist ausgeschaltet. Die Leitung schaltet sie am Dienstplan des Events ein." } }
      : { status: 403, body: { detail: "Dieser TV-Link gilt nicht mehr." } }));
    await page.setViewportSize({ width: 1920, height: 1080 });
    await page.goto("/display/event/herbstfest/dienst?key=falsch");
    await expect(page.getByTestId("tv-key-refused")).toBeVisible();
    await page.goto(LINK);
    await expect(page.getByTestId("tv-duty-off-text")).toContainText("ausgeschaltet");
    await shot(page, "04-ausgeschaltet");
  });
});
