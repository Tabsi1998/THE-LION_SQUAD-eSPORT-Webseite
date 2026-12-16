# LionsAPP – Store-Einträge (App Store und Google Play)

Alles für den **Produktions-Eintrag** der LionsAPP in beiden Stores an einer Stelle, **einheitlich** (gleiche
Texte, gleiche Screenshots, gleicher Name „LionsAPP – THE LION SQUAD“) mit Texten, Screenshots,
Datenschutz- und Altersangaben. Hier wird nur vorbereitet – **eingereicht wird nichts aus dem Repo**. Hochladen
übernimmt der Plattform-Entwickler über die Store-APIs; das Einreichen zur Prüfung gibt der Betreiber frei.

- **Google Play:** Die App ist dort **schon öffentlich in Produktion** (Stand 15.12.2026). Der bestehende
  Store-Eintrag wird **überarbeitet** (Texte und Screenshots ersetzen), nicht neu angelegt.
- **Apple App Store:** Der Eintrag wird **neu aufgebaut** (App in App Store Connect existiert, bisher nur TestFlight).

Grundlagen und Verlauf für Google Play: [`docs/PLAY_STORE.md`](../../docs/PLAY_STORE.md);
iOS-Build und TestFlight: [`mobile/RELEASES.md`](../RELEASES.md) („iOS“).

## Inhalt

| Pfad | Was |
| --- | --- |
| `apple/<sprache>/*.txt` | App Store Connect: `name` (30), `subtitle` (30), `promotional_text` (170), `description` (4000), `keywords` (100 Byte, mit Komma), `support_url`, `marketing_url`, `privacy_url` |
| `google/<sprache>/*.txt` | Play Console: `title` (30), `short_description` (80), `full_description` (4000) |
| `screenshots/roh/` | Bildschirmfotos aus dem Emulator gegen den Abnahme-Stand (Testdaten) |
| `screenshots/apple/iphone-6.9/` | 1320 × 2868 (Pflicht) |
| `screenshots/apple/iphone-6.5/` | 1284 × 2778 |
| `screenshots/apple/ipad-13/` | 2064 × 2752 – Pflicht, weil `ios.supportsTablet` an ist |
| `screenshots/google/phone/` | 1080 × 1920 |
| [`datenschutz.md`](datenschutz.md) | Apple „App-Datenschutz“ und Google „Datensicherheit“, abgeglichen mit Manifest und Firebase-SDKs |
| [`altersfreigabe.md`](altersfreigabe.md) | Apple-Altersfreigabe und IARC-Fragebogen |

Sprachen: `de-DE` (Hauptsprache), `en-US` (optional; die App selbst ist deutsch, das steht im Text).
Die Ordner folgen dem Aufbau von fastlane `deliver`/`supply` (eine Datei je Feld), damit ein Upload-Skript sie
direkt lesen kann. Eine Datei endet mit einem Zeilenumbruch, der nicht mitzählt – beim Hochladen abschneiden.

Store-Grafiken für Google (Symbol 512 px, Funktionsgrafik 1024 × 500) liegen weiter in `docs/store/`
(`scripts/store_graphics.py`). Apple nimmt das Symbol aus dem Build (`assets/icon.png`).

## Screenshots erneuern

1. Abnahme-Stand mit eigenem Projektnamen hochfahren und seeden, App als Debug-Build im Emulator gegen den Stand –
   genau wie in [`docs/entwicklung/abnahme-lokal.md`](../../docs/entwicklung/abnahme-lokal.md)
   („App gegen den Abnahme-Server im Emulator“). **Nie gegen lionsquad.at**, keine echten Namen oder Nachrichten.
2. Demo-Modus für eine saubere Statusleiste, gelbe Warnleiste des Debug-Builds schließen, dann je Seite
   `adb exec-out screencap -p > mobile/store/screenshots/roh/<nr>-<name>.png` (Namen in `SCREENS` im Skript).
3. `python scripts/store_screenshots.py` – schneidet Status- und Gestenleiste ab, setzt das Bild im Vereinsstil
   (Schwarz, Vereinsblau, Gold, Schrift Unbounded/Outfit) und schreibt alle Größen und Sprachen.
4. `python scripts/store_screenshots.py --check` prüft Textlängen und Bildgrößen (auch ohne neue Bilder).

Hinweis Apple: Die Rohbilder kommen aus dem Android-Emulator; das Skript entfernt die Android-Leisten, der Inhalt
ist dieselbe App. Vor der ersten Einreichung einmal mit TestFlight auf dem iPhone/iPad vergleichen und bei sichtbaren
Unterschieden (Schrift, Tastatur, Teilen-Dialog) die betroffenen Bilder vom Gerät ersetzen.

## Ablauf bis zur Einreichung

- [x] Texte, Screenshots, Datenschutz- und Altersangaben vorbereitet (TAB-816)
- [ ] Datenschutz-Angaben mit dem Plattform-Entwickler abgeglichen (offene Punkte in `datenschutz.md`)
- [ ] Plattform-Entwickler lädt Texte und Bilder hoch: Apple neu über die App Store Connect API; Google ersetzt den
      bestehenden Eintrag über die Play Developer API (Edit mit Texten und Bildern, alte Screenshots vorher löschen)
- [ ] Betreiber gibt die Einreichung zur Prüfung frei (Apple: Version zur Prüfung; Google: Änderung am Store-Eintrag
      zur Prüfung senden)
