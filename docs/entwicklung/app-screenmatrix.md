# Screenmatrix der LionsAPP (#1021)

Welche Screens die App hat, in welchen Varianten sie erscheinen und auf welchen Geräten sie geprüft werden. Was Jest
schon prüft, steht unten. Was nur ein Emulator oder ein Handy zeigt, kommt mit Bildern aus dem Rundgang dazu.
Das ist eine geplante Abnahme. Sie sagt nicht, dass alle Screens fehlerhaft oder schon vollständig geprüft sind.
Gefundene Fehler kommen in eigene Issues, die in der Spalte „Ergebnis“ verlinkt werden. Daraus folgt kein großer
Umbau des Designs.

## Was automatisch geprüft wird

| Prüfung | Wo | Was |
| --- | --- | --- |
| Schrift 1,5 und 2 | `mobile/src/a11y/screens.a11y.test.tsx` | jeder registrierte Tab- und Detail-Screen mit langen Namen und Listen: Namen für Knöpfe und Reiter, Tippflächen ab 48 Punkten, Schrift wächst mit, Namen werden nicht auf eine Zeile gekürzt |
| SafeArea | `mobile/src/components/Screen.test.tsx` | Abstand zu Statusleiste, Kerbe und Gestenleiste; unter einer Kopfzeile kein zweiter Abstand |
| Galerie | `mobile/src/screens/main/GalleryViewerScreen.test.tsx` | Bildrahmen aus der gemessenen Fläche: er endet über dem Bildtext, nicht am Fensterrand (MR09). Drehen und Zoom zeigt nur das Gerät |
| Inventar | `mobile/src/navigation/screenMatrix.test.ts` | jeder registrierte Screen steht unten in der Tabelle |

Jest rendert ohne echtes Layout. Abgeschnittene Texte, verdeckte Knöpfe und die Tastatur zeigt nur der Rundgang.

## Rundgang im Emulator

`mobile/e2e/screenmatrix.yaml` nimmt Bilder auf: erster Start, Gast-Home, Anmelden, „Hilfe beim
Anmelden“ und Registrieren mit offener Tastatur, dann die fünf Tabs als Mitglied, jeweils oben und nach dem Scrollen.
`scripts/app_screenmatrix_android.sh` spielt den Rundgang je Profil einmal durch. Schrift, Drehung, Kerbe und
Gestenleiste stellt es danach so ein wie vorher, Größe und Dichte auf Standard. Der Aufbau ist derselbe wie beim App-Flow in der
[Abnahme lokal](abnahme-lokal.md): Abnahme-Stand, Emulator, Debug-Build, Metro. Nie gegen Produktion.

```bash
bash scripts/app_screenmatrix_android.sh                                  # alle Profile
APP_MATRIX_PROFILES="klein-320 schrift-2" bash scripts/app_screenmatrix_android.sh
```

| Profil | Einstellung |
| --- | --- |
| `klein-320` | 320 dp breit (720 × 1280 px, Dichte 360) |
| `telefon-360` | 360 dp breit (1080 × 2280 px, Dichte 480) |
| `tablet` | 800 dp breit (1600 × 2560 px, Dichte 320) |
| `quer` | 360 dp, quer gedreht |
| `schrift-1_5`, `schrift-2` | 360 dp, Schrift 1,5- bzw. 2-fach |
| `kerbe-gesten` | 360 dp, hohe Kerbe und Gestenleiste (wenn der Emulator das kann) |

Bilder und `geraet.txt` (Gerät, Android-Version, App-Version, Stand) liegen in
`.local-testing/abnahme/app-screenmatrix/`. Die Bilder kommen nicht ins Repository, denn sie können Namen zeigen.
Im Ergebnis stehen nur Profil, Gerät und der Befund.

Das Passwort des Test-Mitglieds geht als Parameter an Maestro und ist deshalb in der Prozessliste und im
Protokoll unter `.local-testing/` lesbar. Nimm dafür nur das lokale Abnahme-Konto, nie ein echtes.
Lässt sich ein Profil nicht einstellen, bricht es mit Meldung ab und zählt als nicht durchgelaufen.

