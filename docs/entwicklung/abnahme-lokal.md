# Abnahme lokal: echter Server mit Testdaten

Ein eigener Stand auf dem eigenen Rechner, damit man eine Änderung **im echten Browser gegen den echten Server**
durchklicken kann, bevor sie auf lionsquad.at kommt. Er läuft in Docker neben allem anderen: eigener Projektname
`lsw-abnahme`, eigene Container, eigene Datenbank, eigene Ports (Web `23000`, Backend `28001`). Er enthält nur
Testkonten und Testwerte (`.env.abnahme.example`) – keine echten Geheimnisse, keine echten Mitglieder, nie
Produktion.

Voraussetzungen: Docker Desktop läuft (`docker info`), Python 3.11, Node 24 mit den Paketen in `frontend/`.

## 1. Starten

Aus dem Repo-Ordner. Ohne `ABNAHME_SOURCE` wird der Stand dieses Ordners gebaut; mit `ABNAHME_SOURCE` jeder andere
Ordner – etwa ein zweiter Worktree mit dem Zweig eines PRs, ohne den eigenen umzuschalten:

```bash
# Stand dieses Ordners
docker compose -p lsw-abnahme --env-file .env.abnahme.example \
  -f docker-compose.yml -f docker-compose.abnahme.yml up -d --build

# Stand eines PR-Zweigs, z. B. in einem eigenen Ordner ausgecheckt
git worktree add --detach ../lsw-pr origin/<zweig>
ABNAHME_SOURCE=../lsw-pr docker compose -p lsw-abnahme --env-file .env.abnahme.example \
  -f docker-compose.yml -f docker-compose.abnahme.yml up -d --build
```

Der Ordner für `ABNAHME_SOURCE` sollte kein `frontend/node_modules` haben (frisch mit `git worktree add` angelegt):
Docker nimmt sonst den ganzen Ordner mit ins Bild.

