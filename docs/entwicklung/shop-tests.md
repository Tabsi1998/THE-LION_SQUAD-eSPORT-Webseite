# Shop: Teststrategie ohne Produktionskosten (#1728)

Ziel: Fast alles läuft automatisch und kostenlos. Echtes Printful wird nur gelesen oder mit Entwürfen angesprochen,
die nie produziert werden. Genau **eine** echte Bestellung kostet Geld, und zwar vor dem Livegang. Fachliche
Beschreibung des Shops: [`docs/SHOP.md`](../SHOP.md). Testebenen allgemein: [Teststrategie](teststrategie.md).

| Stufe | Gegen | Kostet | Wer, wann | Stand |
| --- | --- | --- | --- | --- |
| 1 | Fake von Printful und Dolibarr, Vertrag, `page.route` | nichts | jeder PR, lokal und CI | läuft, Lücken unten |
| 2 | echtes Printful, nur lesend und Entwürfe | nichts | Obmann auf dem Abnahme-Stand | vorbereitet |
| 3 | echtes Printful, eine bestätigte Bestellung | eine Bestellung | Obmann, einmal vor dem Livegang | vorbereitet |

Grundregeln für alle Stufen:

- **Schreibende Tests nie gegen Produktion**, nur gegen den Abnahme-Stand (`docker-compose.abnahme.yml`,
  `.env.abnahme.example`, [Abnahme lokal](abnahme-lokal.md)).
- **Testschlüssel getrennt vom Produktivschlüssel.** Der Printful-Schlüssel der Abnahme steht nur in deren
  Shop-Einstellungen (verschlüsselt), nie im Repository, in Issues, PRs oder Logs.
- **Keine echten Personendaten.** Erfundene Gamertags, Anschrift ist die Vereinsadresse.

## Stufe 1: automatisch, ohne Printful

Läuft in jedem PR. Lokal in den Gruppen `backend` und `frontend` von `scripts/local_check.py`, in der CI in den
Jobs für Backend und Web. Es gibt keinen eigenen Schalter: Shop-Tests sind normale Tests.

| Baustein | Ort | Was er sichert |
| --- | --- | --- |
| Vertrag | `backend/tests/contracts/printful/` (`openapi-v2-excerpt.json`, `manifest.json`) | Ausschnitt der API-Beschreibung von Printful v2 mit Quelle und Abrufdatum |
| Fake | `backend/tests/printful_fake.py` | Jeder Aufruf und jede Antwort wird gegen den Vertrag geprüft. Fehler (Zeitüberschreitung, 429, 5xx, 400), Produktoptionen, Druckflächen und Webhook-Signatur lassen sich einspielen |
| Vertrag selbst | `backend/tests/test_printful_contract_unit.py` | Vertrag, Fake und Client passen zusammen: jede Operation hat eine Antwort im Fake, jeder Aufruf im Client steht unter dem richtigen Namen im Vertrag, kein toter Weg, alle `$ref` lösen sich, die Prüfung schlägt wirklich an |
| Client | `backend/tests/test_printful_client_unit.py` | Katalog, Schätzung, Entwurf (bestätigt nie), Bestätigen nur mit Notschalter, Dateien, Mockups, Fehlerklassen, Wiederholen |
| Shop-Logik | `backend/tests/test_shop_*` | Produkte, Druckdateien, Gamertag, Testentwurf, Preise, Statusmaschine, Vorab-Prüfung, Rechte |
| Dolibarr | `backend/tests/dolibarr_fake.py`, `tests/contracts/vereine-openapi.json` | Rechnungen und Mitgliedschaft ohne echtes Dolibarr |
| Web | `frontend/e2e/shop-*.spec.js` (Playwright, API über `page.route`), Vitest in `frontend/src` | Verwaltung des Shops bei 390 und 1440 px |

Einzeln ausführen (aus dem Repo-Stamm):

```bash
APP_ENV=test MONGO_URL=mongodb://127.0.0.1:27017 DB_NAME=tls_ci DISABLE_SCHEDULER=true CI=true \
  python -m pytest -q backend/tests/test_printful_contract_unit.py backend/tests/test_printful_client_unit.py
```

**Wenn Printful seine API ändert:** den Ausschnitt in `openapi-v2-excerpt.json` aus der Quelle im Manifest neu
abschreiben, `retrieved` setzen und die Tests laufen lassen. Was nicht mehr passt, scheitert dann am Vertrag und
nicht erst bei Printful.

### Offene Lücken in Stufe 1

Diese Punkte hängen an Arbeiten, die noch nicht in `main` sind. Sie kommen mit eigenen PRs dazu:

- **Webhooks mit aufgezeichneten Beispielen** (nach #1720): echte Beispielmeldungen von Printful (Sendung, Stand
  geändert, Fehler) als Dateien neben dem Vertrag. Der Fake signiert sie, die Tests spielen sie gegen die
  Webhook-Route.
- **Playwright für Gast, Mitglied, Nicht-Mitglied und Finanzen** (nach Warenkorb #1713 und Shop-Seiten #1712):
  Ende-zu-Ende vom Produkt bis zur Bestellung, API über `page.route`. Heute gibt es nur die Verwaltung.

## Stufe 2: echtes Printful, nur lesend und Entwürfe

**Nicht automatisch.** Der Obmann macht das auf dem Abnahme-Stand mit einem eigenen Printful-Schlüssel. Ein
Entwurf bei Printful wird nie produziert und nie berechnet, er wird danach wieder gelöscht. Alles läuft über die
Verwaltung. Ein Skript braucht es nicht, und so landet kein Schlüssel auf einem anderen Rechner.

Vorbereitung:

1. Abnahme-Stand starten ([Abnahme lokal](abnahme-lokal.md)) mit eigenem `SETTINGS_ENCRYPTION_KEY`. Der Wert aus
   `.env.abnahme.example` ist öffentlich und taugt nicht für einen echten Schlüssel.
2. Bei Printful einen **eigenen Schlüssel für die Abnahme** anlegen, mit den Rechten aus `docs/SHOP.md`
   („Schlüssel bei Printful“). Den Produktivschlüssel nicht verwenden. Ablaufdatum kurz wählen.
3. Verwaltung → Finanzen → Shop: Schlüssel hinterlegen, Stufe „Nur Admins (Test)“. **Notschalter bleibt aus.**
4. Vereinsadresse in den Rechtsangaben prüfen.

Ablauf, je Punkt ein Häkchen im Issue (ohne Schlüssel, Anschrift oder Namen):

| # | Schritt | Erwartung |
| --- | --- | --- |
| 1 | „Verbindung testen“ | Store wird gefunden |
| 2 | Produktsuche, ein Produkt übernehmen (Gildan 5000 oder Testshirt) | Varianten, Druckflächen, Preise und Lager werden geladen |
| 3 | Druckvorlagen laden | Pixelgrößen wie in `manifest.json` („checked_against_official_templates“) |
| 4 | Testentwurf: Vorschau | Kostenschätzung kommt, Bruttopreis passt zum Mitgliederpreis |
| 5 | Testentwurf an Printful senden | Entwurf im Printful-Dashboard sichtbar, Abgleich ohne Abweichungen |
| 6 | Im Printful-Dashboard Position und Druckdateien ansehen | Motiv sitzt richtig, Variante stimmt |
| 7 | Mockup (sobald #1710 da ist) | Bild kommt zurück |
| 8 | Testentwurf löschen | Entwurf bei Printful weg, Stand „gelöscht“ |
| 9 | Allover-Trikot mit Pflichtoption | Entwurf wird angenommen (Produktoption `stitch_color`) |
| 10 | Notschalter prüfen | „Bestätigen“ ist im Testentwurf nicht möglich |

Danach: Schlüssel bei Printful widerrufen oder bis Stufe 3 behalten, Ergebnis kurz im Issue #1728 festhalten.
Weicht eine Antwort vom Vertrag ab, kommt die Korrektur über ein eigenes Issue in Vertrag und Fake.

## Stufe 3: eine echte Testbestellung

**Kostet Geld, genau einmal, vor dem Livegang.** Voraussetzungen: Bestellablauf vollständig in `main` (Warenkorb
#1713, Bestellung und Rechnung, Webhooks #1720, Vorab-Prüfung #1719), Stufe 2 erledigt, Steuerfrage (#1701) für den
geplanten Verkauf geklärt.

1. Auf dem Abnahme-Stand (nicht Produktion) mit dem Schlüssel aus Stufe 2: ein Produkt mit Gamertag, ein Testkonto
   mit erfundenem Namen, Lieferanschrift = Vereinsadresse.
2. Bestellung aufgeben. Die Rechnung kommt aus dem Dolibarr der Abnahme, nie aus dem echten Vereins-Dolibarr. Zahlung
   von Hand als eingegangen markieren.
3. Vorab-Prüfung muss bestehen.
4. **Notschalter nur für diese eine Bestätigung einschalten**, bestätigen und danach sofort wieder ausschalten.
5. Webhooks verfolgen: Stand bis „versendet“ mit Sendungsnummer.
6. Ware prüfen: Größe, Farbe, Position und Schärfe des Drucks, Gamertag, Etikett, Verpackung.
7. Ergebnis ohne Personendaten in #1728 dokumentieren. Kosten verbuchen. Danach den Schlüssel der Abnahme bei Printful
   widerrufen.

Damit ist #1728 abgeschlossen.
