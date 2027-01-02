// Testdaten der Datums-Kachel (#1318): Startseite („Nächste Termine“) und Kalender, alles erfunden. Die Uhr steht auf
// Mittwoch, 2. Dezember 2026, 11:00 in Wien. Genutzt von e2e/datums-kachel.spec.js (Maße, Farben, Kontrast) und
// e2e/bildvergleich/datums-kachel.spec.js (Bildvergleich).

const NOW = new Date("2026-12-02T10:00:00+00:00");
const json = (body, status = 200) => ({ status, contentType: "application/json", body: JSON.stringify(body) });

const TODAY_CUP = { id: "t-heute", slug: "heute-cup", title: "Abend-Cup", start_date: "2026-12-02T18:30:00+00:00", status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" }, max_participants: 8, participant_count: 2 };
const WINTER_CUP = { id: "t-cup", slug: "winter-cup", title: "Winter-Cup", start_date: "2026-12-12T18:00:00+00:00", status: "registration_open",
  public_phase: { state: "registration_open", label: "Anmeldung offen" }, max_participants: 16, participant_count: 5 };
const LAP = { id: "f-lap", slug: "winter-lap", title: "Winter-Lap", start_date: "2026-12-05T09:00:00+00:00", status: "scheduled",
  public_phase: { state: "scheduled", label: "Bald" } };
const LAN = { id: "e-lan", slug: "winter-lan", name: "Winter-LAN", title: "Winter-LAN", start_date: "2026-11-30T09:00:00+00:00",
  end_date: "2026-12-02T20:00:00+00:00", status: "scheduled", location: "Vereinsheim",
  schedule: { multi_day: true, count: 3, label: "3 Tage · Mo 30. November – Mi 2. Dezember" } };
const HOME = {
  has_live: false,
  live: { events: [], tournaments: [], challenges: [] },
  today: { events: [], tournaments: [TODAY_CUP], challenges: [] },
  soon: { events: [LAN], tournaments: [], challenges: [LAP] },
  upcoming: { events: [], tournaments: [WINTER_CUP], challenges: [] },
  news: [], featured_news: [], stats: {}, club_numbers: {},
};
const CALENDAR = [
  { id: "t-cup", kind: "tournament", slug: "winter-cup", title: "Winter-Cup", start: "2026-12-12T19:00:00+01:00", end: null, status: "registration_open",
    phase: { label: "Anmeldung offen", state: "registration_open" }, location: "Mario Kart 8", path: "/tournaments/winter-cup", visibility: "public", mine: false, marker: null },
  { id: "f-lap", kind: "fastlap", slug: "winter-lap", title: "Winter-Lap", start: "2026-12-05T10:00:00+01:00", end: null, status: "scheduled",
    phase: null, location: "Vereinsheim", path: "/fastlap/winter-lap", visibility: "public", mine: false, marker: null },
  ...[30, 1, 2].map((day, index) => ({
    id: `e-lan-tag-${index + 1}`, kind: "event", slug: "lan", title: `Winter-LAN – Tag ${index + 1}/3`,
    start: `2026-${index ? "12" : "11"}-${String(day).padStart(2, "0")}T10:00:00+01:00`, end: `2026-${index ? "12" : "11"}-${String(day).padStart(2, "0")}T22:00:00+01:00`,
    status: "scheduled", phase: null, location: "Vereinsheim", path: "/events/lan", visibility: "public", mine: false, marker: "event_day", event_id: "e-lan", event_name: "Winter-LAN",
  })),
];

/** Die API nachstellen; `fixed` hält die Uhr an (Bildvergleich: kein Countdown, der weiterläuft). */
async function mockApi(page, { view = "", fixed = false } = {}) {
  // Ohne Einblenden: axe misst sonst die halb durchsichtige Fläche mitten in der Bewegung.
  await page.emulateMedia({ reducedMotion: "reduce" });
  if (fixed) await page.clock.setFixedTime(NOW);
  else await page.clock.install({ time: NOW });
  await page.addInitScript((calendarView) => {
    window.localStorage.setItem("tls_cookie_consent_v1", JSON.stringify({ essential: true, external_media: false, analytics: false, meta: false, tiktok: false, saved_at: Date.now(), expires_at: Date.now() + 30 * 24 * 60 * 60 * 1000 }));
    if (calendarView) window.localStorage.setItem("tls_calendar_view", calendarView);
  }, view);
  await page.route("**/api/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/me") return route.fulfill(json({ detail: "anonym" }, 401));
    if (path === "/api/settings/public") return route.fulfill(json({ club_name: "THE LION SQUAD", domain: "lionsquad.at" }));
    if (path === "/api/home/state") return route.fulfill(json(HOME));
    if (path === "/api/calendar") return route.fulfill(json({ items: CALENDAR, signed_in: false, feed_path: "/api/calendar/feed.ics" }));
    return route.fulfill(json([]));
  });
}

module.exports = { NOW, HOME, CALENDAR, mockApi };
