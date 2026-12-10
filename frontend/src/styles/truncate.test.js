import { readFileSync, readdirSync } from "node:fs";
import path from "node:path";

// Wächter „Nichts Wichtiges mit …“ (#1314): Titel, Namen, Daten, Orte, Rollen und Zustände werden nicht mit `truncate`
// oder `line-clamp` gekürzt - sie brechen um (`tls-wrap` in index.css), lange Titel kommen eine Stufe kleiner
// (lib/longTitle.js). „…“ bleibt Vorschau-Texten (Anrisse, Beschreibungen) und technischen Werten (Hash, Token, Pfad,
// Link), die ihren vollen Text im `title` tragen. Jede Kürzung im Bereich steht unten mit Grund; eine neue schlägt an.
//
// Bereich Teil 1: öffentliche Seiten außerhalb von Profil, Team, Liga und Turnier (Start, News, Events, Kalender,
// Verein, Über uns, Kontakt, Galerie, Hilfe, Kopf, Glocke) und die Verwaltung ohne Liga, Turnier, Serien, Maps, F1 und
// Mitgliederprofile. Teil 2 nimmt die übrigen Seiten in SCOPE auf.

const root = path.join(process.cwd(), "src");

const PUBLIC_PAGES = [
  "HomePage", "NewsPage", "NewsDetailPage", "EventsPage", "EventDetailPage", "EventLivePage", "EventLeadPage",
  "CalendarPage", "VereinPage", "AboutPage", "ClubPages", "ContactPage", "GalleryPage", "GalleryAlbumPage", "FaqPage",
  "HelpTopicPage", "SeasonPage",
  // „Mein Dienst“ am Event (#2635). Das Raster der Verwaltung (pages/admin/duty/roster/DutyGrid.jsx) liegt schon im Bereich der
  // Verwaltung unten; kurze Blöcke wählen dort ihre Form selbst (lib/dutyRoster.js, blockLabel).
  "EventDutyPage",
].map((name) => `pages/public/${name}.jsx`);

const COMPONENTS = [
  "NewsLead", "NewsTextCard", "NotificationBell", "NotificationRow", "UserMenu", "GlobalSearch", "GlobalSearchDialog", "PublicLayout",
  "MainNav", "BottomNav", "EventRecap", "AdminLayout", "PersonPicker", "UploadProgressPanel", "BoardPortrait",
  "LiveStreamSlider", "TwitchClips", "SeasonPassWidget", "HomeTodayStrip", "HomeLeaguePromo", "SponsorTicker",
].map((name) => `components/tls/${name}.jsx`);

// Verwaltung ohne die Bereiche, an denen Teil 2 bzw. andere Tickets arbeiten.
const ADMIN_OUTSIDE = /^pages\/admin\/(league|tournament|referenceSeries|maps|f1|members)\/|^pages\/admin\/(AdminTournament|AdminSeasons|AdminClubMemberProfiles|AdminF1|AdminPrizes|AdminStations|AdminReferenceSeries)|^pages\/admin\/games\/GameMapsTab/;

function sourceFiles(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) sourceFiles(full, out);
    else if (/\.jsx?$/.test(entry.name) && !entry.name.includes(".test.")) out.push(full);
  }
  return out;
}

const rel = (file) => path.relative(root, file).split(path.sep).join("/");

const SCOPE = [
  ...PUBLIC_PAGES,
  ...COMPONENTS,
  ...sourceFiles(path.join(root, "pages/admin")).map(rel).filter((name) => !ADMIN_OUTSIDE.test(name)),
];

