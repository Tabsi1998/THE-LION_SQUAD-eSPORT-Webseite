# LionsAPP – Datenschutz-Angaben für App Store und Google Play

Vorschlag zum Eintragen in App Store Connect („App-Datenschutz“) und in der Play Console („Datensicherheit“).
Grundlage: `expo.ios.privacyManifests` in `mobile/app.json` (daraus entsteht `PrivacyInfo.xcprivacy`), die
Berechtigungen der Plugins und der Abschnitt „LionsAPP“ der Datenschutzerklärung `https://lionsquad.at/privacy`.
**Die Angaben im Store müssen zum Datenschutz-Manifest passen** – ändert sich eins, das andere mitziehen.

Stand 15.12.2026, App 1.8.0. Abgleich mit dem Plattform-Entwickler: offen (siehe „Zum Abgleich“ unten).

## Grundsätze (gelten für beide Stores)

- **Kein Tracking:** keine Werbung, keine Werbe-ID, kein Datenaustausch mit Datenhändlern (`NSPrivacyTracking: false`).
- **Alles nur für App-Funktionen:** Konto, Turniere, Chat, Mitgliederbereich, Benachrichtigungen, Stabilität.
  Keine Analyse, keine Personalisierung, kein Marketing.
- **Übertragung verschlüsselt** (HTTPS, `NSAllowsArbitraryLoads: false`).
- **Löschen:** in der App unter Profil → „Konto löschen“; Datenexport auf der Website unter Einstellungen → Datenschutz.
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
| Sonstige Daten | Sonstige Datentypen (Geburtsdatum) | ja | nein | App-Funktionalität – **erst nach Abgleich Punkt 1** |
| Kennungen | Benutzer-ID | ja | nein | App-Funktionalität |
| Kennungen | Geräte-ID | ja | nein | App-Funktionalität (Push-Token) |
| Diagnose | Absturzdaten | **nein** | nein | App-Funktionalität (Firebase Crashlytics, ohne Nutzerkennung) |

**Nicht erfasst:** Gesundheit und Fitness, Finanzinfos (Beitragsstand und Belege kommen vom Server, die App
erfasst keine Zahlungsdaten), Standort, sensible Daten, Kontakte, Browserverlauf, Suchverlauf,
**Nutzungsdaten** (keine Produktinteraktion, keine Werbedaten), Kaufverlauf, andere Diagnosedaten
(siehe Fehlerprotokoll oben), Umgebungsscan, Körper, Sonstige.

Datenschutzerklärung-URL: `https://lionsquad.at/privacy`.

## Google Play: Datensicherheit (Play Console)

- Erfasst oder teilt die App Nutzerdaten? **Ja**
- Werden alle Daten bei der Übertragung verschlüsselt? **Ja**
- Können Nutzer das Löschen ihrer Daten beantragen? **Ja** (in der App; Web-Link zur Löschung:
  `https://lionsquad.at/einstellungen/konto`)

| Datentyp (Google) | Erfasst | Geteilt | Optional | Zweck |
| --- | --- | --- | --- | --- |
| Persönliche Infos → Name | ja | nein | nein | App-Funktionen, Kontoverwaltung |
| Persönliche Infos → E-Mail-Adresse | ja | nein | nein | App-Funktionen, Kontoverwaltung |
| Persönliche Infos → Nutzer-IDs | ja | nein | nein | App-Funktionen, Kontoverwaltung |
| Persönliche Infos → Telefonnummer | ja | nein | ja | App-Funktionen (Vereinsakte) |
| Persönliche Infos → Adresse | ja | nein | ja | App-Funktionen (Vereinsakte) |
| Persönliche Infos → Sonstige Infos (Geburtsdatum) | ja | nein | ja | App-Funktionen (Vereinsakte, Altersgrenze „Freunde beim Event“) |
| Nachrichten → Andere In-App-Nachrichten | ja | nein | ja | App-Funktionen |
| Fotos und Videos → Fotos, Videos | ja | nein | ja | App-Funktionen (nur selbst hochgeladene) |
| App-Aktivitäten → Andere nutzergenerierte Inhalte | ja | nein | ja | App-Funktionen |
| App-Infos und -Leistung → Absturzprotokolle | ja | nein | nein | Analyse der Stabilität (Crashlytics) |
| Geräte- oder andere IDs | ja | nein | nein | App-Funktionen (Push-Token über Firebase Cloud Messaging) |

„Geteilt: nein“, weil Google (Firebase Cloud Messaging, Crashlytics) als Dienstleister im Auftrag des Vereins
arbeitet – das zählt laut Google nicht als Teilen.

**Nicht erfasst:** Standort, Finanzinfos, Gesundheit und Fitness, E-Mails, SMS, Audio, Dateien und Dokumente
(Belege und Dokumente lädt die App nur vom Server herunter), Kalender (nur schreibend, siehe oben), Kontakte,
Web-Browsing, App-Interaktionen, Suchverlauf, installierte Apps, Diagnose außer Absturzprotokollen.

Die Tabelle in [`docs/PLAY_STORE.md`](../../docs/PLAY_STORE.md) („Datensicherheit“) nennt Telefonnummer und
Adresse noch nicht; diese Datei ist der neuere Stand.

## Zum Abgleich mit dem Plattform-Entwickler

1. **Telefonnummer und Anschrift:** stehen im Datenschutz-Manifest; Mitglieder ändern sie im Mitgliederbereich
   (`MyMembershipScreen`, Felder der Vereinsakte) – geprüft, bleiben drin.
   **Geburtsdatum:** zeigt der Mitgliederbereich ebenfalls (ändern nur durch den Vorstand) und es steuert
   „Freunde beim Event“ (unter 14 aus). Im Manifest fehlt es. Vorschlag: bei Google als „Persönliche Infos →
   Sonstige Infos“ angeben (Zeile oben), bei Apple als „Sonstige Daten“ – dann auch
   `NSPrivacyCollectedDataTypeOtherDataTypes` ins Manifest. Entscheidung Plattform-Entwickler.
2. **Firebase-SDKs:** Bringen Crashlytics oder Messaging zusätzliche Datentypen mit (z. B. „Leistungsdaten“,
   Installations-ID)? Abgleich mit dem zusammengeführten `PrivacyInfo.xcprivacy` aus dem ersten EAS-Build.
3. **Absturzdaten „nicht verknüpft“:** `crashReports.ts` setzt keine Benutzer-ID (geprüft 15.12.) – muss so bleiben.
4. **Web-Link zur Kontolöschung** (`/einstellungen/konto`) für Google: Google verlangt eine Seite, die auch ohne
   App erreichbar ist. Ohne Anmeldung leitet die Seite zum Login – bitte prüfen, ob das reicht, sonst eine
   Hilfeseite unter `/faq/…` verlinken.
