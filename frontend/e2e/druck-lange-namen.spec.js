const { test, expect } = require("@playwright/test");

// Druckansicht mit langen Namen (#2719): In Tabelle, Spielplan, Check-in-Liste und Tagesplan brechen Namen und Texte um,
// statt mit „…“ zu enden - und nichts ragt aus dem Inhaltsbereich eines A4-Blatts, hoch und quer. Im Turnierbaum steht ein
// langer Name eine Stufe kleiner und bricht notfalls um, sein Platz wird höher. Alle Namen erfunden, alle Antworten aus dem
// Test (page.route). Bild in SHOT_DIR, wenn gesetzt.

const SHOTS = process.env.SHOT_DIR || "";
const LONG = [
  "Donaudampfschifffahrtsgesellschaftskapitäne Esports Akademie Probeberg",
  "HTL Probeberg Klasse 4B Informationstechnik und Netzwerktechnik",
  "Die Unaufhaltsamen Nordlicht-Wölfe aus dem oberen Waldviertel",
];
// Breite Zeichen (QA zu #2719): lauter „M“, chinesisch/japanisch geschriebene Namen und „WWWWWWWW MMMMMMMM …“ - erlaubt
// (Anzeigename bis 50, Teamname bis 60 Zeichen), selten, aber sie dürfen unten keine Zeile verlieren.
const WIDE = [
  (index) => `${"M".repeat(40)} ${index + 1}`,
  () => "東京電子競技部隊北海道支部選抜チーム第三班と大阪電子競技部隊近畿支部選抜",
  () => "WWWWWWWW MMMMMMMM WOLFSRUDEL WWWWWWWW MMMMMMMM",
];
// Gewöhnliche Namen in Großbuchstaben (QA zu #2719): breiter, als eine Schätzung je Zeichen annimmt - der erste ist Sieger
// seines Spiels und steht fett.
const CAPS = ["THE UNSTOPPABLE BROTHERHOOD", "GOODGUYS GAMING CREW", "ABCDEFGHJKNOPQRSTUVD", "QQQQQQQQQQQQQQQQQQQQQQ"];
const NAMES = {
  gross: (index) => CAPS[index % CAPS.length],
  lang: (index) => (index % 3 === 0 ? `${LONG[index % LONG.length]} ${index + 1}` : `Spieler ${index + 1}`),
  breit: (index) => (index % 3 === 0 ? WIDE[(index / 3) % WIDE.length](index) : `Spieler ${index + 1}`),
};
let REGS = [];

function matches() {
  const out = [];
  for (let index = 0; index < 12; index += 1) {
    out.push({
      id: `m${index}`, stage_id: "s1", stage_type: "league", section: "league", round: Math.floor(index / 4) + 1, order: index % 4, match_key: `M${index + 1}`,
      round_label: index % 2 ? "Spieltag" : "Spieltag mit sehr langem Namen für die Gruppenphase am Samstag", status: "pending",
      station_text: index % 3 ? `PC ${index}` : "Rennsimulator-Cockpit hinten links beim Notausgang",
      scheduled_at: `2026-10-31T${String(9 + Math.floor(index / 2)).padStart(2, "0")}:${index % 2 ? "30" : "00"}:00Z`,
      slots: [{ slot: 1, registration_id: `r${index * 2}` }, { slot: 2, registration_id: `r${index * 2 + 1}` }],
    });
  }
  // Ein Lauf mit 8 Plätzen, darunter lange Namen.
  out.push({
    id: "h1", stage_id: "s1", stage_type: "league", section: "league", round: 4, order: 0, match_key: "L1", round_label: "Finallauf", status: "pending", match_type: "ffa",
    scheduled_at: "2026-10-31T16:00:00Z", slots: Array.from({ length: 8 }, (_, index) => ({ slot: index + 1, registration_id: `r${index * 3}` })),
  });
  return out;
}

const standingsOf = () => REGS.map((reg, index) => ({
  registration_id: reg.id, display_name: reg.display_name, rank: index + 1, played: 3, won: 2, drawn: 0, lost: 1, score_diff: 2, points: 6,
  ...(index === 3 ? { exit: { kind: "withdrawn" } } : {}),
}));

const checkinOf = () => ({
  expected: REGS.map((reg, index) => ({ id: reg.id, name: reg.display_name, ingame_name: index % 3 ? "" : "Langer Ingame-Name mit Zusatz", team_tag: index % 3 ? "" : "LONGTAG", seed: index + 1, checked_in: index < 2 })),
  waitlist: [{ id: "w1", name: `${LONG[0]} Warteliste` }],
  counts: { expected: REGS.length, checked_in: 2, waitlist: 1 },
});