// Erlaubte Kürzungen: Datei, ein eindeutiges Stück der Zeile, wie oft, und der Grund.
const ALLOWED = [
  { file: "pages/public/HomePage.jsx", needle: "line-clamp-3\">{news.excerpt}", why: "Vorschau: Anriss der News" },
  { file: "pages/public/NewsPage.jsx", needle: "line-clamp-3 flex-1\">{n.excerpt}", why: "Vorschau: Anriss der News" },
  { file: "pages/public/EventsPage.jsx", needle: "line-clamp-2 flex-1\">{descriptionPreview}", why: "Vorschau: Beschreibung des Events" },
  { file: "pages/public/EventDetailPage.jsx", needle: "line-clamp-2\">{n.excerpt}", why: "Vorschau: Anriss der News" },
  { file: "pages/public/EventLivePage.jsx", needle: "truncate\" title={station.notes", why: "Vorschau: Notiz zur Station, ganz im title" },
  { file: "pages/public/CalendarPage.jsx", needle: "block h-5 min-w-0 truncate", why: "Balken im Monatsraster: ganz im title und aria-label, darunter in der Liste ohne Kürzung" },
  { file: "pages/public/GalleryPage.jsx", needle: "line-clamp-2\">{a.description}", why: "Vorschau: Beschreibung des Albums" },
  { file: "pages/public/FaqPage.jsx", needle: "line-clamp-2\">{treffer.text}", why: "Vorschau: Antworttext im Suchtreffer" },
  { file: "components/tls/GlobalSearchDialog.jsx", needle: "line-clamp-2\"><Highlighted text={line}", why: "Vorschau: Antworttext im Suchtreffer, ganz in der FAQ" },
  { file: "components/tls/NewsLead.jsx", needle: "line-clamp-3\">{news.excerpt}", why: "Vorschau: Anriss der News" },
  { file: "components/tls/NewsTextCard.jsx", needle: "line-clamp-4 ${SENTENCE_SIZE", why: "Vorschau: Satz aus der News auf der Bild-Fläche" },
  { file: "components/tls/NotificationRow.jsx", needle: "truncate\" data-testid={`${testIdPrefix}-preview-", why: "Vorschau: Text der Benachrichtigung" },
  { file: "components/tls/UserMenu.jsx", needle: "max-w-[10rem] truncate", why: "eigener Name im Kopf: einzeilig, ganz im title, im aria-label und im Menü" },
  { file: "components/tls/EventRecap.jsx", needle: "line-clamp-2\">{recap.report.excerpt}", why: "Vorschau: Anriss des Berichts" },
  { file: "components/tls/LiveStreamSlider.jsx", needle: "line-clamp-2 font-semibold text-white\" title={activeStream.title", why: "Vorschau: Titel des fremden Twitch-Streams, ganz im title" },
  { file: "components/tls/LiveStreamSlider.jsx", needle: "truncate tls-type-small text-white/50\" title={stream.title", why: "Vorschau: Titel des fremden Twitch-Streams, ganz im title" },
  { file: "components/tls/AdminLayout.jsx", needle: "block truncate tls-type-small font-normal text-quiet", why: "Vorschau: Suchhinweis unter dem Menüpunkt" },
  { file: "components/tls/SeoPreviewPanel.jsx", needle: "truncate\">{hostLabel(urlLabel)}", why: "Nachbildung der Google- bzw. Teilen-Vorschau, die selbst so kürzt" },
  { file: "components/tls/SeoPreviewPanel.jsx", needle: "mt-1 truncate tls-type-small text-[#3c4043]\">{urlLabel}", why: "Nachbildung der Google- bzw. Teilen-Vorschau, die selbst so kürzt" },
  { file: "components/tls/SeoPreviewPanel.jsx", needle: "mt-2 line-clamp-2 tls-type-card", why: "Nachbildung der Google- bzw. Teilen-Vorschau, die selbst so kürzt" },
  { file: "components/tls/SeoPreviewPanel.jsx", needle: "mt-1 line-clamp-3 tls-type-body", why: "Nachbildung der Google- bzw. Teilen-Vorschau, die selbst so kürzt" },
  { file: "components/tls/SeoPreviewPanel.jsx", needle: "line-clamp-2 tls-type-small font-bold text-white\">{title}", why: "Nachbildung der Google- bzw. Teilen-Vorschau, die selbst so kürzt" },
  { file: "components/tls/SeoPreviewPanel.jsx", needle: "line-clamp-2 tls-type-small leading-relaxed text-white/50\">{description}", why: "Nachbildung der Google- bzw. Teilen-Vorschau, die selbst so kürzt" },
  { file: "pages/admin/achievements/CatalogTab.jsx", needle: "truncate\">{g.description", why: "Vorschau: Beschreibung" },
  { file: "pages/admin/AdminAppReleasesPage.jsx", needle: "truncate max-w-[16rem]\" title={row.sha256", why: "technisch: Prüfsumme, ganz im title" },
  { file: "pages/admin/AdminBenefitsPage.jsx", needle: "line-clamp-3\">{b.description}", why: "Vorschau: Beschreibung" },
  { file: "pages/admin/AdminGameServersPage.jsx", needle: "line-clamp-2\">{server.description}", why: "Vorschau: Beschreibung" },
  { file: "pages/admin/AdminMediaPage.jsx", needle: "truncate\" title={it.filename}", why: "Dateiname in der Bildkachel, ganz im title" },
  { file: "pages/admin/AdminMobilePushPage.jsx", needle: "truncate\">{token.token_preview}", count: 2, why: "technisch: Ausschnitt des Geräte-Tokens" },
  { file: "pages/admin/AdminNavPage.jsx", needle: "font-mono truncate max-w-[180px]\">{it.to}", why: "technisch: Pfad des Menüpunkts" },
  { file: "pages/admin/AdminNavPage.jsx", needle: "font-mono truncate max-w-[160px]\">{c.to}", why: "technisch: Pfad des Unterpunkts" },
  { file: "pages/admin/AdminOpsPage.jsx", needle: "truncate\" title={tile.detail}", why: "Vorschau: Betriebs-Detail, ganz im title" },
  { file: "pages/admin/AdminPartnersPage.jsx", needle: "line-clamp-2\">{p.description}", why: "Vorschau: Beschreibung" },
  { file: "pages/admin/AdminPartnersPage.jsx", needle: "truncate max-w-full\" title={p.link}", why: "technisch: Link, ganz im title" },
  { file: "pages/admin/AdminSponsorsPage.jsx", needle: "line-clamp-2\">{s.description}", why: "Vorschau: Beschreibung" },
  { file: "pages/admin/AdminSponsorsPage.jsx", needle: "hover:underline truncate\" title={s.link}", why: "technisch: Link, ganz im title" },
  { file: "pages/admin/GameMatchDataFields.jsx", needle: "truncate tls-type-small text-white/70\" title={rule}", why: "Vorschau: Regeltext, ganz im title" },
  { file: "pages/admin/media/parts.jsx", needle: "truncate\">{event.mime", why: "technisch: Dateityp" },
  { file: "pages/admin/settings/DiscordGuildsPanel.jsx", needle: "hover:text-white truncate\" title={guild.invite_url}", why: "technisch: Einladungslink, ganz im title" },
  // Stufe 1 (Teil 2): Vorschau-Texte, die auf Turnier-, Fast-Lap-, Profil- und Dashboard-Seiten bleiben.
  { file: "pages/public/PublicProfilePage.jsx", needle: "line-clamp-2\">{tm.description}", why: "Vorschau: Beschreibung des Teams, ganz auf der Teamseite" },
  { file: "pages/public/PublicProfilePage.jsx", needle: "truncate min-w-0\" title={stream.title", why: "Vorschau: Titel des fremden Twitch-Streams, ganz im title" },
  { file: "pages/public/F1ListPage.jsx", needle: "line-clamp-2\">{c.description}", why: "Vorschau: Beschreibung der Fast Lap" },
  { file: "components/tls/tournament/TournamentLiveStreams.jsx", needle: "truncate\" title={[stream.title, stream.game_name]", why: "Vorschau: Titel des fremden Twitch-Streams, ganz im title" },
  // Stufe 2: Vorschau-Texte, die auf Team-, Liga-, Erfolge-, Partner-, Server- und Mitglieder-Seiten bleiben.
  { file: "pages/public/TeamsPage.jsx", needle: "line-clamp-2\">{t.description}", why: "Vorschau: Beschreibung des Teams in der Liste, ganz auf der Teamseite" },
  { file: "components/tls/DocumentViewer.jsx", needle: "font-mono truncate border-t border-white/5\" data-testid=\"document-viewer-hash\"", why: "technisch: Prüfsumme des Originals" },
  { file: "pages/user/MemberAreaPage.jsx", needle: "line-clamp-2\">{benefit.description}", why: "Vorschau: Beschreibung des Vorteils, ganz unter „Alle Vorteile“" },
  { file: "pages/user/DocumentRows.jsx", needle: "line-clamp-2\">{d.description}", why: "Vorschau: Beschreibung des Dokuments, ganz im Dokument" },
  { file: "pages/user/MemberNewsPage.jsx", needle: "line-clamp-2\">{n.excerpt}", why: "Vorschau: Anriss der News" },
  { file: "pages/user/MessagesPage.jsx", needle: "truncate\">{chatPreview(item)}", why: "Vorschau: letzte Nachricht der Unterhaltung, ganz im Chat" },
  { file: "pages/public/ServersPage.jsx", needle: "line-clamp-3\">{server.description}", why: "Vorschau: Beschreibung des Servers in der Karte" },
  { file: "pages/public/PartnerDetailPage.jsx", needle: "truncate min-w-0\" title={[twitch.title", why: "Vorschau: Titel des fremden Twitch-Streams, ganz im title" },
  // Stufe 3 (#2719): in der Ergebnis-Eingabe bleiben nur technische Werte gekürzt, Namen und Sätze brechen um.
  { file: "components/tls/results/ProofList.jsx", needle: "truncate\" title={item.link}", why: "technisch: Link des Nachweises, ganz im title" },
  { file: "components/tls/results/ProofList.jsx", needle: "truncate font-mono tls-type-small text-quiet\" title={item.sha256}", why: "technisch: Prüfsumme der Datei, ganz im title" },
];

