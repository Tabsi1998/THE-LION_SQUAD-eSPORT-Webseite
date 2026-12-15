# PDF-Stil: ein Schema für alle PDFs, Premium-Urkunde (#3089)

Vorgabe vom Design für jedes PDF, das die Website selbst erzeugt (`backend/pdf_service.py`). Die Musterseiten zeichnet
`scripts/make_pdf_style_samples.py` mit genau den Werten unten. Die Umsetzung im Code folgt in einem eigenen PR.

```bash
python scripts/make_pdf_style_samples.py   # schreibt die PNGs nach docs/assets/pdf-stil/
```

## Vorher

| Urkunde heute | Liste heute |
|---|---|
| ![Urkunde vorher](../assets/pdf-stil/vorher-urkunde.png) | ![Teilnehmerliste vorher](../assets/pdf-stil/vorher-teilnehmer.png) |

Was stört:

- **Das Logo fehlt auf jedem Ausdruck.** `tls-wordmark.png` und `tls-mascot.png` sind weiß auf transparent (für den
  dunklen Auftritt). Auf Papier bleibt nur „The Lion Squad“ übrig, Löwe und „E-SPORTS“ sind unsichtbar, links im Kopf
  steht ein Loch.
- Die Urkunde kachelt das Maskottchen über die ganze Seite: wirkt wie Geschenkpapier, nicht wie eine Auszeichnung.
- Helvetica statt der Vereinsschriften; Asap und Rajdhani liegen schon in `backend/assets/print/`.
- Tabellen mit Gitter in jeder Zelle, Platzierung ohne Gewicht, viel leere Fläche in der Mitte der Urkunde.

## Nachher: Musterseiten

| Tabelle | Textdokument | Bericht |
|---|---|---|
| ![Tabelle](../assets/pdf-stil/muster-tabelle.png) | ![Regelwerk](../assets/pdf-stil/muster-text.png) | ![Bericht](../assets/pdf-stil/muster-bericht.png) |

## Grundlagen

### Seite

- A4 hoch (Tabellen mit vielen Spalten: A4 quer, gleiche Werte). Ränder links und rechts **18 mm**.
- Heller Grund, dunkle Schrift. Farbe nur als Linie, Punkt oder schmale Kante, nie als volle Fläche.

### Schriften

Nur die beiden Schriften aus `backend/assets/print/` (SIL OFL, im PDF eingebettet). Kein Helvetica mehr.

| Rolle | Schrift | Größe | Farbe |
|---|---|---|---|
| Dokumenttitel | Asap Bold | 20 pt | Tinte |
| Abschnitt (§, Gruppe) | Asap Bold 13 pt, Nummer davor in Rajdhani Bold 13 pt | | Tinte / Türkis-Tinte |
| Fließtext | Asap Regular | 10 pt, Zeilenabstand 14,5 pt | Tinte |
| Tabellenzelle | Asap Regular 9,5 pt (Top 3: Asap Bold) | | Tinte |
| Zahlen, Punkte, Zeiten | Rajdhani Bold, rechtsbündig | 10,5 pt in Tabellen | Tinte |
| Label, Kicker, Spaltenkopf | Rajdhani Bold, **Versalien, gesperrt** (+1 bis +1,6 pt) | 7–9 pt | Türkis-Tinte |
| Meta-Zeile unter dem Titel | Asap Regular | 9 pt | Tinte weich |
| Fuß | Asap Regular | 7 pt | Tinte blass |

### Farben (Papier)

| Name | Hex | Wofür |
|---|---|---|
| Tinte | `#14181D` | Text, Logo auf Papier |
| Tinte weich | `#5A6472` | Meta, Nebentext |
| Tinte blass | `#8B95A3` | Fuß, Labels ohne Gewicht |
| Linie | `#D7DDE4` | Trennlinien |
| Hauch | `#F3F6F9` | Tabellenkopf, Hinweis-Kasten (Zebra: `#F8FAFB`) |
| Türkis | `#23AAE1` | Kante oben, Linien, Balken – **nie für Text** |
| Türkis-Tinte | `#125B7B` | Text in Vereinsfarbe (genug Kontrast auf Weiß) |

Die Werte gibt es in `pdf_service.py` schon (`INK`, `INK_SOFT`, `INK_FAINT`, `RULE`, `TINT`, `CYAN`, `CYAN_INK`); sie
bleiben, nur jedes PDF nimmt sie.

Rangfarben (Tabellen-Punkt, Urkunde):