Von Hand, weil Maestro das nicht abdeckt: TalkBack (Lesereihenfolge und Namen), Detail-Screens mit langen, leeren
und fehlerhaften Daten, Flugmodus. Die Punkte für echte Geräte stehen auf der [Geräte-Prüfliste](geraete-pruefliste.md).

## Vertiefungen

- **MR01 Anmelden:** Anmelden, Registrieren und „Hilfe beim Anmelden“ scrollen. Unter Android hielt die Fläche keinen
  Abstand zur Tastatur, weil das randlose Fenster nicht kleiner wird (aus dem Code gelesen, am Gerät noch nicht
  gezeigt). Seit #1021 ist es dieselbe Tastatur-Behandlung wie im Chat (`react-native-keyboard-controller`). Ob das
  Verdecken vorher wirklich auftrat und nachher weg ist, zeigt erst der Rundgang mit `klein-320`. Zu prüfen: 320 und 360 dp und quer mit offener Tastatur, Schrift
  1,5 und 2, TalkBack und Wiederherstellungscode. Alle Felder, „Anmelden“, „Wiederherstellen“ und „Registrieren“
  müssen erreichbar bleiben.
- **MR09 Galerie:** Hochformat und quer, Tablet und Foldable, Kerbe und Gestenleiste. Das Bild darf nicht
  abgeschnitten sein, Steuerung, Beschriftung und Teilen müssen erreichbar bleiben. Nach dem Drehen muss dasselbe
  Bild stehen. Zoomen, Verschieben und Blättern dürfen sich nicht stören.

## Inventar

Zugang laut Code: **alle** = auch als Gast, **Konto** = angemeldet, **Mitglied** = Vereinsmitglied, **Recht** = mit
Recht oder Rolle (Turnierleitung, Einlass, Dienstplan). Gäste sehen auf Seiten mit Konto einen Hinweis zum Anmelden.
„Ergebnis“ ist offen, bis der Rundgang mit Build, Android-Version und Gerät eingetragen ist. Stand 23.12.2026: Der
Rundgang ist vorbereitet, aber noch nicht gelaufen – die Umgebung, in der Inventar und Werkzeug entstanden, hat
keinen Emulator. Issue #1021 bleibt offen, bis die Ergebnisse hier stehen.

### Vor dem Start und Anmelden

| Screen | Titel | Zugang | Varianten | Ergebnis |
| --- | --- | --- | --- | --- |
| `Boot` | – | alle | Laden | offen |
| `Lock` | – | Konto | App-Sperre an | offen |
| `Consent` | – | Konto | neue Bedingungen | offen |
| `Login` | Anmelden | alle | Passwort, Passkey, Zwei-Faktor, Wiederherstellungscode, Fehler | offen |
| `Register` | Registrieren | alle | Fehler, Regeln für Namen und Passwort | offen |
| `LoginHelp` | Hilfe beim Anmelden | alle | Passwort vergessen, Bestätigungs-Mail | offen |

### Tabs

| Screen | Titel | Zugang | Varianten | Ergebnis |
| --- | --- | --- | --- | --- |
| `Dashboard` | Home | alle | Gast, Mitglied, leer, offline | offen |
| `TournamentList` | Events | alle | Suche, Filter, leer | offen |
| `CommunityHub` | Community | alle | Gast, ungelesene Chats | offen |
| `VereinHub` | Verein | alle | Gast, Mitglied, Saison-Deko | offen |
| `MeinBereich` | Einstellungen | alle | Gast, Konto, Mitglied, Suche | offen |

### Unterseiten (in jedem Tab-Stapel)