// Kürzungen im Code (JS/JSX), Review S6: Tailwind-Klassen (`truncate`, `text-ellipsis`, `line-clamp-2`), beliebige Werte
// (`line-clamp-[3]`, `[-webkit-line-clamp:2]`, `[text-overflow:ellipsis]`), Inline-Stile (`textOverflow: "ellipsis"`,
// `WebkitLineClamp: 2`) und die eigenen Kürz-Klassen aus dem CSS (`.tls-standing-name` …, siehe cuttingClasses).
const CUT_CLASSES = /(?<![\w-])(?:truncate|text-ellipsis|line-clamp-(?:\d+|\[[^\]\s]+\])|\[-webkit-line-clamp:(?!none)[^\]\s]+\]|\[text-overflow:ellipsis\])(?![\w-])/g;
const CUT_STYLES = /\btextOverflow\s*:\s*["'`]ellipsis|\bWebkitLineClamp\s*:\s*["'`]?\d/g;
const CSS_CUT = /text-overflow\s*:\s*ellipsis|-webkit-line-clamp\s*:\s*\d/g;

function allSources(dir, out = []) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) allSources(full, out);
    else if (/\.(jsx?|css)$/.test(entry.name) && !/\.(test|spec)\./.test(entry.name)) out.push(full);
  }
  return out;
}