| Rang | Akzent (Linie, Siegel) | Tinte (Text) | Hauch (Guilloche, Rosette) |
|---|---|---|---|
| 1 Gold | `#B8912F` | `#7A5F1C` | `#E6D7AB` |
| 2 Silber | `#8E98A5` | `#4E5864` | `#D9DEE4` |
| 3 Bronze | `#A96B3F` | `#6E4222` | `#E8D2C0` |
| Teilnahme | `#23AAE1` | `#125B7B` | `#C9E8F5` |

### Logo

- **Auf Papier immer die Papier-Fassung:** Weiß im Logo wird zu Tinte `#14181D`, Türkis bleibt. Am einfachsten zwei
  Dateien `tls-wordmark-paper.png` und `tls-mascot-paper.png` in `backend/assets/print/` erzeugen (siehe
  `paper_logo()` im Musterskript) und in `_light_brand_path` vor allen anderen nehmen.
- Kopf: Wortmarke links, **11 mm hoch**. Urkunde: Wortmarke mittig, 15 mm hoch.
- Das Maskottchen in Weiß gibt es nur noch **einmal**, im Siegel der Urkunde (auf dunklem Grund).
- **Keine Wasserzeichen, keine gekachelten Logos oder Fotos, kein Turnierbanner im Hintergrund.**

### Kopf (jede Seite)

1. Kante ganz oben: 2 mm Türkis über die volle Breite.
2. Wortmarke links, Oberkante 10 mm vom Rand.
3. Rechts: Dokumentart (`TABELLE`, `TEILNEHMERLISTE`, `REGELWERK`, `BERICHT` …) in Rajdhani 9 pt gesperrt,
   Türkis-Tinte; darunter `lionsquad.at` in Asap 7,5 pt.
4. Trennlinie bei 25 mm, 0,6 pt, Linie.

### Titelblock (erste Seite)

Kicker (Event · Spiel, Rajdhani 9 pt gesperrt, Türkis-Tinte) → Titel (Asap Bold 20 pt) → Meta-Zeile (Stand, Anzahl,
Datum, 9 pt weich). 22 mm Abstand bis zum Inhalt.

### Fuß (jede Seite)

Linie bei 12 mm. Darunter 7 pt: links `THE LION SQUAD - eSPORTS · lionsquad.at`, Mitte `Erstellt am TT.MM.JJJJ, hh:mm`
(Vereinszeit), rechts `Seite x von y`.

### Sponsorenband (optional)

- Direkt über dem Fuß, 14 mm hoch, oben eine Linie. Links `UNTERSTÜTZT VON` (Rajdhani 6,5 pt gesperrt, blass).
- Höchstens 6 Logos, alle **gleich hoch (8 mm)**, in gleich breiten Feldern verteilt, Originalfarben.
- Gilt für Listen, Tabellen und Berichte. Regelwerke ohne Band. Urkunde: eine Textzeile im Rahmen (siehe unten).

### Tabellen

- Kopfzeile: Hauch-Fläche, Rajdhani 8,5 pt Versalien gesperrt in Türkis-Tinte, darunter **eine** kräftige Linie
  (0,8 pt, Tinte).
- Zeilen 7,5 mm hoch, nur waagrechte Linien (0,4 pt), **keine senkrechten Linien**, Zebra jede zweite Zeile `#F8FAFB`.
- Text links, Zahlen rechts (Rajdhani). Lange Namen erst verkleinern (bis 8 pt), dann kürzen.
- Platz 1–3: Punkt in der Rangfarbe vor der Nummer, Name fett.
- Zonen (Aufstieg, Abstieg): farbige Linie **unter** der letzten Zeile der Zone (1,2 pt, Farben aus `_ZONE_COLORS`),
  keine eingefärbten Zeilen.
- Kopfzeile wiederholt sich auf jeder Seite.

### Hinweis-Kasten, Kennzahlen, Diagramme

- Hinweis: Hauch-Fläche, 1,2 mm Türkis-Kante links, Label in Rajdhani, Text Asap 9,5 pt.
- Kennzahl-Kacheln: dünner Rahmen (Linie), 0,8 mm Türkis-Kante oben, Zahl Rajdhani 26 pt, Label darunter.
- Balken in Türkis, Gitter in Linie, Werte über den Balken in Rajdhani.

## Premium-Urkunde

| Platz 1 | Platz 2 |
|---|---|
| ![Urkunde Platz 1](../assets/pdf-stil/urkunde-platz-1.png) | ![Urkunde Platz 2](../assets/pdf-stil/urkunde-platz-2.png) |
| **Platz 3** | **Teilnahme** |
| ![Urkunde Platz 3](../assets/pdf-stil/urkunde-platz-3.png) | ![Urkunde Teilnahme](../assets/pdf-stil/urkunde-teilnahme.png) |

