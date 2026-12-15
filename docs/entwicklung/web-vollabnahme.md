# Web-Vollabnahme in Teilen (#993)

Wie die ganze Web-Suite (Lint, Build, Vitest, Playwright) auf einem **geteilten, ausgelasteten Rechner** im
Vordergrund und in Teilen unter 10 Minuten läuft – und wie man Last-Zeitüberschreitungen von echten Fehlern trennt.
Die CI bleibt die maßgebliche Vollabnahme (E2E in 6 Teilen, [GitHub-Automatik](github.md)); dieser Ablauf ist die
lokale Probe davor.

## Ablauf

Alles aus `frontend/`, Node 24, mit eigenem `TMPDIR` im Arbeitsordner (siehe unten):

```bash
yarn install --frozen-lockfile      # frisch, ~15 s
yarn lint && yarn build             # ~90 s und ~20 s
# Vitest in 12 Teilen (je ~100–200 s), nie alles in einem Aufruf (>9 min unter Last)
for i in $(seq 1 12); do npx vitest run --shard=$i/12 --maxWorkers=4 --reporter=dot; done
# E2E: Testliste je Teil nach gemessener Dauer planen, dann mit begrenzten Workern laufen lassen
node scripts/e2e-shards.mjs plan 3/16 /tmp/e2e-teil.txt
E2E_PORT=3993 E2E_ISOLATED=1 E2E_WORKERS=3 E2E_OHNE_PRUEFTOR=1 npx playwright test --test-list=/tmp/e2e-teil.txt
```

- `E2E_PORT` + `E2E_ISOLATED=1` geben jedem Lauf einen eigenen Vite-Dienst; ein hängengebliebener Dienst
  (`… is already used`) wird mit seiner PID beendet, nicht mit `pkill -f`.
- `E2E_OHNE_PRUEFTOR=1` lässt die Prüftor-Tests weg; sie laufen im CI-Job „Prüftor“.
- Jeder Teil läuft im Vordergrund mit `timeout` unter 10 Minuten. Was ein Teil nicht schafft, übernimmt die CI.

## Gemessen am 15.12.2026 (main `dd34e81b`, Last 20–55 auf 12 Kernen)

| Stufe | Ergebnis |
| --- | --- |
| Install (`--frozen-lockfile`) | grün, 14 s |
| Lint | 0 Fehler, 1 Warnung (`AnalyticsHead.jsx` `no-console`) |
| Build | grün, 19 s |
| Vitest, 12 Teile | 1132 Dateien, 9 348 Tests: alle grün (drei davon erst im Einzellauf, siehe unten) |
| E2E, Teile 1 und 2 von 16 | 241–270 von 255–280 Tests in 9 min, ohne Fehler außer einem Lastfall, danach Zeitlimit durch Last |

## Rote Tests unter Last sind kein Produktfehler

Beim ersten Durchlauf fielen unter Last vier Tests, **alle einzeln und ohne Last grün**:

| Test | Einzellauf |
| --- | --- |
| `BracketTree.tv.test.jsx` – TV-Linien enden in der Zeile ihres Platzes | grün |
| `MeinBereich.test.jsx` – Einwilligungen des Vereins | grün |
| `IncidentPanel.test.jsx` – Antwortzeit um, Seite lädt einmal neu | grün |
| `achievements-light.spec.js` (Handy) – Aufklappen in unter einer Sekunde | grün |

Regel: Ein roter Test zählt erst als Fehler, wenn er **einzeln** (`npx vitest run <Datei>` bzw.
`npx playwright test <Datei> --workers=1`) auf ruhigem Rechner wieder rot wird. Zeitmessende Tests (Aufklappen in
unter einer Sekunde, Antwortzeit) sind die ersten, die bei Last kippen.

## Offen

- Vollständiger lokaler E2E-Durchlauf in 16 Teilen: auf dem geteilten Rechner nicht in 10 Minuten je Teil zu schaffen;
  die CI führt ihn in 6 Teilen aus.
- Gefüllte/lange Zustände bei 320/390/768/1366 px, 403/404/5xx und Schriftvergrößerung: vorhanden in
  `zustands-schilder`, `a11y-pages`, `schrift-treppe`, `lesetext`, `bracket-lines` u. a.; Lücken stehen in der
  [Teststrategie](teststrategie.md). Ein eigener Spec für vertauschte Antworten je Auditfall folgt in einem eigenen PR.