/** Klassen, deren CSS-Regel kürzt (text-overflow: ellipsis oder -webkit-line-clamp: N) - die letzte Klasse je Selektor. */
export function cuttingClasses(cssTexts) {
  const names = new Set();
  for (const text of cssTexts) {
    const css = text.replace(/\/\*[\s\S]*?\*\//g, "");
    for (const [, selectors, body] of css.matchAll(/([^{}]+)\{([^{}]*)\}/g)) {
      if (!/text-overflow\s*:\s*ellipsis|-webkit-line-clamp\s*:\s*\d/.test(body)) continue;
      for (const selector of selectors.split(",")) {
        const last = selector.trim().split(/[\s>+~]+/).pop() || "";
        for (const [, name] of last.matchAll(/\.([\w-]+)/g)) names.add(name);
      }
    }
  }
  return [...names].sort();
}

const CSS_FILES = allSources(root).filter((file) => file.endsWith(".css"));
const CUT_CLASS_NAMES = cuttingClasses(CSS_FILES.map((file) => readFileSync(file, "utf8")));
const escape = (name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
const classPattern = (names) => (names.length ? new RegExp(`(?<![\\w-])(?:${names.map(escape).join("|")})(?![\\w-])`, "g") : null);
const CUT_CLASS_USE = classPattern(CUT_CLASS_NAMES);

/** Kürzungen in einer Zeile JS/JSX (Klassen, Werte, Inline-Stile, Kürz-Klassen) bzw. CSS (Regeln). */
export function lineCuts(line, { css = false, classes = CUT_CLASS_USE } = {}) {
  if (css) return (line.match(CSS_CUT) || []).length;
  return (line.match(CUT_CLASSES) || []).length + (line.match(CUT_STYLES) || []).length + (classes ? (line.match(classes) || []).length : 0);
}

function findings() {
  const unexplained = [];
  const used = new Map(ALLOWED.map((entry) => [entry, 0]));
  // Ausnahmen gibt es auch außerhalb des Bereichs (Teil 2, Grundlinie): dort zählen sie nur, damit keine veraltet.
  const inScope = new Set(SCOPE);
  const files = [...SCOPE, ...new Set(ALLOWED.map((entry) => entry.file).filter((file) => !inScope.has(file)))];
  for (const file of files) {
    const lines = readFileSync(path.join(root, file), "utf8").split(/\r?\n/);
    lines.forEach((line, index) => {
      if (!lineCuts(line)) return;
      const entry = ALLOWED.find((item) => item.file === file && line.includes(item.needle));
      if (entry) used.set(entry, used.get(entry) + 1);
      else if (inScope.has(file)) unexplained.push(`${file}:${index + 1}: ${line.trim().slice(0, 120)}`);
    });
  }
  const stale = ALLOWED.filter((entry) => used.get(entry) !== (entry.count || 1)).map((entry) => `${entry.file}: ${entry.needle} (${used.get(entry)} statt ${entry.count || 1})`);
  return { unexplained, stale };
}

test("der Bereich ist nicht leer und jede Datei darin gibt es", () => {
  expect(SCOPE.length).toBeGreaterThan(100);
  for (const file of SCOPE) expect(() => readFileSync(path.join(root, file), "utf8"), file).not.toThrow();
});

test("keine neue Kürzung an Titeln, Namen, Daten, Orten oder Rollen - nur die erlaubten mit Grund", () => {
  expect(findings().unexplained).toEqual([]);
});

test("die Liste der Ausnahmen ist aktuell: jede trifft genau so oft wie angegeben", () => {
  expect(findings().stale).toEqual([]);
});

test("jede Ausnahme hat einen Grund", () => {
  for (const entry of ALLOWED) expect(entry.why.length, entry.needle).toBeGreaterThan(8);
});

// Teil 2 (Stufe 1 von #1314): alle übrigen Dateien nach dem Ratschen-Prinzip (wie styles/colors.test.js). Gezählt wird
// je Datei jede Kürzung (lineCuts: in JS/JSX Klassen, beliebige Werte, Inline-Stile und die Verwendung der Kürz-Klassen
// aus dem CSS; in CSS `text-overflow: ellipsis` und `-webkit-line-clamp: N`), ohne die erlaubten Vorschau-Texte aus
// ALLOWED. Die Zahl je Datei steht in styles/truncate.baseline.json: mehr ist eine neue Kürzung (rot), weniger heißt, die
// Grundlinie mitzusenken. Neue Dateien stehen nie darin. Wer an einer Stelle wirklich nur Vorschau-Text kürzt, trägt sie
// mit Grund in ALLOWED ein statt die Zahl zu erhöhen.

const BASELINE = JSON.parse(readFileSync(path.join(root, "styles/truncate.baseline.json"), "utf8"));

/** Kürzungen in einem Text: JS/JSX zählt Klassen, Werte, Stile und Kürz-Klassen, CSS zählt Regeln; ALLOWED zählt nicht. */
export function countCuts(text, { css = false, allowed = [], classes = CUT_CLASS_USE } = {}) {
  return text.split(/\r?\n/).reduce((sum, line) => {
    if (allowed.some((needle) => line.includes(needle))) return sum;
    return sum + lineCuts(line, { css, classes });
  }, 0);
}

/** Kürzungen je Datei außerhalb des Bereichs von Teil 1 (Pfad relativ zu src/), nur Dateien mit mindestens einer. */
export function countOutside() {
  const inScope = new Set(SCOPE);
  const result = {};
  for (const file of allSources(root)) {
    const name = rel(file);
    if (inScope.has(name)) continue;
    const allowed = ALLOWED.filter((entry) => entry.file === name).map((entry) => entry.needle);
    const count = countCuts(readFileSync(file, "utf8"), { css: name.endsWith(".css"), allowed });
    if (count) result[name] = count;
  }
  return result;
}

test("Gegenprobe: Klassen und CSS-Regeln zählen, line-clamp-none und ähnliche Namen nicht", () => {
  expect(countCuts('<h3 className="truncate">{t}</h3>\n<p className="line-clamp-2">{x}</p>')).toBe(2);
  expect(countCuts('className="line-clamp-none tls-truncate-x truncated [-webkit-line-clamp:none]"')).toBe(0);
  expect(countCuts(".a { text-overflow: ellipsis; }\n.b { -webkit-line-clamp: 2; line-clamp: 2; }", { css: true })).toBe(2);
  expect(countCuts('<p className="truncate">{x}</p>', { allowed: ['truncate">{x}'] })).toBe(0);
});

test("Gegenprobe (Review S6): text-ellipsis, beliebige Werte, Inline-Stile und Kürz-Klassen aus dem CSS zählen", () => {
  expect(countCuts('className="text-ellipsis line-clamp-[3] [-webkit-line-clamp:2] sm:[text-overflow:ellipsis]"')).toBe(4);
  expect(countCuts('style={{ textOverflow: "ellipsis", WebkitLineClamp: 2 }}\nstyle={{ WebkitLineClamp: "3" }}')).toBe(3);
  expect(countCuts('style={{ textOverflow: "clip", WebkitLineClamp: "none" }}')).toBe(0);
  const names = cuttingClasses([
    ".x-name { overflow: hidden; text-overflow: ellipsis; }\n@media (min-width: 1px) { .y-row .y-cell, .z > .z-text { -webkit-line-clamp: 2; } }",
    "/* .kommentar { text-overflow: ellipsis; } */ .frei { -webkit-line-clamp: none; } .w span:last-child { text-overflow: ellipsis; }",
  ]);
  expect(names).toEqual(["x-name", "y-cell", "z-text"]);
  const classes = classPattern(names);
  expect(countCuts('<span className="x-name">{a}</span> <b className={`y-cell ${x}`}>{b}</b> <i className="x-name-long y-row">', { classes })).toBe(2);
  // Was Stufe 2 und 3 umbrechen lassen, zählt nicht mehr. Die letzte Kürz-Klasse aus dem CSS (Map-Namen der Team-Liga)
  // ist mit ihr gegangen (#2025) - eine neue erscheint hier und muss bewusst dazukommen.
  expect(CUT_CLASS_NAMES).toEqual([]);
  for (const name of ["tls-head-name", "tls-standing-name", "tls-sched-name", "tls-podium__name", "tls-veto-card__name", "tls-league-strip__label",
    "tv-standings__name", "tv-standings__nametext", "tv-call__station", "tls-print-ellipsis", "tls-print-slot__name"]) {
    expect(CUT_CLASS_NAMES).not.toContain(name);
  }
});

test("außerhalb von Teil 1: keine neue Kürzung - je Datei höchstens so viele wie in der Grundlinie", () => {
  const problems = Object.entries(countOutside())
    .filter(([file, count]) => count > (BASELINE.dateien[file] || 0))
    .map(([file, count]) => `${file}: ${count} Kürzungen (Grundlinie ${BASELINE.dateien[file] || 0}) - umbrechen statt „…“ (tls-wrap)`);
  expect(problems).toEqual([]);
}, 30_000);

test("die Grundlinie ist knapp: wer Kürzungen entfernt, senkt die Zahl mit", () => {
  const found = countOutside();
  const stale = Object.entries(BASELINE.dateien)
    .filter(([file, count]) => (found[file] || 0) !== count)
    .map(([file, count]) => `${file}: Grundlinie ${count}, gefunden ${found[file] || 0}`);
  expect(stale).toEqual([]);
  for (const file of Object.keys(BASELINE.dateien)) expect(SCOPE.includes(file), `${file} gehört zu Teil 1`).toBe(false);
}, 30_000);

test("der Baustein bricht an Wortgrenzen um, trennt deutsch und schneidet nichts ab", () => {
  const css = readFileSync(path.join(root, "index.css"), "utf8");
  const rule = css.split("\n").find((line) => line.startsWith(".tls-wrap {")) || "";
  expect(rule).toContain("overflow-wrap: anywhere");
  expect(rule).toContain("hyphens: auto");
  expect(rule).toContain("min-width: 0");
  expect(rule).not.toContain("ellipsis");
  expect(readFileSync(path.join(process.cwd(), "index.html"), "utf8")).toContain('<html lang="de">');
});
