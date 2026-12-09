# Shop: Teststrategie ohne Produktionskosten (#1728)

Ziel: Fast alles läuft automatisch und kostenlos. Echtes Printful wird nur gelesen oder mit Entwürfen angesprochen,
die nie produziert werden. Genau **eine** echte Bestellung kostet Geld, und zwar vor dem Livegang. Fachliche
Beschreibung des Shops: [`docs/SHOP.md`](../SHOP.md). Testebenen allgemein: [Teststrategie](teststrategie.md).

| Stufe | Gegen | Kostet | Wer, wann | Stand |
| --- | --- | --- | --- | --- |
| 1 | Fake von Printful und Dolibarr, Vertrag, `page.route` | nichts | PRs im Backend bzw. Web, lokal und CI | läuft, Lücken unten |
| 2 | echtes Printful, nur lesend und Entwürfe | nichts | Obmann auf dem Abnahme-Stand | vorbereitet |
| 3 | echtes Printful, eine bestätigte Bestellung | eine Bestellung | Obmann, einmal vor dem Livegang | vorbereitet |

Grundregeln für alle Stufen:

- **Schreibende Tests nie gegen Produktion**, nur gegen den Abnahme-Stand (`docker-compose.abnahme.yml`,
  `.env.abnahme.example`, [Abnahme lokal](abnahme-lokal.md)).
- **Testschlüssel getrennt vom Produktivschlüssel.** Der Printful-Schlüssel der Abnahme steht nur in deren
  Shop-Einstellungen (verschlüsselt), nie im Repository, in Issues, PRs oder Logs.
- **Keine echten Personendaten.** Erfundene Gamertags, Anschrift ist die Vereinsadresse.

## Stufe 1: automatisch, ohne Printful

Lokal in den Gruppen `backend` und `frontend` von `scripts/local_check.py`, in der CI in den Jobs für Backend und
Web. Die CI überspringt Bereiche, die ein PR nicht berührt; die Backend-Tests laufen also bei jeder Änderung im
Backend, die Web-Tests bei jeder im Frontend. Es gibt keinen eigenen Schalter: Shop-Tests sind normale Tests.

| Baustein | Ort | Was er sichert |
| --- | --- | --- |
| Vertrag | `backend/tests/contracts/printful/` (`openapi-v2-excerpt.json`, `manifest.json`) | Ausschnitt der API-Beschreibung von Printful v2 mit Quelle und Abrufdatum |
| Webhook-Beispiele | `backend/tests/contracts/printful/webhooks/`, `backend/tests/test_shop_printful_webhook_examples_unit.py` | Meldungen in der Form des Vertrags (Sendung, Stand geändert, Fehler) mit erfundenen Werten. Der Fake signiert sie (`FakePrintful.webhook`), der Test spielt sie gegen `POST /api/shop/printful/webhook`. Quelle und Stand stehen im Manifest (`webhook_examples`) |
| Fake | `backend/tests/printful_fake.py` | Jeder Aufruf und jede Antwort wird gegen den Vertrag geprüft. Fehler (Zeitüberschreitung, 429, 5xx, 400), Produktoptionen, Druckflächen und Webhook-Signatur lassen sich einspielen |
| Vertrag selbst | `backend/tests/test_printful_contract_unit.py` | Vertrag, Fake und Client passen zusammen: jede Operation hat eine Antwort im Fake, jeder Aufruf im Client steht unter dem richtigen Namen im Vertrag, kein toter Weg, alle `$ref` lösen sich, die Prüfung schlägt wirklich an |
| Client | `backend/tests/test_printful_client_unit.py` | Katalog, Schätzung, Entwurf (bestätigt nie), Bestätigen nur mit Notschalter, Dateien, Mockups, Fehlerklassen, Wiederholen |
| Shop-Logik | `backend/tests/test_shop_*` | Produkte, Druckdateien, Gamertag, Testentwurf, Preise, Statusmaschine, Vorab-Prüfung, Rechte |
| Dolibarr | `backend/tests/dolibarr_fake.py`, `tests/contracts/vereine-openapi.json` | Rechnungen und Mitgliedschaft ohne echtes Dolibarr |
| Web | `frontend/e2e/shop-*.spec.js` (Playwright, API über `page.route`), Vitest in `frontend/src` | Verwaltung des Shops bei 390 und 1440 px |

