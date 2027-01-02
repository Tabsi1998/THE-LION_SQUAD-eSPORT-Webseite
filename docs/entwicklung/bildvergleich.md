# Bildvergleich der Hauptseiten

Jeder PR, der etwas in `frontend/` ändert, nimmt Bilder der wichtigsten Seiten auf und vergleicht sie mit main (#3060).
So fällt ein Design-Bruch auf, bevor jemand von Hand durchklickt.

| Seite | Adresse | Angemeldet als |
| --- | --- | --- |
| Start | `/` | niemand |
| Turnierseite | `/tournaments/sommer-cup` | niemand |
| Profil | `/u/testspieler` | Spieler (eigenes Profil) |
| Admin-Start | `/admin` | Superadmin |

Jede Seite als ganze Seite am PC (1440 × 900) und am Handy (Pixel 5).

## So läuft es

Der Workflow [Bildvergleich](../../.github/workflows/bildvergleich.yml) startet bei PRs, die kein Entwurf sind:

1. PR und seine Basis (main) auschecken. Beide Stände bekommen dieselbe Aufnahme aus dem PR
   ([`e2e/bildvergleich/`](../../frontend/e2e/bildvergleich/hauptseiten.spec.js),
   [`playwright.bildvergleich.config.js`](../../frontend/playwright.bildvergleich.config.js)).
2. main bauen und die Bilder aufnehmen (`--update-snapshots=all`).
3. Den PR bauen und mit Playwright (`toHaveScreenshot`) mit diesen Bildern vergleichen.
4. Bei Abweichungen: Warnung im Lauf, Tabelle der Seiten in der Zusammenfassung und das Artefakt **bildvergleich**.
   Darin `playwright-report/index.html` öffnen: Vorher, Nachher, Unterschied und ein Schieberegler je Seite.

Vorerst ist das nur ein Hinweis: Der Job bleibt grün und ist keine Pflichtprüfung. Eine Abweichung ist oft gewollt –
dann reicht ein Blick, ob nur das Gewollte anders ist.

## Was feststeht

Damit nur Änderungen am Code auffallen und nichts von selbst kippt:

- **Uhr:** Mittwoch, 17. Juni 2026, 12:00 in Wien (`page.clock.setFixedTime`) – kein Saison-Schmuck, Countdowns stehen.
- **API:** nachgestellt mit `page.route`, erfundene Testdaten, keine echten Mitglieder. Unbekannte Abrufe bekommen
  eine leere Liste.
- **Browser:** Sprache `de-AT`, Zeitzone Wien, dunkles Farbschema, reduzierte Bewegung, Animationen aus.
- **Cookie-Hinweis:** vorab gewählt.
- **Versionsnummer im Fuß:** abgedeckt, sie unterscheidet sich zwischen main und einem älteren PR-Stand.
- **Gebautes dist** wie beim [Prüftor](prueftor.md) (`scripts/serve-dist.mjs`), nicht der Entwicklungsserver.

Eine Abweichung zählt erst ab 0,1 % der Bildpunkte (`maxDiffPixelRatio`), Kantenglättung bleibt darunter.

## Lokal nachstellen

```bash
cd frontend
yarn build
# Vergleichsbilder aufnehmen (z. B. auf main) ...
BILDVERGLEICH=1 BILDVERGLEICH_DIR=/tmp/bilder npx playwright test -c playwright.bildvergleich.config.js --update-snapshots=all
# ... Zweig wechseln, neu bauen, vergleichen
yarn build
BILDVERGLEICH=1 BILDVERGLEICH_DIR=/tmp/bilder npx playwright test -c playwright.bildvergleich.config.js
npx playwright show-report
```

Ohne `BILDVERGLEICH=1` überspringt sich die Aufnahme. In den normalen E2E-Läufen ist sie nicht dabei
(`testIgnore` in `playwright.config.js`).

## Seite ergänzen

Außer den Hauptseiten nimmt `vereinsseiten.spec.js` „Über uns“ und Vorstand bei 390, 768, 1440 und 2560 px auf
(#1309, nur im Projekt „pc“, die Breite setzt der Test selbst).
`datums-kachel.spec.js` nimmt dort ebenso Startseite („Nächste Termine“) und Kalender mit der Datums-Kachel auf (#1318).

`kartenarten.spec.js` nimmt die sechs Seiten aus „Kein Kasten im Kasten“ (#1310) auf: Dashboard, Mitgliederbereich
und Event bei 390, 768, 1440 und 2560 px, dazu Start, Turnier und Profil bei 768 und 2560 px – PC und Handy hat für
diese schon `hauptseiten.spec.js`. Auch hier nur im Projekt „pc“. Die Datei steht für sich, denn der Workflow
kopiert nur `e2e/bildvergleich/` auf main.

`platzhalter.spec.js` nimmt Spielerliste und Turnierbaum bei 390, 768, 1440 und 2560 px auf (#1319): Personen ohne
Foto mit zwei Buchstaben auf der Farbe ihres Kontos, Mitglieder mit der kleinen Krone. Auch hier nur im Projekt „pc“.
Die Daten liegen in `platzhalter-daten.js` im selben Ordner, damit sie mit auf main kopiert werden. Weil die Aufnahme
auch auf main läuft, wartet sie nur auf Elemente, die es dort schon gibt; Buchstaben, Farbe und Krone prüft der normale
Test `e2e/platzhalter.spec.js` mit denselben Daten.

In `hauptseiten.spec.js` einen Eintrag in `PAGES` anlegen und die Abrufe der Seite in `mockApi` nachstellen. Termine
in den Testdaten fest zur Uhr oben setzen, nicht relativ zu heute. Lokal zweimal hintereinander vergleichen: Beide
Läufe müssen ohne Abweichung durchgehen, sonst flackert etwas (Zufall, Uhr, ein Abruf ohne Antwort).