const EVENT = {
  id: "e1", slug: "probe-event", title: "Probe-Event", start_date: "2026-10-31T08:00:00Z", end_date: "2026-10-31T20:00:00Z", door_time: "2026-10-31T07:30:00Z",
  tournaments: [
    { id: "t1", title: `${LONG[0]} Herbst-Cup`, start_date: "2026-10-31T10:00:00Z", end_date: "2026-10-31T14:00:00Z", check_in_from: "2026-10-31T09:00:00Z" },
    { id: "t2", title: "Kurz-Cup", start_date: "2026-10-31T15:00:00Z", end_date: "2026-10-31T17:00:00Z" },
  ],
  f1_challenges: [{ id: "f", title: `${LONG[2]} Fast Lap`, start_date: "2026-10-31T09:00:00Z" }],
};

async function mockApi(page, names = "lang") {
  REGS = Array.from({ length: 60 }, (_, index) => ({ id: `r${index}`, display_name: NAMES[names](index) }));
  const json = (body, status = 200) => (route) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
  await page.addInitScript(() => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
  });
  await page.route("**/api/**", json([]));
  await page.route("**/api/auth/me", json({ detail: "Nicht angemeldet" }, 401));
  await page.route("**/api/auth/refresh", json({ detail: "Nicht angemeldet" }, 401));
  await page.route("**/api/settings/public", json({ club_name: "THE LION SQUAD", tagline: "eSports", domain: "example.test" }));
  await page.route("**/api/tournaments/probe-cup", json({ id: "t1", slug: "probe-cup", title: "Probe-Cup", format: "league", status: "live", can_check_in: true, start_date: "2026-10-31T08:00:00Z" }));
  await page.route("**/api/tournaments/t1/bracket", json({ tournament: { id: "t1", slug: "probe-cup", format: "league" }, stages: [{ id: "s1", number: 1, stage_type: "league" }], registrations: REGS, matches_v2: matches() }));
  await page.route("**/api/tournaments/t1/standings", json(standingsOf()));
  await page.route("**/api/tournaments/t1/print/checkin", json(checkinOf()));
  await page.route("**/api/events/probe-event", json(EVENT));
  // K.-o.-Cup mit 16 für den Turnierbaum: Runde 1 mit allen Namen, ein langer Rundenname.
  await page.route("**/api/tournaments/ko-cup", json({ id: "t2", slug: "ko-cup", title: "KO-Cup", format: "single_elim", status: "live", start_date: "2026-10-31T08:00:00Z" }));
  await page.route("**/api/tournaments/t2/bracket", json({ tournament: { id: "t2", slug: "ko-cup", format: "single_elim" }, stages: [{ id: "k1", number: 1, name: "K.-o." }], registrations: REGS, matches_v2: koMatches() }));
}

function koMatches() {
  const out = [];
  let count = 8;
  for (let round = 1; count >= 1; round += 1, count /= 2) {
    for (let order = 0; order < count; order += 1) {
      out.push({
        id: `k${round}-${order}`, stage_id: "k1", section: "WB", round, order, match_key: `${"ABCDEFGHIJKLMNO"[out.length]}`, status: "pending",
        round_label: round === 1 ? "Achtelfinale der oberen und unteren Hälfte am Samstagvormittag" : "",
        station_text: order % 2 ? "" : "Rennsimulator-Cockpit hinten links",
        slots: round === 1 ? [{ slot: 1, registration_id: `r${order * 2}` }, { slot: 2, registration_id: `r${order * 2 + 1}` }] : [{ slot: 1 }, { slot: 2 }],
        // Das erste Spiel ist entschieden: der Sieger steht fett.
        ...(round === 1 && order === 0 ? { status: "completed", winner_id: "r0", results: [{ registration_id: "r0", rank: 1, score: 2 }, { registration_id: "r1", rank: 2, score: 1 }] } : {}),
      });
    }
  }
  return out;
}

/** Turnierbaum: jede Karte im Inhaltsbereich, kein Name und kein Rundenname abgeschnitten, nirgends „…“. */
function inspectTree(page) {
  return page.evaluate(() => {
    const out = [];
    let names = 0;
    document.querySelectorAll("[data-orientation]").forEach((sheet, index) => {
      const body = sheet.querySelector("[data-print-body]");
      const box = body.getBoundingClientRect();
      for (const card of body.querySelectorAll("[data-testid='print-match']")) {
        const rect = card.getBoundingClientRect();
        if (rect.bottom > box.bottom + 1 || rect.right > box.right + 1) out.push(`Blatt ${index + 1}: Karte „${card.textContent.trim().slice(0, 30)}“ über dem Rand`);
      }
      for (const node of body.querySelectorAll(".tls-print-slot__name, [data-testid='print-round-title'] > span")) {
        names += 1;
        if (getComputedStyle(node).textOverflow === "ellipsis") out.push(`Blatt ${index + 1}: „…“ an „${node.textContent.trim().slice(0, 40)}“`);
        if (node.scrollWidth > node.clientWidth + 1 || node.scrollHeight > node.clientHeight + 1) out.push(`Blatt ${index + 1}: „${node.textContent.trim().slice(0, 40)}“ abgeschnitten`);
        // Der Platz selbst darf nicht überlaufen (Name höher als seine Zeile).
        const slot = node.closest(".tls-print-slot, [data-testid='print-round-title']");
        if (slot && node.getBoundingClientRect().bottom > slot.getBoundingClientRect().bottom + 1) out.push(`Blatt ${index + 1}: „${node.textContent.trim().slice(0, 40)}“ ragt aus seinem Platz`);
      }
    });
    return { problems: [...new Set(out)], names };
  });
}

