# Update-Anleitung

Der normale Server-Ablauf ist:

```bash
cd /root/THE-LION_SQUAD-eSPORT-Webseite
./update.sh u
```

Das Script zieht den neuesten Code, baut Frontend/Backend neu, startet die Container und prueft Backend, Frontend und wichtige SPA-Routen.

## Automatische Updates (#3021)

Statt `./update.sh u` von Hand prüft ein systemd-Timer jede Nacht um 04:00 (Wiener Zeit), ob es ein **neues Release**
gibt (Tag `vX.Y.Z` aus dem Verlauf von `main`, nie ein beliebiger Stand, nie eine Vorversion), und installiert es mit
`scripts/auto-update.sh`:

1. Vorab prüfen, während die Seite normal läuft: Checkout sauber, genug Platz, Seite gesund, kein Backup aktiv.
2. Verschlüsseltes Backup, dann neue Images **bauen, solange die alte Version läuft**.
3. Umschalten (Container tauschen) und prüfen: Backend bereit, Frontend, SPA-Routen, `check-web-update.py`.
4. Schlägt die Prüfung nach dem Umschalten fehl: **automatisch zurück** auf den vorherigen Stand
   (`scripts/rollback-release.sh`). Vor dem Umschalten bricht der Lauf ab, ohne dass die Seite etwas merkt.
