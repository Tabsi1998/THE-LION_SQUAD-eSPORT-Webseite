# App-Releases

Die LionsAPP für Android wird **lokal gebaut** und als GitHub-Release veröffentlicht. GitHub Actions baut nur noch im Notfall und nur von Hand ([mobile-release.yml](../.github/workflows/mobile-release.yml)), weil Actions-Minuten Geld kosten. Die Webseite ist davon getrennt.

## Versionen

| Version | Bedeutung |
| --- | --- |
| `0.2.0-beta`, `0.3.0-beta` … | Vor 1.0.0 gab es nur Betas (historisch). |
| `1.0.0` | Das erste Release, zugleich die erste Version in Google Play. |
| `1.4.0`, `1.5.0`, `1.5.1` … | Ab 1.0.0 geht jede Version direkt ohne `-beta` in den **offenen Test** der Play Console; die Freigabe für alle (Produktion) klickt der Betreiber. |

- Neue Funktionen: Minor erhöhen, z. B. `1.4.0` → `1.5.0`.
- Nur Fehlerbehebungen: Patch erhöhen, z. B. `1.5.0` → `1.5.1`.
- Ein Fix nach einem schon hochgeladenen Build ist immer eine neue Patch-Version – eine Version wird nie ein zweites Mal hochgeladen.
- `-beta` nimmt das Release-Skript technisch noch an (dann als Pre-Release auf GitHub), genutzt wird es seit 1.0.0 nicht mehr.
- Die Version steht gleich in `mobile/package.json`, `mobile/package-lock.json` und `mobile/app.json`. Der Preflight prüft das.

### Build-Zähler

Android vergleicht beim Update nicht die Version, sondern `expo.android.versionCode` in `app.json`. Er steigt mit **jedem** Build um mindestens 1, auch wenn dieselbe Version neu gebaut wird. `expo.ios.buildNumber` zieht mit.