/** Je Blatt: nichts ragt aus dem Inhaltsbereich, keine Zeile endet mit „…“, kein Text ist seitlich abgeschnitten. */
function inspect(page) {
  return page.evaluate(() => {
    const out = [];
    let rows = 0;
    document.querySelectorAll("[data-orientation]").forEach((sheet, index) => {
      const body = sheet.querySelector("[data-print-body]");
      if (body.scrollHeight > body.clientHeight + 1 || body.scrollWidth > body.clientWidth + 1) out.push(`Blatt ${index + 1}: Inhalt ${body.scrollWidth}x${body.scrollHeight} > ${body.clientWidth}x${body.clientHeight}`);
      const box = body.getBoundingClientRect();
      for (const row of body.querySelectorAll("tbody tr")) {
        rows += 1;
        const rect = row.getBoundingClientRect();
        if (rect.bottom > box.bottom + 1) out.push(`Blatt ${index + 1}: Zeile „${row.textContent.trim().slice(0, 40)}“ unter dem Rand`);
        for (const cell of row.querySelectorAll("td, td *")) {
          const style = getComputedStyle(cell);
          if (style.textOverflow === "ellipsis") out.push(`Blatt ${index + 1}: „…“ an „${cell.textContent.trim().slice(0, 40)}“`);
          if (cell.scrollWidth > cell.clientWidth + 1 || cell.scrollHeight > cell.clientHeight + 1) out.push(`Blatt ${index + 1}: „${cell.textContent.trim().slice(0, 40)}“ abgeschnitten`);
        }
      }
    });
    return { problems: [...new Set(out)], rows, sheets: document.querySelectorAll("[data-orientation]").length };
  });
}

for (const orientation of ["hoch", "quer"]) {
  for (const names of ["lang", "breit"]) {
  test(`Turnier ${orientation}, ${names}e Namen: Tabelle, Spielplan und Check-in-Liste - ganz, nichts über den Rand`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockApi(page, names);
    await page.goto(`/print/tournaments/probe-cup?teile=tabelle,spielplan,liste&listen=${orientation}`);
    await expect(page.getByTestId("print-checkin-row").first()).toBeVisible({ timeout: 15000 });
    await expect(page.getByTestId("print-standing-row").first()).toBeVisible();
    await expect(page.getByTestId("print-schedule-row").first()).toBeVisible();
    await expect(page.getByText(REGS[0].display_name, { exact: false }).first()).toBeVisible();
    const result = await inspect(page);
    if (SHOTS) {
      for (const kind of ["print-standing-row", "print-schedule-row", "print-checkin-row"]) {
        await page.getByTestId(kind).first().locator("xpath=ancestor::section[1]").screenshot({ path: `${SHOTS}/druck-${kind}-${orientation}-${names}.png` });
      }
    }
    expect(result.rows).toBeGreaterThan(40);
    expect(result.problems).toEqual([]);
  });
  }

  test(`Event ${orientation}: Tagesplan mit langen Programmpunkten - ganz, nichts über den Rand`, async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await mockApi(page);
    await page.goto(`/print/events/probe-event?teile=tagesplan&listen=${orientation}`);
    await expect(page.getByTestId("print-dayplan-row").first()).toBeVisible({ timeout: 15000 });
    const result = await inspect(page);
    if (SHOTS) await page.getByTestId("print-dayplan-row").first().locator("xpath=ancestor::section[1]").screenshot({ path: `${SHOTS}/druck-event-${orientation}.png` });
    expect(result.rows).toBeGreaterThan(2);
    expect(result.problems).toEqual([]);
  });
}

for (const orientation of ["quer", "hoch"]) {
  for (const names of ["lang", "breit", "gross"]) {
    test(`Turnierbaum ${orientation}, ${names}e Namen: eine Stufe kleiner, umbrochen, nichts über den Rand`, async ({ page }) => {
      await page.setViewportSize({ width: 1440, height: 900 });
      await mockApi(page, names);
      await page.goto(`/print/tournaments/ko-cup?teile=baum&baum=${orientation}`);
      await expect(page.getByTestId("print-match").first()).toBeVisible({ timeout: 15000 });
      await expect(page.getByText(REGS[0].display_name, { exact: false }).first()).toBeVisible();
      const result = await inspectTree(page);
      if (SHOTS) await page.getByTestId("print-match").first().locator("xpath=ancestor::section[1]").screenshot({ path: `${SHOTS}/druck-baum-${orientation}-${names}.png` });
      expect(result.names).toBeGreaterThan(16);
      expect(result.problems).toEqual([]);
    });
  }
}