| Screen | Titel | Zugang | Varianten | Ergebnis |
| --- | --- | --- | --- | --- |
| `TournamentDetail` | Turnier | alle | Gast, angemeldet, Warteliste, Turnierbaum | offen |
| `EventDetail` | Event | alle | Gast, angemeldet, Tickets beim Veranstalter | offen |
| `EventDuty` | Mein Dienst | Recht | Dienstplan, Änderung wünschen | offen |
| `FastLapDetail` | Fast Lap | alle | Gast, Mitglied, lange Bestenliste | offen |
| `MatchDetail` | Match | alle | Zuschauer, Spieler, Liga, Streitfall | offen |
| `TournamentLead` | Turnierleitung | Recht | Cockpit, Check-in, Stationen | offen |
| `StationCheckin` | Antreten | Konto | Gast, angetreten, alle da, falscher Code | offen |
| `TournamentChat` | Turnier-Chat | Konto | Tastatur, lange Nachrichten | offen |
| `TeamDetail` | Team | alle | Gast, Mitglied des Teams, Leitung | offen |
| `TeamChat` | Team-Chat | Konto | Tastatur, lange Nachrichten | offen |
| `PublicProfile` | Profil | alle | langer Name, versteckt | offen |
| `DirectThread` | Chat | Konto | Tastatur, Bilder | offen |
| `NewsList` | News | alle | leer, viele | offen |
| `NewsDetail` | News | alle | langer Titel, zurückgezogen | offen |
| `Gallery` | Galerie | alle | leer, viele Alben | offen |
| `GalleryAlbum` | Album | alle | leer, viele Bilder | offen |
| `GalleryViewer` | Galerie | alle | Bild, Video, Einbettung, quer (MR09) | offen |
| `Notifications` | Benachrichtigungen | Konto | leer, viele | offen |
| `Search` | – | alle | ohne Treffer, Tastatur | offen |
| `SeasonPass` | Jahreswertung | alle | leer, lange Liste | offen |
| `AchievementShowcase` | Erfolge | alle | Gast, eigene, fremde | offen |
| `AdventCalendar` | Adventkalender | alle | Gast, geöffnete Türchen | offen |
| `EasterHunt` | Ostereiersuche | alle | Gast, gefunden | offen |
| `MyInvoices` | Meine Rechnungen | Mitglied | leer, viele | offen |
| `MyPrizes` | Meine Gewinne | Konto | leer | offen |
| `MyLeagues` | Meine Ligen | Konto | leer, Ladefehler, mehrere Ligen, Tablet zweispaltig | offen |
| `MyRequests` | Meine Anfragen | Konto | leer, Ladefehler, langer Verlauf | offen |
| `MyMembership` | Meine Mitgliedschaft | Mitglied | aktiv, beendet | offen |
| `MemberDocuments` | Dokumente | Mitglied | leer | offen |
| `MyDocuments` | Deine Unterlagen | Mitglied | leer | offen |
| `MemberMeetings` | Versammlungen | Mitglied | leer, offene Abstimmung | offen |
| `MemberHelperShifts` | Helferdienste | Mitglied | leer, Vorstand | offen |
| `MemberCard` | Mitgliedskarte | Mitglied | offline, Google Wallet | offen |
| `Admission` | Einlass | Recht | Kamera, Fehler | offen |
| `InfoCenter` | Verein | alle | Mitglied | offen |
| `ReferenceSeason` | Saison | alle | lange Titel | offen |
| `ReferenceRound` | Runde | alle | lange Titel | offen |
| `LeagueOverall` | Gesamtwertung | alle | lange Tabelle | offen |
| `LeagueApply` | Anmelden | Konto | Gast, vier Schritte | offen |
| `ClubAbout` | Über uns | alle | Mitglied | offen |
| `YearReview` | Dein Jahr | Konto | leeres Jahr | offen |
| `OwnProfile` | Mein Profil | Konto | Gast, Mitglied | offen |
| `MeinBereichGruppe` | Gruppe aus Einstellungen | Konto | Gast, je Gruppe | offen |
| `ProfileEdit` | Profil bearbeiten | Konto | Tastatur, Fehler | offen |
| `CalendarSubscription` | Mein Kalender-Abo | Konto | Gast | offen |
| `Faq` | FAQ | alle | Suche ohne Treffer | offen |

Neue Screens kommen in diese Tabelle. Der Test `screenMatrix.test.ts` schlägt sonst fehl.