Im September 2026 fing die sichtbare Version neu bei 0.x an (#205). Die alten 1.x- und 2.x-Betas sind historisch; der Build-Zähler lief einfach weiter, von Build 56 auf 57. Gleichzeitig kam ein neuer Signaturschlüssel (siehe unten): Wer eine App bis Build 56 installiert hat, muss sie einmal löschen und Build 57 neu installieren.

### Namen

| | Beispiel |
| --- | --- |
| Tag | `mobile-v1.5.0-build91` |
| Release | `LionsAPP v1.5.0 (Build 91)` |
| APK | `LionsAPP-v1.5.0-build91-<commit>.apk` |

Releases erscheinen auf GitHub als „Latest“; die alten Betas vor 1.0.0 stehen dort als Pre-Release.

## Einmalig einrichten

Alles Geheime liegt **außerhalb des Repos**, standardmäßig in `%USERPROFILE%\.lionsapp-release`. Ein anderer Ort geht über die Umgebungsvariable `LIONSAPP_RELEASE_DIR`.

```text
.lionsapp-release\
  upload.jks             Upload-Schlüssel der App (seit Build 57)
  google-services.json   aus Firebase, Android-App at.lionsquad.app (für Push)
  signing.json           Passwörter und Pfade
  play-service-account.json   Dienstkonto der Play Console, nur für --play (#412)
```

Aufbau von `signing.json`:

```json
{
  "storeFile": "upload.jks",
  "storePassword": "…",
  "keyAlias": "…",
  "keyPassword": "…",
  "javaHome": "C:/Pfad/zum/jdk-21",
  "androidHome": "C:/Users/<name>/AppData/Local/Android/Sdk"
}
```

Pfade mit `/` schreiben. Ein einzelner `\` ist in JSON ungültig; das Skript meldet dann die Stelle, aber nie den Inhalt.

Statt der Datei gehen auch Umgebungsvariablen: `LIONSAPP_KEYSTORE`, `LIONSAPP_KEYSTORE_PASSWORD`, `LIONSAPP_KEY_ALIAS`, `LIONSAPP_KEY_PASSWORD`, `LIONSAPP_GOOGLE_SERVICES`, `LIONSAPP_JAVA_HOME`, `LIONSAPP_ANDROID_HOME`.

Außerdem nötig: JDK 21, Android SDK mit Build-Tools und eine angemeldete GitHub CLI (`gh auth login`).

**Der Schlüssel lässt sich nicht ersetzen.** Eine APK mit anderem Schlüssel lässt sich nicht über eine installierte LionsAPP installieren; alle müssten die App erst löschen. Das Skript bricht deshalb ab, wenn das Zertifikat nicht das erwartete ist (SHA-256 `6f69a289…cb98`, vollständig in `scripts/release-version.cjs`).

Genau das ist mit Build 57 einmal passiert: Der alte Schlüssel (SHA-256 `0c5562d7…97a1`) lag nur noch als GitHub-Secret vor. Statt ihn über GitHub Actions zurückzuholen, gibt es seit Build 57 einen neuen (#205). Die Push-Datei ließ sich dagegen aus der veröffentlichten APK von Build 56 zurückgewinnen, denn ihre Werte stecken in jeder APK.

### Schlüssel sichern

Den ganzen Ordner `%USERPROFILE%\.lionsapp-release` sichern, zum Beispiel auf einem USB-Stick, der sicher verwahrt wird, oder als Anhang im Passwortmanager. Nie ins Repo, nie in einen Chat oder ein Log. Geht er verloren, muss jede installierte App wieder gelöscht und neu installiert werden.

## Release bauen

Vorher im PR: Version und Build-Zähler erhöhen, einen Abschnitt in `CHANGELOG.md` schreiben, `npm run whatsnew` ausführen, den Versionshinweis für Google Play in `PLAY_NOTES.md` eintragen (siehe unten), die Version unten in der Historie eintragen. Dann nach `main` mergen und lokal `main` holen.

**Versionshinweis für Google Play:** `PLAY_NOTES.md` hat je Version einen Abschnitt `## 1.2.3` mit genau dem Text
für die Play Console – erste Zeile `Neu in 1.2.3:`, darunter jeder Punkt in einer eigenen Zeile mit `• `, höchstens
500 Zeichen inklusive Zeilenumbrüchen, kurz und für Mitglieder verständlich. Preflight und `--check` brechen ab, wenn
er fehlt oder nicht passt. Das Release-Skript setzt ihn als Block „Versionshinweis für Google Play (zum Kopieren)“ in
den GitHub-Release-Text, legt ihn als `builds/play-notes-<Version>-build<N>.txt` ab, gibt ihn am Ende im Terminal aus
und schickt mit `--play` genau diese Fassung an Google.

```bash
cd mobile
npm run release:local -- --check           # zeigt, was fehlt
npm run release:local -- --dry-run --aab   # baut APK und App-Bundle und prüft, veröffentlicht nichts
npm run release:local -- --aab             # baut, prüft und legt das Release mit APK und App-Bundle an
npm run release:local -- --play            # … und lädt das Bundle in den offenen Test der Play Console (#412, #925)
```

Das Skript geht so vor:

1. Es prüft Version, Build-Zähler gegen alle bisherigen Tags, einen sauberen Stand auf `main` wie auf GitHub, Werkzeuge und Schlüssel. Ob der Schlüssel **der richtige** ist, zeigt schon `--check`, ohne zu bauen: keytool liest das Zertifikat, das Passwort geht dabei nur über eine Umgebungsvariable.
2. Es führt Preflight, Typecheck und Tests aus.
3. Es erzeugt das Android-Projekt (`expo prebuild`) und baut mit Gradle die APK.
4. Es prüft die Signatur: kein Debug-Zertifikat, das erwartete Zertifikat. Dann berechnet es SHA-256.
5. Es legt das GitHub-Release an, mit APK, Prüfsumme, Signaturangaben, dem Changelog-Abschnitt und dem
   Versionshinweis für Google Play zum Kopieren.
6. Mit `--aab` baut es zusätzlich das App Bundle für die Play Console (`bundleRelease`), legt es mit
   Prüfsumme in `builds/` ab und hängt es ans Release. Das Bundle ist mit dem Upload-Schlüssel
   signiert; Google signiert es beim Ausliefern mit dem App-Signaturschlüssel (Play App Signing) –
   dessen SHA-256 steht deshalb zusätzlich in `assetlinks.json` und beim Passkey-Login (#394).
7. Mit `--play` lädt es das Bundle nach dem Release über die Google Play Developer API in den
   **offenen Test** der Play Console (bei Google „beta“) – dazu die R8-Zuordnung als Deobfuskation.
   Interner und geschlossener Test sind abgeschaltet (Entscheidung 05.10., #925), Produktion
   sowieso: die Freigabe an alle klickt der Betreiber. `--play` schließt `--aab` ein.
   Versionshinweis ist der Abschnitt aus `PLAY_NOTES.md` (auf 500 Zeichen geprüft, wird nicht gekürzt).
   Scheitert der Upload, bleibt das GitHub-Release gültig; das Skript endet mit Code 1 und nennt das
   Bundle unter `builds/` zum Hochladen von Hand.

**Hinweise der Play Console beim Hochladen (#393):** „Mit diesem App Bundle ist keine
Offenlegungsdatei verknüpft“ ist reine Information – die App wird nicht verschleiert
(`enableMinifyInReleaseBuilds` ist aus, es gibt keine R8-Mapping-Datei, Absturzberichte sind
ohne Zuordnung lesbar). Die nativen Debug-Symbole (`BUNDLE-METADATA/…debugsymbols`) stecken
schon im Bundle; ein getrenntes Hochladen ist nicht nötig. Beides geprüft am 23.09. an Build 75.
Sollte die App einmal verkleinert werden (R8 an), muss `mapping.txt` aus
`app/build/outputs/mapping/release/` mit ans Release und in die Play Console – dann dieses
Skript erweitern.

Passwörter bekommt Gradle nur über Umgebungsvariablen. Die Push-Datei wird nach dem Build aus `mobile/` entfernt, auch wenn der Build abbricht. `android/` und `builds/` sind von Git ausgeschlossen.

Gebaut wird in einem eigenen Ordner außerhalb des Repos (Standard `C:\lsb`, änderbar mit `buildDir` in `signing.json`). Das Skript legt dort ein Git-Worktree des Commits an und installiert die Abhängigkeiten; beim nächsten Mal bleiben sie erhalten. So entspricht die APK genau dem Commit, und der Pfad ist kurz und ohne Leerzeichen. Im Projektpfad `C:\GIT Privat\…` brach der native Build von react-native-reanimated mit `manifest 'build.ninja' still dirty after 100 tries` ab; ein Umweg über ein `subst`-Laufwerk half nicht, weil Node die Pfade wieder zum echten Ort auflöst. Der Ordner braucht einige GB und darf jederzeit gelöscht werden. Der erste Build dauert rund 15 Minuten.

### Play Console: Bundle automatisch laden (#412)

Einmalig, sobald das Entwicklerkonto freigegeben ist (etwa zehn Minuten Klickweg):

1. Play Console → **Einrichtung → API-Zugriff** → „Google Cloud-Projekt verknüpfen“ (das Firebase-Projekt der App geht; sonst ein neues anlegen lassen).
2. Dort **Dienstkonto erstellen** → in der Google Cloud Console ein Dienstkonto `lionsapp-release` anlegen, **Schlüssel → JSON** erzeugen und herunterladen.
3. Zurück in der Play Console beim Dienstkonto **Zugriff gewähren** → App „LionsAPP“ → Berechtigung „Releases in Test-Tracks veröffentlichen“ (genutzt wird nur der offene Test, #925). **Produktion bewusst nicht** – die Freigabe für alle klickt der Betreiber selbst.
4. Die JSON-Datei als `play-service-account.json` nach `%USERPROFILE%\.lionsapp-release` legen (anderer Ort: `playServiceAccountFile` in `signing.json` oder `LIONSAPP_PLAY_SERVICE_ACCOUNT`). **Nie ins Repo, nie in einen Chat.**

`npm run release:local -- --check` sagt danach, ob das Dienstkonto die App sehen darf – ein lesender Aufruf (Edit anlegen, Tracks lesen, Edit verwerfen). Ohne die Datei ist das kein Fehler; sie ist nur für `--play` nötig.

Automatisch: Bundle hochladen, Versionshinweis aus `PLAY_NOTES.md`, Track fertigstellen. Klick bleibt: Produktion, Store-Eintrag, Datensicherheits-Formular, Tester-Listen.

## Update aus der App (#250)

**Seit 1.0.0 (#593) kommen Updates über Google Play.** Die App fragt beim Start und beim Zurückkehren
in den Vordergrund höchstens einmal pro Stunde `GET /api/mobile/app-version?build=…`, zeigt bei einem
neueren Build einen Banner mit „Was ist neu“ und „Später“, startet Googles Update-Dialog (#421) oder
öffnet die Store-Seite. Die Abfrage braucht keine Anmeldung: Gäste bekommen die Prüfung genauso (#1002). Sie liefert zum Release nur
Build, Version, „Was ist neu“, Größe, Prüfsumme, Mindest-Build und Kanal (`APP_VERSION_FIELDS` in
`backend/services/app_releases.py`), ist fünf Minuten öffentlich zwischenspeicherbar und je Adresse auf 60 Abrufe
pro Minute gebremst.
„Später“ gilt für den angebotenen Build und einen Tag, auch nach einem Neustart; ein neuerer Build zeigt
den Banner wieder (#1003). Liegt der eigene Build unter `min_build`, ist das Update Pflicht und der Banner
nicht wegdrückbar. Den eigenen APK-Download mit Installer gibt es nicht mehr: Google erlaubt die
Berechtigung `REQUEST_INSTALL_PACKAGES` nur App-Stores. Geräte ohne Google Play holen die APK vom
GitHub-Release im Browser (das Repository ist öffentlich – der Link zum Release genügt).

Der Vereinsserver hält je Build weiter eine Kopie (`uploads/app-releases`, Sammlung `app_releases`,
Download für angemeldete Nutzer über `GET /api/mobile/app-download/{build}`) – für den Admin und als
Ablage, nicht mehr als Update-Weg der App; der Schalter „Server-Updater“ im Admin ist damit weg.

**Wie die APK auf den Server kommt**

Vor dem Server sitzt Cloudflare und nimmt höchstens **100 MB je Anfrage** an. Die APK enthält deshalb seit
Build 84 nur die beiden ARM-Arten echter Handys (`armeabi-v7a`, `arm64-v8a`, rund 60 MB); x86 und x86_64 laufen
nur in Emulatoren und machten Build 81 bis 83 105 MB groß – deren Upload scheiterte mit HTTP 413. Das App-Bundle
für Google Play behält alle Arten.

1. Automatisch: Das Release-Skript schickt sie nach `gh release create`, wenn zwei Werte gesetzt
   sind – als Umgebungsvariablen `LIONSAPP_UPLOAD_URL` (z. B. `https://lionsquad.at`) und
   `LIONSAPP_UPLOAD_TOKEN`, oder als `uploadUrl`/`uploadToken` in `.lionsapp-release/signing.json`.
   Das Token ist dasselbe wie `APP_RELEASE_UPLOAD_TOKEN` in der `.env` des Servers (mindestens 24
   Zeichen, `openssl rand -hex 24`; `docker-compose.yml` reicht die Variable an den Backend-Container
   weiter, #305). Schlägt der Upload fehl, bleibt das GitHub-Release gültig; die APK lässt sich
   nachreichen: `npm run release:local -- --upload-only` schickt die zuletzt gebaute APK der
   aktuellen Version aus `mobile/builds/`, ohne neu zu bauen.
2. Von Hand: Admin → System → App-Versionen, APK auswählen, Version und Build eintragen.

Dort steht auch, welches Release „aktuell“ ist und ab welchem Build ein Update Pflicht wird.

## „Was ist neu“ in der App (#249)

`npm run whatsnew` schreibt den Abschnitt der aktuellen Version aus `CHANGELOG.md` nach
`src/whatsnew.json`; die App zeigt ihn einmal nach dem Update und jederzeit unter Mehr. Der
Preflight bricht ab, wenn die Datei nicht zum Changelog passt – nach jedem Versionssprung also
`npm run whatsnew` ausführen und die Datei einchecken.

## iOS (App Store, ab 2027, #2647)

Das Apple-Konto des Vereins steht seit 15.12.2026 (Team-ID `BP4YK85533`, App in App Store Connect `6847760001`, Store-Name „LionsAPP – THE LION SQUAD“, am Gerät „LionsAPP“). Gebaut wird **in der Expo-Cloud** (EAS Build), nicht lokal: ein iOS-Build braucht macOS mit Xcode, ein Mac ist nicht nötig. Jeder Cloud-Build kostet Kontingent, darum nur bauen, wenn eine Version wirklich nach TestFlight soll.

### Was im Repo steht

| Datei | Inhalt |
| --- | --- |
| `app.json` → `expo.ios` | Bundle-ID `at.lionsquad.app`, `buildNumber` (zieht mit `versionCode` mit), Universal Links und Passkeys (`associatedDomains`), Exportangabe „keine eigene Verschlüsselung“ (`ITSAppUsesNonExemptEncryption: false`), Nutzungstexte auf Deutsch, Datenschutz-Manifest (`privacyManifests`) |
| `app.json` → Plugins | Nutzungstexte für Kamera, Fotos, Face ID, Kalender und Bewegung; `expo-build-properties` mit statischen Frameworks (nötig für Firebase unter iOS); `@react-native-firebase/app` mit `ios.disableSPM` – Firebase kommt über CocoaPods, denn SPM verträgt keine statischen Frameworks und `pod install` bräche ab (#3071) |
| `app.config.js` | holt `GoogleService-Info.plist` in der Expo-Cloud aus der Datei-Variable `GOOGLE_SERVICES_INFO_PLIST` |
| `eas.json` | iOS in `preview` und `production`; `submit.production.ios` mit `ascAppId`, `appleTeamId` und Key-ID des App-Store-Connect-API-Schlüssels; der Pfad zur `.p8` kommt aus `EXPO_ASC_API_KEY_PATH`, die Issuer-ID aus `EXPO_ASC_ISSUER_ID` (beide setzt das Release-Skript; die Issuer-ID steht nicht im Repo, #3204) |
| `scripts/ios-testflight.cjs` | iOS-Schritt von `npm run release:local`: stößt den Cloud-Build an, der danach von selbst nach TestFlight geht |
| `frontend/public/.well-known/apple-app-site-association` | Universal Links (`applinks`) und Passkeys (`webcredentials`) für die Website |

Icon und Splash nimmt iOS aus denselben Dateien wie Android (`assets/icon.png` ist 1024 × 1024 und deckend, so wie Apple es verlangt). Das Datenschutz-Manifest `PrivacyInfo.xcprivacy` entsteht aus `expo.ios.privacyManifests` beim Bauen; Firebase und die Expo-Module bringen ihre eigenen Manifeste mit, Xcode legt sie zusammen.

Push unter iOS geht über denselben Weg wie unter Android: Die App holt ein Expo-Push-Token, der Server schickt über den Expo-Push-Dienst. Dafür braucht EAS einen APNs-Schlüssel (siehe unten), am Server ändert sich nichts.

### Xcode-Version und Build-Image (#3076)

Apple nimmt neue Uploads nur an, wenn sie mit einem aktuellen iOS-SDK gebaut sind. Ab April 2027 muss es das iOS-27-SDK (Xcode 27) sein, sonst lehnt App Store Connect den Upload ab (Hinweis ITMS-90725 in der Mail nach dem Upload).

- `eas.json` legt in `preview` und `production` das Image fest: `ios.image` = `macos-tahoe-26.6-xcode-27.2`. Ohne diese Angabe nähme EAS das Image, das zum Expo-SDK gehört, und das ist für SDK 57 noch Xcode 26.6. Die verfügbaren Images stehen unter [docs.expo.dev/build-reference/infrastructure](https://docs.expo.dev/build-reference/infrastructure/).
- Baut man mit Xcode 27, startet die App unter iOS 27 nur mit dem UIKit-Scene-Lebenszyklus. Unter SDK 57 schaltet ihn `expo-build-properties` → `ios.enableSceneSupport: true` in `app.json` ein (ab `expo` 57.0.23). Links aus Benachrichtigungen und Universal Links reicht Expos Scene-Delegate an den AppDelegate weiter.
- **Beim Update auf Expo SDK 58:** `enableSceneSupport` entfernen (SDK 58 bringt die Scenes selbst mit) und `ios.image` auf das Image des neuen SDK setzen oder ganz weglassen.
- **Vor jedem iOS-Release** die letzte Mail von App Store Connect lesen. Kündigt Apple ein neues Mindest-SDK an, das Image in `eas.json` rechtzeitig anheben und vorher einen Test-Build nach TestFlight schicken. Apple verlangt meist jedes Frühjahr das SDK, das im Herbst davor erschienen ist. Spätestens Mitte März sollte das neue Image eingetragen sein.

### Universal Links

- Apple holt `https://lionsquad.at/.well-known/apple-app-site-association` (ohne Endung, ohne Weiterleitung, als `application/json`). Das regelt ein eigener Block in `frontend/nginx.conf`.
- Die Pfade sind dieselben wie die App-Links unter Android (`expo.android.intentFilters`); `test_passkeys_mobile_unit.py` hält beide gleich. Neuer App-Link = in beiden Dateien eintragen.
- Nur `lionsquad.at`, nicht `www.lionsquad.at`: www leitet mit 308 weiter, und Apple folgt keiner Weiterleitung.
- In `appIDs` und `webcredentials.apps` steht `BP4YK85533.at.lionsquad.app` (Team-ID, nicht geheim; #3071). `test_passkeys_mobile_unit.py` hält sie fest.
- Nach dem Update der Website: `scripts/check-web-update.py` prüft, dass die Datei als JSON kommt. Apple liest sie über sein CDN: `https://app-site-association.cdn-apple.com/a/v1/lionsquad.at` zeigt, was iOS-Geräte sehen (kann bis zu einem Tag hinterherhinken).

### Einmalig eingerichtet (Stand 15.12.2026)

1. Apple Developer Program als Organisation, App in App Store Connect angelegt (Betreiber).
2. Firebase-App für iOS `at.lionsquad.app`; `GoogleService-Info.plist` liegt in `.lionsapp-release` und in der Expo-Cloud als Datei-Variable `GOOGLE_SERVICES_INFO_PLIST` (secret, preview und production).
3. Verteilungszertifikat und Provisioning-Profil (App Store) liegen in der Expo-Cloud, angelegt mit `eas credentials:configure-build -p ios -e production` und dem App-Store-Connect-API-Schlüssel. Beide laufen am 15.12.2027 ab; EAS erneuert sie beim nächsten Build, wenn man es dann mit dem Schlüssel anstößt.
4. App-Store-Connect-API-Schlüssel (Rolle „App Manager“): `AuthKey_<Key-ID>.p8` in `.lionsapp-release`, nie ins Repo (`.gitignore` sperrt `*.p8`). Die Key-ID steht in `eas.json`. Die Issuer-ID steht in `asc-issuer-id` in `.lionsapp-release` (eine Zeile, nur die UUID; App Store Connect → Benutzer und Zugriff → Integrationen → App Store Connect API, über der Schlüsselliste) oder kommt als `EXPO_ASC_ISSUER_ID` aus der Umgebung. In `eas.json` steht nur `$EXPO_ASC_ISSUER_ID`, das eas-cli beim Aufruf einsetzt; Gitleaks hält die echte ID sonst für ein Geheimnis (#3204).
5. Expo-Zugang des Release-Rechners: `expo-token` in `.lionsapp-release` (Robot der Organisation).

Was EAS mit dem API-Schlüssel **nicht** kann: einen APNs-Schlüssel für Push anlegen und einen ASC-Schlüssel in der Expo-Cloud speichern – beides verlangt die Anmeldung mit einer Apple-ID. Der ASC-Schlüssel muss dort nicht liegen (er kommt bei jedem Aufruf vom Release-Rechner). Für Push unter iOS legt der Betreiber einmal unter developer.apple.com → Keys einen Schlüssel mit „Apple Push Notifications service“ an und lädt ihn bei expo.dev → Projekt → Credentials → iOS → Push Key hoch (oder `eas credentials -p ios` → Push Notifications mit Apple-ID). Ohne ihn läuft die App, nur Push kommt unter iOS nicht an.

### iOS-Build und TestFlight

Mit dem Release läuft iOS automatisch mit: `npm run release:local` stößt nach dem Android-Release den Build in der Expo-Cloud an (`eas build --no-wait --auto-submit`). Ist er fertig, lädt EAS ihn nach App Store Connect; nach Apples Verarbeitung steht er in TestFlight in der internen Gruppe „Team (Expo)“, die EAS beim ersten Upload anlegt und mit den Admins des Kontos füllt, und in der externen Gruppe „Öffentliche Beta“ (`submit.production.ios.groups` in `eas.json`, #3079). Diese Gruppe hat einen öffentlichen Link für alle (bis 10.000 Tester), den die Website ohne App-Store-Link als „iPhone-Beta über TestFlight“ zeigt. Externe Gruppen brauchen einen Hinweis „Was testen“. EAS nimmt ihn (`--what-to-test`, intern `changelog`) nur im Enterprise-Plan an und lehnt sonst das ganze Einreichen ab (#3154). Darum gibt das Skript den Abschnitt der Version aus `PLAY_NOTES.md` am Ende nur in einer Zeile aus; er wird in App Store Connect unter TestFlight → Build → Testdetails eingefügt. Den ersten Build einer neuen Version prüft Apple (Beta App Review, meist binnen eines Tages), weitere Builds derselben Version meist ohne Wartezeit. Beta-Testinformationen (Beschreibung, Feedback-Adresse, Datenschutz-Link) und die Angaben für die Prüfung liegen einmalig in App Store Connect unter TestFlight → Testinformationen. `--check` zeigt, ob iOS mitläuft; fehlt Token, Schlüssel, Issuer-ID oder Firebase-Datei, wird iOS übersprungen, Android nie. `--dry-run` baut kein iOS (jeder Cloud-Build kostet Kontingent), `--no-ios` lässt es weg. Scheitert der Anstoß (z. B. Kontingent aufgebraucht), bleibt das Android-Release gültig.

Von Hand (aus `mobile/`, Werte aus `.lionsapp-release` als Umgebung – so wie `scripts/ios-testflight.cjs` sie setzt):

```bash
export EXPO_TOKEN=… EXPO_ASC_API_KEY_PATH=~/.lionsapp-release/AuthKey_<Key-ID>.p8 EXPO_ASC_KEY_ID=<Key-ID> \
  EXPO_ASC_ISSUER_ID="$(cat ~/.lionsapp-release/asc-issuer-id)" EXPO_APPLE_TEAM_ID=BP4YK85533 EXPO_APPLE_TEAM_TYPE=COMPANY_OR_ORGANIZATION \
  GOOGLE_SERVICES_INFO_PLIST=~/.lionsapp-release/GoogleService-Info.plist
npx eas-cli build --platform ios --profile production --non-interactive --no-wait   # Version und buildNumber aus app.json
npx eas-cli submit --platform ios --latest --non-interactive                         # lädt nach App Store Connect → TestFlight
```

- Version und `buildNumber` setzt wie bei Android das Release-Skript; `eas.json` hat `appVersionSource: local` und kein `autoIncrement`. Eine `buildNumber` wird nie zweimal hochgeladen.
- `GOOGLE_SERVICES_INFO_PLIST` lokal braucht eas-cli nur, um die App-Konfiguration zu lesen; im Cloud-Build kommt die Datei aus der Datei-Variable.
- Fehler erst lokal eingrenzen, bevor ein neuer Build Kontingent kostet: `npx expo prebuild -p ios --no-install --clean` (danach `ios/` löschen) zeigt Fehler der Config-Plugins und den erzeugten `Podfile`.
- `preview` baut für Testgeräte, die im Apple-Konto registriert sind (Ad-hoc); für den Vorstand ist TestFlight einfacher.
- Für alle veröffentlichen bzw. zur App-Prüfung einreichen klickt der Betreiber in App Store Connect.

### Store-Abnahme

- Geräteprüfung nach [`RELEASE_SMOKE_TEST.md`](RELEASE_SMOKE_TEST.md) auf einem iPhone über TestFlight: Notch und Home-Balken, Tastatur, Kamera beim Einlass, Teilen und „Bild sichern“, Passkey-Anmeldung, Push samt Erlaubnis-Frage, ein Universal Link aus einer Benachrichtigung.
- Angaben in App Store Connect: Datenschutz-Angaben passend zu `privacyManifests` (Name, E-Mail, Telefon, Adresse, Benutzer-ID, Geräte-ID für Push, Fotos und Videos, Nachrichten, sonstige Inhalte – alles für die App-Funktion, mit dem Konto verknüpft, kein Tracking; Absturzdaten nicht verknüpft), Datenschutz-URL `https://lionsquad.at/privacy`, Altersfreigabe, Kategorie, Beschreibung auf Deutsch, Screenshots für 6,9″ (und iPad, solange `supportsTablet` an ist).
- Store-Eintrag (Texte, Screenshots, App-Datenschutz, Altersfreigabe): [`store/`](store/README.md) (#3097).
- Für die Prüfung durch Apple ein Testkonto ohne echte Daten angeben. „Konto löschen“ muss in der App erreichbar sein.

## Notweg über GitHub Actions

Den Workflow `Mobile APK Release` von Hand starten. Er braucht die Repository-Secrets `ANDROID_KEYSTORE_BASE64`, `ANDROID_KEYSTORE_PASSWORD`, `ANDROID_KEY_ALIAS`, `ANDROID_KEY_PASSWORD` und `GOOGLE_SERVICES_JSON_BASE64`. Er baut eine signierte APK als Artefakt (7 Tage aufbewahrt) und veröffentlicht nichts.

## Anzeige auf GitHub

GitHub sortiert Releases nach Veröffentlichungsdatum, nicht nach Version. Alte Releases deshalb nicht neu veröffentlichen, höchstens Titel oder Text korrigieren.

## Historie

Neueste oben.

- `1.9.1`: Build 114, Sticker und GIFs der Tastatur im Chat, ein Datumsformat wie im Web, Turnier und Fast Lap vor Ort mit „Jetzt / Als Nächstes“, Wochen-Aufgaben, Selbst-Check-in per QR, „Jetzt einchecken“ aus der Meldung, Mitgliedskarte in Google Wallet, eigene Anfragen, Live-Abstimmung, Event-Erinnerung, Mikro-Feedback, Schimmer beim Laden, ruhigere Seitenwechsel, Tastatur beim Anmelden, Kamera-Hinweis am Einlass, „Wunschnummer“ ohne Wortbruch, Mitgliedskarte ohne Überlappung mit dem Chip (#1013, #1014, #1307, #1637, #1669, #1654, #1165, #2692, #2252, #1670, #1676, #1680, #1679, #1678, #1021, #1020, #1955, #2240, #2477, #2590, #2173)
- `1.9.0`: Build 113, Aufruf als große Karte mit Countdown und Aufruf-Ton, Check-in und Stationen in der Turnierleitung, Änderungswünsche und Tausch bei Diensten, Wappen, Szenen und Plaketten bei Erfolgen, Tickets beim Veranstalter, „Einstellungen“ statt „Mein Bereich“, Schriftstufen wie im Web; iOS mit Xcode 27 (#1164, #2393, #2635, #2742, #1689, #3030, #2753, #2597, #3064, #2240, #3076, #3109)
- `1.8.0`: Build 112, Ligen an Profil und Team mit Saisonverlauf, Maps und Aufstellungen am Liga-Spiel, Startgeld vor Ort, Thema „Shop-Bestellungen“, Mitgliedschaft wie im Web (#2590, #2881, #2902, #1722, #2173, #2025)
- `1.7.17`: Build 111, Events: Teilnehmer mit Gesichtern und Einlass-Tisch, „Mein Dienst“ am Event und unter Mein Bereich, Thema „Dienstplan“, Zeitregel wie Web (#2676, #2635, #2684)
- `1.7.16`: Build 110, Events in der App wie im Web: Abstimmungen, Begleitpersonen, Pläne je Standort, Strichliste mit Bestand; Zahlungsangaben mit QR, Lesetext, Suche, Vibrations-Schalter, Sieger-Moment; enthält 1.7.15 (#2612, #2614, #2615, #2636, #2616, #2655, #1244, #1308, #1237, #1168, #1179, #1180)
- `1.7.15`: Build 109 (nicht einzeln veröffentlicht, in 1.7.16 enthalten), Liga in der App: Saisonende-Moment, Startrechte, Anmeldung mit Co-Team, Spieltag mit Maps, Vorfällen und Verfahren; Mein Bereich mit Suche; Ecken für „du“, Vereinsintern, ruhige Saison-Deko (#2584, #1627, #2542, #2173, #2059, #1677, #1316, #2516, #1169)
- `1.7.14`: Build 108, FAQ in der App, Push-Frage im richtigen Moment, Hinweis bei zurückgezogenen Beiträgen (#2449, #1208, #2164)
- `1.7.13`: Build 107, Benachrichtigungen in Stufen und Ruhezeit, Zeremonie je Konto, Installations-Kennung, zusammengelegte Läufe, Liga-Stand, Vereinsmitglied (#2444, #2450, #2470, #2459, #2453, #1267)
- `1.7.12`: Build 106, Turniertag: Cockpit, Spielzeit-Uhr, Hinweis der Turnierleitung (#2393)
- `1.7.11`: Build 105, Liga Teil 2: Gesamtwertung, Trophäen mit Filtern, Embleme, Rankingbanner, Nachmeldung, Hinweis zur Backup-Pause (#2173)
- `1.7.10`: Build 104, Liga in der App: Check-in, Map-Veto live, Matchablauf, Anmeldestatus, Tabelle mit Zonen, Season-Historie, Belohnungen und Zeremonie (#2173)
- `1.7.9`: Build 103, Wunschnummer in der Mitgliedschaft wählen bzw. per Antrag ändern (#2050)
- `1.7.8`: Build 102, Turnierserien mit Turniertagen ohne Ort und Flagge, „Termin folgt“, Einsätze in den Wörtern der Serie (#2024); erste Store-Version nach 1.7.5 (1.7.6 und 1.7.7 nie gebaut)
- `1.7.7`: Build 101, Original-Bilder im Vollbild (#1933), „Daten von …“ (#1964), Fahrer-Anpassungen in der Teamwertung (#2000), Mikro-Bewegung, Fast Lap mit Komma und wischbare Reiter (#1969)
- `1.7.6`: Build 100, Referenzen nachgezogen: Runde mit Läufen und Ergebnis je Runde, Statistik, Team-Liga mit Map-Veto und Map-Statistik, Turnierserien, Sonderregeln, Partner und Komma-Zeiten (#1974)
- `1.7.5`: Build 99, Verein › Erfolge im neuen Design, Saison-Ansicht für Renn- und Team-Ligen, Profil-Referenzen (#1945), News-Filter mit Anzahl und Such-Symbol (#1946), wirksame Check-in-Zeiten und Wartelisten-Platz (#1938, #1941)
- `1.7.4`: Build 98, Galerie-Großansicht über Bildtext und Reiterleiste (#1910), News als Text-Karte mit Sieger und Anmelde-Karte nach dem ersten Absatz (#1912), Profile ohne Nullen und leere Reiter, privates Profil ohne Referenzen und Teams (#1916)
- `1.7.3`: Build 97, „nicht erschienen“ im Lauf vorbelegt und im Baum durchgestrichen (#1840), Abzeichen einzeilig und mit Farbe wie im Web (#1797, #1869), Fast-Lap-Titel ohne Wortbruch und Symbol ohne Überlappung (#1867, #1868), Teilnehmerliste ohne Rohwerte (#1870)
- `1.7.2`: Build 96, „Mein Kalender“ mit eigenen Terminen und persönlichem Kalender-Abo, Eintrag in den Einstellungen und einmaliger Hinweis nach der Anmeldung (#1788)
- `1.7.1`: Build 95, Weiterkommen in vier Modi mit Show-Auslosung als Moment, neue Baum-Namen und „voraussichtlich“ (#1633), Fast-Lap-Versuche und Gäste wie auf der Website (#1585)
- `1.7.0`: Build 94, neue Turnieransicht mit Turnierbaum und Linien, „Dein Weg“, Live, Tabellen und gruppiertem Spielplan, gemischten Runden und Vibration (#1563, #1548, #1168), Fast Lap mit einem Zeit-Parser, Rückfrage bei unplausiblen Zeiten und Hinweis nach der Veröffentlichung (#1584)
- `1.6.1`: Build 93, Anmeldung mit Wiederherstellungscode, MFA abbrechen und Hilfe beim Anmelden (#995, #996), Einwilligungen in der App (#1537), Einlass mit sauberer Kamera und aktuellen Zahlen (#1056, #1063, #1064), Kalender in Wiener Zeit (#1062), Dateien und Medien nur mit Anmeldung vom eigenen Server (#1054, #1057, #1059, #1060)
- `1.6.0`: Build 92, Events als Klammer um ihre Turniere mit „Nur meine“ (#1182, #1189), „Spielst du auch mit?“ nach der Event-Anmeldung (#1184), Kalender mit Heute, Balken, Vereinsterminen und Abo (#1271, #1190), Event-Fotos mit Hinweis und Einsenden (#1185, #1186), Rückblick nach dem Event und Freunde beim Event (#1187, #1188), Löwen-Rang-Rahmen im Profil, in Listen und auf dem Podest (#1457, #1463) mit Aufstiegs-Moment und Haptik (#1456), App-Sperre und Kontowechsel ohne Inhalte des vorigen Kontos (#1052, #1053), Team-Verwaltung nur mit Zwei-Faktor (#1479)
- `1.5.0`: Build 91, Ergebnisse am Handy mit Foto und Bestätigen per Tipp, Problem melden, Aufruf mit Countdown, fünf Benachrichtigungs-Kanäle (#1132–#1140, #1156–#1160, #1370), neue Event-Seite und ein Kalender-Knopf (#1183, #1272, #1273, #1346), Teams mit Wappen, Einladungs-Link und Spieltag, Jahresrückblick (#1191–#1197, #1274, #1347), Verein und Mitgliederbereich (#1024, #1251–#1257, #1332–#1336), Bilder vom Handy, Teilen, Zustände mit Löwe, große Schrift (#1151–#1155, #1231, #1324, #1325)
- `1.4.0`: Build 90, neuer Aufbau mit fünf Tabs, Kopfzeile mit Suche und Glocke, Einstellungen am Zahnrad, Tab Verein, alle Chats in einer Liste, ein Profil (#1143–#1150), Sitzungen bleiben offline (#942), mehrtägige Events (#884), Bewegung (#1100, #1085), Saison-Deko an Karten (#1087–#1094)
- `1.3.0`: Build 89, Links öffnen die App (auch von außen, #921), Passkey ohne Gegenstück am Server (#949), Schneehaube im Dashboard (#729), Neigungssensor für Netz, Spinne, Flocken und Sterne (#667), Einlass per Mitgliedskarte für den Vorstand (#845)
- `1.2.2`: Build 88, mehrere Passkeys: Einladung auch, wenn dieses Handy noch keinen hat, Gerätename im Passkey (#939); dazu am Server jede Schreibweise der App-Herkunft (#938)
- `1.2.1`: Build 87, aus Google Play kommen Updates nur noch über Google Play – kein eigenes Update-Fenster (#926); Release-Skript nur noch offener Test (#925), Versionshinweise an Punktgrenzen (#924)
- `1.2.0`: Build 86, ohne Konto gleich hinein und Passkeys ohne eigenen Knopf, Abstimmung live, Ehrungen und Teilnahmen im Profil, Konten und einmalige Freigabe in „Meine Mitgliedschaft“, Feinschliff der Jahreszeiten; Release-Build mit R8 und ohne Hochkant-Sperre im Manifest (Meilensteine App 1.2.0, Vereinsmodul 1.5, #917, #918, #919)
- `1.1.0`: Build 85, Erfolge in der App (Abzeichen, Zeremonien, Reiter „Erfolge“, Schaukasten), Ostern und Ostereiersuche, Vereinsgeburtstag, Fasching, Discord im Mitgliederbereich, dazu der Inhalt der nie gebauten 1.0.6 (Silvester mit Skia, Winterhimmel, Töne nach Medienlautstärke) (Meilensteine Erfolge II, Jahreszeiten II und III, Discord V und VI, #623, #647)
- `1.0.5`: Build 84, Schnee und Wetter in der App, Weihnachten mit Lichterkette und Gruß, Nikolausstiefel mit Sticker (Meilenstein Jahreszeiten II, #642, #771, #736)
- `1.0.4`: Build 83, Adventkalender und Adventkranz in der App, Halloween-Fundstücke zählen aus der App, Katze wedelt an der Wurzel (Meilenstein Jahreszeiten II, #641, #637, #678)
- `1.0.3`: Build 82, Halloween III – rundes Netz mit Netzbau, Fledermäuse zum Antippen, Mini-Friedhof mit Geistern, Spinne lässt los (Meilenstein Jahreszeiten I, #665)
- `1.0.2`: Build 81, Halloween-Feinschliff – dezent und detailreich, Netzbau, je Screen anders, Gruß als Karte (Meilenstein Jahreszeiten I, #655)
- `1.0.1`: Build 80, saisonale Deko mit Halloween – Spinnweben, Fledermäuse, Kürbislaterne, Schalter unter Mehr → Darstellung (Meilenstein Jahreszeiten I, #636)
- `1.0.0`: Build 79, erste Play-Store-Version – Updates über Google Play, kein eigener Installer mehr (Meilenstein App 1.0.0, #593, #592)
- `0.18.0-beta`: Build 78, Sticker und GIFs der Tastatur im Chat, Versammlungen und Abstimmungen, Konten verknüpfen (Meilenstein App 0.9.0-beta, #239)
- `0.17.0-beta`: Build 77, Updates je nach Herkunft – Play-Installationen bekommen Googles Update-Dialog, Server-APK nur für Sideload (Meilenstein App 1.0.0, #421)
- `0.16.0-beta`: Build 76, kostenpflichtige Events in der App, Teilnehmer für Verwaltung und Vorstand, Melden und Blockieren (Meilenstein App 1.0.0, #396, #397, #414)
- `0.15.0-beta`: Build 75, „Konto löschen“ in der App (Google-Play-Pflicht vor dem geschlossenen Test, #390)
- `0.14.1-beta`: Build 74, Auszeichnungen im eigenen Reiter statt unter Referenzen (#230 Nachtrag); erster Build, der auch als App-Bundle (AAB) für den internen Test in der Play Console gebaut wird
- `0.14.0-beta`: Build 73, Auszeichnungen – Gewinnerbanner und Trophäen im Profil (Meilenstein Auszeichnungen und Marke, #230)
- `0.13.0-beta`: Build 72, Absturzberichte über Firebase Crashlytics (Meilenstein App 1.0.0, #219 Teil 2)
- `0.12.0-beta`: Build 71, Passkey-Anmeldung in der App mit dem Passkey der Website (Meilenstein App 1.0.0, #217 Stufe 2)
- `0.11.0-beta`: Build 70, Meine Rechnungen für alle mit Quelle und Filtern (Meilenstein Abrechnung I)
- `0.10.0-beta`: Build 69, App-Sperre mit Fingerabdruck, Gesicht oder Gerätesperre, Bilder in passender Größe, Release-Skript mit `--aab` (Meilenstein App 1.0.0, Teil 1)
- `0.9.1-beta`: Build 68, Logo, Maskottchen und Vereinsname aus den Einstellungen (Meilenstein Auszeichnungen und Marke)
- `0.9.0-beta`: Build 67, Freunde in der App, Laufbanner oben über den Tabs (Meilenstein App 0.9.0-beta)
- `0.8.0-beta`: Build 66, Kalender mit „In meinen Kalender“, Galerie in der App, Startgeld-Haken (Meilenstein App 0.8.0-beta)
- `0.7.0-beta`: Build 65, Mitgliederbereich in der App – Mitgliedschaft, Belege, Dokumente, Intern-Kennzeichen, Mitgliedskarte mit QR (Meilenstein App: Mitgliederbereich)
- `0.6.0-beta`: Build 64, Erfolge mit Symbolen, Fortschritt und Freischalt-Moment, sanfte Übergänge (Meilenstein App 0.6.0-beta)
- `0.5.0-beta`: Build 63, Was ist neu, Update aus der App, In-App-Banner gebündelt, Nickname weg (Meilenstein App 0.5.0-beta)
- `0.4.1-beta`: Build 62, Chat-Bilder in der App über den API-Client, HTTP-Status in der Kachel (Meilenstein App 0.4.1-beta)
- `0.4.0-beta`: Build 61, Seiten aufräumen II – Events-Tab, Mehr, eigene Seiten, Sponsoren, Startseite (Meilenstein App 0.4.0-beta)
- `0.3.1-beta`: Build 60, nur Fehler aus dem Test von Build 59 (Meilenstein App 0.3.1-beta)
- `0.3.0-beta`: Build 59, Startseite, Profil, Mehr und Teams aufgeräumt (Block 14.4)
- `0.2.1-beta`: Build 58, Tastatur-Fehler im Chat und Texte (Block 14.3)
- `0.2.0-beta`: Build 57, erste Version im neuen Schema

Vor dem Neustart bei 0.x galt ein Schema mit Zähler (`-beta.N`, `-alpha.N`). Diese Versionen sind historisch:

```text
2.0.0-beta.2
2.0.0-beta.1
1.5.0-beta.9
1.5.0-beta.8
1.5.0-beta.7
1.5.0-beta.6
1.5.0-beta.5
1.5.0-beta.4
1.5.0-beta.3
1.5.0-beta.2
1.5.0-beta.1
1.0.0-beta.13
1.0.0-beta.12
1.0.0-beta.11
1.0.0-beta.10
1.0.0-beta.9
1.0.0-beta.8
1.0.0-beta.7
1.0.0-beta.6
1.0.0-beta.5
1.0.0-beta.4
1.0.0-beta.3
1.0.0-beta.2
1.0.0-beta.1
0.12.0-beta.3
0.12.0-beta.2
0.12.0-beta.1
0.11.0-alpha.2
0.11.0-alpha.1
0.10.0-alpha.1
0.9.0-alpha.1
0.8.0-alpha.1
0.7.0-alpha.1
0.6.0-alpha.1
0.5.0-alpha.1
0.4.0-alpha.1
0.3.0-alpha.1
0.2.0-alpha.1
0.1.1-alpha.1
0.1.0-alpha.14
0.1.0-alpha.13
0.1.0-alpha.12
0.1.0-alpha.11
0.1.0-alpha.10
0.1.0-alpha.9
0.1.0-alpha.8
0.1.0-alpha.7
0.1.0-alpha.6
0.1.0-alpha.5
0.1.0-alpha.4
0.1.0-alpha.3
0.1.0-alpha.2
0.1.0-alpha.1
```

Die alte 0.x-Alpha-Reihe endete bei `0.12.0-beta.3`. Mit dem neuen Schema geht es bei `0.2.0-beta` weiter; die Tags unterscheiden sich durch den Build (`-build57`), deshalb gibt es keinen Konflikt.
