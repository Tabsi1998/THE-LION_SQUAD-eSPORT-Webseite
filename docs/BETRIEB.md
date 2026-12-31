# Betrieb, Logs und Alarme

Was die Website über sich selbst festhält, wo es steht und wann sie sich meldet.

## Wo was steht

| Seite | Was | Woher |
|---|---|---|
| System → Betrieb & Logs → **Fehler** | Gruppen unbehandelter Serverfehler, Antworten mit Status 5xx und Fehler aus Website und App (#1657) – mit Quelle, Anzahl, erstem und letztem Auftreten, Version und oberster Code-Stelle, nie mit Meldungstext; Filter nach Stand, Quelle und Text (auch die Kennung von der Fehlerseite); darüber die Erreichbarkeit von Website, API und Datenbank; „Als gelöst markieren“ direkt in der Zeile, mehrere ankreuzen und „Ausgewählte als gelöst“ (#2447) | `ops_errors`, 30 Tage (einstellbar) |
| System → Betrieb & Logs → **Tempo** | Anfragen über der Schwelle (Route, Dauer); Datei-Uploads mit Kennzeichen „Upload“ am Ende, sie zählen nicht als langsam (#2447) | `ops_slow_requests` |
| System → Betrieb & Logs → **Vitals** | Ladezeiten aus dem Browser je Route (LCP, INP, CLS, TTFB), anonym | `ops_vitals` |
| System → Betrieb & Logs → **Checks** | Auto-Checks alle fünf Minuten: Datenbank, Speicher, Mail-Warteschlange, Twitch, Dolibarr, Fehlergruppen, Besucher-Adresse, eindeutige Indizes, Datei-Nacharbeit, Bild-Erkennung (Tesseract und zweiter Leser, #2018), Shop (Stufe, Notschalter, Printful-Schlüssel, Fehler des letzten Verbindungstests, #1706), Shop-Bestellungen (hängend, offene Freigaben, Sperre nach Wiederherstellung), Printful-Meldungen (letzter Webhook, letzter Abgleich) und Mockup-Warteschlange (#1730, [SHOP.md](SHOP.md#betrieb-und-wiederherstellung-1730)); darunter die Dateien, deren Löschung scheiterte, mit „Erneut versuchen“. „Jetzt neu prüfen“ läuft sofort, höchstens dreimal je Minute und Person (#2447) | `ops_check_runs`, `ops_check_episodes`, `pending_file_cleanups` |
| System → Betrieb & Logs → **Alarme** | Wer bei welchem Ereignis eine Meldung bekommt, Sperrfrist, Testalarm, Aufbewahrung, letzte Alarme | `settings/ops_alerts`, `ops_alert_log` |
| System → Betrieb & Logs → **Überblick** | Je Quelle Zähler und „X auffällig“ (nur Offenes), darunter die offenen Probleme zum Quittieren – siehe [Quittieren](#quittieren-und-von-selbst-erledigt-2447) | Sammelsicht |
| System → Betrieb & Logs → **Ereignisse** | Alle Quellen in einer Liste: Serverfehler, Auto-Checks, Alarme, App-Logs, E-Mail-Versand, Mail-Warteschlange, Adminaktionen, Uploads, Dolibarr-Abgleich, Discord-Bot – Filter nach Quelle, Schwere, Zeitraum, Text; „Als CSV“; „Nur offene“ und „Quittierte zeigen“ (#2447). Auto-Checks stehen je **Zustand** darin, nicht je Lauf: ein Eintrag je Wechsel von Ampel oder betroffenen Prüfungen, mit „seit … · 92× geprüft · zuletzt …“ (#2080). Beim ersten Start nach diesem Update trägt der Server die gespeicherten Läufe der letzten 7 Tage einmal nach (Merker `settings/ops_check_episodes_backfill`, zugleich Sperre: bleibt er nach einem Abbruch länger als 10 Minuten auf „running“, übernimmt ihn der nächste Start; Rückweg: `ops_check_episodes` leeren und den Merker löschen) | `GET /api/admin/ops/events` |
| System → Betrieb & Logs → **App-Logs** | Fehler und Meldungen der LionsAPP (Gerät, Version, Stufe) mit Status und Notiz. Fehler der Website gehen seit #1657 an den Fehler-Sammler (Reiter **Fehler**, nur mit eingeschaltetem Sammler); ältere Website-Einträge stehen hier, bis sie ablaufen | `mobile_client_logs`, 90 Tage |
| E-Mail → Mail-Warteschlange | Wartende und fehlgeschlagene Sendungen, neu einreihen | `mail_jobs` |
| Übersicht → **Statistik** | Eigene Zahlen, Sponsoren-Reichweite, Uptime Kuma und Search Console an einem Ort, nur Summen, mit Zeitraum und CSV – siehe [Statistik-Übersicht](#statistik-übersicht-3090) | `stats_daily`, `stats_source_status` |

Die früheren Seiten Logs, Audit Logs, App-Logs und Versandlogs leiten auf die passenden Reiter um
(`/admin/logs` → Ereignisse, `/admin/audit` → Ereignisse mit Quelle Adminaktionen, `/admin/mobile-logs`
→ App-Logs, `/admin/settings/mail-logs` → Ereignisse mit Quelle E-Mail).

## Besucher-Adresse: sieht der Server die Besucher oder nur den Proxy? (#941)

Die Prüfung „Besucher-Adresse“ unter Checks liest die Sitzungen der letzten 24 Stunden. Kommen alle von
einer einzigen Adresse oder nur aus privaten Netzen bzw. denen von Cloudflare, steht sie auf Gelb: der
Server sieht dann den Proxy statt der Besucher, und jede Bremse je Adresse (Registrierung fünfmal je
Stunde, Passwort vergessen, Zwei-Faktor) gilt für alle gemeinsam. In der Sitzungsliste im Profil steht
in dem Fall bei jedem Gerät dieselbe Adresse.

So wird es richtig, wenn der Nginx Proxy Manager auf einem anderen Rechner läuft:

1. Server-`.env`: `TRUSTED_PROXY_CIDRS` um die Adresse des Proxy-Rechners ergänzen
   (`…,172.16.0.0/12,<Adresse des Proxys>/32`), danach `docker compose up -d backend`.
2. Nur mit Cloudflare davor (orange Wolke): Proxy Manager → Host → Advanced →
   `real_ip_header CF-Connecting-IP;` und je Netz von Cloudflare eine Zeile `set_real_ip_from …;`
   (Liste: cloudflare.com/ips). Mit grauer Wolke braucht es den Block nicht.

Gelb ist kein Fehler, wenn an dem Tag wirklich alle im selben Netz waren, etwa am Vereinsabend.
Cloudflare lässt je Anfrage höchstens 100 MB durch – größere Uploads enden mit 413, egal was im Proxy
Manager eingestellt ist (Ausweg: der Upload-Host ohne Cloudflare, siehe unten).

## Anmelde-Grenze je Netz für Events (#1802)

Von einer Internet-Adresse aus sind höchstens **30 Anmeldungen je Minute** und **5 Registrierungen je
Stunde** möglich (Web und App zusammen). Im Hallen- oder Vereins-WLAN teilen sich alle Handys eine
öffentliche Adresse; beim Einlass kommen dann auch richtige Anmeldungen nicht durch. Betroffene lesen
„Zu viele Anmeldungen aus diesem Netz. Bitte versuche es in … erneut.“ – nach spätestens einer Minute
(Registrierung: einer Stunde) geht es wieder.

Einstellen unter **Admin → System → Zugang → Grenze je Netz** (nur Superadmin):

<img src="assets/betrieb/zugang-grenze-je-netz.png" alt="Karte Grenze je Netz mit normalen Werten, Event-Zeitraum und Event-Werten" width="520">

| Feld | Vorgabe | Erlaubt | Wofür |
| --- | --- | --- | --- |
| Anmeldungen je Minute | 30 | 10–300 | Alltag |
| Registrierungen je Stunde | 5 | 3–100 | Alltag |
| Event-Zeitraum Beginn/Ende | leer | höchstens drei Tage | Nur in diesem Zeitraum gelten die Event-Werte, danach von selbst wieder die normalen |
| Event: Anmeldungen je Minute | 150 | 10–1000 | Einlass, Turnierstart |
| Event: Registrierungen je Stunde | 50 | 3–500 | Anmeldung vor Ort |

**Vor einem Event:** Beginn eine Stunde vor Einlass, Ende nach dem letzten Programmpunkt eintragen,
**Grenzen speichern**. Solange der Zeitraum läuft, steht oben rechts „Läuft gerade“. Richtwert für
Anmeldungen je Minute: etwa so viele, wie in den ersten zehn Minuten gleichzeitig ankommen; höher
als nötig bringt nichts. Wer in der Minute schon einmal angemeldet ist, braucht keine weitere Anmeldung.

**Wann erhöhen:** Melden am Einlass mehrere Leute die Meldung „aus diesem Netz“, oder ist die Anmeldung
vor Ort über QR-Code geplant. Für einen Vereinsabend reicht meist die Vorgabe.

**Was gleich bleibt:** Der Schutz je Konto – nach sieben falschen Passwörtern für dieselbe E-Mail sind
15 Minuten Pause – hängt nicht an diesen Werten und lässt sich nicht lockern. Die Grenzen stehen nur
in der Verwaltung, nicht auf der öffentlichen Seite.

Zählt der Server alle Besucher als eine Adresse (Prüfung „Besucher-Adresse“ oben auf Gelb), gilt die
Grenze für alle gemeinsam – dann zuerst den Proxy richtig einstellen, nicht die Grenze hochdrehen.

## Migrationen beim Start (#1006)

Beim Start legt das Backend zuerst die Indizes an und arbeitet dann die offenen Migrationen ab
(`backend/services/migrations.py`, vermerkt in `schema_migrations`). Es migriert immer genau ein Start, auch wenn
mehrere Backends gegen dieselbe Datenbank starten oder ein Container mitten im Lauf neu startet:

1. **Sperre holen.** Wer zuerst kommt, bekommt `schema_migration_lock` (atomar, nur wenn sie frei oder abgelaufen
   ist, mit eigenem Token) und migriert. Im Protokoll steht je Migration „beginnt“ und „fertig nach … s“, lange
   Migrationen melden zwischendurch ihren Stand.
2. **Verlängern.** Während des Laufs verlängert der Halter die Sperre im festen Takt. Stirbt er, wird sie nicht mehr
   verlängert, läuft ab, und ein wartender Start übernimmt.
3. **Warten.** Jeder andere Start wartet, bis der Halter fertig ist bzw. jede Migration vermerkt ist, und zieht
   dann selbst nach, was noch offen ist. Bis dahin nimmt er keine Anfragen an. Im Protokoll steht alle 30 Sekunden
   „Ein anderer Start (…) migriert gerade – dieser wartet“.
4. **Bereit.** `/api/health/ready` (und damit der Docker-Healthcheck über `/api/health`) meldet erst bereit, wenn
   der Migrationslauf dieses Prozesses abgeschlossen ist (`checks.migrations`, dazu `migrations.state`; die
   Antwort ist öffentlich, welche Migrationen offen sind, steht nur im Protokoll). Eine Migration, die bewusst offen
   bleibt (`MigrationIncomplete`, etwa eine Saison mit Fehler), hält den Start nicht auf. Sie steht als Fehler im
   Protokoll und läuft beim nächsten Start erneut.

**Sperre verloren.** Gelingt die Verlängerung bis einen Takt vor Ablauf nicht (Datenbank weg, Prozess hing) oder hat
inzwischen ein anderer Start die Sperre, hört die laufende Migration auf. Migrationen mit Schritten hören am nächsten
Schritt auf, die anderen werden abgebrochen – spätestens 5 Sekunden (mindestens einen halben Takt) vor Ablauf
der Sperre, sofort, wenn schon ein anderer Start sie hat. Die Migration wird nicht vermerkt, und der Start bricht mit
`MigrationLeaseLost` ab; Docker startet den Container neu (`restart: unless-stopped`). Weil jede Migration nur das
Fehlende nachzieht, macht der nächste Halter dort weiter – ohne halben Stand.

**Zeitlimits** (Umgebung des Backends; ohne Angabe gilt der Standard):

| Variable | Standard | Bereich | Bedeutung |
|---|---|---|---|
| `MIGRATION_LEASE_SECONDS` | 180 | 30–3600 | So lange gilt die Sperre ab der letzten Verlängerung. So lange dauert die Übernahme nach einem Absturz höchstens. |
| `MIGRATION_LEASE_RENEW_SECONDS` | ein Viertel der Sperre (45) | 1 bis ein Drittel der Sperre | Takt der Verlängerung. Bleibt sie bis einen Takt vor Ablauf aus, gibt der Halter auf. |
| `MIGRATION_WAIT_SECONDS` | 1800 | 30–86400 | So lange wartet ein Start ohne Sperre. Danach bricht er mit `MigrationWaitTimeout` und dem Namen des Halters ab. Nach dem Neustart wartet er erneut oder übernimmt die inzwischen abgelaufene Sperre. |

**Deploy mit langer Migration.** Auch der Halter meldet sich erst nach dem Migrieren bereit. Zwei Wartezeiten
greifen nacheinander:

- Zuerst `docker compose up` (auch in `update.sh`): Das Frontend hängt per `depends_on: service_healthy` am
  Backend. Der Healthcheck hat `start_period: 600s` – Fehlversuche in den ersten zehn Minuten zählen nicht, der
  erste Erfolg beendet die Anlaufzeit sofort. Danach braucht es noch fünf Fehlversuche im Abstand von 15 Sekunden.
  Ist das Backend nach rund 11 Minuten (`start_period` + 5 × 15 s) nicht bereit, bricht schon `docker compose up`
  mit „unhealthy“ ab – `update.sh` kommt dann gar nicht mehr zu seiner eigenen Wartezeit.
- Danach wartet `update.sh` noch `BACKEND_READY_TIMEOUT` Sekunden auf `/api/health/ready` (Umgebung oder `.env`,
  Standard 600, 30 bis 86400). Läuft die Zeit ab, nennt es den Befehl für das Protokoll und bricht ab. Das Backend
  migriert dabei weiter.

Für eine Migration, die länger als zehn Minuten dauern kann, vor dem Deploy beides erhöhen: `start_period` in der
`docker-compose.override.yml` auf dem Server ergänzen (gibt es sie noch nicht, aus
`docker-compose.override.example.yml` anlegen; vorhandene Einträge wie `extra_hosts` bleiben), etwa

```yaml
services:
  backend:
    healthcheck:
      start_period: 1800s
```

und `BACKEND_READY_TIMEOUT=1800` in der `.env`. Nach dem Deploy beide Einträge wieder herausnehmen.

Bricht `update.sh` ab oder meldet `docker compose up` „dependency failed to start: container tls-backend is
unhealthy“, **nicht neu starten** – ein Neustart beginnt die abgebrochene Migration von vorn:

1. `docker compose logs --tail=200 backend | grep -E 'migration|Startup complete'` ansehen. Steht dort
   „… beginnt“ ohne „fertig“, läuft die Migration noch; lange Migrationen melden zwischendurch ihren Stand.
2. Warten, bis „Startup complete“ steht und `curl -fsS http://localhost:8001/api/health/ready` antwortet.
3. Danach das Frontend nachziehen: `docker compose up -d frontend`.

Steht im Protokoll `MigrationLeaseLost` oder `MigrationWaitTimeout`, startet Docker das Backend von selbst neu; es
wartet dann bzw. übernimmt.

**Für Migrationsautoren** (`backend/services/migrations.py`): Jede Migration zieht beim zweiten Lauf nur Fehlendes
nach (bedingte Updates, `$setOnInsert`). Lange Migrationen arbeiten in Schritten und prüfen zwischen den Schritten
`migration_lease_ok()` oder `extend_migration_lease(db)` und werfen sonst `MigrationIncomplete`. Kein langer
blockierender Sync-Code (Bilder, große Berechnungen) im Event-Loop – dafür `asyncio.to_thread`. Sonst kommt die
Verlängerung im Hintergrund nicht dran, und der Halter verliert die Sperre.

## Eindeutige Indizes und Altdubletten (#930, #1043)

Einige Sammlungen dürfen je Schlüssel nur eine Zeile haben (etwa XP je Konto, Discord-Aktivität je Person und
Tag). Liegen beim Start schon alte Dubletten vor, scheitert der eindeutige Index; der Server startet trotzdem mit
einem gewöhnlichen, und die Prüfung „Eindeutige Indizes“ unter Checks steht auf Gelb und nennt den Index. Gelöscht
wird dabei nie etwas – bereinigt wird bewusst, im Backend-Container:

1. Sicherung ziehen (`BACKUP_RESTORE.md`).
2. Trockenlauf, ändert nichts:
   `docker compose exec backend python scripts/unique_index_duplicates.py`
   Er nennt je Index die Zahl der Gruppen und der überzähligen Zeilen und die Regel. Schlüssel nennt er nicht.
3. Bereinigen mit Protokoll:
   `docker compose exec -T backend python scripts/unique_index_duplicates.py --anwenden --wer "Name" > dubletten-protokoll.json`
   Je Gruppe bleibt die älteste Zeile (die liest und beschreibt die Anwendung); bei Plattform-Verknüpfungen je
   Person die zuletzt verknüpfte, wie beim Start. Danach legt das Werkzeug den eindeutigen Index gleich an. Die
   Datei enthält jede entfernte Zeile und taugt zum Zurückspielen; sie enthält Kennungen von Personen – nach der
   Prüfung löschen. Bei laufendem Betrieb möglich, besser in ruhiger Zeit: Gelöscht wird je Zeile und nur, wenn
   sie noch genau so aussieht wie beim Suchen; eine inzwischen geänderte Zeile bleibt und steht unter `skipped`
   (dann später noch einmal). Ins Adminprotokoll kommen nur die Zahlen (`ops.unique_duplicates.apply`). Mit
   `--nur sammlung.index` (mehrfach möglich) nur einzelne Indizes.
4. Unter Checks „Jetzt neu prüfen“: die Prüfung ist grün.

Zwei Indizes bereinigt das Werkzeug nie, es meldet sie mit „HAND“: dasselbe fremde Konto bei mehreren Personen
(`platform_links.platform_external`) und mehrere Rechnungsaufträge für dieselbe Buchung
(`billing_orders.booking_key`). Dort entscheidet ein Mensch, was gilt.

## Datei-Nacharbeit (#1046)

Scheitert beim Löschen eines Kontos oder in der Mediathek das Löschen einer Datei (Rechte, Sperre), läuft die
Löschung trotzdem durch; die Datei steht als Eintrag in `pending_file_cleanups`. Der stündliche Job
`erasure_file_cleanup` versucht es erneut – nach einer, zwei, vier … Stunden, höchstens einem Tag Abstand. Nach
acht Versuchen gibt er auf; jeder Fehler zählt als Versuch, auch einer außerhalb der Datei selbst. Die Prüfung
„Datei-Nacharbeit“ steht bei offenen Einträgen auf Gelb, bei aufgegebenen auf Rot (mit Alarm). Unter Checks stehen
die Einträge mit Datei, Versuchen und Fehlerart (Klasse und Code, etwa `PermissionError EACCES`); Log und Eintrag
nennen weder Pfad noch Konto, ältere Einträge werden beim Anzeigen entsprechend gekürzt. Nach dem Beheben am Server (meist die Rechte am Upload-Volume) „Erneut versuchen“: Das gibt
aufgegebenen Einträgen eine neue Runde und versucht alles Offene sofort. Was schon weg ist, gilt als gelöscht; was
inzwischen wieder verwendet wird, bleibt.

## Quittieren und von selbst erledigt (#2447)

Unter **Überblick** stehen nur noch **offene Probleme**: Fehler und Warnungen, die weder quittiert noch von selbst
erledigt sind. Die Kacheln „X auffällig“ zählen genau diese; ein Tipp auf eine auffällige Kachel öffnet die
Ereignisse mit dieser Quelle und **Nur offene**. Ist nichts offen, steht dort „Alles erledigt“.

- **Quittieren** (Knopf in der Zeile) heißt: gesehen, erledigt. Der Eintrag verschwindet aus den offenen Problemen und
  aus den Zählern. Unter **Ereignisse** bleibt er mit **Quittierte zeigen** sichtbar, mit „Quittiert von … · Zeitpunkt“.
  **Alle quittieren** fragt vorher in der Seite nach und nennt die Zahl. Im Überblick nimmt es alles Offene, unter
  Ereignisse **genau die gezeigten** offenen Einträge (Quelle, Schwere, Suche, Discord-Server und Zeitraum gelten). In
  beiden Fällen nur, was bis zum Laden der Seite auftrat – was danach neu dazukam, bleibt offen. Wer schon gültig
  quittiert hat, bleibt mit Namen und Zeitpunkt stehen; gezählt wird nur, was neu quittiert wurde. Ein Eintrag, der kein
  offenes Problem ist (gesendete Mail, schon quittiert, gelöste Fehlergruppe), lässt sich nicht quittieren.
  Jede Quittierung steht im Adminprotokoll (`ops.event.ack`, `ops.event.ack_all`), das Lösen von Fehlergruppen als
  `ops.errors.resolve` bzw. `ops.errors.reopen`.
- **Dasselbe Problem** heißt gleiche Quelle, Art und Schlüssel. Quittieren trifft alle offenen Einträge mit diesem Schlüssel:

  | Quelle | Art + Schlüssel |
  |---|---|
  | Serverfehler | Fehlerart + Fingerabdruck der Gruppe; quittieren heißt hier „gelöst“ |
  | Auto-Checks | Ampel (gelb/rot) + betroffene Prüfungen (der laufende Zustand) |
  | Alarme | Ereignisart + Alarmschlüssel (etwa `check:disk`, `error:<Fingerabdruck>`, `job:<Job>`) |
  | App-Logs | Stufe + Fingerabdruck der Meldung |
  | E-Mail-Versand | Stand (fehlgeschlagen/übersprungen) + Weg + Vorlage bzw. Anlass + bei Discord Server und Ziel + Grund bzw. Fehlertext; freie Mails (Vorlage `custom`) und Zeilen ohne Vorlage/Anlass einzeln |
  | Mail-Warteschlange, Uploads | der einzelne Eintrag |
  | Dolibarr-Abgleich, Discord-Bot | der aktuelle Fehler |

- **Kachel und Liste:** „X auffällig“ zählt ohne Zeitgrenze; **Nur offene** unter Ereignisse zeigt darum ebenfalls
  alles Offene, der Zeitraum ist dort ausgeschaltet.
- **Tritt es wieder auf**, ist es wieder offen: eine neue Zeile mit demselben Schlüssel, eine Zeile, deren Zeitpunkt
  nach der Quittierung liegt (App-Log wiederholt sich, Mail-Job scheitert erneut), eine Fehlergruppe, die wieder
  auftritt, ein neuer gelber oder roter Zustand der Auto-Checks, ein Dolibarr-Fehler nach einem grünen Abgleich,
  ein Bot-Fehler, nachdem der Bot wieder verbunden war.
- **Von selbst erledigt:** Ein Zustand der Auto-Checks ist **behoben**, sobald danach alles grün war, oder
  **abgelöst**, wenn ein anderer gelber/roter Stand folgte (der steht selbst als offenes Problem da). Ein Alarm mit
  Gegenstück ist **behoben**, wenn die Prüfung nicht mehr rot ist, die Fehlergruppe gelöst ist, der Dolibarr-Abgleich
  wieder grün läuft oder der Bot wieder verbunden ist. Unter Ereignisse steht dann „Behoben um …“. Alarme ohne
  Gegenstück (Hintergrundjob, Mail nicht zustellbar, App-Fehler) bleiben offen, bis jemand quittiert.
- **Rechte:** Quittieren, Lösen und „Jetzt neu prüfen“ prüft der Server – nur mit dem Bereich System und bestätigter
  Zwei-Faktor-Anmeldung.

Gespeichert wird an der Zeile selbst (`acknowledged_at`, `acknowledged_by` bzw. bei Fehlergruppen `resolved_at`,
`resolved_by`; beim Dolibarr-Abgleich und Bot `ack` im Zustand unter `settings`), nur die Kennung – der Name kommt erst
beim Lesen. Die Regel steht in `backend/services/ops_acks.py`.

**Langsame Routen:** Datei-Uploads dauern so lange wie die Leitung des Hochladenden (der APK-Upload beim App-Release
brauchte 47 s) und zählen weder bei „Langsam“ noch als „Langsamste Route“. Anfragen mit Datei (`multipart/form-data`)
erkennt der Server selbst; für ältere Einträge und Sonderfälle gilt die Liste **Upload-Routen** unter Alarme (eine
Route je Zeile, `*` am Ende heißt „beginnt mit“; Vorgabe: App-Releases, Shop-Druckdateien und -Designs,
`/api/uploads/*`). Ohne Methode gilt eine Zeile nur für POST und PUT – ein langsames GET derselben Route bleibt eine
langsame Route; mit Methode davor (`PATCH /api/…`) nur für diese. Höchstens 40 Zeilen; zu breite Muster wie `/api/*`
oder `/api/admin/*` lehnt die Seite ab.

## Alarme (#517)

Unter **System → Betrieb & Logs → Alarme** legt der Admin je Ereignisart fest, ob eine Meldung per **Discord**
(der Bot schickt in den Betriebskanal – ein privater Kanal nur für den Vorstand, gewählt unter Verbindungen → Discord; Bot aus = kein Alarm)
und/oder per **E-Mail** an die eingetragenen Empfänger geht.

| Ereignis | Wann |
|---|---|
| Auto-Check rot | eine der Prüfungen wechselt auf rot; bleibt sie rot, erinnert sie nach der eingestellten Frist („weiterhin rot seit …“, Vorgabe 24 h, 0 = aus). Als gemeldet gilt Rot erst, wenn die Meldung raus ist – scheitert der Versand, versucht es der nächste rote Lauf nach der Sperrfrist erneut (#2080) |
| Serverfehler (5xx) | eine neue Fehlergruppe |
| Mail nicht zustellbar | eine Mail ist nach allen Versuchen endgültig fehlgeschlagen – nur per Discord, eine Mail darüber käme ja nicht an |
| Hintergrundjob abgebrochen | ein Job des Schedulers (Abgleich, Erinnerungen, Versand …) bricht mit einem Fehler ab |
| Dolibarr-Abgleich rot | der Abgleich mit der Mitgliederverwaltung schlägt fehl. Schlüssel, Rechte oder ungültige Antwort melden sich sofort; nicht erreichbar (Netz, Zeitüberschreitung, 5xx) erst nach der eingestellten Zahl gescheiterter Abgleiche in Folge (**Dolibarr-Alarm nach gescheiterten Abgleichen in Folge**, Vorgabe 3, also rund 30 Minuten). Je Ausfall eine Meldung; beim ersten gelungenen Abgleich danach kommt „Dolibarr wieder erreichbar“ (#3123) |
| Discord-Bot offline | der Bot ist eingeschaltet, kommt aber nicht mehr auf den Server |
| App: kritischer Fehler | die LionsAPP meldet einen kritischen Fehler (Absturz, Anmeldung, Push) |
| Turnierabschluss unvollständig | beim Veröffentlichen der Ergebnisse ist ein Schritt gescheitert (Jahreswertung, Auszeichnungen, Erfolge, Gewinne) – beim Turnier **Abschluss nachholen** tippen (#2460) |
| Häufung von Fehlern | eine Fehlergruppe **des Servers** tritt im Zeitfenster öfter auf als die Schwelle (Vorgabe 20 in 10 Minuten) – genau eine Warnung je Fenster, dazu die Sperrfrist je Gruppe. Häufungen aus Website und App melden sich nie sofort, sie stehen nur in der Tageszusammenfassung (#1657) |
| Tageszusammenfassung | einmal am Tag ab der eingestellten Stunde (Vorgabe 8 Uhr Wien): aktive und neue Fehlergruppen der letzten 24 Stunden, die häufigsten fünf, offene Gruppen, Ausfälle und die Häufungen aus Website und App. An ruhigen Tagen nichts; je Tag höchstens eine (#1657) |
| Erreichbarkeit | Website, API oder Datenbank antworten nach der eingestellten Zahl von Fehlversuchen in Folge nicht (Vorgabe 2) – und wenn sie nach der eingestellten Zahl von Erfolgen in Folge wieder da sind (Vorgabe 2), mit Ausfallzeit. Je Wechsel genau eine Meldung, siehe [Erreichbarkeit](#erreichbarkeit-und-statusseite-1657) |

Vorgabe: Discord an, E-Mail aus. **Höchstzahl je Stunde (#1657):** Häufung, neue Serverfehler-Gruppe und kritischer
App-Fehler melden sich höchstens so oft je Ereignisart und Stunde wie unter **Meldungen je Ereignisart und Stunde**
eingestellt (Vorgabe 10); danach kommt genau eine Sammelmeldung, bis zur nächsten vollen Stunde nichts mehr. **Sperrfrist:** je Schlüssel (eine Prüfung, eine Fehlergruppe, ein Job,
ein App-Fingerabdruck) meldet die Website höchstens einmal je Frist (Vorgabe 60 Minuten) – ein
Dauerfehler flutet keinen Kanal. **Erinnerung bei Dauer-Rot** (Stunden, Vorgabe 24, 0 = aus): so lange
wartet ein roter Auto-Check, bis er sich mit „weiterhin rot seit …“ wieder meldet (#2080). Die Sperrfrist wird
atomar geholt – zwei Läufe zugleich melden nie doppelt; ein unlesbarer Zeitstempel gilt als „nie gesendet“. Scheitert
ein eingerichteter Weg, gilt die Sperrfrist nicht als verbraucht, der nächste Versuch kommt aber frühestens nach
5 Minuten, dann nach 10, 20 … bis zur Sperrfrist (`retry_after`) – auch ein Job, der jede Minute scheitert, meldet
nicht jede Minute. Der **Testalarm** geht alle Wege, die irgendeine Regel nutzt, ohne
Sperrfrist. Jede Meldung steht unter „Letzte Alarme“, auch wenn kein Weg eingerichtet war – bei einem roten Auto-Check
ohne Weg (oder mit gescheitertem Versand) aber nur einmal je Rot-Phase; danach bleibt es still, bis die Prüfung wechselt
oder ein Weg trägt.

Alarme tragen nie Nutzdaten: keine Namen, keine vollständigen E-Mail-Adressen, keine Tokens – nur
Ereignis, Route, Fehlerart und Zähler.

## Aufbewahrung

- Versandlogs: 90 Tage (einstellbar unter Alarme, 7 Tage bis 10 Jahre)
- Adminaktionen: 2 Jahre (einstellbar)
- Fehlergruppen: 30 Tage ab dem letzten Auftreten (einstellbar unter Alarme, 7 Tage bis 10 Jahre, #1657) – das Ablaufdatum an
  der Gruppe folgt der Frist beim Schreiben, der tägliche Job löscht zusätzlich alles, was älter ist
- App-Logs 90 Tage, Tempo-Messungen und Upload-Ereignisse: feste Frist, räumt die Datenbank selbst
- Alarm-Verlauf: 1 Jahr

Der Job `ops_retention` läuft einmal am Tag.

## Fehler-Sammler (#1657)

Server, Website und App melden Fehler in dieselbe Liste (**Fehler**), selbst gehostet, ohne Fremddienst.

**Schalter:** Fehler aus Website und App nimmt der Server nur an, wenn unter **Alarme** „Fehler aus Website und App
sammeln“ an ist – **ab Werk aus**, bis der Hinweis in der Datenschutzerklärung freigegeben ist. Aus heißt: Der Browser
schickt weiter (er fragt den Schalter nicht ab, damit das Start-Bündel nicht wächst), der Server antwortet 204 und
speichert nichts. Fehler des Servers sammelt die Website immer.

**Obergrenze:** höchstens **200 neue Gruppen aus Website und App je Tag** (UTC, unter Alarme einstellbar, 10 bis 5000).
Darüber zählt jeder Fehler, der eine neue Gruppe wäre, in der Sammelgruppe **„Weitere Fehler (Obergrenze)“**; bekannte
Gruppen zählen weiter. Je Meldung bleiben höchstens 15 Code-Stellen. Die Zähler dafür (Häufungsfenster, Obergrenze je Tag,
Meldungen je Stunde) stehen in `ops_alert_state` und verschwinden nach zwei Tagen mit dem täglichen Job.

- **Server:** jede unbehandelte Ausnahme und jede 5xx-Antwort (Middleware `OpsMonitorMiddleware`, `services/ops_monitor.py`).
- **Website:** die Fehlergrenzen (`AppErrorBoundary`, `OptionalBoundary`) und `window.onerror`/`unhandledrejection`
  (`frontend/src/lib/clientLog.js`) schicken an `POST /api/ops/client-errors` – ohne Anmeldung, damit auch Fehler von
  Gästen ankommen. Der Browser sendet höchstens 12 je Minute und gleiche Fehler nur einmal je 30 Sekunden; der Server
  nimmt höchstens 16 KB je Meldung und 20 Meldungen je Adresse und Minute an (sonst 413 bzw. 429), auch während der
  Backup-Schreibpause. Als Fehlerart geht nur der Name eines echten Fehlers mit, und nur als Bezeichner
  (`TypeError`); alles andere wird `Error`. Vom Stack geht der Kopf mit der Meldung nicht mit.
- **App:** derselbe Endpunkt mit `"source": "app"`. Die LionsAPP meldet noch nicht dorthin (Folgepunkt); bis dahin bleiben
  App-Fehler unter **App-Logs**.

**Was gespeichert wird:** nur Quelle, Fehlerart, Code-Stellen (Datei, Zeile, Funktion – nie Quelltext, nie Werte), die Seite
als Vorlage (`/u/:slug`, `/api/teams/{team_id}`), die Version (`APP_VERSION` bzw. `VITE_APP_VERSION`) und die Anzahl mit
erstem und letztem Auftreten; beim Server zusätzlich Methode, Status und „angemeldet“/„anonym“. **Der Meldungstext einer
Ausnahme wird nie gespeichert** – er kann Namen, E-Mail-Adressen, Tokens, IP-Adressen und Inhalte enthalten, und Namen lassen
sich nicht sicher erkennen. Statt Personendaten zu suchen, übernimmt `services/ops_error_scrub.py` nur, was sicher Code ist;
alles andere fällt vor dem Speichern weg. Den vollen Text gibt es nur im Container-Log. Gruppen aus der Zeit davor verlieren
ihre Meldung beim nächsten Auftreten.

**Gruppe:** gleiche Quelle, Fehlerart, Route bzw. Seite und oberste Code-Stelle. Der Hash im Dateinamen der Bausteine
(`TeamPage-AbC12_x9.js`) zählt nicht, so bleibt eine Gruppe über Deploys gleich. Die Kennung, die Admins auf der Fehlerseite
sehen, ist der Fingerabdruck der Gruppe; „Unter Betrieb & Logs ansehen“ öffnet **Fehler** mit dieser Suche.

**Ampel:** Der Auto-Check **Fehlergruppen** zählt nur Gruppen des Servers – Browser-Fehler (Erweiterungen, alte Browser)
halten die Ampel nicht gelb; für sie gibt es die **Häufung**.

## Erreichbarkeit und Statusseite (#1657)

Der Job `ops_reachability` prüft jede Minute:

| Ziel | Wie | Adresse |
|---|---|---|
| Website | `GET` auf den Frontend-Container | `OPS_REACH_WEB_URL`, Vorgabe in `docker-compose.yml`: `http://frontend/health` |
| API | `GET` auf das eigene Backend | `OPS_REACH_API_URL`, Vorgabe: `http://127.0.0.1:8001/api/health/live` |
| Datenbank | `ping` | – |

Ohne Adresse (leer) wird ein Ziel nicht geprüft. Die Adressen kommen bewusst nur aus der Umgebung, nicht aus der
Verwaltung – der Server ruft sie selbst auf. Ein Ziel gilt nach **Ausfall nach Fehlversuchen in Folge** (unter Alarme,
Vorgabe 2, also nach rund 2 Minuten) als ausgefallen und nach **Wieder da nach Erfolgen in Folge** (Vorgabe 2) als wieder
da – ein einzelner Erfolg zwischen Fehlversuchen meldet nichts. Jeder Wechsel meldet sich genau einmal (Ereignis
**Erreichbarkeit**); der Stand wird vor dem Senden gespeichert, damit kein späterer Lauf dieselbe Meldung wiederholt. Die
Wiederkehr nennt die Ausfallzeit und markiert den Ausfall unter Ereignisse als behoben. Ist die Datenbank selbst weg, läuft der Job ohne Sperre weiter und merkt sich den Stand im Speicher; denn Discord-Kanal
und Empfänger stehen in der Datenbank. Ginge die Ausfallmeldung erst nach der Wiederkehr raus, kommt stattdessen genau
eine Meldung „… war nicht erreichbar“ mit „von … bis …“. Während der
Schreibpause fürs Backup setzt der Job aus.

**Statusseite** `/status` (öffentlich, `noindex`, nicht in der Sitemap): zwei Zustände, die die Prüfung selbst umstellt –
**„Alles läuft“** („Website und Server laufen.“) und **„Störung, wir sind dran“**, ohne Einzelheiten. Geprüft werden nur
nginx (`/health`), die API und die Datenbank – nicht App, Anmeldung oder einzelne Seiten. Sie liest `GET /api/ops/status`
(nur `state` und `checked_at`) und fragt jede Minute neu. Verlinkt ist sie klein in der Fußzeile und auf den Fehlerseiten.
Störung heißt: ein Ziel ist ausgefallen, der letzte Lauf ist veraltet, der Stand ist nicht lesbar oder der Server antwortet
gar nicht. **Veraltet** heißt: älter als die längste Backup-Schreibpause (`BACKUP_WRITE_PAUSE_MAX_SECONDS`, Vorgabe 900 s – das
Backend bekommt denselben Wert wie `scripts/backup.sh` über `docker-compose.yml`, siehe [Backup](../BACKUP_RESTORE.md))
plus die Lease (120 s) plus zwei Takte, mindestens 15 Minuten – in der Pause setzt die Prüfung ja aus. Die Antwort von
`/api/ops/status` hält der Server bis zu 15 Sekunden vor; ein neuer Lauf der Prüfung gilt sofort. Wurde nie geprüft (frische Installation, Job aus),
zeigt sie „Alles läuft“.

**Mini-Spiel „Löwen-Sprung“** (#3018): liegt eigenständig in `frontend/public/spiel/` (`loewen-sprung.html` und
`loewen-sprung.js`, ohne Abhängigkeiten) und steht auf der 404-Seite im Rahmen (`?eingebettet`). Für eine statische
Ausfallseite (etwa bei Cloudflare) beide Dateien nebeneinander ablegen; die Seite braucht keinen Server und keine API.
Punkte und Bestwert liegen nur im Browser (`localStorage`). Nur auf der 404-Seite und nur für Angemeldete meldet die Seite
Rundenstart und -ende an `/api/spiel/loewen-sprung/…` – für den Erfolg „Verirrt, aber flink“ (Handbuch Erfolge). nginx liefert `/spiel/` mit einer Stunde Cache statt
„immutable“, weil die Dateinamen keinen Hash tragen.

**Grenze – wichtig:** Diese Prüfung läuft **auf demselben Server**. Fällt der ganze Server, Docker, der Backend-Prozess, das
Netz oder der Proxy davor aus, prüft und meldet niemand; die Statusseite ist dann selbst nicht erreichbar. Auch ein Fehler
zwischen Besuchern und Server (DNS, Cloudflare, Zertifikat) bleibt unbemerkt, weil die Website-Prüfung den Frontend-Container
direkt fragt. Einen Totalausfall meldet nur eine Prüfung **von außen** – siehe [Externe Überwachung](#externe-überwachung).

## Live-Updates (SSE)

Web- und TV-Ansichten bekommen Aktualisierungen über `/api/changes/stream` (Server-Sent Events):

- Am Reverse Proxy für genau diese Route Puffer und Cache aus, lange Lese-/Sendezeiten,
  `Last-Event-ID` unverändert weiterreichen.
- Das Backend läuft standardmäßig mit **einem** Uvicorn-Prozess; mehr sind über `BACKEND_WORKERS` möglich, siehe
  [Mehrere Worker-Prozesse](#mehrere-worker-prozesse-1803). Alle Prozesse teilen den Änderungsstrom über
  `change_event_log`, `Last-Event-ID` funktioniert an jedem Prozess.
- Gäste bekommen nur geschwärzte Signale, rohe Admin-Pfade nur angemeldetes Personal. Nach einem
  Neustart fordert ein `reset`-Event einen vollständigen Neuabruf an.
- Eine Änderung an einem öffentlichen Turnier (in einem öffentlichen Event oder ohne Event) nennt
  `tournament_id` und `parent_event_id` (#1801): Seiten eines Turniers laden dann nur bei seinen
  Änderungen nach, Seiten mit Stationen auch bei denen der anderen Turniere desselben Events.
  Eine Station nennt ihr Turnier oder - hängt sie nur am Event - ihr Event. Meldungen ohne Kennung
  (Turniere nur für Mitglieder, neue oder geänderte Stationen) laden überall nach - wie vorher.
  Turnier und Event werden je Turnier, Spiel und Station 45 Sekunden zwischengespeichert; jede
  Änderung an Event-Zuordnung (auch im Programm des Events), Sichtbarkeit oder Status leert den
  Speicher sofort.

## Einzelläufer und Leader-Sperre (#1803)

Planer (alle Hintergrundjobs) und Discord-Bot laufen nur in **einem** Backend-Prozess, dem Leader. Wer das ist,
entscheidet eine Lease in der Sammlung `leader_leases` (`backend/services/leader.py`):

- Beim Start bewirbt sich jeder Prozess. Ist die Sperre frei, starten Planer und Bot sofort – mit einem Worker wie
  bisher. Die anderen Prozesse versuchen es alle 10 Sekunden wieder.
- Der Leader erneuert die Sperre alle 10 Sekunden (Laufzeit 30 Sekunden). Kann er sie gut 20 Sekunden lang nicht
  bestätigen (Datenbank weg), hält er Planer und Bot an und bewirbt sich danach neu – im Protokoll
  `[leader] Leader-Sperre verloren`.
- Beim Herunterfahren gibt der Leader die Sperre frei. Stirbt der Prozess hart (`kill -9`, Absturz), übernimmt der
  nächste nach höchstens 30 Sekunden plus einem Versuchstakt; so lange laufen keine Hintergrundjobs.
- `/api/health/ready` zählt den Planer nur beim Leader; ein anderer Prozess ist bereit, solange er sich bewirbt.
  `/admin/system-status` zeigt unter `scheduler.leader`, ob der antwortende Prozess führt.
- `DISABLE_SCHEDULER=true` schaltet Wahl, Planer und Bot ganz ab.
- Die Sperre liegt bewusst nicht in `mutation_locks`: Die Schreibpause fürs Backup wartet, bis dort keine Sperre mehr
  gehalten wird.

Jeder Job-Takt behält zusätzlich seine eigene Sperre (`scheduler:<job>` in `mutation_locks`) – auch zwei Container
an derselben Datenbank schicken nichts doppelt.

## Änderungsstrom über Prozesse (#1803)

Die Live-Meldungen (`/api/changes/stream`) laufen über die gedeckelte Sammlung `change_event_log` in MongoDB
(`services/change_bus.py`): Jeder Prozess schreibt seine Meldungen hinein und liest alle mit, auch die der anderen.
Zuschauer sehen damit Änderungen aus jedem Prozess, und `Last-Event-ID` lässt sich an jedem Prozess nachspielen.

- Die Sammlung hält höchstens 2000 Meldungen (4 MB) und legt sich beim Start selbst an; es ist nichts einzurichten.
- Auch `reset_scope_cache()` geht über die Sammlung: Turnier-Zuordnungen sind in allen Prozessen sofort neu, nicht erst
  nach 45 s.
- Fällt ein Prozess so lange aus, dass sein letzter gelesener Eintrag aus der Sammlung gefallen ist, laden seine
  Zuschauer neu (`reset`); im Protokoll steht `[change-bus] Lücke im Protokoll`.
- Geht der Eintrag in die Sammlung schief (Datenbank weg), liefert der Prozess die Meldung nur an seine eigenen
  Zuschauer aus. Scheitert der Start, steht `[change-bus] Start fehlgeschlagen` im Protokoll und der Strom gilt je Prozess.
- `/admin/system-status` zeigt unter `change_bus`, ob er läuft. `CHANGE_EVENT_BUS=0` schaltet ihn ab (Notbremse).

## Discord über Prozesse (#1803)

Der Discord-Bot ist nur im Leader verbunden. Kommt eine Anfrage mit Discord-Anteil in einem anderen Prozess an
(Direktnachricht, Kanal- und Rollenlisten im Admin, Testnachricht, Ticket-Raum, „Bot neu starten“, Bot-Status), legt
dieser Prozess den Aufruf als Auftrag in die Sammlung `discord_bot_calls` (`services/discord_relay.py`). Der Leader holt
ihn ab, führt ihn mit seiner Verbindung aus und schreibt die Antwort zurück.

- Holt kein Leader den Auftrag binnen 3 Sekunden ab (etwa beim Leader-Wechsel), nimmt der Prozess ihn zurück und meldet
  wie bisher „Bot offline“; im Protokoll `[discord-relay] Kein Leader holt ab`.
- Ist er abgeholt, wartet der Prozess bis zu 25 Sekunden (Rollenabgleich 120, Befehle 90) auf die Antwort; sonst
  „Bot offline“ und `[discord-relay] Keine Antwort vom Leader`. **Achtung:** Die Nachricht kann dann trotzdem
  rausgegangen sein – vor einem erneuten Versuch im Discord-Kanal nachsehen, sonst steht sie doppelt da.
- Rangwechsel, Prestige oder Trennen in einem Prozess ohne Bot stoßen den Rollenabgleich ebenfalls beim Leader an.
- Offene Aufträge, die älter als 30 Sekunden sind, führt der Leader nicht mehr aus (der fragende Prozess hat längst
  aufgegeben). Erledigte und liegengebliebene löscht MongoDB nach zehn Minuten (TTL-Index), es ist nichts einzurichten.
- Vormerkungen für Einbettungen und Brackets aus anderen Prozessen landen in `discord_refresh_marks`; der Minuten-Job
  im Leader holt sie vor jedem Lauf ab.
- Mit einem Prozess (Standard) oder ohne Wahl (`DISABLE_SCHEDULER=true`) ändert sich nichts. `DISCORD_RELAY=0` schaltet
  die Weiterleitung ab (Notbremse) - dann bekommen Anfragen an anderen Prozessen wieder „Bot offline“.


## Mehrere Worker-Prozesse (#1803)

`BACKEND_WORKERS` (in `.env`, Vorgabe **1**) legt fest, wie viele Uvicorn-Prozesse der Backend-Container startet
(`backend/docker-entrypoint.py`, `--workers N`). Erlaubt sind 1 bis 8; ungültige Werte (Text, 0, negativ) fallen auf 1,
größere auf 8 - im Protokoll steht `[entrypoint] BACKEND_WORKERS=…`. `WEB_CONCURRENCY` wird bewusst ignoriert.
Mit `CHANGE_EVENT_BUS=0` (Notbremse, siehe oben) bleibt es bei einem Prozess, weil die Live-Meldungen sonst nicht bei allen
Zuschauern ankämen. Ab zwei Prozessen gibt der Start dem Uvicorn-Überwacher 30 statt 5 Sekunden für die Antwort eines
ausgelasteten Prozesses (sonst startet er ihn neu und alle seine SSE-Zuschauer reißen ab).

**Umschalten ist ein Betriebsschritt, kein Standard.** Vor dem ersten Einsatz in Produktion:

1. [Mehrere Worker](entwicklung/mehrere-worker.md) lesen: was je Prozess gilt (Zwischenspeicher, Grenzen). Discord-Aufrufe
   aus Anfragen gehen über den Leader ([Discord über Prozesse](#discord-über-prozesse-1803)).
2. Backup, dann `BACKEND_WORKERS=2` in `.env`, `docker compose up -d tls-backend`.
3. Prüfen: Protokoll zeigt zwei `Started server process`, **genau eine** Zeile `[leader] Dieser Prozess führt die
   Einzelläufer aus`; `/api/health/ready` ist 200; `/admin/system-status` zeigt `scheduler.leader` je nach antwortendem
   Prozess wechselnd `true`/`false`; Live-Ansicht (Turnierbaum) in zwei Browsern aktualisiert sich; der Bot-Status im
   Admin zeigt bei jedem Neuladen „verbunden“ (die Antwort kommt vom Leader).
4. Zurück: `BACKEND_WORKERS=1` und neu starten - keine Datenänderung nötig.

Speicher: Jeder Prozess hält die eigenen Zwischenspeicher, Bild- und Passwort-Pools; die
Grenzen je Prozess stehen im Inventar.

**Lasttest** (lokal, gegen eine leere Test-Datenbank, nie Produktion):

```bash
python scripts/lasttest_worker.py --python backend/.venv/bin/python --mongo-url mongodb://127.0.0.1:27017 \
  --workers 4 --viewers 150 --events 60
```

Lauf A startet die echte Startzeile mit `BACKEND_WORKERS=N` und hält 150 SSE-Zuschauer (100 Gäste, 50 mit echter Anmeldung
als Personal): jeder muss jede der Änderungen in gleicher Reihenfolge bekommen. Lauf B startet N einzelne Prozesse an einer
Datenbank und prüft Anmeldung an Prozess 1 / Strom an Prozess N, `Last-Event-ID` an einem anderen Prozess und genau einen
Leader. Exit 0 = grün; Bericht und Protokolle liegen im Ausgabeordner (`--out`).

## Uploads und der Upload-Host ohne Cloudflare

Uploads brauchen ein dauerhaftes Docker-Volume, ein beschreibbares Upload-Verzeichnis und ein großes
Upload-Limit am Reverse Proxy. Richtwerte:

```env
UPLOAD_DIR=/app/backend/uploads
MAX_IMAGE_UPLOAD_MB=50
MAX_VIDEO_UPLOAD_MB=1536
MAX_ORIGINAL_UPLOAD_MB=1536
MAX_DOCUMENT_UPLOAD_MB=50
MAX_MOSS_UPLOAD_MB=200
PROXY_UPLOAD_LIMIT_MB=1700
PUBLIC_UPLOAD_BACKEND_URL=https://upload.lionsquad.at
```

**MOSS-Datei der Liga (#2297):** `MAX_MOSS_UPLOAD_MB` (200) gilt nur für die ZIP am Nachweis-Bezug „MOSS“
(`POST /api/matches/{id}/proofs`); andere Dokumente bleiben bei `MAX_DOCUMENT_UPLOAD_MB`. Die Datei wird auf die Platte
gestreamt, nie ganz in den Speicher geladen, und liegt im geschützten Nachweis-Ordner (nicht unter den öffentlichen Uploads).
Das Web schickt sie über den Upload-Host (`VITE_UPLOAD_BACKEND_URL` bzw. `PUBLIC_UPLOAD_BACKEND_URL`), weil Cloudflare je
Anfrage höchstens 100 MB durchlässt; `frontend/nginx.conf` nimmt unter `/api` bis 1700 MB an und braucht keine Änderung.
Beim Deploy: Variable setzen (ohne sie gilt 200), der Upload-Host muss wie für Videos erreichbar sein, und auf dem Volume
der Nachweise braucht es Platz für mehrere Dateien dieser Größe je Verfahren.

Die Grenzen liest das Web über `GET /api/uploads/limits` (#2122) – das Bildfeld zeigt also, was der Server wirklich nimmt;
die `VITE_MAX_…`-Werte gelten nur, bis die Antwort da ist. `MEDIA_CLEANUP_MIN_AGE_HOURS` (24, mindestens 1): „Ungenutzte
löschen“ in der Mediathek lässt jüngere Dateien in Ruhe, weil das Formular dazu vielleicht noch offen ist.

**SVG-Logos (#1952, streng seit #2073):** Logo-Felder nehmen SVG an – nur über die Logo-Uploads (`/api/uploads/logo`,
`/sponsor-logo`, `/team-logo` nur für Admins und die Turnierleitung). Das Backend lehnt Gefährliches mit Meldung ab und
bereinigt den Rest beim Hochladen (Positivliste, `defusedxml`)
und zeichnet sie **einmal** zur PNG-Fassung daneben (`resvg-py`, ohne Systembibliothek) – in einem eigenen Prozess mit
Zeit- und Speichergrenze, höchstens ein Bild zugleich. Eine SVG-Adresse lässt sich nur in Logo-Feldern speichern.
Ausgeliefert wird das SVG mit eigener, strenger Content-Security-Policy samt `sandbox` (`frontend/nginx.conf` und
Backend); die App
(erkannt an ihrer Kennung) bekommt bei Abrufen die PNG-Fassung. Grenzen und Stellschrauben (Backend, z. B. in
`docker-compose.override.yml`): `MAX_SVG_UPLOAD_MB` (2), `SVG_MAX_ELEMENTS` (4000), `SVG_MAX_PATH_NUMBERS` (100000),
`SVG_RASTER_PX` (2000), `SVG_RASTER_TIMEOUT_SECONDS` (5), `SVG_RASTER_MEMORY_MB` (512), `SVG_RASTER_CONCURRENCY` (1),
`SVG_UPLOAD_RATE_LIMIT` (20 je `SVG_UPLOAD_RATE_WINDOW_SECONDS` = 3600). Der Datei-Dialog prüft vorab 2 MB
(`VITE_MAX_SVG_UPLOAD_MB` beim Bau). Die Prüfung der Bildfelder liest JSON-Anfragen vor der Route bis
`JSON_BODY_MAX_KB` (4096), darüber 413; Webhooks der Integrationen, gestreamte Bilder und Uploads liest sie nicht.
Bereinigung und Zeichnen sind ein gemeinsamer Baustein mit den Shop-Motiven (`backend/services/svg_safe.py`, #2069;
Beschreibung in [SHOP.md](SHOP.md#motive-2069)). Für Druckgrößen dort zusätzlich: `SVG_PRINT_TIMEOUT_SECONDS` (30),
`SVG_PRINT_MEMORY_MB` (1536), `SVG_MAX_RASTER_SIDE` (20000 px), `SVG_MAX_RASTER_MEGAPIXELS` (60).
Aus Logo und Maskottchen leitet `backend/services/brand_logos.py` (#2073) beim Speichern des Brandings Hell-Variante,
Favicons (samt PNG-Größen in `brand_icons`), QR-Logo und Teilen-Banner ab; was automatisch kam, steht in `brand_auto`,
jeder andere Wert gilt als eigene Datei. Neu erzeugt wird nur, wenn sich die Quellen ändern
(`POST /api/settings/branding/logos/derive` erzwingt es).

Beim Lesen eines Uploads legt FastAPI die Datei zuerst in `TMPDIR` ab (#2548). Im Backend-Container ist `/tmp` ein tmpfs mit nur 128 MB; `TMPDIR` zeigt deshalb auf das eigene Volume `upload_spool` (`/app/backend/spool`). Ohne das scheitert jedes Video über rund 128 MB mit „There was an error parsing the body“. Nach dem Einspielen legt `docker compose up -d --build backend` das Volume an. Die Dateien darin löscht FastAPI nach jedem Upload selbst.

Cloudflare lässt je Anfrage höchstens 100 MB durch. Große Uploads laufen deshalb über eine Subdomain
**ohne** Cloudflare-Proxy (graue Wolke), z. B. `upload.lionsquad.at`, die im Nginx Proxy Manager auf
denselben Upstream zeigt, mit:

```nginx
client_max_body_size 2048m;
client_body_timeout 3600s;
proxy_connect_timeout 300s;
proxy_send_timeout 3600s;
proxy_read_timeout 3600s;
send_timeout 3600s;
proxy_request_buffering off;
proxy_buffering off;
proxy_max_temp_file_size 0;
```

Keine aggressive Cache-Regel auf `/api/uploads/*`.

Der Frontend-Build trägt `PUBLIC_UPLOAD_BACKEND_URL` und `PUBLIC_BACKEND_URL` automatisch in
`connect-src` der Content-Security-Policy ein (`frontend/csp-connect-origins.sh`). Ohne diesen Eintrag blockiert der
Browser jeden Upload an den Upload-Host schon vor dem Senden. In der Oberfläche steht dann nur „Network Error“, und
Backend wie nginx sehen keine Anfrage. Nach einer Änderung der Adresse daher das Frontend neu bauen:
`docker compose up -d --build frontend`. Leer gelassen laufen die Uploads über die eigene Adresse, dann gilt das
Cloudflare-Limit von 100 MB.

Das Backend nimmt denselben Host automatisch in seine Host-Prüfung auf (`runtime_config.trusted_http_hosts`, die
Variable reicht `docker-compose.yml` an den Backend-Container weiter). Fehlt er dort, antwortet das Backend auf jeden
Upload mit 400 und dem reinen Text „Invalid host header“. In `TRUSTED_HOSTS` muss er also nicht stehen.

## Ergebnis-Bilder auslesen (#1756)

Im Ergebnis-Blatt einer Serie liest „Bild auslesen“ (oder Strg+V) einen Screenshot des Veranstalters. Gelesen wird
**im Backend-Container** mit Tesseract (Englisch und Deutsch, feste Versionen im `backend/Dockerfile`) – ohne externen
Dienst. Das Bild bleibt beim Lesen im Speicher und wird nicht gespeichert; erst beim Übernehmen des Blatts hängt die
Oberfläche es als Original-Bild an (siehe unten). Tesseract bekommt es über stdin, ohne Shell, mit leerer
Umgebung und Zeitlimit. Grenzen wie bei jedem Bild-Upload (`MAX_IMAGE_UPLOAD_MB`, `MAX_IMAGE_PIXELS`), dazu:

```env
RESULT_IMAGE_RATE_LIMIT=30            # Bilder je Konto …
RESULT_IMAGE_RATE_WINDOW_SECONDS=600  # … in diesem Zeitfenster
RESULT_IMAGE_CONCURRENCY=1            # gleichzeitig gelesene Bilder (CPU)
RESULT_IMAGE_OCR_TIMEOUT_SECONDS=20   # je Aufruf von Tesseract
RESULT_IMAGE_OCR_BUDGET_SECONDS=60    # alle Aufrufe je Bild zusammen - danach ist der Rest gelb
```

Je Konto wird ein Bild zur Zeit gelesen; dekodiert wird erst, wenn ein Platz frei ist (wer wartet, hält nur die
Datei). Reicht das Zeitbudget nicht für die ganze Seite, kommt eine feste Meldung (422).

Fehlt Tesseract (etwa ein altes Image), sagt das Blatt „Texterkennung gerade nicht verfügbar“ – Einfügen und Abtippen
gehen weiter. Prüfen: `docker compose exec backend tesseract --list-langs` (muss `deu` und `eng` nennen).

### Bild-Erkennung: zweiter Leser (#2018)

Namen, Teams, den Kopf und die Ziffern liest ein **zweiter Leser** noch einmal: RapidOCR 3.10.0 mit dem
Erkennungsmodell PP-OCRv6 small (ONNX, über das schon vorhandene onnxruntime) – ebenfalls im Backend-Container, ohne
externen Dienst. Was beide Leser gleich lesen, ist grün, auch ohne bekannte Teilnehmer. Das Modell lädt das
`backend/Dockerfile` beim Bau (Vorgabe-Adresse im Dockerfile, SHA-256 fest in `backend/ocr-model.sha256`, nach
`/opt/ocr-models/`); zur Laufzeit wird nie etwas geladen. Lizenz: Apache-2.0 (RapidOCR und PP-OCRv6); die Python-Abhängigkeiten stehen mit fester Version in
`backend/requirements.txt` (omegaconf, shapely: BSD-3-Clause; pyclipper, colorlog, six, PyYAML: MIT; tqdm: MPL-2.0/MIT).

```env
RESULT_IMAGE_SECOND_READER=on          # off schaltet ab - dann gilt nur Tesseract (Namen nur mit Kader grün)
RESULT_IMAGE_SECOND_READER_THREADS=2   # CPU-Threads des Modells
OCR_MODEL_URL=                         # nur beim Bau: Quelle des Modells, leer = Vorgabe im Dockerfile (siehe unten)
```

Er liest im selben Zeitbudget wie Tesseract (`RESULT_IMAGE_OCR_BUDGET_SECONDS`), ein Bild zur Zeit je Prozess.
Gemessen an 25 echten Bildern auf 2 CPUs: +0,3 bis 1,2 s je Bild (Tesseract 3 bis 8 s), Speicher des lesenden
Prozesses bis etwa +210 MB (das Modell bleibt nach dem ersten Bild geladen), Image +120 MB (1,37 → 1,49 GB). Fehlt
der zweite Leser oder reicht die Zeit nicht, liest der Server weiter – mit der Warnung im Blatt; Namen und Teams sind
dann nur mit bekannten Teilnehmern grün. Unter **Checks** steht „Bild-Erkennung“ dann auf Gelb (geprüft wird, ohne das
Modell zu laden). Prüfen:
`docker compose exec backend python -c "from services import result_image_second as s; print(s.status())"`
(muss `'status': 'ok'` nennen); sonst das Backend-Image neu bauen.

**Quelle des Modells umstellen** (etwa auf eine Kopie im GitHub-Release, falls die Vorgabe-Quelle vom Server aus nicht
erreichbar ist): Die Datei muss genau dieselbe sein – ihre SHA-256 steht fest in `backend/ocr-model.sha256`, eine
andere Datei bricht den Bau ab.

1. Die Datei `PP-OCRv6_rec_small.onnx` von der Vorgabe-Adresse (im `backend/Dockerfile`) laden und die Prüfsumme
   vergleichen: `sha256sum PP-OCRv6_rec_small.onnx` muss die Zahl aus `backend/ocr-model.sha256` nennen.
2. Die Datei als Anhang eines Releases ablegen (das Release legt der Obmann an).
3. In der Server-`.env` die Adresse eintragen, etwa
   `OCR_MODEL_URL=https://github.com/<Konto>/<Repo>/releases/download/<Tag>/PP-OCRv6_rec_small.onnx` –
   `docker-compose.yml` reicht sie als Build-Argument weiter; leer heißt die Vorgabe.
4. `docker compose build backend` (oder wie gewohnt `update.sh`) und `docker compose up -d backend`, danach wie oben
   prüfen. Ohne Compose: `docker build --build-arg OCR_MODEL_URL=… backend`.

## Original-Bilder je Termin (#1933)

Screenshots des Veranstalters als Beleg eines Ergebnisses liegen **privat** unter `uploads/reference-originals/` (mit
Vorschaubildern in `variants/`), neu kodiert als WebP ohne EXIF und Ort. Ausgeliefert wird nur über die API: öffentlich,
wenn das Bild öffentlich und freigegeben ist, sein Ergebnis veröffentlicht ist und die Saison sichtbar ist. Die Dateien
gehören zur Sicherung wie der übrige Upload-Ordner; das Upload-Inventar (`scripts/uploads-inventory.py`) zeigt sie als
eigenen Bereich, die Mediathek zählt sie. Grenzen (Größe wie jeder Bild-Upload, `MAX_IMAGE_UPLOAD_MB`) und:

```env
REFERENCE_ORIGINAL_MAX_PER_ROUND=24        # Bilder je Termin
REFERENCE_ORIGINAL_RATE_LIMIT=60           # Hochladen je Konto …
REFERENCE_ORIGINAL_RATE_WINDOW_SECONDS=600 # … in diesem Zeitfenster
REFERENCE_ORIGINAL_CONCURRENCY=2           # gleichzeitig neu kodierte Bilder (CPU)
```

## Suchmaschinen und Search Console

Welche Pfade indexiert, privat, umgeleitet oder entfernt sind, steht in
[`PUBLIC_ROUTE_INVENTORY.md`](../PUBLIC_ROUTE_INVENTORY.md); `301`/`410` entscheidet das Frontend-Nginx.
Nach Änderungen an SEO oder Routen:

```bash
curl -fsS https://lionsquad.at/sitemap.xml | head
curl -fsS https://lionsquad.at/robots.txt
curl -I -A "Googlebot" "https://lionsquad.at/u/beispiel"
```

Öffentliche Events und Turniere tragen strukturierte Daten nach schema.org (`Event` bzw. `SportsEvent`, #1688):
Zeiten mit Wiener Zone, `EventCancelled` bei Absage, die Anmeldung als `Offer`, solange sie offen ist oder noch
öffnet. Fast-Lap-Challenges tragen dieselben Angaben als Online-`SportsEvent`. Nicht öffentliche Einträge bekommen
keine. Die Teilen-Vorschau nennt bei eigenen Bildern (Standardbild, Uploads) Breite und Höhe
(`og:image:width`/`height`), damit Messenger schon beim ersten Teilen die große Karte zeigen. Prüfen lässt sich das mit dem
[Test für Rich-Suchergebnisse](https://search.google.com/test/rich-results) (öffentliche Adresse, nur lesend)
oder lokal mit `curl -A "Googlebot" http://127.0.0.1:3000/events/<slug>`.

Danach in der Google Search Console die betroffenen Adressen prüfen („Fehlerbehebung validieren“).
Sichtbare Suchergebnisse ziehen oft erst nach Tagen nach.

Öffentlichen Inhalt im echten Browser prüfen (Sitemap-Crawl, meldet Platzhalter, kaputte Bilder,
Browser- und HTTP-Fehler). Der Audit startet nur mit ausdrücklich gewählter Adresse eines lokalen oder
Staging-Stands (#1007); ohne `PUBLIC_AUDIT_BASE_URL` bricht er vor jedem Netzzugriff mit einer Meldung ab.
Nie als CI-Schritt gegen die Live-Seite:

```bash
cd frontend
PUBLIC_AUDIT_BASE_URL=http://127.0.0.1:3000 yarn audit:public
```

Die echte Seite lehnt der Audit ab, außer `PUBLIC_AUDIT_ALLOW_PRODUCTION=1` ist zusätzlich gesetzt
(nur lesend, nur nach Absprache).

Das interne Nginx setzt je HTML-Antwort eine CSP-Nonce; JSON-LD, SEO-Vorschauen und Cloudflares
JavaScript-Erkennung nutzen dieselbe Nonce, `script-src` braucht kein `unsafe-inline`.

## Docker-Build-Kontext (#1050)

`backend/.dockerignore` und `frontend/.dockerignore` begrenzen, was `docker compose build` an Docker
schickt. Raus bleiben Tests, `node_modules`, `venv`, `uploads`, `.env*`, Schlüssel- und Zugangsdateien,
Build- und Testausgaben. Im Backend-Image bleiben `scripts/`, `static/` und `docker-entrypoint.py`.

Wer zur Laufzeit (Backend) oder im Build (Frontend) eine neue Datei im Image braucht, muss sie aus der
jeweiligen `.dockerignore` herausnehmen, sonst fehlt sie im Image. Prüfen:

```bash
docker compose build
docker compose exec backend ls scripts static
```

## Betriebsskripte im Backend-Container (#1583)

Skripte, die im laufenden Container gebraucht werden, liegen in `backend/scripts/` (nur das kommt ins
Backend-Image, die Skripte im Repo-Ordner `scripts/` nicht). Aufruf immer aus dem Container:

```bash
docker compose exec backend python3 scripts/media-report.py
docker compose exec backend python3 scripts/uploads-inventory.py > /tmp/upload-inventar.md
docker compose exec backend python scripts/unique_index_duplicates.py
docker compose exec -T backend python scripts/zeitwerte_zaehlen.py > /tmp/zeitwerte-bericht.json
```

Alle vier lesen nur (Dubletten-Skript: ohne `--anwenden`). Das Zeitwerte-Skript zählt Altwerte ohne Zone (#1568,
siehe [Design-System, Datum](entwicklung/design-system.md#gespeicherte-zeitpunkte-1568)).

## Betriebsskripte im Backend-Container (#1583)

Skripte, die im laufenden Container gebraucht werden, liegen in `backend/scripts/` (nur das kommt ins
Backend-Image, die Skripte im Repo-Ordner `scripts/` nicht). Aufruf immer aus dem Container:

```bash
docker compose exec backend python3 scripts/media-report.py
docker compose exec backend python3 scripts/uploads-inventory.py > /tmp/upload-inventar.md
docker compose exec backend python scripts/unique_index_duplicates.py
```

Alle drei lesen nur (das Dubletten-Skript ohne `--anwenden`).

## Browser-Benachrichtigungen einrichten (Web-Push, #1163)

Die Website schickt Meldungen auf Wunsch auch an Browser (PC und Handy, am iPhone nur mit der Website auf dem
Home-Bildschirm) – neben dem Push an die LionsAPP, mit denselben Themen und dem Kanal „Browser“ in den Einstellungen.
Dafür braucht der Server ein Schlüsselpaar (VAPID). Ohne Schlüssel ist Web-Push still aus: kein Fehler, kein Knopf.

1. Schlüssel einmal erzeugen (gibt zwei Zeilen aus, nichts wird gespeichert):

   ```bash
   docker compose exec backend python -m services.web_push --generate
   ```

2. Beide Zeilen in die `.env` auf dem Server eintragen (`WEB_PUSH_VAPID_PUBLIC_KEY=…`, `WEB_PUSH_VAPID_PRIVATE_KEY=…`).
   Der private Schlüssel ist ein Geheimnis wie `JWT_SECRET`: nicht ins Repository, nicht in Issues oder Chats.
3. Optional `WEB_PUSH_CONTACT` (`mailto:…` oder eine https-Adresse; leer = `SENDER_EMAIL`) und `WEB_PUSH_TTL_SECONDS`
   (wie lange ein Push-Dienst eine Meldung aufhebt, Vorgabe 21600 = 6 Stunden).
4. `docker compose up -d backend` – danach erscheinen der Kanal „Browser“ und die Frage nach der ersten Anmeldung.

Die Schlüssel danach nicht mehr wechseln: Mit einem neuen Paar gelten alle bisherigen Browser-Anmeldungen nicht mehr;
die Website meldet einen Browser beim nächsten Besuch selbst neu an. Passen öffentlicher und privater Schlüssel nicht
zusammen, bleibt Web-Push aus und das Protokoll sagt es einmal (`[web-push] …`). Verschickt wird nur an die Push-Dienste
der Browser (Google, Mozilla, Apple, Microsoft); einen weiteren Dienst nimmt `WEB_PUSH_EXTRA_HOSTS` (Komma-Liste) auf.
Abgelaufene Anmeldungen (Antwort 404 oder 410 des Dienstes) löscht der Versand selbst, ebenso nicht lesbare und solche,
die der Dienst dreimal dauerhaft ablehnt. Eine Browser-Anmeldung hängt an der Sitzung, in der sie entstand: Abmelden,
„Überall abmelden“, Passwort ändern oder zurücksetzen und Zwei-Faktor abschalten löschen sie; eine abgelaufene Sitzung
(ohne „Angemeldet bleiben“ nach 24 Stunden, sonst nach 90 Tagen) bekommt nichts mehr, bis die Person die Website in diesem
Browser wieder öffnet. Ein Konto meldet höchstens zehn Browser je Minute und 20 insgesamt an. Chat-Texte und Beträge stehen
nie in einer Browser-Meldung. Im Abnahme-Stand (`OUTBOUND_DISABLED=true`) geht nichts hinaus.

## Was tun bei gelben Checks (#2080)

Die Checks **Freier Speicher** und **Bildvarianten** schreiben im gelben bzw. roten Zustand selbst hin, was hilft:

- **Freier Speicher** gelb (unter 15 % frei) bzw. rot (unter 5 %): am Server alte Docker-Images und Build-Cache
  löschen – `docker image prune -a` und `docker builder prune` entfernen nur, was kein Container nutzt –, alte
  Backups und Logs prüfen. Verwaiste Uploads zeigt `scripts/uploads-inventory.py` (liest nur), große Dateien
  Admin → Medien. Nie `docker compose down -v`.
- **Bildvarianten** gelb (mehr als 50 breite Bilder ohne 400er-Fassung): Bilder bis 400 Pixel Breite und animierte
  zählen nicht, sie bekommen nie eine Fassung. Fehlende baut die Website beim ersten Aufruf eines Bildes selbst; einen
  Knopf zum Nacherzeugen gibt es noch nicht. Bleibt die Zahl hoch: Checks **Upload-Volume** (beschreibbar?) und
  **Freier Speicher** ansehen, im Backend-Log nach `[media]` suchen, Überblick mit `scripts/media-report.py`.

## Automatische Updates (#3021)

`tls-auto-update.timer` startet jede Nacht um 04:00 Wiener Zeit `scripts/auto-update.sh`. Ablauf, Einschalten, Notbremse
und Rückweg stehen in [`UPDATE.md`](../UPDATE.md#automatische-updates-3021). Für den Betrieb:

- **Nur Release-Tags** `vX.Y.Z`, die im Verlauf von `origin/main` liegen; nie rückwärts, nie Vorversionen. Steht der Server
  auf einem Stand, der nicht vor dem Tag liegt (z. B. von Hand auf `main`), installiert die Automatik nichts und meldet es.
- **Umschaltzeit** ist die Zeit von „Container tauschen“ bis „Frontend antwortet“; `update.sh` schreibt dafür bei
  `UPDATE_PHASE_FILE` die Phasen `build`, `switch`, `ready` mit Uhrzeit. Die Meldung nennt sie – daran lässt sich ablesen,
  ob sich ein Umbau auf paralleles Starten (Sekunden-Umschaltung) lohnt.
- **Rückweg** nur, wenn die Seite nach dem Umschalten lokal nicht gesund ist. Bemängelt nur die öffentliche
  Cache-Prüfung etwas, bleibt die neue Version und die Meldung sagt es (ein Rückweg wäre ein zweiter Ausfall).
- **Migrationen werden nicht zurückgedreht.** `AUTO_UPDATE_ALLOW_MIGRATIONS=false` hält Releases mit geänderter
  `backend/services/migrations.py` zurück.
- **Meldungen** gehen an einen Discord-Webhook (Adresse nur in `/etc/tls-arena/auto-update-webhook`, nie im Repository,
  nie in einer Ausgabe). Fehler beim Melden lassen das Update nie scheitern; das Journal enthält immer alles
  (`journalctl -u tls-auto-update.service --since '7 days ago'`).
- Das Skript wartet auf ein laufendes Backup (`tls-backup.service`, 03:15) und verschiebt sonst auf die nächste Nacht.
  `Persistent=false`: ein Server, der um 04:00 aus war, holt das Update nicht mittags nach.

## Statistik-Übersicht (#3090)

Übersicht → **Statistik** (Vereinsverwaltung oder System) zeigt die Kennzahlen des Vereins an einem Ort. Teil 1 hat vier
Quellen. Jede Quelle trägt einen Stand: **Verbunden**, **Fehler** (mit kurzem Grund, gesammelte Tage bleiben) oder
**Nicht eingerichtet**. Gespeichert und gezeigt werden nur Summen.

| Quelle | Woher | Einrichten |
|---|---|---|
| Eigene Zahlen | Mitglieder (aktiv und Ehren), neue Konten, Turniere ohne Liga-Staffeln mit Anmeldungen, App-Geräte mit Push | nichts, rechnet bei jedem Aufruf |
| Sponsoren | Tageszähler der Logo-Anzeigen und -Klicks (`sponsor_reach_daily`, #1955) | nichts |
| Uptime Kuma | öffentliches JSON einer Statusseite (`/api/status-page/<slug>` und `/api/status-page/heartbeat/<slug>`), ohne Anmeldung | `STATS_UPTIME_KUMA_URL`, `STATS_UPTIME_KUMA_SLUG` |
| Google Search Console | Search Console API, nur Bereich `webmasters.readonly` | `STATS_SEARCH_CONSOLE_SITE`, `STATS_SEARCH_CONSOLE_CREDENTIALS` |

Der Job `club_stats` holt Uptime Kuma und Search Console jeden Morgen um 6:05 Uhr (Wien) und legt Tageswerte in
`stats_daily` ab; „Jetzt abrufen“ auf der Seite geht sofort (höchstens sechsmal je Stunde und Person). Search Console
meldet mit zwei bis drei Tagen Verzug, darum holt jeder Lauf die letzten zehn Tage neu. Die Verfügbarkeit ist der Schnitt
der täglichen 24-Stunden-Werte von Uptime Kuma – sie entsteht ab dem Tag der Einrichtung, rückwirkend gibt es nichts.

**Uptime Kuma:** Die Instanz selbst beschreibt [UPTIME_KUMA](UPTIME_KUMA.md) (#3058). Dort eine Statusseite mit den gewünschten Monitoren anlegen. Die Basisadresse
(`https://status.example.org`) und den Slug der Statusseite in die `.env` eintragen. Die Seite ist ohnehin öffentlich.

**Search Console:**

1. In der Google Cloud Console ein Projekt wählen, die „Google Search Console API“ aktivieren und ein Dienstkonto
   anlegen. Dazu einen JSON-Schlüssel erzeugen. Das Dienstkonto braucht keine Rolle im Cloud-Projekt.
2. In der Search Console unter Einstellungen → Nutzer und Berechtigungen die Mailadresse des Dienstkontos mit der
   Berechtigung **Eingeschränkt** (nur lesen) hinzufügen.
3. In der `.env` die Property eintragen: `sc-domain:lionsquad.at` für eine Domain-Property oder die URL mit
   Schrägstrich am Ende für eine URL-Property. Den Schlüssel einzeilig als base64 eintragen:
   `STATS_SEARCH_CONSOLE_CREDENTIALS=$(base64 -w0 schluessel.json)`. Die Datei danach vom Server löschen.
4. `docker compose up -d backend` und auf der Seite „Jetzt abrufen“.

Der Schlüssel steht nur in der Server-Umgebung, nie in der Datenbank, im Code oder im Protokoll. Fehlermeldungen der
Dienste übernimmt die Seite nicht, sie zeigt nur feste Gründe („Kein Zugriff (HTTP 403) – Recht des Dienstkontos
prüfen“).

## Google Wallet (#2692)

Die Mitgliedskarte gibt es als Pass in Google Wallet – kostenlos über die Google Wallet API. Ohne Einrichtung fehlt nur
der Knopf „Zu Google Wallet hinzufügen“ auf der Karte (Web: Einstellungen → Mitgliedschaft, App: Verein → Karte).

Im Pass stehen Verein, Name, Nummer, Art, „Gültig bis“ und der Link „Prüfcode öffnen“ zur Karte auf der Website. Ein Foto
und einen QR-Prüfcode hat er nicht: Der Prüfcode gilt fünf Minuten und erneuert sich, das kann ein Pass nicht.

Aussehen: Grund `#0A0A0A` wie die Website, oben der Löwe als rundes Logo, unten das Vereinsbanner. Beide Bilder liegen
unter `frontend/public/assets/brand/wallet/` und werden von der eigenen Website geladen – Google holt sie dort ab.

1. In der [Google Pay & Wallet Console](https://pay.google.com/business/console) ein Ausstellerkonto anlegen und die
   **Aussteller-ID** notieren (nur Ziffern). Bis Google das Konto für alle freischaltet, können nur die dort
   eingetragenen Testkonten Pässe speichern.
2. In der Google Cloud Console die „Google Wallet API“ aktivieren, ein Dienstkonto anlegen und einen JSON-Schlüssel
   erzeugen. Das Dienstkonto braucht keine Rolle im Cloud-Projekt.
3. In der Wallet Console unter „Nutzer“ die Mailadresse des Dienstkontos als **Entwickler** eintragen.
4. In die `.env`: `GOOGLE_WALLET_ISSUER_ID=<Aussteller-ID>` und
   `GOOGLE_WALLET_CREDENTIALS=$(base64 -w0 schluessel.json)`. Die Datei danach vom Server löschen.
5. `docker compose up -d backend`; auf der Karte steht jetzt der Knopf.

Der Knopf legt die Klasse `<Aussteller-ID>.mitgliedskarte` (einmal) und den Pass des Mitglieds an oder schreibt ihn neu und
öffnet Googles Speichern-Seite. Der Job `google_wallet_sync` schreibt jede Nacht um 4:40 Uhr (Wien) geänderte Pässe neu
(z. B. „Gültig bis“) und setzt den Pass auf **inaktiv**, sobald die Karte nicht mehr gilt – Austritt, Konto gelöscht oder
gesperrt. In `google_wallet_passes` steht je Konto nur, dass es einen Pass gibt. Fehler von Google stehen ohne Inhalt im
Protokoll (`[google_wallet]`); der nächste Lauf versucht es wieder. Im Staging- und Abnahme-Stand (`OUTBOUND_DISABLED`)
bleibt Google Wallet aus. Der Schlüssel steht nur in der Server-Umgebung.

## Apple Wallet (#3243)

Dieselbe Karte gibt es als Pass in Apple Wallet – ohne Zusatzkosten über das Apple-Developer-Konto des Vereins. Ohne
Einrichtung fehlt nur der Knopf „Zu Apple Wallet hinzufügen“ auf der Karte im Web (nur auf iPhone, iPad und Mac) (eine iOS-App gibt es noch nicht, #2647).

Im Pass stehen dieselben Daten wie bei Google: Verein, Name, Nummer, Art, „Gültig bis“ und hinten der Link zum Prüfcode.
Kein Foto, keine E-Mail, kein Barcode. Bilder (Löwe als Symbol und Logo, Vereinsbanner als Streifen) liegen fertig
unter `backend/assets/apple_wallet/`, daneben das öffentliche Apple-WWDR-Zwischenzertifikat G4 (gültig bis 10.12.2030).

**Stufe 1 ist statisch:** Der Pass hat keinen Update-Dienst. Am Konto speichert der Server nur eine zufällige
Seriennummer (`apple_wallet_serial`), damit ein neu geladener Pass den alten ersetzt. Die Kennung des Kontos steht nicht
im Pass. Beim Löschen des Kontos wird die Seriennummer entfernt. Jeder Klick baut den Pass frisch und signiert ihn. Nach Austritt, Sperre oder Deaktivierung gibt die Website keinen mehr heraus. Ist in Dolibarr ein
Austritt eingetragen, trägt der Pass diesen Tag als Ablaufdatum und erscheint danach in Wallet als abgelaufen. „Bezahlt bis“
lässt den Pass nicht ablaufen – ein fälliger Beitrag ist kein Austritt, wie bei Google Wallet. **Grenze von Stufe 1:** Ein
schon gespeicherter Pass ohne Austrittstag bleibt nach Austritt oder Sperre im Wallet (er trägt keinen Prüfcode, gilt also
nicht als Nachweis); zurückziehen kann ihn erst der Update-Dienst (Stufe 2). Eine Änderung auf dem Gerät kommt erst, wenn
das Mitglied den Pass neu hinzufügt.

1. Im [Apple-Developer-Portal](https://developer.apple.com/account/resources/identifiers/list/passTypeId) unter
   „Identifiers“ eine **Pass Type ID** anlegen, z. B. `pass.at.lionsquad.mitgliedskarte`. Die **Team ID** steht unter
   „Membership details“.
2. Auf dem Server Schlüssel und Zertifikatsanfrage erzeugen (der Schlüssel bleibt dort):
   `openssl req -new -newkey rsa:2048 -nodes -keyout pass.key -out pass.csr -subj "/CN=Mitgliedskarte"`.
3. Im Portal bei der Pass Type ID „Create Certificate“, `pass.csr` hochladen und `pass.cer` herunterladen.
4. Zertifikat umwandeln und mit dem Schlüssel zusammenlegen:
   `openssl x509 -inform der -in pass.cer -out pass.pem && cat pass.pem pass.key > pass-bundle.pem`.
5. In die `.env`: `APPLE_WALLET_PASS_TYPE_ID=<Pass Type ID>`, `APPLE_WALLET_TEAM_ID=<Team ID>` und
   `APPLE_WALLET_CERTIFICATE=$(base64 -w0 pass-bundle.pem)`. Danach `pass.key`, `pass.csr`, `pass.cer`, `pass.pem` und
   `pass-bundle.pem` vom Server löschen (eine Kopie gehört in den Passwort-Tresor des Vereins).
6. `docker compose up -d backend`; auf der Karte steht jetzt der Knopf. Am iPhone in Safari antippen – Wallet zeigt den Pass.

Der Server prüft (einmal je Wert, die Laufzeit bei jedem Abruf), ob Zertifikat und Schlüssel zusammengehören, ob das Zertifikat zur Pass Type ID
passt, von Apple-WWDR G4 ausgestellt und noch gültig ist und ob der Schlüssel RSA oder EC ist. Sonst bleibt der Knopf weg und
im Protokoll steht einmal der Grund (`[apple_wallet]`). **Das Pass-Zertifikat läuft nach einem Jahr ab** – rechtzeitig mit Schritt 2–5 erneuern
(Kalendereintrag). Im Staging- und Abnahme-Stand (`OUTBOUND_DISABLED`) bleibt Apple Wallet aus.

## Ausfallseite bei Cloudflare (#3019)

Ist die Website nicht erreichbar (Antwort 502/503/504/52x oder keine Antwort binnen 10 Sekunden auf die Antwortköpfe – etwa bei Wartung oder
Update), zeigt Cloudflare die Seite „Wir sind gleich zurück“ statt der grauen Cloudflare-Fehlerseite. Dafür läuft ein
Cloudflare-Worker (Gratis-Paket, keine Kosten) vor `lionsquad.at/*`. Code: [`deploy/cloudflare/`](../deploy/cloudflare/).

- Normale Aufrufe laufen unverändert durch. Nur lesende Seitenaufrufe (GET/HEAD) bekommen im Fehlerfall die Seite
  (Status 503, `Cache-Control: no-store`, `Retry-After: 60`) – nichts davon landet im Cache.
- `/api/*` bekommt nie HTML: Antworten des Servers (auch ein 503 „gleich wieder da“ als JSON) kommen unverändert zurück.
  Kommt gar nichts oder die HTML-Fehlerseite von Cloudflare (502/503/504/52x ohne JSON), liefert der Worker JSON
  (`503`, `{"detail": "Der Server ist gerade nicht erreichbar."}`). Bilder und Skripte bekommen im Fehlerfall nur Text.
- Das 10-Sekunden-Limit gilt nur bis die Antwortköpfe da sind. Große Downloads, Videos und Streams laufen danach ohne
  Limit weiter; Schreibzugriffe (POST/PUT/…, Uploads) haben kein Limit.
- Die Seite ist im Worker eingebettet und ruft nichts von außen ab. Das Spiel „Löwen-Sprung“ wird in
  `deploy/cloudflare/src/ausfallseite.js` an der markierten Stelle eingesetzt (bis dahin steht dort ein Platzhalter).
- Test (aus `deploy/cloudflare/`): `npm ci && npm test` – schnelle Tests mit nachgestelltem `fetch` plus Tests im echten
  Worker-Laufzeitsystem (Miniflare, `test-worker/`) für Köpfe, `Set-Cookie` und `Upgrade: websocket`.

**Warum ein Worker und nicht „Fehlerseiten“ von Cloudflare?** Die Funktion „Custom Error Pages“/Fehlerregeln steht laut
[Cloudflare-Doku](https://developers.cloudflare.com/rules/custom-errors/) im Gratis-Paket nicht zur Verfügung (Fehlerseiten
für 5xx erst in bezahlten Paketen). Der Worker ist im Gratis-Paket möglich, trennt `/api/*` von Seitenaufrufen und
bindet später das Spiel ein. Gibt es die Funktion im Gratis-Paket, ist sie die einfachere Lösung (kein Code) und der
Worker kann entfallen.

**Ausrollen – nur nach Freigabe des Betreibers.** Das Live-Schalten ändert die Produktion und passiert nie automatisch.

1. **Token anlegen** (Cloudflare-Konto des Vereins): Profil → *API-Tokens* → *Token erstellen* → *Eigenes Token*.
   Rechte: *Konto → Workers-Skripte → Bearbeiten* und *Zone → Workers-Routen → Bearbeiten*. Kontoressourcen: nur das
   Vereinskonto; Zonenressourcen: *Bestimmte Zone → lionsquad.at*. Laufzeit auf wenige Wochen setzen. Der Token wird nur
   einmal angezeigt.
2. **Token auf den Server**: in eine Datei legen, die nur der Betreiber lesen kann – nie in den Chat, ins Repository
   oder in eine Befehlszeile:
   ```bash
   install -m 600 /dev/null ~/.cloudflare-worker-token
   nano ~/.cloudflare-worker-token        # nur den Token einfügen, speichern
   ```
3. **Ausrollen** (aus `deploy/cloudflare/`):
   ```bash
   npm ci && npm test
   CLOUDFLARE_API_TOKEN="$(cat ~/.cloudflare-worker-token)" npx wrangler deploy
   ```
   Die Route `lionsquad.at/*` steht in `wrangler.toml`; der Upload-Host ohne Cloudflare bleibt außen vor.
4. **Prüfen**: `curl -sI https://lionsquad.at/` zeigt weiter 200. Zum Probieren den Frontend-Container kurz anhalten
   (`docker compose stop tls-frontend`): die Startseite zeigt die Ausfallseite (Kopfzeile `x-tls-ausfallseite: 1`),
   `/api/health/live` gibt weiter eine API-Antwort. Danach `docker compose start tls-frontend`.
5. **Zurücknehmen**: `CLOUDFLARE_API_TOKEN=… npx wrangler delete` oder im Cloudflare-Dashboard unter *Workers &
   Pages → tls-ausfallseite → Einstellungen → Löschen*. Danach den Token widerrufen, wenn er nicht mehr gebraucht wird.

Grenze: Der Worker greift nur, solange der Verkehr über die orange Wolke von Cloudflare läuft.
## Staging-Server: erst dort aktualisieren, dann live (#1684)

Staging ist ein zweiter, getrennter Stack auf vorhandener Hardware (`docker-compose.staging.yml`, Projekt
`tls-staging`, eigene Container, Volumes und Ports 13000/18001, Vorlage `.env.staging.example`). Er ist **nur intern**
erreichbar und verschickt nichts.

**Was die Sperre tut** (`STAGING_MODE=true`, in der Compose-Datei fest gesetzt):

| Bereich | Wirkung |
| --- | --- |
| Mails | `send_mail` und die Mail-Warteschlange versenden nichts; im Versandprotokoll steht „gesperrt“ |
| Push und Discord | wie `OUTBOUND_DISABLED=true`: kein Push, keine Discord-Nachricht, kein Bot ([#1609](https://github.com/Tabsi1998/THE-LION_SQUAD-eSPORT-Webseite/issues/1609)) |
| Zeitjobs | `DISABLE_SCHEDULER` steht auf `true`; nur für gezielte Tests mit Testdaten abschalten |
| Suchmaschinen | `/robots.txt` liefert `Disallow: /` mit `X-Robots-Tag: noindex, nofollow` |
| Schlüssel | `RESEND_API_KEY` und die Web-Push-Schlüssel sind im Container leer |

Zahlungen aus dem Shop und der Kasse sind **nicht** Teil dieser Sperre; in Staging bleibt der Shop ohne
Zahlungsanbieter eingerichtet (die Anonymisierung leert alle Schlüssel in den Einstellungen).

**Einmalig einrichten (Betreiber, auf dem Staging-Rechner – nicht auf dem Produktivserver):**

1. Eigenen Checkout anlegen (z. B. `/opt/tls-arena-staging`), `cp .env.staging.example .env.staging`, **eigene**
   Geheimnisse setzen (nie die der Produktion), `FRONTEND_URL`/`CORS_ORIGINS` auf die interne Adresse
   (z. B. `https://test.lionsquad.at`).
2. Den Reverse-Proxy für diese Adresse nur aus dem Vereins-/VPN-Netz erreichbar machen (IP-Freigabe oder
   Basis-Anmeldung) und dort `add_header X-Robots-Tag "noindex, nofollow" always;` setzen. Kein öffentlicher
   DNS-Eintrag nötig; wenn doch, die Freigabe am Proxy ist die eigentliche Sperre.
3. `bash scripts/staging-preflight.sh` (nur lesend: Speicher, Platte, Ports), dann `bash scripts/staging-up.sh`.

**Testdaten statt Personendaten:** Entweder leer starten und mit `scripts/seed_abnahme.py` füllen, oder eine
Produktionssicherung nach [BACKUP_RESTORE.md](../BACKUP_RESTORE.md) (Staging-Shell!) einspielen und **sofort**
anonymisieren, bevor jemand Staging öffnet:

```bash
docker exec -e STAGING_TEST_PASSWORD='<mindestens 12 Zeichen, nur für Staging>' tls-staging-backend \
  python staging_anonymize.py --yes
```

Das Werkzeug läuft nur mit `STAGING_MODE=true` und einem Datenbanknamen mit „staging“. Es ersetzt Namen,
E-Mail-Adressen und Kennungen (`test7@staging.invalid`), setzt für alle Konten das Testpasswort, löscht Sitzungen,
Tokens, Push-Adressen, Nachrichten, Versandprotokolle und Verknüpfungen und leert alle Schlüssel in den Einstellungen.
Welche Sammlungen geleert werden, leitet das Werkzeug aus `services/personal_data.py` (`PERSONAL`) ab; ein Test
verlangt, dass keine fehlt. Zusätzlich:

- Schlüsselfelder (`*pass*`, `*key*`, `*token*`, `dpop_*` …) werden auch in Listen geleert; `game_servers.access_secret` ebenso.
- Dolibarr steht danach auf `mode=off`, `write_enabled=false`; der Shop ist ausgeschaltet. Zahlungen und Kasse sind
  bewusst **nicht** gesperrt (Vorgabe aus #1684) und müssen in der Abnahme ausdrücklich bestätigt werden.
- Kontaktangaben des Vereins (Impressum, `contact_email`) bleiben stehen – bewusste Entscheidung, es sind Vereinsdaten.
- Hochgeladene Dateien (Avatare, Druckdateien) liegen im Dateisystem und werden **nicht** angefasst: nie mit
  kopieren, Upload-Volume des Staging leer lassen.
- Rückbau: `scripts/staging-down.sh` stoppt nur und behält die Datenvolumes. Zum endgültigen Löschen der Datenkopie
  `docker compose -p tls-staging -f docker-compose.yml -f docker-compose.staging.yml down -v` (löscht Datenbank und Uploads
  von Staging, nie die der Produktion).

**Stichprobe (Abnahme):**

```bash
curl -s http://127.0.0.1:18001/robots.txt                  # User-agent: * / Disallow: /
docker exec tls-staging-mongodb mongosh --quiet -u "$MONGO_USERNAME" -p "$MONGO_PASSWORD" --authenticationDatabase admin \
  tls_arena_staging --eval 'db.users.countDocuments({email: {$not: /@staging\.invalid$/}})'   # erwartet 0
docker exec tls-staging-mongodb mongosh --quiet -u "$MONGO_USERNAME" -p "$MONGO_PASSWORD" --authenticationDatabase admin \
  tls_arena_staging --eval '["shop_orders","memberships","billing_customers","tournament_registrations","audit_logs"].map(c => c + ": " + db[c].countDocuments({}))'   # erwartet überall 0
```

Außerdem im Adminbereich eine Test-Mail auslösen: sie darf nicht ankommen, das Versandprotokoll zeigt „gesperrt“.

Ablauf einer Aktualisierung steht in [UPDATE.md](../UPDATE.md#erst-staging-dann-live-1684).

## Externe Überwachung

Ein Uptime-Dienst prüft mindestens jede Minute `https://lionsquad.at/api/health/live`,
`/api/health/ready` und `/health` und meldet sich nach zwei bis drei Fehlern in Folge.

**Umsetzung (#3058, vorbereitet, noch nicht eingeschaltet):** Uptime Kuma auf eigenem Rechner mit Meldung per Discord, Prüfpunkte
und Ablauf in [UPTIME_KUMA](UPTIME_KUMA.md). Die folgende Abwägung bleibt als Alternative:

**Vorschlag (#1657):** ein kostenloser Uptime-Dienst von außen, etwa UptimeRobot (Gratisstufe mit
Prüfung im 5-Minuten-Takt) oder Better Stack Uptime (Gratisstufe mit 3-Minuten-Takt) – Takt und Grenzen der Gratisstufen vor
dem Einrichten beim Anbieter nachsehen, sie ändern sich. Zwei HTTP-Prüfungen: `https://lionsquad.at/health` (Website über
Cloudflare und Proxy) und `https://lionsquad.at/api/health/ready` (API und Datenbank); Meldung nach zwei Fehlversuchen per
Mail an den Vorstand oder per Discord-Webhook in den Betriebskanal. Der Dienst sieht nur diese zwei Adressen, keine
Personendaten. Ergänzend möglich: ein „Herzschlag“ bei healthchecks.io (Gratisstufe), den der Server regelmäßig anpingt –
bleibt er aus, meldet der Dienst; das fängt auch einen hängenden Server. Anbieter-Sitz und Datenschutz vor dem Einrichten
prüfen. Dazu
Speicherplatz (Warnung 80 %, kritisch 90 %), Docker-Neustarts und die Backup-Timer im Blick behalten:

```bash
docker compose ps
docker compose logs --since 7d backend | tail -n 200
systemctl list-timers 'tls-*'
journalctl -u tls-backup.service --since '7 days ago'
```

Während des nächtlichen Backups gibt es eine **kurze Schreibpause** (#1009, meist 10 bis 60 Sekunden): Lesen geht
weiter, Speichern bekommt 503 „gleich wieder da“, Hintergrundjobs im Takt lassen ihn aus, Jobs zu festen Uhrzeiten laufen danach. Die Health-Prüfungen per GET
bleiben grün. Ablauf, Schalter und wie man eine Pause von Hand beendet: [`BACKUP_RESTORE.md`](../BACKUP_RESTORE.md).

## Wenn etwas passiert ist

1. Auswirkungen begrenzen: betroffene Integration oder Konto sperren.
2. Zeitpunkte, Logs und betroffene Daten sichern – Logs nie öffentlich teilen.
3. Zugangsdaten rotieren, Sitzungen widerrufen.
4. Aus dem Backup nur nach bestandenem Restore-Check wiederherstellen ([`BACKUP_RESTORE.md`](../BACKUP_RESTORE.md)). Danach bestätigt der Shop
   nichts bei Printful, bis der Abgleich gelaufen ist ([SHOP.md](SHOP.md#betrieb-und-wiederherstellung-1730)).
5. Datenschutz einbeziehen, gesetzliche Meldefristen prüfen.
6. Ursache, Maßnahmen und Nachkontrolle intern festhalten.

Niemals ohne Absicht `docker compose down -v` – das löscht die Volumes.
