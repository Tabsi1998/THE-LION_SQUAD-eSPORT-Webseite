# GitHub-Automatik: Workflows, Releases, Vorlagen und Einstellungen

Was auf GitHub von selbst passiert, wie Website-Releases entstehen und welche Einstellungen dafür gesetzt sein
müssen (#1734). Die Prüfregeln selbst stehen in [`CLAUDE.md`](../../CLAUDE.md) und in den Workflows.

## Workflows auf einen Blick

| Workflow | Wann | Was |
| --- | --- | --- |
| [CI](../../.github/workflows/ci.yml) | PR (kein Entwurf), Merge auf `main`, jede Nacht voll, von Hand voll | Geheimnis-Scan und Doku-Links immer, sonst nur die Jobs der berührten Bereiche ([Pfade → Jobs](#welche-jobs-bei-welchen-pfaden-laufen)); „CI-Ergebnis“ ist Pflicht für `main`; Nachtlauf rot → Issue „Nächtliche CI rot“ |
| [CodeQL](../../.github/workflows/codeql.yml) | PR, Merge mit Code, montags, von Hand | Sicherheits-Analyse für JavaScript/TypeScript und Python |
| [PR-Titel](../../.github/workflows/pr-title.yml) | jeder PR, auch beim Umbenennen | Titel beginnt mit `feat:`, `fix:` … (siehe unten) |
| [PR-Labels](../../.github/workflows/labeler.yml) | jeder PR | Labels nach Ordner: `backend`, `web`, `app`, `documentation`, `github_actions`, `operations`, `dependencies` ([Regeln](../../.github/labeler.yml)) |
| [Dependabot Auto-Merge](../../.github/workflows/dependabot-auto-merge.yml) | PRs von Dependabot | Patch-Updates (x.y.Z) mergen sich nach grünen Pflicht-Prüfungen selbst |
| [Website-Release](../../.github/workflows/release-please.yml) | Merge auf `main`, von Hand | pflegt den Release-PR, nach dessen Merge Tag, Release, `CHANGELOG.md` |
| [Bildvergleich](../../.github/workflows/bildvergleich.yml) | PR mit Änderungen in `frontend/` (kein Entwurf) | vergleicht Bilder von Start, Turnier, Profil und Admin-Start mit main – nur Hinweis, keine Pflicht ([Bildvergleich](bildvergleich.md)) |
| [README-Bilder](../../.github/workflows/readme-screenshots.yml) | am Monatsersten, von Hand | nimmt die README-Bilder im Abnahme-Stand auf und schlägt sie als PR vor |
| [Nächtliche Abnahme](../../.github/workflows/nightly-abnahme.yml) | jede Nacht, von Hand | spielt den Event-Abend im [Abnahme-Stand](abnahme-lokal.md) durch, rot → Issue „Nächtlicher Abnahme-Test rot“ |
| [Zeitreise-Woche](../../.github/workflows/zeitreise-woche.yml) | montags, von Hand | Backend, Web und App mit der Uhr in 1, 6 und 12 Monaten ([Zeitreise-Probe](zeitreise.md)), rot → Issue „Zeitreise: Test kippt ab …“ |
| [Externe Links](../../.github/workflows/links.yml) | montags, von Hand | ruft alle http(s)-Links der Markdown-Dateien ab, tote Links landen in einem Issue |
| [Expo-Patches](../../.github/workflows/expo-updates.yml) | am 3. jedes Monats, von Hand | `npx expo install --fix` im installierten SDK, PR mit Auto-Merge nach grünen Pflicht-Prüfungen |
| [Größere Updates](../../.github/workflows/major-updates.yml) | am 5. jedes Monats, von Hand | Issue mit neuen Hauptversionen und neuem Expo-SDK – nichts wird eingespielt |
| [Mobile APK Release](../../.github/workflows/mobile-release.yml) | nur von Hand | Notweg für eine signierte APK, siehe [App-Releases](../../mobile/RELEASES.md) |

Von Hand starten: Reiter **Actions** → Workflow links wählen → **Run workflow**.

Das Repository ist öffentlich, Actions-Minuten auf den Standard-Runnern kosten deshalb nichts. Die CI läuft
trotzdem nur für die Bereiche, die eine Änderung berührt – das spart Wartezeit, nicht Geld: GitHub lässt etwa
20 Jobs gleichzeitig laufen, ein voller Lauf hat 26.

Alle Workflows laufen fest auf `ubuntu-24.04`, nicht auf `ubuntu-latest` (#1739): GitHub stellt `ubuntu-latest`
am 19.10.2026 auf Ubuntu 26 um. Der Umstieg kommt bewusst in einem eigenen PR, wenn Browser-Installation,
Docker und Playwright dort geprüft sind.

## CI in Teilen: unter 15 Minuten

Die CI soll von Push bis „CI-Ergebnis“ höchstens 15 Minuten brauchen (#2054). Dafür laufen die langen Suiten in
Teilen auf mehreren Rechnern gleichzeitig – mit denselben Tests und denselben Schwellen wie in einem Job:

| Job | Was |
| --- | --- |
| Doku-Links | Linkziele aller Markdown-Dateien und die Größe von `CLAUDE.md` (`scripts/check-doc-links.py`), bei jeder Änderung |
| Backend-Prüfungen | Kompilieren, Shell-Skripte, flake8, pip-audit (befristete Ausnahmen in `scripts/backend-audit.py`) |
| Backend-Tests (1/6 … 6/6) | je ein Sechstel der Testdateien, darin vier Prozesse (`pytest-xdist`, `--numprocesses=auto`) |
| Backend-Coverage | prüft, dass jede Testdatei in genau einem Teil lief, legt die Coverage aller Teile zusammen und verlangt wie bisher **35 % über das ganze Backend** |
| Backend-Abläufe auf MongoDB (1/2, 2/2) | je die Hälfte der Liga-, Squad-, Match- und Map-Abläufe auf echtem MongoDB, ein eigener Job prüft danach, dass jede Datei in genau einem Teil lief; jeder Prozess mit eigener Datenbank ([Abnahme lokal](abnahme-lokal.md#7-backend-abläufe-auf-echtem-mongodb), #2200) |
| Frontend | Compose- und Nginx-Konfiguration, Routen-Vertrag, Audit, ESLint, Build |
| Frontend-Unit-Tests (1/2, 2/2) | je die Hälfte der Vitest-Dateien (`--shard`), mit Blob-Bericht samt Coverage |
| Frontend-Coverage | legt beide Berichte zum Gesamtbericht zusammen (`--merge-reports`), wie vorher aus einem Lauf |
| Browser-Tests (1/6 … 6/6) | je ein Sechstel der Browser-Tests (Desktop und Handy) |
| Prüftor | Barrierefreiheit, Kontrast, Bundle, Ladezeit der Startseite am Handy und Bewegungsregeln gegen das gebaute dist; rot heißt nicht mergen ([Prüftor](prueftor.md), #1660) |
| Prüftor-Kommentar | schreibt bzw. aktualisiert den einen Kommentar des Prüftors im PR (nur PRs aus diesem Repo) |

Verteilt wird nach **gemessener Dauer**, nicht nach Zahl der Tests: die längsten Gruppen zuerst auf den Teil mit
der wenigsten Arbeit. Eine Gruppe ist im Backend eine Testdatei
([`shard_plan.py`](../../backend/tests/shard_plan.py), Variable `TEST_SHARD=n/gesamt`), bei den Browser-Tests eine
Testdatei je Projekt ([`e2e-shards.mjs`](../../frontend/scripts/e2e-shards.mjs)); eine Gruppe bleibt beisammen
und läuft wie bisher in ihrer Reihenfolge. Jeder Teil rechnet denselben Plan; die Browser-Teile prüfen ihre
Testliste vorab mit Playwright, der Coverage-Job die Backend-Teile hinterher. Neue Dateien ohne Messwert zählen
mit der mittleren Dauer je Test.

Das Zeitlimit der Backend-Teile (20 Minuten) liegt bewusst über dem Ziel: Die Rechner bei GitHub sind
unterschiedlich schnell, bis etwa um den Faktor 2 (#2896). Es soll nur hängende Läufe beenden.

**Dauern auffrischen**, wenn ein Teil deutlich länger braucht als die anderen – aus den Artefakten eines
grünen CI-Laufs (sie bleiben sieben Tage):

```bash
gh run download <lauf-id> -p "backend-test-results-*" -D ci-zeiten/backend
gh run download <lauf-id> -p "frontend-e2e-timings-*" -D ci-zeiten/browser
python scripts/test-shards.py durations ci-zeiten/backend/*/backend-junit-*.xml > backend/tests/shard-durations.json
cd frontend && node scripts/e2e-shards.mjs durations ../ci-zeiten/browser/*/e2e-durations-*.json > e2e/shard-durations.json
```

Die Abläufe auf MongoDB haben eigene Messwerte (`backend/tests/shard-durations-mongo.json`): Auf echtem MongoDB
kostet jeder Test einen festen Aufschlag, mit den Dauern von mongomock lief ein Teil über sein Zeitlimit (#3257). Ihr
Job lädt keine JUnit-Berichte hoch; gemessen wird lokal gegen einen MongoDB-Container
([Abnahme lokal](abnahme-lokal.md#7-backend-abläufe-auf-echtem-mongodb)), danach dieselbe Umrechnung:

```bash
FLOW_MONGO_URL=mongodb://127.0.0.1:27217 python scripts/flow_mongo_tests.py -n 4 --junitxml=ci-zeiten/mongo.xml
python scripts/test-shards.py durations ci-zeiten/mongo.xml > backend/tests/shard-durations-mongo.json
```

Lokal ändert sich nichts: `python -m pytest -m "not live"` und `yarn test:e2e` laufen wie bisher ganz.
Schneller geht das Backend lokal mit `-n auto` (pytest-xdist); jeder Prozess bekommt dabei einen eigenen
Upload-Ordner unter `UPLOAD_DIR`, die Datenbank im Speicher (mongomock) hat ohnehin jeder für sich.

## Welche Jobs bei welchen Pfaden laufen

Der erste Job „Bereiche und Geheimnis-Scan“ ordnet die geänderten Dateien eines PRs (Vergleich mit dem Stand, von dem
der Zweig abging) mit [`scripts/ci-changed-areas.py`](../../scripts/ci-changed-areas.py) Bereichen zu. Jeder Job prüft
seinen Bereich mit `if:` auf Job-Ebene (#2668). Ein übersprungener Job zählt in „CI-Ergebnis“ als grün; der Name der
Pflicht-Prüfung ändert sich nie. Filter mit `paths:` auf Workflow-Ebene gibt es bewusst nicht: Dann fehlte die
Pflicht-Prüfung ganz, und der PR hinge.

| Bereich | Jobs |
| --- | --- |
| immer | Bereiche und Geheimnis-Scan, Doku-Links, CI-Ergebnis |
| `backend` | Backend-Prüfungen, Backend-Tests (1/6 … 6/6), Backend-Coverage, Backend-Abläufe auf MongoDB (1/2, 2/2, Teile vollständig) |
| `frontend` | Frontend, Frontend-Unit-Tests (1/2, 2/2), Frontend-Coverage, Browser-Tests (1/6 … 6/6), Prüftor, Prüftor-Kommentar |
| `frontend_unit` | nur Frontend-Unit-Tests und Frontend-Coverage |
| `frontend_build` | nur Frontend (Konfiguration, Audit, Lint, Bau) – Release-PRs, siehe unten |
| `mobile` | Mobile App |
| `container` | Production container smoke |
| `prueftor` | nur Prüftor und Prüftor-Kommentar |

| Geänderter Pfad | Bereiche |
| --- | --- |
| `.github/**` (alle Workflows), `scripts/ci-changed-areas.py` | alle |
| Pfad, den keine Regel kennt (z. B. `docs/*.json`, `.release-please-manifest.json`) | alle – im Zweifel läuft ein Job |
| Release-PR von release-please, nur Version und Changelog | `frontend_build` (siehe unten) |
| `*.md` | keine (nur Doku-Links) |
| `docs/BETRIEB.md` | `backend` (ein Test liest den Text) |
| `mobile/*.md` (Changelog, Release-Anleitung, Play-Hinweis) | `mobile` |
| `frontend/PERFORMANCE_BUDGETS.md` | `prueftor` |
| `backend/**` | `backend`, `container` |
| `backend/models.py`, `backend/services/round_labels.py`, `levels.py`, `public_phase.py` | dazu `frontend_unit` (Vitest liest sie) |
| `frontend/**` | `frontend`, `container` |
| `frontend/src/lib/*.json` (Fälle, Länder, Rechte …) | dazu `backend`, `mobile` |
| `frontend/src/hilfe/*.json`, `frontend/src/hilfe/index.js` | dazu `backend`, `mobile` |
| Abzeichen-Kunst (`frontend/src/components/achievements/motifs/`, `badgeArt.jsx`) | dazu `backend`, `mobile` |
| `frontend/e2e/fixtures/**`, `frontend/src/**/*.cases.json`, `lib/motion.js`, `lib/meinBereich.js`, `styles/system.css` | dazu `mobile` |
| `frontend/nginx.conf`, `App.jsx`, `index.css`, `Dockerfile`, Flaggen und Logo in `public/` (und weitere, die Backend-Tests lesen) | dazu `backend` |
| `mobile/**` | `mobile` |
| `mobile/src/theme.ts`, `ImagePickField.tsx`, `LionArt.tsx`, `lib/teamColors.ts` | dazu `frontend_unit` |
| `mobile/src/notifications/channels.ts` | dazu `backend` |
| `backend/auth.py`, `services/permissions.py`, `league_permissions.py`, `team_colors.py`, die Shop-Routen | dazu `frontend_unit` (Vitest gleicht Rechte und Farben ab) |
| `backend/services/levels.py`, `push_notifications.py` | dazu `mobile` (Jest gleicht Stufen und Kanäle ab) |
| `scripts/**` | `backend` (dazu je nach Skript `frontend`, `mobile`, `container`) |
| `docker-compose*.yml`, `.env.example`, `.env.staging.example` | `frontend`, `container` (`docker-compose.yml` und `.env.example` auch `backend`) |
| `.env.abnahme.example` | alle (keine Regel) |
| `.gitignore`, `LICENSE`, `.editorconfig` | keine |

So startet ein reiner App-PR nur „Mobile App“, ein reiner Doku-PR nur die drei Jobs, die immer laufen, und ein
Backend-PR keine Browser-Tests: Die laufen gegen eine nachgestellte API (`page.route`), ein Backend-Stand ändert
ihr Ergebnis nicht. `mobile/src/faq/webFaq.generated.json` ist eine Kopie der Web-FAQ; ob sie zum Web passt, prüft
der App-Job – bei jeder Änderung an der Kopie und an `frontend/src/hilfe/`.

**Querverweise.** Liest ein Test eine Datei eines anderen Bereichs (Backend-Tests die FAQ, Vitest-Tests das Theme
der App, Jest-Tests die Turnierbäume des Webs), startet eine Änderung an dieser Datei auch den lesenden Job. Der
Wächter in [`test_ci_changed_areas_unit.py`](../../backend/tests/test_ci_changed_areas_unit.py) sucht die Pfade in
den Tests aller drei Bereiche (relativ, ab dem Repo-Stamm wie `path.join(repo, "backend/…")` und Dateien im Stamm
wie `.env.example`; Kommentarzeilen nicht) und wird rot, wenn ein neuer Querverweis in
`scripts/ci-changed-areas.py` fehlt. Pfade, die ein Test aus Variablen zusammensetzt, findet er nicht – die stehen
dort als feste Fälle.

**Release-PRs.** Der PR „chore: Website X.Y.Z veröffentlichen“ von release-please ändert nur
`.release-please-manifest.json`, `CHANGELOG.md` und die Zeile `version` in `frontend/package.json`. Kommt er aus einem
Zweig `release-please--…` dieses Repos, ruft die CI das Skript mit `--release-pr` auf. Das prüft an den Dateien, dass
es wirklich nur das ist: keine anderen Dateien, in `package.json` außer `version` nichts geändert, Manifest und
`package.json` mit derselben Version. Dann laufen nur Doku-Links (Changelog) und der Job „Frontend“ (Bau mit der neuen
Version); „CI-Ergebnis“ wird grün. Steht im PR mehr – etwa eine geänderte Abhängigkeit in `package.json` –, gelten die
Regeln wie bei jedem PR, und weil das Manifest keiner Regel zugeordnet ist, läuft alles.

**Alte Läufe abbrechen.** Bei PRs bricht ein neuer Push den laufenden CI-Lauf desselben Zweigs ab (`concurrency`
mit `cancel-in-progress`); auf `main` läuft jeder Lauf zu Ende, sonst zeigte das Badge „abgebrochen“.

**Auf `main`.** Nach jedem Merge läuft die CI noch einmal (#1734, für das Badge in der README) – mit denselben Regeln
wie im PR. Basis ist der vorige Stand von `main` (`github.event.before`). Alles läuft, wenn sich das nicht sicher
sagen lässt: bei einem Force-Push, ohne Vorgänger oder wenn Git den Unterschied nicht ermitteln kann. Dazu kommt
**jede Nacht ein voller Lauf** (01:30 UTC, also 02:30 Wien im Winter und 03:30 im Sommer) und auf Wunsch einer von
Hand (Actions → CI → Run workflow). Der Nachtlauf fängt, was zwischen den Bereichen durchrutscht, hält die Caches
(Yarn, pip, Browser) warm und lädt den Vergleichswert des Prüftors (`prueftor-main`) neu hoch. Er hat eine eigene
`concurrency`-Gruppe und verdrängt keinen wartenden Merge-Lauf. Am vollen Lauf auf `main` hängt sonst nichts: Es gibt
kein automatisches Deployment, release-please ist ein eigener Workflow, und die Coverage-Schwellen gelten je Lauf.
Ist der Nachtlauf rot, legt der Job „Nachtlauf als Issue“ das Issue **„Nächtliche CI rot“** an (Labels `testing`,
`bug`, `priority:P1`) oder kommentiert das offene – je Commit höchstens einmal; der erste grüne Nachtlauf kommentiert
und schließt es, wie bei der Liga-Abnahme.

## Tests ohne Wackeln

Ein Test, der nur unter Last rot wird, kostet einen ganzen CI-Lauf (#2390). Die CI-Rechner sind kleiner und voller
als ein PC: Was lokal in 50 ms erscheint, kommt dort manchmal erst nach einer Sekunde. Deshalb gilt: **auf einen
Zustand warten, nie auf eine Zeit oder einen Augenblick.** Globale Zeitgrenzen hochsetzen, mehr Wiederholungen
oder überspringen sind keine Lösung.

Vitest (Testing Library):

- Was erst nach einem Abruf oder im nächsten Durchgang erscheint, mit `findBy…` oder `waitFor` holen, nicht mit
  `getBy…`. Das gilt auch für den zweiten Abruf nach einem Klick.
- Viel `user.type` ist langsam: Lange Texte (Links, Absätze) mit `user.click(feld)` und `user.paste(text)` einfügen.
  Sonst reißt die Grenze von 5 s je Test oder die 1 s von `waitFor`. Wo das Tippen selbst geprüft wird, der einen
  Prüfung eine eigene Zeitgrenze geben (`waitFor(…, { timeout: 5000 })`, Test mit `}, 15_000)`), nie global.
- Uhrzeit und Datum nur mit fester Uhr (`runAtTestClock`/`TEST_NOW` aus `@/testClock`, `vi.setSystemTime`), und
  Uhrzeiten aus festen ISO-Zeiten mit Zone: Die CI läuft in UTC, der PC in Wien (siehe [Zeitreise](zeitreise.md)).

Playwright:

- Web-First-Prüfungen (`await expect(locator).toBeVisible()`, `toHaveText`, `toHaveCSS`) warten von selbst. Werte
  aus `evaluate`, `boundingBox()` oder `getAttribute` warten nicht: erst auf den Zustand warten, dann messen,
  oder gleich `await expect.poll(() => …)`.
- Was die nachgestellte API mitschreibt (`calls`, `posts`, `state.patches`), kommt nach dem Klick erst an:
  `await expect.poll(() => calls.length).toBe(1)` statt `expect(calls).toHaveLength(1)`.
- `waitForTimeout` nur, um zu zeigen, dass etwas **nicht** passiert. Für Bewegungen nicht zu einem Zeitpunkt
  messen, sondern die Animation selbst prüfen: `getComputedStyle(el).animationDelay` für eine Staffelung,
  `getAnimations()` mit `effect.getComputedTiming()` für „Bewegung reduzieren“. Vor dem Messen von Größen auf
  `document.fonts.ready` und auf das Ende der Animationen warten (`settled(page)` in `station-lead.spec.js`).
- Datum und Uhrzeit mit `page.clock` festlegen, nie vom echten Kalender abhängig (Advent, Ostern, Silvester).

So findet man Wackler, bevor die CI es tut:

```powershell
cd frontend
$env:TZ = "UTC"; npx vitest run --maxWorkers=12        # zwei davon gleichzeitig erzeugen Last
npx playwright test e2e/<datei>.spec.js --repeat-each=10 --workers=8
```

Welche Tests in der CI zuletzt rot oder „flaky“ waren, steht im Protokoll der Browser-Teile ganz unten
(„N flaky“ mit Liste) und bei Vitest in den `FAIL`-Zeilen.

## PR-Titel und Commits

Gemergt wird mit „Squash and merge“: Der PR-Titel wird zur Commit-Nachricht auf `main`, und daraus schreibt
release-please Version und Changelog. Der Titel beginnt deshalb mit einem Typ, der Rest bleibt Deutsch. Die
Commits im Zweig dürfen frei benannt sein.

| Typ | Wofür | Version | Im Changelog |
| --- | --- | --- | --- |
| `feat:` | neue Funktion | 1.**2**.0 | Neu |
| `fix:` | Fehler behoben | 1.1.**1** | Fehlerbehebungen |
| `perf:` | schneller | 1.1.**1** | Schneller |
| `docs:` | nur Doku | – | Dokumentation |
| `revert:` | Rücknahme | 1.1.**1** | Zurückgenommen |
| `chore:`, `refactor:`, `test:`, `ci:`, `build:`, `style:`, `deps:` | Pflege ohne sichtbare Änderung | – | – |
| `feat!:` / `fix!:` | bricht etwas | **2**.0.0 | mit Hinweis |

Beispiele: `feat: Turnierbaum zeigt den Sieger-Moment`, `fix(app): Anmeldung vergisst die Begleitperson`.
Ein Bereich in Klammern ist erlaubt, aber nicht nötig. Änderungen nur unter `mobile/` (und im App-Handbuch
`docs/handbuch/app.md`) zählen nicht für die Website-Version. **App-PRs** tragen `(app)` im Titel und ändern nur
dort – die Prüfung „App-PR nur in mobile/“ meldet sonst die Website-Dateien; die gehören in einen eigenen PR
(z. B. `test: …`), damit eine App-Neuheit nicht im Changelog der Website landet.

## Releases der Website

1. Nach jedem Merge auf `main` öffnet oder aktualisiert release-please den PR
   **„chore: Website X.Y.Z veröffentlichen“** mit der nächsten Version und dem Changelog-Entwurf.
2. Wenn du veröffentlichen willst: diesen PR mergen. Daraus entstehen Tag `vX.Y.Z`, ein GitHub-Release und der
   Eintrag in [`CHANGELOG.md`](../../CHANGELOG.md); `frontend/package.json` bekommt dieselbe Version.
3. Den Server spielst du danach wie gewohnt ein ([UPDATE](../../UPDATE.md)) – es gibt kein automatisches
   Deployment.

**Wann veröffentlichen?** Nicht nach jedem Fix. Der Release-PR sammelt still; veröffentlicht wird bewusst – mal
ein größerer Meilenstein mit Neuem und Fixes, mal ein paar Fixes, mal ein einzelner wichtiger Fix.

**Mehrere Einträge je PR.** Beim „Squash and merge“ wird ein PR sonst zu genau einer Zeile (der Titel). Bringt
ein PR mehrere Neuerungen oder Fixes, steht im PR-Text ein Block – jede Zeile wird ein eigener Eintrag unter
„Neu“, „Fehlerbehebungen“ usw., und die Version richtet sich danach:

```
BEGIN_COMMIT_OVERRIDE
feat: TV zeigt „Auslosung bereit“ mit leuchtenden Zielspielen (#1634)
feat: Live-Warteschlange je Station am TV (#1634)
fix: Defekte Stationen erscheinen am TV mit „Bitte nicht benutzen“ (#1634)
END_COMMIT_OVERRIDE
```

Die Prüfung „Changelog-Block im PR-Text“ meldet Zeilen ohne Typ. Nur sichtbare Änderungen gehören hinein; Tests,
CI und Umbau bleiben draußen (oder als `test:`/`ci:` – die erscheinen nicht).

**Netto für Nutzer, nichts doppelt.** Ein Release beschreibt, was sich für Nutzer seit der letzten Version geändert
hat – kein Git-Log (Grundsatz nach „Keep a Changelog“):

| Fall | Im Release |
| --- | --- |
| neue Funktion | eine Zeile unter „Neu“, egal wie viele Commits |
| Nachbesserung im selben PR (Prüfungs-Befund, eigener Fehler) | keine eigene Zeile |
| Fix an Gemergtem, das noch **nicht** veröffentlicht ist | keine eigene Fehlerbehebung; bei Bedarf den Block des ursprünglichen PRs anpassen (release-please liest ihn auch nach dem Merge) |
| Fix an schon **Veröffentlichtem** | eigene Zeile unter „Fehlerbehebungen“ |

Vor jedem Release wird die fertige Liste im Release-PR durchgesehen (Doppeltes, Unverständliches) und erst dann
gemergt.

**Lesbares Changelog.** Nach jedem Lauf räumt [`scripts/tidy_changelog.py`](../../scripts/tidy_changelog.py) den
Release-PR auf und beim Veröffentlichen den Text des GitHub-Release: je Eintrag nur die Issue-Nummer („(#1634)“,
ohne PR-Link und Commit-Hash), Überschrift „1.2.0 (19.10.2026)“.

Die erste Version ist **1.0.0** und umfasst alles ab dem Stand vom 15.10.2026. Die App behält ihren eigenen
Ablauf mit Tags `mobile-v*` ([App-Releases](../../mobile/RELEASES.md)). Der Server holt App-Updates nur aus
Releases mit genau diesem Tag-Muster (`backend/services/github_releases.py`), Website-Releases stören ihn
nicht. Die Markierung „Latest“ auf GitHub trägt immer das zuletzt veröffentlichte Release, egal ob Website
oder App; die README-Badges filtern deshalb nach dem Release-Namen: „Website“ auf `v*`, „App“ auf `LionsAPP*`.

**Pflicht-Prüfungen im Release-PR.** PRs, die ein Workflow mit dem eingebauten `GITHUB_TOKEN` öffnet, starten
keine weiteren Workflows – CI und CodeQL laufen dort also nicht von selbst, und die Regel für `main` lässt den
Merge nicht zu. Zwei Wege:

- **Einmal einrichten (empfohlen):** fein granulierten Token anlegen und als Secret `RELEASE_PLEASE_TOKEN`
  speichern (Anleitung unten). Release-PR und Bilder-PR prüfen sich dann selbst.
- **Ohne Token:** den Release-PR einmal **schließen und wieder öffnen**. Dann starten CI und CodeQL wie bei jedem
  anderen PR.

Auto-Merges (Dependabot, Expo-Patches) schaltet der Workflow mit `RELEASE_PLEASE_TOKEN` ein; der Merge zählt dann
als Merge des Betreibers und löst auf `main` CI und release-please aus. Für Dependabot muss der Token zusätzlich
als **Dependabot-Secret** liegen (Tabelle unten), weil Workflows, die Dependabot startet, nur diese Secrets sehen.

## Updates: was automatisch kommt und was nicht

| Art | Weg | Automatisch gemergt? |
| --- | --- | --- |
| Patch (x.y.**Z**) von npm, pip, Actions | Dependabot, montags | ja, nach grünen Pflicht-Prüfungen |
| Minor (x.**Y**.0) | Dependabot, montags | nein – du prüfst und mergst |
| Expo-Patches im installierten SDK | Workflow „Expo-Patches“, monatlich | ja, nach grünen Pflicht-Prüfungen |
| Major (**X**.0.0), neues Expo-SDK | nur der Bericht „Größere Updates“ als Issue | nie |

## Größere Updates

Der Bericht ([`scripts/major-updates-report.py`](../../scripts/major-updates-report.py)) listet einmal im Monat in
einem Issue, wo es eine neue Hauptversion gibt. Unter 1.0 zählt schon eine neue Minor-Version, so wie SemVer es
vorsieht. Pakete, die das Expo-SDK vorgibt (`expo-*`, React, React Native …), stehen nicht einzeln darin;
stattdessen meldet er ein neues SDK.

So gehst du ein größeres Update an:

1. Ein Issue, ein Paket (oder ein Expo-SDK). Den Changelog des Pakets lesen, vor allem „Breaking Changes“.
2. Zweig `chore/<nr>-<paket>-<version>`, Update einspielen, lokal prüfen (`python scripts/local_check.py`).
3. Expo-SDK: `npx expo install expo@latest --fix` in `mobile/`, dann `npx expo-doctor` und die
   [Geräteabnahme](../../mobile/RELEASE_SMOKE_TEST.md), bevor eine App-Version veröffentlicht wird.
4. PR mit `chore:` (oder `feat!:`, wenn sich für Nutzer etwas sichtbar ändert), CI grün, mergen.

## Doku-Screenshots neu aufnehmen

[`scripts/render_doc_images.py`](../../scripts/render_doc_images.py) lässt alle Specs mit Bildausgabe laufen und
ersetzt in `docs/assets` und `docs/handbuch/bilder` die vorhandenen Bilder mit gleichem Namen (#2733). Die rohen
Aufnahmen gehören in einen Ordner außerhalb des Repos:

```bash
python scripts/render_doc_images.py aufnehmen --ziel /tmp/doku-bilder            # nachgestellte API
ABNAHME_SHOTS=/tmp/doku-bilder/abnahme bash scripts/run_abnahme_all.sh up         # eigener Abnahme-Stand
ABNAHME_SHOTS=/tmp/doku-bilder/abnahme bash scripts/run_abnahme_all.sh run
python scripts/render_doc_images.py uebernehmen --ziel /tmp/doku-bilder
```

Jeden Treffer vor dem Commit ansehen: Nicht jede Aufnahme zeigt denselben Ausschnitt und Zustand wie das alte
Bild. `--nur-liste <datei>` beschränkt das Ersetzen auf die angeführten Pfade. Mit `--budget <sekunden>` läuft
`aufnehmen` in Teilen und macht beim nächsten Aufruf weiter. Hilfe-Bilder: [FAQ-Doku](hilfe-bilder.md).

Doku-Bilder ohne eigene Feature-Spec haben eine Szene in `frontend/e2e/doku-bilder/` (nachgestellte API, nur
erfundene Daten). Die Tests laufen normal mit und prüfen, dass jede Szene steht; mit `DOKU_BILDER=1` schreiben sie
das Bild direkt an seinen Platz in `docs/`:

```bash
cd frontend && DOKU_BILDER=1 npx playwright test e2e/doku-bilder --project=chromium
```

Bilder, für die es noch keine wiederholbare Aufnahme gibt, stehen in
`backend/tests/contracts/bilder_altes_blau.txt`.

## README-Bilder

Die Bilder in [`docs/assets/readme/`](../assets/readme) zeigen nur Testdaten aus dem
[Abnahme-Stand](abnahme-lokal.md). Der Workflow „README-Bilder“ baut den Stand, befüllt ihn mit
`scripts/seed_abnahme.py` und nimmt mit
[`readme-screenshots.spec.js`](../../frontend/e2e/abnahme/readme-screenshots.spec.js) auf. Von Hand am eigenen
Rechner, wenn der Abnahme-Stand läuft und befüllt ist:

```bash
cd frontend
ABNAHME=1 E2E_BASE_URL=http://127.0.0.1:23000 README_SHOTS=../docs/assets/readme \
  npx playwright test e2e/abnahme/readme-screenshots.spec.js --project=chromium --workers=1
```

Das Banner (`banner-dark.png`, `banner-light.png`) ist aus den Brand-Bildern in
`frontend/public/assets/brand/` gebaut und ändert sich nur mit dem Logo.

## Einstellungen auf GitHub

Was nicht in Dateien steht, sondern in den Einstellungen des Repositorys gesetzt wird:

| Wo | Was | Wofür |
| --- | --- | --- |
| Settings → General → Pull Requests | „Allow squash merging“ → Standard-Nachricht **„Pull request title“** | Commit auf `main` = PR-Titel, auch bei PRs mit einem einzigen Commit |
| Settings → General → Pull Requests | „Allow auto-merge“ an (schon gesetzt) | Dependabot Auto-Merge |
| Settings → Actions → General → Workflow permissions | „Allow GitHub Actions to create and approve pull requests“ an | Release-PR und Bilder-PR |
| Settings → Advanced Security | „Private vulnerability reporting“ an | Meldeweg aus [SECURITY](../../SECURITY.md) und den Issue-Vorlagen |
| Settings → General → Social preview | Bild hochladen: `frontend/public/assets/brand/og-default.png` | Vorschau beim Teilen des Repo-Links |
| Startseite → Zahnrad bei „About“ | Beschreibung, Website `https://lionsquad.at`, Topics | Kurzprofil des Repos |
| Settings → Secrets and variables → Actions | Secret `RELEASE_PLEASE_TOKEN` (optional, siehe unten) | Pflicht-Prüfungen in Release- und Bilder-PRs |
| Settings → Secrets and variables → Dependabot | dasselbe Secret `RELEASE_PLEASE_TOKEN` | Dependabot-Auto-Merge löst CI und Release aus |
| Settings → Rules → „main schützen“ | „CI-Ergebnis“ und CodeQL als Pflicht (schon gesetzt), dazu „PR-Titel prüfen“ | Merge nur mit grünen Prüfungen und gültigem Titel, auch für Auto-Merge |

**Token für `RELEASE_PLEASE_TOKEN`:** GitHub → Profilbild → Settings → Developer settings → Personal access
tokens → Fine-grained tokens → Generate new token. Repository access: nur dieses Repository. Permissions:
Contents **Read and write**, Pull requests **Read and write**. Ablaufdatum setzen und rechtzeitig erneuern. Den
Wert nur im Secret speichern – nie in Dateien, Issues oder Chats.

## Vorlagen

- Issues: Formulare [Fehler melden](../../.github/ISSUE_TEMPLATE/fehler.yml) und
  [Idee vorschlagen](../../.github/ISSUE_TEMPLATE/idee.yml), dazu Verweise auf die private Sicherheitsmeldung und
  das Kontaktformular ([Auswahl](../../.github/ISSUE_TEMPLATE/config.yml)).
- Pull Requests: [Vorlage](../../.github/pull_request_template.md) mit Titel-Hilfe und Prüfliste.
- [CODEOWNERS](../../.github/CODEOWNERS): Der Betreiber wird bei jedem PR als Prüfer eingetragen.
