# LionsAPP – Datenschutz-Angaben für App Store und Google Play

Vorschlag zum Eintragen in App Store Connect („App-Datenschutz“) und in der Play Console („Datensicherheit“).
Grundlage: `expo.ios.privacyManifests` in `mobile/app.json` (daraus entsteht `PrivacyInfo.xcprivacy`), die
Berechtigungen der Plugins und der Abschnitt „LionsAPP“ der Datenschutzerklärung `https://lionsquad.at/privacy`.
**Die Angaben im Store müssen zum Datenschutz-Manifest passen** – ändert sich eins, das andere mitziehen.

Stand 16.12.2026, App 1.8.0. Abgleich mit dem Plattform-Entwickler: erledigt (siehe „Abgleich“ unten).

## Grundsätze (gelten für beide Stores)

- **Kein Tracking:** keine Werbung, keine Werbe-ID, kein Datenaustausch mit Datenhändlern (`NSPrivacyTracking: false`).
- **Alles nur für App-Funktionen:** Konto, Turniere, Chat, Mitgliederbereich, Benachrichtigungen, Stabilität.
  Keine Auswertung des Nutzungsverhaltens, keine Personalisierung, kein Marketing. Einzige „Analyse“: Diagnosedaten
  der Firebase-SDKs zur Stabilität, ohne Nutzerbezug (siehe Abgleich Punkt 2).
- **Übertragung verschlüsselt** (HTTPS, `NSAllowsArbitraryLoads: false`).
- **Löschen:** in der App unter Mein Bereich → Datenschutz → „Konto löschen“, auf der Website unter Mein Bereich → Datenschutz; Datenexport auf der Website unter Einstellungen → Datenschutz.
- **Bleibt auf dem Gerät:** Fingerabdruck und Face ID (App-Sperre, Passkey), Kalender (die App schreibt nur
  beim Antippen „In meinen Kalender“, liest nie), Kamera (liest nur den QR-Code der Mitgliedskarte am Einlass,
  speichert kein Bild), Bewegungssensor (Deko der Jahreszeiten).
- **Fehlerprotokoll an den Vereinsserver** (`mobileLog.ts`) ist im Release-Build aus (`extra.clientLogging: false`)
  und zählt daher nicht.

## Apple: App-Datenschutz (App Store Connect)

Frage „Erfassen Sie oder Drittanbieter Daten von dieser App?“ → **Ja**.

| Kategorie | Datentyp | Mit Identität verknüpft | Tracking | Zweck |
| --- | --- | --- | --- | --- |
| Kontaktinformationen | Name | ja | nein | App-Funktionalität |
| Kontaktinformationen | E-Mail-Adresse | ja | nein | App-Funktionalität |
| Kontaktinformationen | Telefonnummer | ja | nein | App-Funktionalität (Vereinsakte, freiwillig) |
| Kontaktinformationen | Anschrift | ja | nein | App-Funktionalität (Vereinsakte der Mitglieder) |
| Benutzerinhalte | E-Mails oder Textnachrichten | ja | nein | App-Funktionalität (Team-, Turnier-, Direkt-Chat) |
| Benutzerinhalte | Fotos oder Videos | ja | nein | App-Funktionalität (nur selbst hochgeladene) |
| Benutzerinhalte | Andere Benutzerinhalte | ja | nein | App-Funktionalität (Profil, Anmeldungen, Abstimmungen) |
| Sonstige Daten | Sonstige Datentypen | ja | nein | App-Funktionalität (Geburtsdatum der Vereinsakte, siehe Abgleich Punkt 1) |
| Kennungen | Benutzer-ID | ja | nein | App-Funktionalität |
| Kennungen | Geräte-ID | ja | nein | App-Funktionalität (Push-Token) |
| Diagnose | Absturzdaten | **nein** | nein | App-Funktionalität (Firebase Crashlytics, ohne Nutzerkennung) |
| Diagnose | Andere Diagnosedaten | **nein** | nein | Analyse (kommt aus den Firebase-SDKs, siehe Abgleich Punkt 2) |

**Nicht erfasst:** Gesundheit und Fitness, Finanzinfos (Beitragsstand und Belege kommen vom Server, die App
erfasst keine Zahlungsdaten), Standort, sensible Daten, Kontakte, Browserverlauf, Suchverlauf,
**Nutzungsdaten** (keine Produktinteraktion, keine Werbedaten), Kaufverlauf, Leistungsdaten, Umgebungsscan,
Körper.

Datenschutzerklärung-URL: `https://lionsquad.at/privacy`.

## Google Play: Datensicherheit (Play Console)

- Erfasst oder teilt die App Nutzerdaten? **Ja**
- Werden alle Daten bei der Übertragung verschlüsselt? **Ja**
- Können Nutzer das Löschen ihrer Daten beantragen? **Ja** (in der App und auf der Website; Web-Link zur Löschung:
  `https://lionsquad.at/faq/datenschutz-und-konto`)

