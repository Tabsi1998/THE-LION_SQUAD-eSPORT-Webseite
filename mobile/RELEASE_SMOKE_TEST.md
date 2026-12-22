# LionsAPP Beta Smoke-Test

Version: `2.0.0-beta.1`
Android build: `55`
Channel: `beta`

## GitHub Actions Build

1. GitHub Repository öffnen.
2. `Actions` -> `Mobile APK Release` öffnen.
3. `Run workflow` starten.
4. `channel` auf `beta` setzen.
5. Nach erfolgreichem Lauf das APK-Artefakt herunterladen.

Der Workflow muss vor dem Build `Prepared mobile/google-services.json for Android Firebase/FCM push config.` ausgeben. Falls stattdessen `Missing GOOGLE_SERVICES_JSON_BASE64` erscheint, fehlt das Firebase-Secret für Android-Push.

Erwarteter APK-Name:

```text
LionsAPP-BETA-v2.0.0-build55-<commit>.apk
```

## Handy-Matrix

- Samsung Galaxy S26 Ultra, aktuelle One UI, Samsung Keyboard.
- Kompaktes Android-Gerät mit Gboard.
- Android 13 oder neuer mit frischer Installation: Benachrichtigungsberechtigung muss abgefragt und erlaubt werden.
- Ein Gerät mit älterem Android, falls verfügbar, für Sideload- und Layout-Prüfung.

## Installationscheck