Bricht `up --build` mit „failed to execute bake“ ab, ohne Bake bauen: `COMPOSE_BAKE=false` vor den Befehl setzen (PowerShell:
`$env:COMPOSE_BAKE='false'`). `scripts/run_abnahme_all.sh` setzt das selbst (#2529).

Fertig, wenn `http://127.0.0.1:23000/health` antwortet. Zeitgesteuerte Läufe (Mails, Erinnerungen, Statuswechsel,
Discord) sind aus; was die Testdaten brauchen, stößt der Seed selbst an. Zwei Jobs laufen bewusst mit
(`SCHEDULER_JOBS=result_holds,draw_show`, #1609): gehaltene Ergebnisse werden sicher veröffentlicht, und die
Show-Auslosung erinnert und lost nach ihrer Frist selbst - wie am Turnierabend.

## 2. Befüllen

```bash
python scripts/seed_abnahme.py
```

Das Skript läuft im Backend-Container und legt über die echten Routen an: Admin, Turnierleitung, Helfer, 16 Spieler,
ein Spiel (Mario Kart 8, Grand Prix 12 Min.), den Vor-Ort-Cup (FFA 16, Winner und Loser Bracket, Gegner gemischt,
4 Stationen) einmal mit Vorschau-Baum und einmal nach dem Check-in-Ende (Plan übernommen, live, zwei Läufe gewertet,
einer läuft), ein Online-Turnier, eine Liga (erster Spieltag gespielt), ein Gruppen-Turnier (2 Gruppen), eine beendete
Liga mit veröffentlichten Ergebnissen und geteiltem Platz 1 (Podest, Sieger-Moment), eine Fast Lap mit Zeiten und je ein
Vor-Ort-Turnier (live, zwei Stationen, geplant, Turnierleitung eingeteilt) für die vier Modi des Weiterkommens
(#1590): fester Baum und Auslosung nach der Runde (K.-o. 8), Show-Auslosung (FFA 16, drei von vier Läufen fertig,
Erinnerung nach 3 Min.) und sofort zufällig (K.-o. 8, noch ohne Ergebnis).
Dazu ein Mitglieder-Turnier vor Ort mit offener Anmeldung für den Vor-Ort-Zugang (#1592) und ein Gast-Konto ohne
Mitgliedschaft (`vor-ort-abnahme.spec.js`). Für Hallen- und Aufruf-Tafel mit Event-Schlüssel (#1822) ein laufendes
Event „Vereinsabend“ mit einem öffentlichen Cup und einem Cup „Nur Mitglieder“ (beide K.-o. 8, live, zwei Stationen;
`tv-abnahme.spec.js`).
Spieler 1 spielt überall mit und ist der Spieler-Zugang der Tests. Es lässt sich mehrfach aufrufen: Konten
bleiben, Turniere kommen dazu.

Die Testzugänge stehen nur im Skript. Für die Browser-Tests schreibt es Kennungen und Zugänge nach
`.local-testing/abnahme/state.json` (nicht im Repo). Zum Anmelden von Hand: E-Mail und Passwort aus dem Skript,
den Zwei-Faktor-Code erzeugt jede Authenticator-App aus dem Test-Geheimnis im Skript.

### Liga (CoD-Liga, Season 1)

```bash
python scripts/seed_abnahme_liga.py
```

Eigener Seed mit eigenen Konten (`liga-…@abnahme.lionsquad.at`) für die Liga Stufe 1 ([LIGA.md](../LIGA.md), #2096):
Spiel „Call of Duty“ (falls es fehlt) mit drei Modi und fünf erfundenen Test-Maps mit Platzhalterbild, Liga
„CoD-Liga“, Season 1 (Start an einem Dienstag mindestens acht Tage voraus, 10 Wochen, „Weihnachtspause“ in den
Wochen 7 und 8, nur Hinrunde, Best of 3, Teamgröße 4, Modus je Map, Map-Pool, Regeltext-Platzhalter, Sichtbarkeit
„Nur Turnierleitung“), Liga 1, Staffel A (Entwurf) und acht erfundene Hauptteams mit je einem Co-Team (4 bis 6 im
Kader, Captain und Vertreter), zugeteilt. Den Spielplan erzeugt erst **Liga starten** auf der Staffel-Seite
(`/admin/leagues/staffeln/<id>`) – so lässt sich die [Checkliste vor dem Season-Start](../handbuch/liga.md#6-checkliste-vor-dem-season-start) am
Stand durchspielen. Die Tage rechnet der Seed vom heutigen Tag aus, der Stand läuft also nicht aus (#2200).

Mit `--schaufenster` kommt die öffentliche Season-Seite mit allem dazu (#2268): „Alpenliga“, Season 1 mit Modus-Symbolen und
Ergebnisregeln, Map-Pool und Sperrliste mit Bildern, Regelwerk, Liga 1 und Liga 2 mit gestarteten Staffeln, Ergebnissen (Maps,
kampflos, wiederholte Map, „in Klärung“), Banner, Emblem und Team-Logos – für `liga-season-seite-abnahme.spec.js`. Es setzt dafür
Symbol und Regel an den Modi des Spiels, und das bleibt: Danach zeigen die Seed-Modi nicht mehr den Platzhalter, den
`modus-symbol-abnahme.spec.js` erwartet. Die nächtliche Abnahme lässt Specs mit Schaufenster darum zuletzt laufen (#2529).

Für den schreibenden Ablauf kommt die eigene Liga „Liga-Probelauf“ dazu: eine öffentliche Season, Staffel A im Entwurf,
fünf Co-Teams zugeteilt, das sechste teilt die Spec im Browser zu. Ist die Staffel schon gestartet, legt der nächste
Aufruf die nächste Season an.

Mehrfach aufrufbar: Was steht, bleibt; die Vorgaben der Season (auch die Sichtbarkeit) gehen zurück auf den Stand
oben, eine gestartete Staffel bleibt gestartet. Passwort und Zwei-Faktor-Geheimnis entstehen bei jedem Lauf neu und
stehen nur in `.local-testing/abnahme/state-liga.json` (anderer Ort über `ABNAHME_STATE`), dazu die Zugänge von
Captain, Vertreter, einem Mitglied und der Teamleitung des ersten Co-Teams sowie je Co-Team ein Captain.

Zeitgesteuerte Läufe stößt die Abnahme gezielt an, immer nur für eine Staffel – so bleiben die Stände der anderen Specs
unberührt und `SCHEDULER_JOBS` kurz. Das geht nur mit eigenem `ABNAHME_PROJECT`, auf `lsw-abnahme` bricht es ab (die Antwort
steht als JSON in der letzten Zeile):

```bash
python scripts/seed_abnahme_liga.py --job matchday_schedule --tournament <id>   # Standardtermin schreiben
python scripts/seed_abnahme_liga.py --job match_reminders --tournament <id>     # Erinnerung 10 Minuten vorher
python scripts/seed_abnahme_liga.py --job match_deadlines --tournament <id> --hours 49   # Fristen, als wäre es 49 h später
```

## 3. Durchklicken lassen

```bash
cd frontend
ABNAHME=1 E2E_BASE_URL=http://127.0.0.1:23000 ABNAHME_SHOTS=../../lsw-art/screens/abnahme \
  npx playwright test e2e/abnahme --project=chromium --workers=1
```

`e2e/abnahme/` spricht mit dem echten Server – keine nachgestellte API. `konto-abnahme.spec.js` (am PC und am Handy
mit Touch): registrieren, Bestätigungslink aus der Mail-Warteschlange (`seed_abnahme.py --mail-link <adresse>`, versendet
wird nichts), anmelden, abmelden, „Mein Bereich“ als Mitglied (`mitglied@…`) und ohne Mitgliedschaft. `matchplan-abnahme.spec.js`: je Rolle (Admin,
Turnierleitung) und Turnier (vor Ort mit Vorschau-Baum, vor Ort live, online, Liga): Matchplan öffnen, dreimal
zwischen „Matchplan“ und „Spiele“ wechseln, die Ansicht bleibt stehen; „Spiele“ ohne die alte Planung; keine
Konsolenfehler und keine Antwort 4xx/5xx. `tables-schedule-abnahme.spec.js`: Rangliste (Liga, Gruppen), Spielplan
(nach Runden, nach Stationen, „Nur meine Spiele“), Podest und Sieger-Moment – nicht angemeldet, als Spieler und als
Admin, bei 1440 und 375 px. `liga-abnahme.spec.js` (Stand aus `seed_abnahme_liga.py`, also
`ABNAHME_STATE=…/state-liga.json`): Verwaltung „Liga“, Season mit Pause und Pool, Staffel A mit acht Co-Teams und
dem Knopf „Liga starten“, die Ligaseite bei 390 und 1440 px und ohne Anmeldung „Liga nicht gefunden“ – nur lesend.
`liga-ablauf-abnahme.spec.js` (gleiche Stand-Datei, #2200) schreibt: Co-Team zuteilen, „Liga starten“, Standardtermin,
dann bei 390 und 1440 px Terminvorschlag und Annahme durch zwei Captains, Erinnerung, Check-in beider Seiten (D.2, #1652: ohne
Check-in steht statt des Meldeformulars, wer fehlt), Melden mit Maps und Teilnehmerliste,
Bestätigen, Tabelle und Ligaseite als Gast, Einspruch, Entscheidung und Korrektur der Leitung, zuletzt die
48-Stunden-Automatik mit Nachtrag der Liste. Für die Zeit-Jobs braucht sie `ABNAHME_PROJECT` (der Stand) und `PYTHON`.
`liga-regeln-abnahme.spec.js` (gleiche Stand-Datei, #1646) schreibt zwei Versionen des Regelwerks mit Baustein und Anlage; ein Gast liest bei 390
und 1440 px Text, Markierung, Vergleich und PDF, ein Captain stimmt zu.
`liga-anmeldung-abnahme.spec.js` (gleiche Stand-Datei, #2205) schreibt in der eigenen Liga „Liga-Anmeldung“, je Seed eine neue Season mit Regelwerk: Die Leitung setzt Fenster und Startplätze, Captains reichen bei 390 und 1440 px ein und ziehen zurück,
zwei Anträge gehen gleichzeitig auf den letzten Platz, die Leitung nimmt an, setzt auf die Warteliste, lehnt ab und teilt zu.
`spielmodi-abnahme.spec.js` (gleiche Stand-Datei, #2206) legt je Breite (390 und 1440 px) im Spiel „Call of Duty“ einen eigenen Modus
mit Ergebnisregel an, verwendet ihn im Pool der Season „Liga-Anmeldung“ und überträgt ihn auf die Staffel. Entfernen wird abgelehnt
(Schloss, 409), nach dem Deaktivieren steht er in keinem neuen Pool zur Wahl (422), Staffel und Ligaseite zeigen ihn weiter. Die
Seed-Modi bleiben unberührt; jeder Lauf legt zwei Modi dazu, ab 19 Modi überspringt die Spec (Stand neu aufsetzen).
`liga-tabelle-abnahme.spec.js` (gleiche Stand-Datei, #1625) startet die Staffel der „Liga-Probelauf“, trägt Spieltag 1 so ein, dass
zwei Sieger gleich stehen, legt in der Season-Verwaltung die Reihenfolge mit Grund fest, trägt einen Austritt ein (alle Spiele für
die Gegner, Tabellenende) und wertet ein Spiel „beide nicht erschienen“ samt „Neu ansetzen“; die Ligaseite liest ein Gast bei 390
und 1440 px. Sie braucht wie `liga-ablauf-abnahme` eine Staffel im Entwurf, also einen frischen Seed davor.
`liga-strafen-abnahme.spec.js` (gleiche Stand-Datei, E.3, braucht eine Staffel im Entwurf, also den Seed davor) startet die Staffel, trägt
Spieltag 1 ein und verhängt im Reiter Strafen der Season bei 390 px einen Punktabzug und bei 1440 px eine vorläufige Spielsperre, die
die Leitung bestätigt. Ein Gast liest den Abzug in der Tabelle, der Captain legt unter Meine Strafen Einspruch ein, die gesperrte Person
ist nicht spielberechtigt. Über den Einspruch entscheidet eine zweite Person; die Tabelle rechnet zurück.
`spielseite-abnahme.spec.js` (gleiche Stand-Datei, #2249) öffnet je Breite die Spielseite über das Zahnrad, legt im Reiter Modi
einen Modus an, im Reiter Maps eine Map und gibt sie per Häkchen in zwei Modi frei, deaktiviert den Modus und prüft die
Weiterleitung der alten Map-Adresse; Map und Modus räumt sie danach wieder weg.
`liga-ergebnisregeln-abnahme.spec.js` (gleiche Stand-Datei, #1617, nach `liga-ablauf-abnahme.spec.js`) stellt in der Season „Liga-Probelauf“
Ergebnisregeln ein und überträgt sie auf die laufende Staffel; je Breite meldet ein Captain einen falschen Endstand (vom Server und
vom Formular abgelehnt) und dann den richtigen, die Gegenseite bestätigt ohne Punkte; die Korrektur der Leitung prüft dieselbe Regel
und übergeht sie nur mit Grund.
`ausruestung-abnahme.spec.js` (gleiche Stand-Datei, #2218) legt im Spiel „Call of Duty“ eine Waffe mit erfundenem Bild und Aufsätze an
(Reiter „Ausrüstung“ der Spielseite, Hinweis „Aufsätze ohne Waffe“),
setzt die Sperrliste der Season „Liga-Anmeldung“ im Browser, überträgt sie, veröffentlicht das Regelwerk mit Baustein „Sperrliste“, ändert
die Liste und bestätigt den Vorschlag einer neuen Version; ein Gast liest Ligaseite, Regelwerk und PDF bei 390 und 1440 px.
`liga-checkin-abnahme.spec.js` (gleiche Stand-Datei, #1652, braucht eine Staffel „Liga-Probelauf“ im Entwurf - also den Seed davor) schreibt: Die
Leitung speichert den Check-in der Season, veröffentlicht ein Regelwerk mit Zustimmungspflicht und startet die Staffel; bei 390 px lehnt die Seite
den Check-in ohne Zustimmung ab, zwei Captains stimmen zu und checken in zwei Browser-Kontexten ein, zu wenige Anwesende lehnt der Server ab; bei
1440 px startet eine Seite (der zweite Start ist eine Wiederholung); am zweiten Spiel legt der Fristen-Job nach dem Fenster nur den Vorschlag an,
die Leitung sieht ihn in Mein Dienst und entscheidet in der Leitungsansicht. Für den Zeit-Job braucht sie `ABNAHME_PROJECT` und `PYTHON`.
`liga-veto-abnahme.spec.js` (gleiche Stand-Datei, #1618, braucht eine Staffel „Liga-Probelauf“ im Entwurf - also den Seed davor) schreibt: Die
Leitung speichert Check-in und Veto der Season (Vorschlag aus Modusfolge und Pools, 1440 px), startet die Staffel und legt den Termin auf jetzt;
zwei Captains checken bei 390 px in zwei Browser-Kontexten ein, das Veto beginnt von selbst, beide ziehen abwechselnd bis die Spielreihenfolge
steht (ein Zug der falschen Seite und eine im selben Modus gesperrte Map lehnt der Server ab); bei 1440 px startet eine Seite und das
Meldeformular zeigt die Maps laut Veto fest.
Ohne `ABNAHME=1` überspringt der normale Testlauf diese Tests.
`ABNAHME_SHOTS` legt Bilder ab (optional). Anmeldungen: Die Tests merken sich die Sitzung je Konto
(`.local-testing/abnahme/sessions-…/`) und melden sich nur neu an, wenn sie nicht mehr gilt - nie zweimal mit einem
Zwei-Faktor-Code aus demselben 30-Sekunden-Fenster. So läuft auch ein großer Lauf nicht in die Sperre gegen
Rateversuche.

## Zwei Stände nebeneinander

> **Regel: Jeder PR bekommt seinen eigenen Stand – eigener Projektname (`ABNAHME_PROJECT`), eigene Ports, eigene
> Stand-Datei (`ABNAHME_STATE`). Den gemeinsamen Stand `lsw-abnahme` nie für einen anderen Zweig umbauen, solange
> jemand anderes darauf prüft:** Wer ihn neu baut, tauscht dem anderen den Code unter den Füßen aus, und dessen
> Ergebnis gilt nicht mehr (ist am 14.10. passiert). Im Zweifel: `docker ps --filter name=lsw-abnahme` zeigt, was läuft.

Prüfen zwei Leute (oder zwei Agenten) gleichzeitig, bekommt jeder seinen eigenen Stand - sonst baut einer dem anderen den
Server unter den Füßen um. Eigener Projektname, eigene Ports und Adressen, eigene Stand-Datei:

```bash
export ABNAHME_PROJECT=lsw-abnahme-2 FRONTEND_PORT=24000 BACKEND_PORT=29001   FRONTEND_URL=http://127.0.0.1:24000 PUBLIC_BACKEND_URL=http://127.0.0.1:24000 CORS_ORIGINS=http://127.0.0.1:24000   ABNAHME_STATE=$PWD/.local-testing/abnahme/state-2.json
docker compose -p $ABNAHME_PROJECT --env-file .env.abnahme.example -f docker-compose.yml -f docker-compose.abnahme.yml up -d --build
python scripts/seed_abnahme.py
cd frontend && ABNAHME=1 E2E_BASE_URL=http://127.0.0.1:24000 npx playwright test e2e/abnahme --project=chromium --workers=1
```

Den ganzen Event-Abend einmal mit der Turnierleitung durchspielen (Generalprobe vor einem Event): Drehbuch
[Probelauf](probelauf.md), die übrigen Rollen spielt `scripts/probelauf_mitspieler.py`.

## App gegen den Abnahme-Server im Emulator

Die Release-App spricht fest mit lionsquad.at - **nie gegen Produktion testen**. Ein Debug-Build im Android-Emulator
liest die Adressen aus `EXPO_PUBLIC_API_BASE_URL` und `EXPO_PUBLIC_WEBSITE_BASE_URL` (`mobile/src/config.ts`; ohne sie
`10.0.2.2:8001` bzw. `:3000`, nie Produktion). `10.0.2.2` ist im Emulator der eigene Rechner. So entstanden die
App-Bilder der [Helfer-Anleitung](../handbuch/helfer.md) (#1686):

```bash
# Stand wie oben (eigener Projektname), dazu den Emulator als Host zulassen
export TRUSTED_HOSTS=127.0.0.1,localhost,10.0.2.2   # sonst 400 „Invalid host header“
# App: mobile/node_modules vorhanden (Skia-Bibliotheken fehlen? npx install-skia)
cd mobile
# Platzhalter-google-services.json mit Paket at.lionsquad.app anlegen (Fantasiewerte, nie die echte Datei -
# so landet aus dem Test nichts in Firebase), dann:
npx expo prebuild --platform android --no-install
(cd android && ./gradlew app:assembleDebug -PreactNativeArchitectures=x86_64)
emulator -avd <avd> -read-only -no-snapshot          # -read-only: das AVD bleibt unverändert
adb install -r android/app/build/outputs/apk/debug/app-debug.apk
adb reverse tcp:8081 tcp:8081
EXPO_PUBLIC_API_BASE_URL=http://10.0.2.2:25000 EXPO_PUBLIC_WEBSITE_BASE_URL=http://10.0.2.2:25000 npx expo start --clear
```

Vor dem Anmelden prüfen, dass die App wirklich am Stand ankommt: `docker logs <projekt>-frontend` zeigt Anfragen mit
`okhttp`. Angemeldet wird mit den Testzugängen aus der Stand-Datei (Zwei-Faktor wie oben aus dem Test-Geheimnis).
Bildschirmfotos: `adb exec-out screencap -p > bild.png`; eine saubere Statusleiste gibt der Demo-Modus
(`adb shell settings put global sysui_demo_allowed 1`, dann `am broadcast -a com.android.systemui.demo -e command
clock -e hhmm 1200` usw.). Die gelbe Warnleiste des Debug-Builds unten mit dem X schließen. Danach: Emulator zu,
`mobile/android/` und die Platzhalter-Datei löschen (beide nicht im Repo).
Die drei App-Bilder der Turnierleitung (`a3-ergebnis-app`, `a4-rueckgaengig-app`, `x-aufmerksamkeit-app`, #3191)
entstehen in der „Show-Auslosung“ des Seeds als Turnierleitung: Cockpit → Durchgang D aufrufen → „Defekt“ →
„Braucht Aufmerksamkeit“ → „Umlegen“; dann „Bereit“, starten, „Ergebnisse“ → „Eintragen“. Die Leiste „Rückgängig“
steht nur 10 Sekunden - direkt nach „Ergebnis speichern“ mehrmals `adb exec-out screencap -p` aufnehmen.

### App-Flow mit Maestro

`mobile/e2e/start-anmeldung.yaml` spielt in der App durch: erster Start als Gast, falsches und richtiges Passwort,
Turnier-Anmeldung, Neustart mit gespeicherter Sitzung. Voraussetzung ist der Aufbau oben (Stand, Emulator, Debug-Build,
Metro auf den Stand) und [Maestro](https://maestro.mobile.dev/). Dann aus dem Repo-Ordner, mit denselben Variablen wie
beim Stand:

```bash
bash scripts/app_e2e_android.sh    # seedet frisch; Bilder in .local-testing/abnahme/app-e2e/
```

Bilder je Geräteprofil (klein, Tablet, quer, große Schrift, Kerbe) nimmt `bash scripts/app_screenmatrix_android.sh`
auf – siehe [Screenmatrix der App](app-screenmatrix.md).

Die Frage nach Benachrichtigungen lässt sich im Emulator nicht prüfen: Die App fragt dort nie
(`PushService.getPushPermission`). Sie steht auf der [Geräte-Prüfliste](geraete-pruefliste.md).

Für den Debug-Build braucht Gradle ein vollständiges JDK 17 (nicht nur die Java-Laufzeit). Findet Gradle nur eine
Laufzeit („does not provide the required capabilities: [JAVA_COMPILER]“): `JAVA_HOME` auf das JDK 17 setzen und
`-Dorg.gradle.java.installations.auto-detect=false -Dorg.gradle.java.installations.paths=$JAVA_HOME` mitgeben.

## 4. Stoppen

```bash
# anhalten, Daten bleiben
docker compose -p lsw-abnahme --env-file .env.abnahme.example -f docker-compose.yml -f docker-compose.abnahme.yml stop

# ganz weg, samt Testdatenbank (nur Projekt lsw-abnahme)
docker compose -p lsw-abnahme --env-file .env.abnahme.example -f docker-compose.yml -f docker-compose.abnahme.yml down --volumes
```

`down --volumes` löscht nur die Volumes des Projekts `lsw-abnahme`, nie die eines anderen Stacks.

## 5. Jede Nacht: der ganze Abend

Der Workflow [Nächtliche Abnahme](../../.github/workflows/nightly-abnahme.yml) spielt jede Nacht um 01:23 UTC (03:23
Wiener Sommerzeit, 02:23 Winterzeit) den Event-Abend auf GitHub durch (#1656): frischer Abnahme-Stand, dann **jede
Abnahme-Spec der Reihe nach, vor jeder frisch geseedet**. Die Specs verbrauchen Testdaten (`advancement-modes` spielt
die Show-Runde, die `tv-abnahme` danach noch braucht) - der Seed legt bei jedem Aufruf neue Turniere an. Specs, die
`seed_abnahme_fastlap.py` bzw. `seed_abnahme_liga.py` nennen, bekommen diesen Seed und eine eigene Stand-Datei; tragen sie
die Zeile `// abnahme:schaufenster`, seedet das Skript mit `--schaufenster` und lässt sie zuletzt laufen (es ändert die Modi des
Spiels, siehe oben). Neue Specs in `e2e/abnahme/` laufen von selbst mit, `readme-screenshots.spec.js` nicht (eigener Workflow).

- **Bericht:** im Lauf unter *Summary* - je Spec grün oder rot, Zahl der Tests, Dauer, bei Rot Testname und erste
  Fehlerzeile. Bilder, Playwright-Bericht und Traces liegen sieben Tage im Artefakt `abnahme-nacht`.
- **Meldung:** Rot legt das Issue „Nächtlicher Abnahme-Test rot“ an oder kommentiert das offene; die erste grüne
  Nacht danach kommentiert „Wieder grün“ und schließt es (`scripts/nightly_abnahme_report.py`).
- **Von Hand:** Actions → „Nächtliche Abnahme“ → *Run workflow*; dort lassen sich die Meldung abschalten und einzelne
  Specs wählen. Oder `gh workflow run nightly-abnahme.yml`.

Derselbe Ablauf am eigenen Rechner, mit eigenem Stand (Vorgabe `lsw-abnahme-nacht`, Ports 24500/29501; den
gemeinsamen Stand `lsw-abnahme` fasst das Skript nicht an):

```bash
bash scripts/run_abnahme_all.sh up     # bauen, starten, auf Health warten (ABNAHME_SOURCE wie oben)
bash scripts/run_abnahme_all.sh run    # Seed → Spec, Seed → Spec …; Bericht in .local-testing/abnahme/nacht-…/summary.md
bash scripts/run_abnahme_all.sh down   # Stand samt Testdatenbank weg
```

`ABNAHME_SPECS="tv-abnahme matchplan-abnahme"` wählt einzelne Specs, `PYTHON` das Python (unter Windows etwa das
eigene venv), `ABNAHME_PYTHON` ein Python mit Pillow für die Testbilder von `serien-ergebnis-bild-abnahme` (Version aus
`backend/requirements.txt`; der Nachtlauf installiert sie selbst). Geplante Workflows laufen nur auf `main`; nach 60 Tagen ohne Aktivität im Repository schaltet GitHub
sie ab - dann im Reiter Actions wieder einschalten.

## 6. Lasttest für den Event-Abend

`scripts/lasttest_abnahme.py` (#1683) setzt einen eigenen Abnahme-Stand unter Last wie am Turnierabend, über die echten
Routen und so, wie die Seiten im Browser abfragen: Zuschauer und Spieler auf Turnierseite, Baum, Spielplan und Fast Lap
(jeder mit Änderungsstrom und Nachladen bei jeder Änderung seines Turniers wie im Web, #1801; ein Teil angemeldet mit
„Du bist als Nächstes“), TVs mit
Anzeige-Schlüssel, Helfer an der Live-Warteschlange (aufrufen, starten, Ergebnis), Fast-Lap-Schnelleingabe und
Vor-Ort-Anmeldungen über den QR-Code. Er bricht vor der ersten Anfrage ab, wenn die Adresse nicht auf diesem Rechner
liegt, der Port nicht zum Docker-Projekt gehört oder dessen Backend nicht die Abnahme-Datenbank nutzt; den gemeinsamen
Stand `lsw-abnahme` nimmt er nie (er trägt Ergebnisse ein). Er verbraucht Testdaten - vor jedem Lauf frisch seeden, nie
zwei Seeds in derselben Minute.

Vor einem Event, auf einem eigenen Stand (hier der des Nachtlaufs):

```bash
bash scripts/run_abnahme_all.sh up
export ABNAHME_PROJECT=lsw-abnahme-nacht FRONTEND_PORT=24500 \
  ABNAHME_STATE=$PWD/.local-testing/abnahme/state-lsw-abnahme-nacht.json
python scripts/seed_abnahme.py
python scripts/lasttest_abnahme.py --minutes 10 --viewers 150   # Bericht: .local-testing/abnahme/lasttest-…/report.md
bash scripts/run_abnahme_all.sh down
```

Stellschrauben: `--minutes`, `--viewers` (Vorgabe 150), `--signed-in` (Anteil angemeldeter Spieler, 0.3), `--tvs` (3),
`--helpers` (4), `--helper-pause` (20 s je Schritt - dichter als am Abend), `--fastlap-pause` (30 s), `--onsite` (20
Anmeldungen), `--ramp` (60 s, bis alle da sind), Grenzwerte `--p95-ms` (800) und `--max-error-rate` (0.005).
`--overlapping-reloads` lädt wie das Web vor #1683 (jede Meldung ein neues Nachladen, auch wenn das vorige noch läuft).
`--reload-every-tournament` lädt wie das Web vor #1801 bei jeder Änderung jedes Turniers nach statt nur bei denen des
eigenen - für den Vergleich vorher/nachher auf demselben Stand (vor jedem Lauf frisch seeden).

Der Bericht (Markdown und JSON) nennt je Gruppe von Endpunkten Anfragen, Fehlerquote, p50/p95/p99, grün oder rot gegen
die Grenzwerte, die langsamsten Anfragen und `docker stats` von Backend, Datenbank und Frontend. 409 „schon erledigt“
zählt als abgelehnt, eine besetzte Turnier-Sperre („bitte erneut versuchen“) als Fehler. Exit 0 grün, 1 rot, 2
abgebrochen. Die Zahlen gelten für diesen Rechner (Docker Desktop), nicht für den Server; „Verzögerung der
Lastschleife“ zeigt, ob der Lasttest selbst bremst. Zugänge stehen nur in der Stand-Datei, nie im Bericht.

## 7. Backend-Abläufe auf echtem MongoDB

Die Ablauf-Tests (`backend/tests/flow_harness.py`) laufen sonst auf mongomock: ohne Indizes und ohne echte Nebenläufigkeit.
Mit `FLOW_MONGO_URL` laufen dieselben Tests gegen einen echten Server (#2200): Jeder Prozess bekommt eine eigene Datenbank
`flowtest_…`, `init_indexes` läuft wie beim Start der Anwendung, jeder Test beginnt leer, am Ende ist die Datenbank weg.
Erlaubt ist genau ein Host, `localhost` oder `127.0.0.1`, ohne Zugangsdaten und ohne `replicaSet`, sonst bricht der Lauf
vor dem ersten Test ab.

```bash
docker run -d --name flow-mongo -p 127.0.0.1:27217:27017 --tmpfs /data/db:size=4g \
  mongo:7.0.40-jammy --wiredTigerCacheSizeGB 1
FLOW_MONGO_URL=mongodb://127.0.0.1:27217 MONGO_URL=mongodb://127.0.0.1:27017 DB_NAME=tls_ci APP_ENV=test DISABLE_SCHEDULER=true \
  python scripts/flow_mongo_tests.py -n 4     # Liga, Squads, Spiele, Maps; --list zeigt die Dateien
docker rm -f flow-mongo
```

`MONGO_URL` und `DB_NAME` gehören dazu, wie im CI-Job (#2561): Ohne sie scheitert lokal etwa `test_migration_lease_flow`. Auf
27017 muss dabei niemand antworten – die Abläufe schreiben nur in ihre eigene Testdatenbank auf `FLOW_MONGO_URL`.

In der CI läuft das als Job „Backend-Abläufe auf MongoDB“, in `scripts/local_check.py` als Schritt `mongo-flows`. Einzelne
Dateien gehen auch direkt mit `FLOW_MONGO_URL=… python -m pytest backend/tests/test_x_flow.py`.

Alle Ablauf-Dateien, nicht nur das Gebiet der CI (#2216): `python scripts/flow_mongo_tests.py --all --chunk 60 -n 4`
(über 500 Dateien, rund 7500 Tests, lokal rund 21 Minuten). `--chunk` teilt sie in mehrere pytest-Aufrufe, weil das
Sammeln vieler Dateien in einem Aufruf sehr langsam wird.