| Datentyp (Google) | Erfasst | Geteilt | Optional | Zweck |
| --- | --- | --- | --- | --- |
| Persönliche Infos → Name | ja | nein | nein | App-Funktionen, Kontoverwaltung |
| Persönliche Infos → E-Mail-Adresse | ja | nein | nein | App-Funktionen, Kontoverwaltung |
| Persönliche Infos → Nutzer-IDs | ja | nein | nein | App-Funktionen, Kontoverwaltung |
| Persönliche Infos → Telefonnummer | ja | nein | ja | App-Funktionen (Vereinsakte) |
| Persönliche Infos → Adresse | ja | nein | ja | App-Funktionen (Vereinsakte) |
| Persönliche Infos → Sonstige Infos | ja | nein | ja | App-Funktionen (Geburtsdatum der Vereinsakte, siehe Abgleich Punkt 1) |
| Nachrichten → Andere In-App-Nachrichten | ja | nein | ja | App-Funktionen |
| Fotos und Videos → Fotos, Videos | ja | nein | ja | App-Funktionen (nur selbst hochgeladene) |
| App-Aktivitäten → Andere nutzergenerierte Inhalte | ja | nein | ja | App-Funktionen |
| App-Infos und -Leistung → Absturzprotokolle | ja | nein | nein | Analyse der Stabilität (Crashlytics) |
| App-Infos und -Leistung → Diagnose | ja | nein | nein | Analyse der Stabilität (Geräte- und Sitzungsdaten von Crashlytics) |
| Geräte- oder andere IDs | ja | nein | nein | App-Funktionen (Push-Token über Firebase Cloud Messaging), Analyse (Installations-ID von Crashlytics) |

„Geteilt: nein“, weil Google (Firebase Cloud Messaging, Crashlytics) als Dienstleister im Auftrag des Vereins
arbeitet – das zählt laut Google nicht als Teilen.

**Nicht erfasst:** Standort, Finanzinfos, Gesundheit und Fitness, E-Mails, SMS, Audio, Dateien und Dokumente
(Belege und Dokumente lädt die App nur vom Server herunter), Kalender (nur schreibend, siehe oben), Kontakte,
Web-Browsing, App-Interaktionen, Suchverlauf, installierte Apps, sonstige App-Leistungsdaten.

Die Tabelle in [`docs/PLAY_STORE.md`](../../docs/PLAY_STORE.md) („Datensicherheit“) nennt seit #3109 auch Telefonnummer,
Adresse und Geburtsdatum; bei Abweichungen gilt diese Datei.

## Abgleich mit dem Plattform-Entwickler (16.12.2026)

1. **Telefonnummer und Anschrift:** stehen im Datenschutz-Manifest; Mitglieder ändern sie im Mitgliederbereich
   (`MyMembershipScreen`, Felder der Vereinsakte) – bleiben drin.
   **Geburtsdatum: in beiden Stores angeben** (Entscheidung 16.12.2026, #3109). Die App schickt es heute nicht an
   den Server – Mitgliederbereich und Profil zeigen es nur an, ändern kann es nur der Vorstand bzw. die Website,
   „Freunde beim Event“ rechnet damit auf dem Gerät. Angegeben wird es trotzdem, weil es zur Vereinsakte gehört, die
   App es anzeigt und eine spätere Eingabe in der App dann nichts mehr übersieht: Apple „Sonstige Daten“, Google
   „Persönliche Infos → Sonstige Infos“, im Manifest `NSPrivacyCollectedDataTypeOtherDataTypes` (verknüpft, kein
   Tracking, App-Funktionalität). Das Manifest wirkt erst mit dem nächsten iOS-Build.
2. **Firebase-SDKs:** Die App nutzt nur `@react-native-firebase/app` und `crashlytics`; Push läuft auf iOS über
   APNs (kein Firebase Messaging im iOS-Build). Die Manifeste der mitgelieferten SDKs (firebase-ios-sdk,
   GoogleDataTransport, Stand `main`) melden:
   - Crashlytics: Absturzdaten, nicht verknüpft, App-Funktionalität – steht schon im App-Manifest.
   - Firebase Installations und GoogleDataTransport: **Andere Diagnosedaten**, nicht verknüpft, kein Tracking,
     Zweck Analyse – deshalb die neue Zeile bei Apple. Ins App-Manifest muss sie nicht, Xcode führt die
     SDK-Manifeste beim Build zusammen.
   - Bei Google (Firebase-Seite „Play data disclosure“): Crashlytics und Firebase Sessions erfassen Geräte- und
     Sitzungsdaten sowie eine Installations-ID – deshalb „Diagnose“ und der Zusatz bei „Geräte- oder andere IDs“.
   Nach dem ersten EAS-Build für den App Store den Datenschutzbericht in Xcode („Generate Privacy Report“) gegen
   diese Liste halten; weicht er ab, gilt der Bericht.
3. **Absturzdaten „nicht verknüpft“:** `crashReports.ts` setzt keine Benutzer-ID (geprüft 16.12.) – muss so bleiben.
   Wer später `setUserId` oder Attribute mit Nutzerbezug ergänzt, muss die Zeile auf „verknüpft“ ändern.
4. **Web-Link zur Kontolöschung:** `/einstellungen/konto` leitet ohne Anmeldung zum Login – das reicht Google
   nicht. Stattdessen die öffentliche Hilfeseite `https://lionsquad.at/faq/datenschutz-und-konto` verlinken: ohne
   Anmeldung erreichbar, nennt die Schritte zum Löschen und was danach bleibt (Ergebnisse ohne Namen).