Einzeln ausführen (aus dem Repo-Stamm):

```bash
APP_ENV=test MONGO_URL=mongodb://127.0.0.1:27017 DB_NAME=tls_ci DISABLE_SCHEDULER=true CI=true \
  python -m pytest -q backend/tests/test_printful_contract_unit.py backend/tests/test_printful_client_unit.py \
  backend/tests/test_shop_printful_webhook_examples_unit.py
```

**Wenn Printful seine API ändert:** den Ausschnitt in `openapi-v2-excerpt.json` aus der Quelle im Manifest neu
abschreiben, `retrieved` setzen und die Tests laufen lassen. Was nicht mehr passt, scheitert dann am Vertrag und
nicht erst bei Printful.

### Offene Lücken in Stufe 1

Diese Punkte hängen an Arbeiten, die noch nicht in `main` sind. Sie kommen mit eigenen PRs dazu:

- **Playwright für Gast, Mitglied, Nicht-Mitglied und Finanzen** (nach Shop-Seiten #1712 und Kasse #1714):
  Ende-zu-Ende vom Produkt bis zur Bestellung, API über `page.route`. Heute gibt es nur die Verwaltung.
- **Webhook-Beispiele mit einer echten Zustellung vergleichen** (Stufe 3): Die Beispiele sind aus dem Schema gebaut,
  Printful nennt in v2 keine fertigen Rümpfe. Weicht die echte Meldung ab, Beispiel und Vertrag nachziehen.

## Stufe 2: echtes Printful, nur lesend und Entwürfe

**Nicht automatisch.** Der Obmann macht das auf einem Abnahme-Stand mit einem eigenen Printful-Schlüssel. Ein
Entwurf bei Printful wird nie produziert und nie berechnet, er wird danach wieder gelöscht. Alles läuft über die
Verwaltung. Ein Skript braucht es nicht, und so landet kein Schlüssel auf einem anderen Rechner.

### Printful muss die Druckdateien erreichen

Printful holt die Druckdateien selbst ab. Deshalb verlangt der Testentwurf eine öffentliche **https**-Adresse
(`shop_print_files.public_url` aus `shop_designs._public_base_url()`; ohne sie meldet die Vorschau „Nicht sendbar“).
Der lokale Abnahme-Stand läuft nur auf `http://127.0.0.1:23000`, damit geht ab Schritt 5 nichts.

**Nicht den ganzen Abnahme-Stand ins Netz stellen.** Die Zugänge aus `seed_abnahme.py` und die Werte aus
`.env.abnahme.example` stehen im öffentlichen Repository, und der Stand hätte einen echten Printful-Schlüssel. Für
Stufe 2 und 3 gibt es deshalb einen **eigenen Shop-Stand**, getrennt vom Abnahme-Stand.

### Shop-Stand aufsetzen

Eigene Dateien **außerhalb des Repositorys**, etwa in `~/lsw-shoptest/`:

1. **`.env`:** Kopie von `.env.abnahme.example` mit diesen Änderungen:
   - `JWT_SECRET`, `SETTINGS_ENCRYPTION_KEY` und `MONGO_PASSWORD` neu erzeugen. Die Werte aus dem Beispiel sind
     öffentlich und taugen nicht für einen echten Schlüssel.
   - Eigene Ports, damit der Abnahme-Stand daneben laufen kann: `FRONTEND_PORT=24000`, `BACKEND_PORT=29001`.
   - `FRONTEND_URL`, `PUBLIC_BACKEND_URL` und `CORS_ORIGINS` auf `http://127.0.0.1:24000`. **`PUBLIC_BACKEND_URL`
     bleibt lokal**: daraus baut das Frontend seine API-Adresse. Zeigte sie auf den Proxy, bekäme die Verwaltung
     dort nur 404.
   - `BACKEND_BIND` und `FRONTEND_BIND` bleiben `127.0.0.1`. Die Verwaltung bedient der Obmann nur lokal.
   - `OUTBOUND_DISABLED=true` bleibt; Printful ist davon nicht betroffen.
   - `ABNAHME_PROJECT=lsw-shoptest` dazuschreiben. Daraus entstehen die Containernamen. Mit `--env-file` gilt der
     Wert dann bei jedem Befehl unten, auch in einer neuen Shell ohne `export`.
2. **`override.yml`:** gibt nur dem Backend die öffentliche Adresse und eine eigene Datenbank.
   `docker-compose.yml` reicht `PUBLIC_BACKEND_URL` nicht ans Backend weiter, `_public_base_url()` liest dann
   `PUBLIC_BASE_URL`:

   ```yaml
   services:
     backend:
       environment:
         PUBLIC_BASE_URL: https://<proxy-adresse>
         DB_NAME: tls_shoptest
   ```

3. **Starten** aus dem Repo-Ordner, mit **eigenem Projektnamen**. Mit `lsw-abnahme` träfe man den gemeinsamen
   Abnahme-Stand samt Seed-Datenbank, und das Aufräumen am Ende löschte dessen Daten:

   ```bash
   export ABNAHME_PROJECT=lsw-shoptest
   docker compose -p lsw-shoptest --env-file ~/lsw-shoptest/.env \
     -f docker-compose.yml -f docker-compose.abnahme.yml -f ~/lsw-shoptest/override.yml up -d --build
   ```

   **Keinen** Seed laufen lassen. `docker compose … config` (gleiche Optionen) zeigt vorher, ob das Backend
   `PUBLIC_BASE_URL` und `DB_NAME: tls_shoptest` bekommt.
4. **Admin-Konto** ohne Seed anlegen. Das ist das einzige Konto des Stands, danach Zwei-Faktor einrichten:

   ```bash
   docker compose -p lsw-shoptest --env-file ~/lsw-shoptest/.env \
     -f docker-compose.yml -f docker-compose.abnahme.yml -f ~/lsw-shoptest/override.yml \
     exec -e BOOTSTRAP_ADMIN_EMAIL=<adresse> -e BOOTSTRAP_ADMIN_PASSWORD=<passwort> backend python bootstrap_admin.py
   ```

   Passwort mit mindestens 12 Zeichen. Der Befehl landet in der Shell-Historie, also danach dort löschen oder das
   Passwort nach der ersten Anmeldung ändern.

### Nach außen nur die Druckdateien

Ein Reverse-Proxy mit gültigem Zertifikat (eigene Subdomain) leitet ausschließlich `GET /api/shop/print-files/…` an
den lokalen Stand weiter und beantwortet alles andere mit 404. Beispiel für nginx:

```nginx
location ^~ /api/shop/print-files/ {
    limit_except GET { deny all; }
    access_log off;  # die Kennung der Datei gehört nicht ins Protokoll
    proxy_pass http://127.0.0.1:24000;
}
location / { return 404; }
```

- **Mit einem https-Tunnel** statt eigener Subdomain zeigt der Tunnel auf diesen filternden Proxy, **nie direkt auf
  Port 24000**. Sonst wäre die ganze Verwaltung im Netz.
- Gibt der Proxy oder Tunnel den öffentlichen Hostnamen weiter, diesen in der `.env` zu `TRUSTED_HOSTS`
  hinzufügen, sonst lehnt das Backend die Abrufe von Printful ab.
- **Probe vor dem ersten Entwurf:** Eine Datei-Adresse aus der Vorschau muss von außen laden. Die Startseite und
  `/api/health/live` über dieselbe Adresse müssen 404 liefern.
- Die Dateien sind auch so nur mit ihrer zufälligen Kennung und dem genauen Namen abrufbar, sie lassen sich nicht
  aufzählen.

**Aufräumen nach Stufe 2 (oder 3):** Proxy bzw. Tunnel abschalten, dann den Stand samt Daten löschen, **nur mit
dem eigenen Projektnamen**:

```bash
docker compose -p lsw-shoptest --env-file ~/lsw-shoptest/.env \
  -f docker-compose.yml -f docker-compose.abnahme.yml -f ~/lsw-shoptest/override.yml down --volumes
```

### Vorbereitung

1. Shop-Stand und Proxy wie oben.
2. Bei Printful einen **eigenen Schlüssel für die Abnahme** anlegen, mit den Rechten aus `docs/SHOP.md`
   („Schlüssel bei Printful“). Den Produktivschlüssel nicht verwenden. Ablaufdatum kurz wählen.
3. Verwaltung → Finanzen → Shop: Schlüssel hinterlegen, Stufe „Nur Admins (Test)“. **Notschalter bleibt aus.**
4. Vereinsadresse in den Rechtsangaben eintragen (Testentwurf und Stufe 3 liefern dorthin).

### Ablauf

Je Punkt ein Häkchen im Issue (ohne Schlüssel, Adressen oder Namen):

| # | Schritt | Erwartung |
| --- | --- | --- |
| 1 | „Verbindung testen“ | Store wird gefunden |
| 2 | Produktsuche, ein Produkt übernehmen (Gildan 5000 oder Testshirt) | Varianten, Druckflächen, Preise und Lager werden geladen |
| 3 | Druckvorlagen laden | Pixelgrößen wie in `manifest.json` („checked_against_official_templates“) |
| 4 | Produkt aufbauen: Motiv hochladen, Position je Fläche festlegen, Druckdateien erzeugen, Varianten anbieten | Vorab-Prüfung des Produkts ohne Fehler |
| 5 | Testentwurf: Vorschau | Kostenschätzung kommt, Bruttopreis passt zum Mitgliederpreis, Datei-Adressen beginnen mit `https://` |
| 6 | Testentwurf an Printful senden | Entwurf im Printful-Dashboard sichtbar, Abgleich ohne Abweichungen |
| 7 | Im Printful-Dashboard Position und Druckdateien ansehen | Motiv sitzt richtig, Variante stimmt |
| 8 | Mockup (sobald #1710 da ist) | Bild kommt zurück |
| 9 | Testentwurf löschen | Entwurf bei Printful weg, Stand „gelöscht“ |
| 10 | Allover-Trikot mit Pflichtoption | Entwurf wird angenommen (Produktoption `stitch_color`) |
| 11 | Notschalter prüfen | „Bestätigen“ ist im Testentwurf nicht möglich |

Danach: Schlüssel bei Printful widerrufen oder bis Stufe 3 behalten, Ergebnis kurz im Issue #1728 festhalten.
Weicht eine Antwort vom Vertrag ab, kommt die Korrektur über ein eigenes Issue in Vertrag und Fake.

## Stufe 3: eine echte Testbestellung

**Kostet Geld, genau einmal, vor dem Livegang.** Diese Anleitung ist ein Rahmen. Vor der Durchführung wird sie mit
dem dann fertigen Bestellablauf ergänzt.

Voraussetzungen:

- Bestellablauf vollständig in `main`: Warenkorb #1713, Bestellung und Rechnung, Webhooks #1720, Vorab-Prüfung #1719.
- Stufe 2 erledigt, Shop-Stand mit Proxy wie oben.
- Steuerfrage (#1701) für den geplanten Verkauf geklärt.
- **Rechnung:** Für die Abnahme gibt es noch kein eigenes Dolibarr. Vorher klären und hier eintragen, ob die Rechnung
  aus einer Test-Instanz von Dolibarr kommt oder dieser Schritt in Stufe 3 von Hand geprüft wird. Nie das echte
  Vereins-Dolibarr verwenden.
- **Webhooks:** Printful liefert sie an eine öffentliche https-Adresse. Der Proxy gibt dafür zusätzlich nur den
  Webhook-Weg aus #1720 frei (nur `POST`), sonst nichts.
- **Käufer-Konto:** Bei Stufe „Nur Admins (Test)“ sehen nur Finanzen, Club-Admin und Superadmin den Shop. Entweder
  bestellt das Admin-Konto selbst, oder es gibt ein zweites Testkonto mit erfundenem Namen und passender Rolle.

Ablauf:

1. Ein Produkt mit Gamertag bestellen (erfundener Gamertag), Lieferanschrift = Vereinsadresse.
2. Rechnung wie oben geklärt prüfen. Zahlung von Hand als eingegangen markieren.
3. Vorab-Prüfung muss bestehen.
4. **Notschalter nur für diese eine Bestätigung einschalten**, bestätigen und danach sofort wieder ausschalten.
5. Webhooks verfolgen: Stand bis „versendet“ mit Sendungsnummer.
6. Ware prüfen: Größe, Farbe, Position und Schärfe des Drucks, Gamertag, Etikett, Verpackung.
7. Ergebnis ohne Personendaten in #1728 dokumentieren. Kosten verbuchen. Danach den Schlüssel der Abnahme bei Printful
   widerrufen, Proxy abschalten, Shop-Stand löschen (Befehl oben, nur mit `-p lsw-shoptest`).

Damit ist #1728 abgeschlossen.
