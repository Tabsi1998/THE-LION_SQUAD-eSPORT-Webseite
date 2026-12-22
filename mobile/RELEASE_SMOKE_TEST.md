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

## Admin-Smoke

- `Admin` -> `Dashboard`: Push-Monitoring und Client-Logs zeigen sinnvolle Zahlen.
- `Admin` -> `Push-Monitoring`: Benutzerliste, Token-Karten auf Handybreite und Receipt-Prüfung funktionieren.
- `Admin` -> `Client-Logs`: Filter nach Status/Priorität funktionieren, gruppierte Wiederholungen werden als `xN` angezeigt.
- Mobile Browseransicht der Admin-Seiten prüfen: keine unlesbaren Tabellen ohne Karten-/Scroll-Fallback.

## Einlass-Abnahme (Vorstand, #1020)

Nur mit einer Testversammlung im Vereinsmodul und der signierten APK, nie bei einer echten Versammlung. In Belegen
(Screenshots, Notizen) QR-Codes und Namen schwärzen.

- Kamerarecht: erste Frage erlauben; einmal ablehnen („Kamera erlauben“ fragt erneut); zweimal ablehnen
  (Hinweis auf die Android-Einstellungen, kein Knopf); in den Einstellungen erlauben bzw. entziehen und zurück in die
  App – der Scanner geht an bzw. aus, ohne Neustart.
- Kameraausfall (Kamera in einer anderen App offen): „Die Kamera startet nicht“ steht da, die Mitgliedsnummer
  lässt weiter ein, „Kamera neu starten“ versucht es erneut. App in den Hintergrund und zurück oder ein anderer Tab
  und zurück versucht es ebenfalls neu.
- Langsames Netz (gedrosselt über die Android-Entwickleroptionen oder einen Proxy mit Verzögerung, nicht den
  Flugmodus – der lässt die Anfrage nur scheitern): denselben und danach einen anderen QR-Code
  schnell hintereinander zeigen – in der Sitzung in Dolibarr steht je Person genau ein Einlass, kein doppelter.
- Abgelaufene oder ungültige Karte (rot mit Grund), zweiter Scan derselben Karte („Schon da“, gelb), Rücknahme mit
  Grund und danach erneuter Scan.
- App in den Hintergrund, anderer Tab, App-Sperre und Abmelden während der Scanner läuft: die Kamera geht aus
  (Android-Kamera-Hinweis in der Statusleiste verschwindet), danach kommt kein Einlass mehr an.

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