- APK auf echtem Android-Gerät installieren.
- App startet ohne Crash.
- Erster Start ohne Konto (#918): die App öffnet gleich die Startseite, kein Anmeldebildschirm. Nach
  etwa 12 Sekunden kommt einmal „Schön, dass du da bist!“ – „Später“ schließt ihn, nach einem
  Neustart kommt er nicht wieder.
- Als Gast: „Mehr“ zeigt oben „Anmelden oder registrieren“ und keinen Block „Konto“; der Tab „Profil“
  zeigt „Anmelden“ und „Konto erstellen“; ein Turnier zeigt „Anmelden oder registrieren“.
- Login mit Testkonto über „Mehr“ funktioniert und führt zurück, woher man kam (etwa zum Turnier).
- Passkey (#919): nach der Passwort-Anmeldung einmal „Nächstes Mal nur mit Fingerabdruck?“ –
  „Passkey anlegen“ fragt nur den Fingerabdruck. Abmelden, „Anmelden“ öffnen: das Gerät bietet den
  Passkey von selbst an. Unter Profil → Einstellungen → Passkeys steht er und lässt sich mit dem
  Passwort entfernen.
- Keine unerwartete Play-Protect- oder Debug-Signatur-Warnung außer normale Sideload-Hinweise.

## Pflicht-Screens

- Home/Dashboard: Termine, Quick-Actions, Jahreswertung, Live-Streams und News sichtbar.
- Events-Tab: Events, Turniere und Fast-Laps laden.
- Direktnachricht: Eingabefeld bleibt sichtbar, während die Tastatur geöffnet ist.
- Teamchat: Verlauf ist scrollbar, Eingabefeld bleibt sichtbar.
- Match-Hub: lokales Staff-only Match zeigt keine Spieler-Ergebnis-/Terminbuttons.
- Match-Hub: Online-Match zeigt Spieler-Report und Konflikthinweise korrekt.
- Fast-Lap Detail: Streckenbild oder sauberer Fallback sichtbar.
- News Detail: eingebettete Turniere/Events/Fast-Laps erscheinen als Karten.
- Jahreswertung: echte Rangliste, Quellen und Profilpunkt-Trennung sichtbar.
- Profil: kompakte Actions, Tabs, Referenzen und Logout wirken sauber.
- Offline-Test: App kurz offline nehmen; Dashboard/Event-Hub/News zeigen gespeicherte Daten mit Offline-Hinweis.

## Push-Pflichttest

- App öffnen, anmelden und Android-Berechtigung für Benachrichtigungen erlauben.
- Website öffnen: `Admin` -> `Push-Monitoring`.
- Eigenen Benutzer auswählen und `Test senden`.
- Benachrichtigung muss im Android-Benachrichtigungsfeld erscheinen, inklusive App-Icon, Titel und Umlauten wie `Ä`, `Ö`, `Ü`.
- App in den Hintergrund legen und erneut testen.
- App komplett aus der Übersicht schließen und erneut testen.
- Danach in `Admin` -> `Push-Monitoring` `Receipts prüfen` ausführen: Ticket/Receipt dürfen keinen Fehler zeigen.

Hinweis: Wenn Android eine App per Systemeinstellung "Stopp erzwingen" beendet, blockiert Android Push-Zustellung bis zum nächsten manuellen Start. Das ist Betriebssystemverhalten und kein App-Fehler.

## App-Links (#1018)

Nur mit der signierten Release-APK oder der Play-Fassung prüfen, nie mit einem Debug-Build. Ein Debug-Build
hat ein anderes Zertifikat, Android verifiziert dann keine Domain.

**Domainverifikation**

- Vorher von außen: `https://lionsquad.at/.well-known/assetlinks.json` und
  `https://www.lionsquad.at/.well-known/assetlinks.json` antworten beide mit **200** und JSON, ohne
  Weiterleitung. Android folgt bei der Prüfung keiner Weiterleitung; bis Android 11 fällt sonst die
  Prüfung für beide Domains durch (#1018).
- Zertifikat der installierten Fassung: `apksigner verify --print-certs <apk>` (Release-APK) oder
  Play Console → App-Integrität → App-Signaturschlüssel (Play-Fassung). Der SHA-256 muss in
  `frontend/public/.well-known/assetlinks.json` stehen.
- Am Gerät: `adb shell pm verify-app-links --re-verify at.lionsquad.app`, kurz warten, dann
  `adb shell pm get-app-links at.lionsquad.app`. Erwartet: `lionsquad.at: verified` und
  `www.lionsquad.at: verified`. Ins Protokoll nur diese Zeilen und den öffentlichen Fingerprint – keine
  Gerätekennungen, keine Konten.

**Übergänge** – Link jeweils aus Chrome und aus einem Messenger antippen (oder
`adb shell am start -a android.intent.action.VIEW -d "<adresse>"`):

- Kaltstart (App beendet), Warmstart (App im Hintergrund) und mit App-Sperre: nach dem Entsperren
  steht der Ziel-Screen da, nicht die Startseite.
- Als Gast ein privates Ziel (etwa `/mein-bereich/rechnungen`): erst Anmelden, danach das Ziel. Beim
  ersten Start zuerst die Einwilligung, danach das Ziel.
- Ziele: News, Event, Team, Match, Profil (`/u/<name>`), Rechnungen. Danach „Zurück“: führt in
  die App (Liste oder Start), nicht in eine leere Seite und nicht aus der App heraus.
- Keine Schleife: eine Adresse ohne App-Screen (etwa `/about`) öffnet den Browser und bleibt dort;
  eine fremde Domain öffnet die App nicht. Kein Hin und Her zwischen App und Browser.

## Admin-Smoke

- `Admin` -> `Dashboard`: Push-Monitoring und Client-Logs zeigen sinnvolle Zahlen.
- `Admin` -> `Push-Monitoring`: Benutzerliste, Token-Karten auf Handybreite und Receipt-Prüfung funktionieren.
- `Admin` -> `Client-Logs`: Filter nach Status/Priorität funktionieren, gruppierte Wiederholungen werden als `xN` angezeigt.
- Mobile Browseransicht der Admin-Seiten prüfen: keine unlesbaren Tabellen ohne Karten-/Scroll-Fallback.

## Release-Entscheidung

Tag erst setzen, wenn:

- GitHub Actions Build erfolgreich ist.
- APK installiert und Smoke-Test bestanden ist.
- Push mit geschlossener App auf mindestens zwei echten Geräten geprüft wurde.
- Signatur- und SHA-256-Dateien im Artefakt vorhanden sind.

Danach optional:

```text
git tag mobile-v2.0.0-beta.1-build55
git push origin mobile-v2.0.0-beta.1-build55
```
