import { DUTY_FITS, DUTY_PER_PAGE, DUTY_SHOWN, dutyCardTight, dutyColumns, dutyFit, dutyPages, dutyReloadDelay, shownPeople } from "@/lib/tvDuty";

// TV „Wer ist gerade wo“ (#2635, Stufe 4): Bereiche als Karten, höchstens sechs je Bild, sonst blättert die Tafel; je Liste
// höchstens vier Namen, der Rest als „+ 4 weitere“ - so läuft auf 1920×1080 nichts aus dem Bild.

const areas = (count) => Array.from({ length: count }, (_, index) => ({ id: `a${index}` }));

test("sechs Bereiche je Bild, mehr blättern - jeder Bereich genau einmal", () => {
  expect(DUTY_PER_PAGE).toBe(6);
  expect(dutyPages(areas(0))).toEqual([]);
  expect(dutyPages(areas(6))).toHaveLength(1);
  const pages = dutyPages(areas(19));
  expect(pages.map((page) => page.length)).toEqual([5, 5, 5, 4]);
  expect(pages.flat().map((area) => area.id)).toEqual(areas(19).map((area) => area.id));
});

test("Spalten: bis vier nebeneinander, ab fünf Bereichen zwei Reihen zu drei", () => {
  expect([1, 2, 3, 4, 5, 6].map(dutyColumns)).toEqual([1, 2, 3, 4, 3, 3]);
});

test("höchstens vier Namen je Liste, der Rest als Zahl", () => {
  expect(DUTY_SHOWN).toBe(4);
  const people = Array.from({ length: 8 }, (_, index) => ({ name: `P${index}` }));
  expect(shownPeople(people)).toEqual({ shown: people.slice(0, 4), more: 4 });
  expect(shownPeople(people.slice(0, 4))).toEqual({ shown: people.slice(0, 4), more: 0 });
  expect(shownPeople(undefined)).toEqual({ shown: [], more: 0 });
});

test("nachladen: zur nächsten Änderung (eine Sekunde danach), spätestens nach 30 s, nie unter 1 s", () => {
  const now = Date.parse("2026-12-10T12:00:00Z");
  expect(dutyReloadDelay("2026-12-10T12:00:10+00:00", now)).toBe(11000);
  expect(dutyReloadDelay("2026-12-10T13:00:00+00:00", now)).toBe(30000);
  expect(dutyReloadDelay("2026-12-10T11:59:00+00:00", now)).toBe(1000);
  expect(dutyReloadDelay(null, now)).toBe(30000);
  expect(dutyReloadDelay("kaputt", now)).toBe(30000);
});

test("Stufen: erst weniger Namen, dann weniger Bereiche je Bild - nie mehr als vorher", () => {
  expect(DUTY_FITS[0]).toEqual({ perPage: DUTY_PER_PAGE, shown: DUTY_SHOWN });
  for (let index = 1; index < DUTY_FITS.length; index += 1) {
    const [before, now] = [DUTY_FITS[index - 1], DUTY_FITS[index]];
    // Jede Stufe nimmt weniger Bereiche je Bild oder - bei gleich vielen - weniger Namen je Liste.
    expect(now.perPage < before.perPage || (now.perPage === before.perPage && now.shown < before.shown)).toBe(true);
  }
  expect(dutyFit(-1)).toBe(DUTY_FITS[0]);
  expect(dutyFit(99)).toEqual({ perPage: 1, shown: 1 });
  expect(dutyPages(areas(6), 4).map((page) => page.length)).toEqual([3, 3]);
  expect(shownPeople([{ name: "A" }, { name: "B" }, { name: "C" }], 2)).toEqual({ shown: [{ name: "A" }, { name: "B" }], more: 1 });
});

test("zu voll ist auch eine Karte, deren Namensliste in die Zeile „Ansprechperson“ läuft (TAB-353)", () => {
  const box = (scrollHeight, clientHeight, body = null) => ({ scrollHeight, clientHeight, querySelector: () => body });
  expect(dutyCardTight(box(200, 200, box(150, 150)))).toBe(false);
  expect(dutyCardTight(box(240, 200, box(150, 150)))).toBe(true);
  // Die Karte selbst passt, nur die Liste ragt über ihren Teil - vorher unbemerkt.
  expect(dutyCardTight(box(200, 200, box(170, 150)))).toBe(true);
  expect(dutyCardTight(box(200, 200))).toBe(false);
  expect(dutyCardTight(null)).toBe(false);
});
