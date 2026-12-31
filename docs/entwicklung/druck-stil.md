# Druck-Stil: Flyer und Plakat in der Ordnung der Schilder (#2781)

Vorgabe vom Design für die Druck-PDFs aus Events (`/api/print/…`, `backend/services/print_layouts.py`). Der
Stations-Aufsteller hat seit #3171 den Aufbau der Schilder aus der [PDF-Stilvorgabe](pdf-stil.md). Flyer und Plakat
haben seit dem Umbau dieselbe Ordnung: dunkler Druck-Auftritt, aber gleiche Kante, gleiche Wortmarke, gleiche Textfolge,
gleicher QR-Block und gleiches Sponsorenband. Die Werte stehen als `FLYER` und `POSTER` in `print_layouts.py`.

`scripts/make_print_style_samples.py` zeichnet die Muster mit erfundenen Daten über die echten Layouts
(`services/print_layouts`), also in CMYK mit 3 mm Beschnitt, TrimBox und BleedBox, eingebetteten Schriften und QR als
Vektor. Das Skript liest jeden QR zum Schluss mit `print_render.decode_qr` zurück. Das Bild „Vorher“ zeigt den alten
Aufbau und wird nicht mehr neu erzeugt.

```bash
python scripts/make_print_style_samples.py          # PNGs nach docs/assets/druck-stil/
python scripts/make_print_style_samples.py --pdf    # zusätzlich die Druck-PDFs (A6, A5, A3, A2, Aufsteller)
```

## Vorher

![Flyer vorn, Flyer hinten, Plakat A3 heute](../assets/druck-stil/vorher-flyer-plakat.png)

Was stört:

- **Drei Blätter, drei Ordnungen.** Der Aufsteller hat Kante, Wortmarke mittig und mittigen Text. Der Flyer hat das
  Logo links und Text links, das Plakat das Logo links und `TURNIER` rechts oben. Nebeneinander am Infotisch sieht das
  nicht nach einer Serie aus.
- **Flyer-Rückseite:** Das Programm steckt in einem Kasten, darunter bleibt ein großes Loch, und das Sponsorenband ist
  ein weißer Streifen über die ganze Breite. Beim Aufsteller steht jeder Sponsor in einem eigenen Feld.
- **Plakat:** Die Fakten stehen in einem Kasten. Die Vorgabe sagt aber Kennzahlen ohne Kästen. Der Aufruf
  „Jetzt anmelden“ ist anders gesetzt als „SCANNEN UND ANMELDEN“ beim Aufsteller.
- Die Bergkante liegt als Linie unter dem Inhalt und kreuzt beim Plakat die Adresse unter der Anmeldung.
- `MIT UNTERSTÜTZUNG VON` hier und `UNTERSTÜTZT VON` beim Aufsteller und bei den Schildern.

## Nachher

Die Bilder erzeugt `scripts/make_print_style_samples.py` mit den echten Layouts der Website und erfundenen Daten
(nach Änderungen an `print_layouts.py` neu erzeugen).