5. Meldung per Discord (Version, Dauer, Dauer der Umschaltung, Backup-Datei, Migration ja/nein) – auch bei Fehlern.
   Ein Abbruch vor dem Umschalten kommt als Embed in Vereinsfarbe mit **Grund** (z. B. „Offsite-Ziel fehlt“, „Passwortdatei fehlt“,
   „Schreibpause“, „kein Speicher“; sonst die gekürzte letzte Fehlerzeile), **Was tun**, Stand vorher/Ziel, Dauer und
   **Nächster Versuch** (Timer-Zeit; der Tag wird erst bei neuem Release-Tag oder nach `rm .deploy/failed-tag` wieder
   probiert). Pfade und Adressen stehen nie darin (#3121).

**Wie lange ist die Seite weg?** Nur beim Umschalten: vom Tausch der Container bis das Backend bereit ist (Start,
Datenbank-Migrationen). Das Bauen und das Backup zählen nicht. Ohne Migration meist unter ein bis zwei Minuten, mit
Migration so lange wie sie dauert; die Meldung nennt die echte Zeit. Währenddessen zeigt Cloudflare die Seite „Wir sind
gleich zurück“ ([Ausfallseite](docs/BETRIEB.md#ausfallseite-bei-cloudflare-3019)) – sofern sie dort eingerichtet ist.

**Grenze:** Eine Datenbank-Migration wird beim Zurückrollen **nicht** zurückgedreht. Ist sie schuld, bleibt der Weg über
den Restore aus dem Backup vor dem Update ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)); der Name der Datei steht in der
Meldung. Wer Migrationen lieber selbst begleitet: `AUTO_UPDATE_ALLOW_MIGRATIONS=false` (siehe unten) – solche Releases
werden dann nur gemeldet.

### Einschalten (einmalig, als root, nach Freigabe)

Voraussetzung: der Checkout auf dem Server enthält `scripts/auto-update.sh` (also einmal normal updaten) und die
Webhook-Adresse eines Discord-Kanals liegt bereit. Liegt der Checkout nicht unter `/root/THE-LION_SQUAD-eSPORT-Webseite`,
den Pfad in `deploy/systemd/tls-auto-update.service` vor dem Kopieren anpassen.

```bash
cd /root/THE-LION_SQUAD-eSPORT-Webseite
install -d -m 700 /etc/tls-arena
install -m 600 deploy/systemd/auto-update.conf.example /etc/tls-arena/auto-update.conf
install -m 600 /dev/null /etc/tls-arena/auto-update-webhook
nano /etc/tls-arena/auto-update-webhook      # nur die Webhook-Adresse in die erste Zeile, speichern

bash scripts/auto-update.sh --check          # zeigt nur, was passieren würde; ändert nichts
cp deploy/systemd/tls-auto-update.service deploy/systemd/tls-auto-update.timer /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tls-auto-update.timer
systemctl list-timers tls-auto-update.timer  # nächster Lauf: 04:00 Wiener Zeit
```

Alles Einstellbare steht in `/etc/tls-arena/auto-update.conf` (jede Zeile kommentiert): täglich oder wöchentlich
(`AUTO_UPDATE_MODE=weekly`, `AUTO_UPDATE_WEEKDAY=sun`), Migrationen erlauben, Mindestplatz.

### Notbremse

```bash
touch /etc/tls-arena/auto-update.pause        # Automatik pausiert: tut nichts, meldet das einmal
rm /etc/tls-arena/auto-update.pause           # weiter
systemctl disable --now tls-auto-update.timer # ganz aus (wieder an: enable --now)
```

Ein laufendes Update bricht die Pause nicht ab; währenddessen `journalctl -fu tls-auto-update.service` ansehen.
Protokoll des letzten Laufs: `.deploy/auto-update.log` im Checkout.

### Von Hand updaten

Die Automatik stellt den Checkout auf den Tag (`detached HEAD`). Deshalb von Hand entweder ein bestimmtes Release
einspielen – mit Backup, Prüfung und Rückweg wie die Automatik:

```bash
cd /root/THE-LION_SQUAD-eSPORT-Webseite
bash scripts/deploy-release.sh v1.139.0       # den Tag einsetzen
```

oder wie früher auf `main` wechseln (dann hält die Automatik still, solange der Server vor/auf einem anderen Stand steht):

```bash
git switch main && ./update.sh u
```

### Wenn nichts mehr geht

1. `docker compose ps` und `docker compose logs --tail=200 backend` ansehen (Migration läuft noch? Dann warten,
   siehe [Migrationen beim Start](docs/BETRIEB.md#migrationen-beim-start-1006)).
2. Zurück auf den vorherigen Stand (Code):
   ```bash
   target=$(cat .deploy/previous-release)
   ROLLBACK_CONFIRM="$target" bash scripts/rollback-release.sh "$target"
   ```
3. Daten kaputt: Dienst stoppen, Restore nach [BACKUP_RESTORE.md](BACKUP_RESTORE.md).
4. Automatik währenddessen pausieren (`touch /etc/tls-arena/auto-update.pause`).

Ein Release, das nach dem Umschalten zurückgerollt wurde, versucht die Automatik **nicht** noch einmal
(`.deploy/failed-tag`); erst ein neuerer Tag bekommt wieder einen Versuch.

## Einstellungen nur für diesen Server: `docker-compose.override.yml`

`docker-compose.yml` wird auf dem Server nie von Hand geändert – sonst bricht
`update.sh` mit „Tracked local changes detected“ ab. Was nur für diesen Server
gilt (etwa ein zusätzlicher Host-Eintrag), gehört in `docker-compose.override.yml`.
Docker Compose lädt diese Datei bei jedem `docker compose`-Aufruf automatisch
mit, Git ignoriert sie, und sie bleibt bei jedem Update erhalten.

Beispiel: Das Backend erreicht `erp.lionsquad.at` nur über die Adresse im
Heimnetz, weil der Router die öffentliche Adresse nicht ins eigene Netz
zurückleitet.

```bash
cd /root/THE-LION_SQUAD-eSPORT-Webseite
git restore docker-compose.yml          # eine frühere Handänderung zurücknehmen
cp docker-compose.override.example.yml docker-compose.override.yml
nano docker-compose.override.yml        # Adresse anpassen
./update.sh u
```

`update.sh` meldet dann „Using this server's settings from docker-compose.override.yml“.
Prüfen, was Compose tatsächlich verwendet: `docker compose config | grep -A3 extra_hosts`.

## Abbruch: `Command createUser requires authentication`

Der bisherige Vorbereitungscheck fragte MongoDB ohne Anmeldung nach dem Admin-Benutzer.
Eine bereits geschützte Datenbank verweigerte das; das Skript versuchte daraufhin
fälschlich erneut die Ersteinrichtung. Dieser Fehler tritt vor Build und Neustart auf.
Der Checkout ist dann schon aktualisiert, die laufenden Container aber noch nicht.

Die korrigierte Vorbereitung meldet sich zuerst mit den bestehenden `.env`-Werten an.
Nur ein nachweislich ungeschütztes, benutzerloses System erhält seinen ersten Benutzer.
Ein falsches Passwort oder ein nicht erreichbarer Server bricht vor Änderungen an
der `.env` ab. Nach Integration dieses Fixes erneut `./update.sh u` ausführen.
Bei weiterem Anmeldefehler die bisherigen Zugangsdaten lokal prüfen; weder MongoDB-
Volumes löschen noch Passwörter oder den Verschlüsselungsschlüssel neu erzeugen.

## Updates, Browser und Proxy-Cache

- HTML, `service-worker.js` und `version.json` werden mit `Cache-Control: no-store`
  ausgeliefert. Der Service Worker bekommt bei jedem veränderten Frontend-Build eine
  Versionskennung und prüft Updates auch nach Rückkehr zum Browser-Tab.
- Seit #3024 gibt es keinen Knopf „Aktualisieren“ mehr: Die Seite lädt die neue
  Version selbst, in einem sicheren Moment – beim nächsten Seitenwechsel, wenn der
  Tab 10 Sekunden im Hintergrund liegt oder nach 10 Minuten ohne Eingabe. Nie bei
  ungespeicherten Eingaben oder Fokus in einem Feld, während einer Schreib-Anfrage
  oder eines Uploads, ohne Netz und nie im Turnier-Cockpit, beim Einlass, an den
  Stationen, an der Kasse oder an der Strichliste – dort erst danach
  (`frontend/src/lib/autoUpdate.js`). Fehlende nachgeladene Dateien lösen dasselbe
  einmalige Neuladen aus. Nur wenn das gleich danach wieder nicht greift, erscheint
  ein leiser Hinweis ohne Schleife.
- Fehlende Dateien unter `/assets/` (404) bekommen `no-store`, damit weder Browser
  noch Cloudflare die Antwort „gibt es nicht“ ein Jahr lang behalten.
- API-Antworten und Seiten mit Bestätigungs-/Reset-Tokens werden nicht vom Service
  Worker gespeichert. Offline erscheint ein Verbindungshinweis.
- Hash-Dateien unter `/assets/` bleiben lang cachebar. Der äußere Proxy muss die
  Cache-Header respektieren. Keine „Cache Everything“-Regel für HTML, `/api/`,
  `/service-worker.js` oder `/version.json` verwenden. Einen bereits vorhandenen
  Proxy-Cache bei diesem Übergang einmal für diese Routen leeren.

Auf `lionsquad.at` wurde am 8. September 2026 der alte Worker öffentlich mit
`CF-Cache-Status: HIT`, `public, immutable` und einem Jahr Gültigkeit bestätigt.
In Cloudflare unter **Caching → Configuration → Purge Cache → Custom Purge** nach
dem Deployment mindestens `https://lionsquad.at/service-worker.js` leeren; anschließend
den Versionscheck erneut ausführen. Die Registrierung verwendet zusätzlich eine
Buildversion im Worker-Link. Wiederkehrendes Strg+F5 ist kein normaler Bestandteil
des Update-Ablaufs.

Stand 15. Dezember 2026 (lesend geprüft): `/`, `/version.json` und
`/service-worker.js` kommen mit `no-store` und `CF-Cache-Status: BYPASS`,
gehashte Dateien unter `/assets/` mit `public, max-age=31536000, immutable` und
`HIT`. Cloudflare hält sich trotz `cache_level: aggressive` an die Kopfzeilen; eine
eigene Cache-Regel braucht es nicht. Wer trotzdem eine setzen will: „Bypass cache“
für `/`, `/index.html`, `/version.json`, `/service-worker.js` und `/api/*`,
„Respect origin“ für `/assets/*`.

Rein lesend prüfen, optional lokale und öffentliche Version vergleichen:

```bash
python3 scripts/check-web-update.py http://localhost:3000 https://lionsquad.at
```

Port bei Bedarf an `FRONTEND_PORT` anpassen. Der Check verlangt passende Buildversionen,
Cache-Header und erreichbare Dateien für Start, Login, Bestätigung und Dashboard.
Er läuft auch im Update und in der Container-CI. Ein öffentliches Prüfproblem nach
dem Neustart meldet das Update ausdrücklich als noch nicht abgenommen.

Quellen: [Vite – fehlende Dateien nach Updates](https://vite.dev/guide/build#load-error-handling),
[Service-Worker-Updatecache](https://developer.mozilla.org/en-US/docs/Web/API/ServiceWorkerRegistration/updateViaCache).

## Danach pruefen

### Bestehendes Konto: „E-Mail-Adresse noch nicht bestätigt“

Vor der verpflichtenden E-Mail-Bestätigung wurden auch Passwort-Konten mit
`email_verified=false` angelegt und konnten sich anmelden. Seit der Härtung
werden diese Konten beim **Passwort-Login vor der MFA-Abfrage** gesperrt, bis
die Adresse bestätigt ist. Ein erneuter Login verschickt keine Mail.
Das Konto muss nicht neu angelegt und das Passwort nicht geändert werden.

1. `https://lionsquad.at/verify-email` öffnen, bisherige E-Mail eintragen und
   den Bestätigungslink einmal anfordern. Einige Minuten warten und Spam prüfen.
2. Link öffnen; danach mit bisherigem Passwort und MFA-/Wiederherstellungscode
   anmelden. MFA stammt aus der Authenticator-App, nicht aus einer Login-E-Mail.
   Die MFA-Zwischenkennung bleibt nur im Arbeitsspeicher. Ein vollständiges Neuladen
   während dieses Schritts startet die Anmeldung neu; sie wird nicht im Browserspeicher abgelegt.
3. Kommt keine Mail: Der Betreiber führt im Server-Checkout folgenden
   **rein lesenden** Bericht aus (Adresse durch die betroffene Adresse ersetzen):

   ```bash
   docker compose exec -T backend python - person@example.test < backend/login_diagnostics.py
   ```

   Der Bericht lässt E-Mail-Adresse, Benutzer-ID, Passwörter, Tokens, Mailtexte
   und rohe Providerfehler weg. Er verändert keine Daten und versendet nichts.
   Nach Aktualisierung des Checkouts ist dafür kein Backend-Neubau nötig.

   - `recent_auth_mail` leer: kein neuer Bestätigungsversand erfasst.
   - `pending`/`sending`: Warteschlange; `scheduler_disabled=true` verhindert
     den automatischen Versand. Status allein beweist keinen laufenden Worker.
   - `skipped`: Versand deaktiviert.
   - `failed` oder `attempts > 0` mit Fehlerkategorie: SMTP/Resend-Konfiguration
     unter **Admin → E-Mail** prüfen. Bei `configuration_readable=false` auch
     den unverändert erforderlichen `SETTINGS_ENCRYPTION_KEY` lokal prüfen;
     Schlüssel niemals hier veröffentlichen oder durch einen neuen ersetzen.
   - `sent`: Mailserver hat angenommen, keine Garantie für Postfachzustellung.
     Spam, Mailserver-Zustellung und Absender-Domain prüfen.

Wenn kein Admin mehr ins Menü kommt, zunächst diesen Bericht auswerten.
Keine pauschale Datenbankänderung aller Konten auf `email_verified=true`, keine
MFA-Deaktivierung und kein Löschen/Neuanlegen des bestehenden Kontos.
Der öffentliche Resend-Endpunkt bestätigt aus Datenschutzgründen weder die
Existenz eines Kontos noch eine erfolgreiche Zustellung.

Referenz: [OWASP – sichere Wiederherstellungsantworten](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html).

```bash
docker compose ps
docker compose logs --tail=100 backend
curl -fsS http://localhost:8001/api/health/live
curl -fsS http://localhost:8001/api/health/ready
```

Antwortet das Backend noch nicht oder steht in `/api/health/ready` unter `checks` `"migrations": false`, läuft
noch eine Migration. `docker compose up` wartet darauf rund 11 Minuten (Healthcheck mit `start_period: 600s`),
danach `update.sh` noch `BACKEND_READY_TIMEOUT` Sekunden (Standard 600). Für längere Migrationen beides vorher
erhöhen (siehe unten verlinkter Abschnitt). Meldet `docker compose up`, `tls-backend` sei „unhealthy“, oder bricht
`update.sh` ab: nicht neu starten, sondern im Protokoll nachsehen
(`docker compose logs --tail=200 backend | grep -E 'migration|Startup complete'`), bis „Startup complete“ steht, dann
`docker compose up -d frontend`. Ablauf und Zeitlimits: [Migrationen beim Start](docs/BETRIEB.md#migrationen-beim-start-1006).

Oeffentlich pruefen:

- `https://lionsquad.at`
- `https://lionsquad.at/community`
- `https://lionsquad.at/events`
- `https://lionsquad.at/members`

Im Admin:

- `Einstellungen -> Status`
- `Einstellungen -> Discord`
- `Einstellungen -> Twitch`
- ein kleiner Upload-Test

## Daten behalten

MongoDB und Uploads liegen in Docker-Volumes bzw. persistenten Upload-Pfaden.

Nicht ausfuehren, ausser du willst Daten bewusst loeschen:

```bash
docker compose down -v
```

## Wenn public routes alte Assets liefern

`update.sh` prueft unter anderem `/community` und `/seasons/current`. Wenn dort alte Vite-Dateien aus `/assets/` auftauchen:

1. Reverse-Proxy-Cache leeren.
2. HTML-Caching fuer SPA-Routen deaktivieren.
3. `./update.sh u` nochmal laufen lassen.

Mehr zu Proxy, Uploads und Live-Updates: [Betrieb](docs/BETRIEB.md).

## Erst Staging, dann live (#1684)

Jede Aktualisierung läuft zuerst auf dem Staging-Server (Einrichtung, Sperre für Mails/Push/Discord und
Anonymisierung: [Betrieb](docs/BETRIEB.md#staging-server-erst-dort-aktualisieren-dann-live-1684)). Der
Produktivserver wird dabei nicht angefasst.

1. **Staging aktualisieren** (im Staging-Checkout): Tag einsetzen und neu bauen:
   ```bash
   git fetch --tags && git checkout v1.139.0        # den Tag einsetzen
   bash scripts/staging-up.sh
   ```
   Soll Staging frische Daten haben: Sicherung der Produktion einspielen und **sofort** mit `staging_anonymize.py`
   anonymisieren (siehe Betrieb).
2. **Prüfen:** Anmelden mit einem Testkonto, die Startseite, Turniere, Mein Bereich, eine Migration im Backend-Protokoll
   (`docker logs tls-staging-backend`), `/api/health/ready`. Stichprobe „keine Personendaten, nichts versandt“ wie im
   Betrieb beschrieben. Bei Fehlern: Staging mit `bash scripts/staging-down.sh` stoppen, nicht live gehen, Fehler melden.
3. **Live:** erst wenn Staging grün ist, auf dem Produktivserver wie gewohnt (`scripts/deploy-release.sh <tag>` oder die
   Automatik). Die Automatik zieht nur Tags; wer sie vor Staging schützen will, pausiert sie bis zur Freigabe
   (`touch /etc/tls-arena/auto-update.pause`, danach wieder löschen).
4. **Rückweg:** Staging zurück auf den vorherigen Tag (`git checkout <alter-tag>` + `staging-up.sh`); live wie im
   Abschnitt [Rollback](#rollback).

## Rollback

Wer ein Release per Tag ausrollt, nutzt `scripts/deploy-release.sh <tag>`: Es verlangt einen sauberen
Checkout, merkt sich den vorherigen Commit, legt ein verschlüsseltes Backup an, baut und prüft Backend,
Frontend und SPA-Routen. Zurück auf den vorherigen Stand, wenn nur der Code kaputt ist:

```bash
target=$(cat .deploy/previous-release)
ROLLBACK_CONFIRM="$target" bash scripts/rollback-release.sh "$target"
```

**Team-Liga wird Referenz (#2025, Migration 27):** Vor diesem Update mit Datenbank-Sicherung starten
(`PRE_UPDATE_BACKUP=true ./update.sh` bzw. `scripts/deploy-release.sh`). Die Migration löscht nichts und hält je
Dokument den Stand davor in `team_league_backups` (`before_conversion`) fest - der gezielte Rückweg steht in
[Serien und Ergebnisse](docs/entwicklung/serien-ergebnisse.md#team-liga-rückweg). Der vollständige Restore bleibt die
Sicherung von `update.sh`.

Hat eine Migration Daten unverträglich geändert: Dienst stoppen, dann den bestätigten Restore aus
[BACKUP_RESTORE.md](BACKUP_RESTORE.md). Ein Datenbank-Restore ist keine Antwort auf einen reinen
Frontend-Fehler. Den getrennten Teststack beschreibt der nächste Abschnitt.