Ein Layout, vier Farbsätze (Rangfarben oben). Alles Vektor, kein Foto.

| Element | Lage (von oben, A4) | Ausführung |
|---|---|---|
| Rahmen außen | 9 mm vom Rand | 1,6 pt Akzent; Ecken mit Raute (Akzent, weißer Kern) |
| Guilloche-Band | 9–17 mm | 7 feine Wellenlinien (0,4 pt, Hauch), je Seite ganze Wellenzahl |
| Rahmen innen | 19 mm | 0,5 pt Rang-Tinte |
| Wortmarke | Unterkante 44 mm | Papier-Fassung, 15 mm hoch, mittig |
| Titel | 62 mm | Rajdhani 30 pt, +5 pt gesperrt: `SIEGERURKUNDE` (1), `URKUNDE` (2, 3), `TEILNAHMEURKUNDE` |
| Zierlinie | 67 mm | zwei Linien à 36 mm, Raute in der Mitte (Akzent) |
| `VERLIEHEN AN` | 80 mm | Rajdhani 9 pt gesperrt, weich |
| Name | 95 mm | Asap Bold 34 pt, verkleinert bis 20 pt bei mehr als 140 mm Breite; Linie darunter 130 mm, Akzent |
| Platzierung | Mitte bei 141 mm | Rosette (Hauch, ⌀ ≈ 66 mm) → weißer Kreis ⌀ 38 mm mit Doppelring → Ziffer Rajdhani 74 pt + `PLATZ`. Teilnahme: `TEILNAHME` + „1 von 64“ |
| Anlass | 186–202 mm | „für den Sieg beim“ / „für den zweiten Platz beim“ / „für den dritten Platz beim“ / „für die erfolgreiche Teilnahme am“ (Asap 11 pt) → Event (Asap Bold 18 pt) → Spiel · Wertung (Rajdhani 9,5 pt, Rang-Tinte) |
| Kennzahlen | 219 mm | bis 3 Werte, Rajdhani 17 pt, Label darunter, dünne Trennstriche, **keine Kästen** |
| Siegel | Mitte, Unterkante ≈ 33 mm von unten | ⌀ 30 mm: Zackenrand Akzent, Scheibe Rang-Tinte, Umschrift `THE LION SQUAD · eSPORTS · JJJJ`, weißes Maskottchen |
| Unterschriften | Linie bei 46 mm von unten | links `TURNIERLEITUNG`, rechts `VORSTAND`, je 56 mm Linie, Name darunter (Asap 8,5 pt) |
| Ort, Datum, Nr. | 29 mm von unten | `Wien, 20.12.2026 · Urkunden-Nr. TLS-2026-0142` (Asap 8 pt) |
| Sponsoren | 22,5 mm von unten | eine Zeile `MIT UNTERSTÜTZUNG VON · …` (Rajdhani 6,5 pt), höchstens 3 Namen; ohne Sponsoren entfällt sie |

Daten, die die Urkunde braucht und heute noch nicht hat (für die Umsetzung):

- Ort der Ausstellung (Vorgabe aus den Vereinseinstellungen, z. B. „Wien“).
- Namen für die beiden Unterschriftsfelder (Turnierleitung des Events, Vorstand aus den Einstellungen). Fehlt ein
  Name, bleibt die Linie zum händischen Unterschreiben leer.
- Urkunden-Nummer: optional. Wenn es eine gibt, sollte sie über eine Seite der Website prüfbar sein – sonst weglassen.
- Teilnahme: Gesamtzahl der Teilnehmer für „1 von 64“ (optional).

## Was nicht dazugehört

- **Rechnungen, Satzung und Mitgliederdokumente** erzeugt Dolibarr, nicht die Website (`invoice_routes.py`,
  `document_routes.py`, `contact_board_routes.py` reichen die Datei nur durch). Ihr Aussehen kommt aus der
  Dolibarr-Vorlage. Pflichtangaben bleiben unberührt.
- **Sponsoring-Angebot** ist ein hochgeladenes PDF (`sponsoring_routes.py`).
- **Druck-Baukasten** (`services/print_kit.py`, Flyer und Plakate für die Druckerei) hat eigene CMYK-Regeln und den
  dunklen Auftritt. Gleiche Schriften und gleiches Türkis, sonst bleibt er wie er ist.