Die Familie: Flyer A6 vorn und hinten, Plakat A3 und der Aufsteller A4 quer (unverändert aus #3171).

![Flyer vorn, Flyer hinten, Plakat A3, Aufsteller A4 quer](../assets/druck-stil/muster-familie.png)

| Flyer A6 (A5 skaliert) | Plakat A3 (A2 skaliert) |
|---|---|
| ![Flyer A6](../assets/druck-stil/muster-flyer-a6.png) | ![Plakat A3](../assets/druck-stil/muster-plakat-a3.png) |

Beschnitt (rot: Endformat, türkis: Sicherheitsabstand). Grund, Foto und Kante laufen bis in den Beschnitt. Text, Logo,
QR und Sponsoren bleiben im Sicherheitsabstand.

![Flyer und Plakat mit Beschnitt](../assets/druck-stil/muster-beschnitt.png)

Grenzfälle: langer Titel (3 Zeilen, dann gekürzt), kein Foto (nur Lichtschein), kein Programm (QR-Block rückt in die
Mitte), keine Sponsoren (Vereinszeile statt Band).

![Grenzfälle](../assets/druck-stil/muster-grenzfaelle.png)

## Gemeinsame Regeln für alle Druck-Blätter

| Element | Regel |
|---|---|
| Grund | Anthrazit `#16191D` bis in den Beschnitt (wie bisher, CMYK-Werte aus `print_kit`) |
| Kante oben | Türkis C73 M13 Y0 K0, volle Breite bis in den Beschnitt: **2 mm** bei A6/A5, **4 mm** ab A4 |
| Wortmarke | offizielles Quer-Logo weiß, **mittig**. Flyer 9 mm hoch (Oberkante 6 mm), Plakat 20 mm (12 mm), Aufsteller 14 mm |
| Foto | füllt oben die Fläche (Flyer 62 %, Plakat 60 %) und läuft unten in Anthrazit aus. Text darf auf dem Auslauf stehen |
| Ohne Foto | nur der türkise Lichtschein. **Die Bergkante gehört nur zum Aufsteller.** Bei Flyer und Plakat kreuzte sie Text |
| Kicker | `ART · SPIEL` (z. B. `TURNIER · RENNSPIEL`), Rajdhani Bold Versalien, +0,2 em gesperrt, Türkis |
| Titel | Asap Bold weiß, mittig, auf die Breite eingepasst, **höchstens 3 Zeilen**, dann gekürzt |
| Trennstrich | Türkis, mittig: Flyer 20 mm × 1 pt, Plakat 50 mm × 2 pt, Aufsteller 40 mm × 1,2 pt |
| QR | immer Schwarz K100 auf Weiß, nie Türkis, **kein Logo in der Mitte**. Darüber `SCANNEN UND ANMELDEN` (Rajdhani, gesperrt, Türkis), darunter die Adresse ohne `https://` (Asap). Ein Modul mind. 0,4 mm, sonst Warnung |
| Sponsoren | feine Linie, `UNTERSTÜTZT VON` mittig (Rajdhani gesperrt, gedämpft), darunter **gleich hohe weiße Felder** mit dem Logo in Originalfarbe. Ohne Logo steht der Name in Asap Bold, nie ein leeres Feld |
| Ohne Sponsoren | eine Zeile `THE LION SQUAD - eSPORTS · LIONSQUAD.AT` (Rajdhani gesperrt, gedämpft) |
| Sicherheitsabstand | 5 mm bei A6/A5, 10 mm ab A4 (wie `print_kit.safe_margin`), Beschnitt 3 mm |
| Keine | Wasserzeichen, Kästen um Programm oder Fakten, Logos von Spielen oder Plattformen (der Kicker nennt das Spiel nur als Text) |

## Flyer A6 (A5 skaliert 1,41×)

**Vorderseite** (mittig, von unten aufgebaut, damit der Text nie ins Foto rutscht):

| Element | Schrift | Abstand davor |
|---|---|---|
| Kicker `ART · SPIEL` | Rajdhani Bold 7,5 pt, Türkis | – |
| Titel | Asap Bold 26 → 14 pt, höchstens 3 Zeilen, Zeilenabstand 1,02 | 1,8 mm |
| Trennstrich | 20 mm Türkis | 3,2 mm |
| Datum · Uhrzeit | Rajdhani Bold 11 pt Versalien, weiß | 3,2 mm |
| Ort | Asap 8 pt, hell gedämpft, 1 Zeile | 0,8 mm |
| Kernbotschaft | Asap 7,6 pt, höchstens 3 Zeilen, 86 % der Breite | 2,6 mm |
| `LIONSQUAD.AT` | Rajdhani Bold 6,8 pt, Türkis, ganz unten im Sicherheitsabstand | – |

**Rückseite** von oben: Kante, Wortmarke (7,6 mm) → `PROGRAMM` (Rajdhani 8 pt, +0,3 em) → Programm als Liste,
höchstens 76 mm breit und mittig. Die Uhrzeit steht in Rajdhani Bold 10 pt Türkis, der Punkt in Asap 8,4 pt weiß, dazu
nur waagrechte Linien (0,4 pt), kein Kasten und höchstens 8 Zeilen. Unten: Aufruf, QR 30 mm, Adresse, Socials
(Rajdhani 6,4 pt) und darunter das Sponsorenband (Felder 24 × 8 mm, höchstens 4).
Ohne Programm rückt der QR-Block in die Mitte der freien Fläche.

## Plakat A3 (A2 skaliert 1,41×)

Von oben: Kante 4 mm → Wortmarke 20 mm → Foto → Textblock mittig:

| Element | Schrift |
|---|---|
| Kicker | Rajdhani Bold 22 pt, Türkis, gesperrt |
| Titel | Asap Bold 120 → 56 pt, höchstens 3 Zeilen |
| Trennstrich | 50 mm × 2 pt, 9 mm unter dem Titel |
| Ort | Asap 22 pt, hell gedämpft |
| Fakten | bis 4 Spalten **ohne Kasten**: Label oben (Rajdhani 14 pt gesperrt, gedämpft), Wert darunter (Rajdhani Bold 44 pt, weiß, bei Bedarf kleiner), feine senkrechte Trennstriche. Leere Werte fallen weg |
| Linie | fein, über die Textbreite |
| Anmelde-Zeile | wie der Aufsteller quer: links `SCANNEN UND ANMELDEN` (Rajdhani 20 pt), Kernbotschaft (Asap 26 pt, höchstens 3 Zeilen), unten die Adresse (Asap 14 pt). Rechts der QR 66 mm |
| Sponsorenband | Felder 58 × 20 mm, höchstens 6 |

Das Datum steht beim Plakat nur in den Fakten, nicht zusätzlich als Zeile. Aus 2–3 m liest man die großen Werte, die
Zeile darüber wäre doppelt.

## Umsetzung

- `print_layouts.event_flyer` und `print_layouts.poster` folgen dieser Vorgabe. Datenquelle, Druck-Einstellungen je
  Event, Warnungen und die QR-Prüfung sind gleich geblieben.
- Der Aufruf über dem QR kommt aus dem Feld **Aufruf beim QR-Code**: „Jetzt anmelden“ wird `SCANNEN UND ANMELDEN`,
  „Alle Infos“ (Event ohne Anmeldung) `SCANNEN FÜR ALLE INFOS`, ein eigener Text steht in Versalien.
- Die Höhe kommt aus dem Endformat: A5 ist nicht genau 1,41 × A6 hoch, sonst endeten Kante und Foto oben 1,4 mm vor
  dem Beschnitt.
- `kit.footer_band`, `draw_panel` und `draw_mascot` sind entfallen, `draw_mountains` zeichnet nur noch den Aufsteller.
- `test_print_pdfs_unit.py` prüft Kante oben (Höhe mit Beschnitt), Wortmarke mittig, `UNTERSTÜTZT VON`, die
  Vereinszeile ohne Sponsoren, keinen Kasten und keine Bergkante, den Aufruf, höchstens 8 Programmzeilen und Text im
  Sicherheitsabstand. Maße, CMYK, Schriften und Gesamtfarbauftrag bleiben geprüft.

## Offen

- **PDF/X-4 mit Output-Intent ISO Coated v2 300 %**: Dafür fehlt weiterhin das ICC-Profil aus dem Druckpaket (siehe
  #2781).
- Kein Probedruck. Kontrast von Türkis auf Anthrazit und die Größe der kleinsten Schrift (Flyer, 5,6 pt Band-Label)
  sollte ein Probedruck bestätigen.
