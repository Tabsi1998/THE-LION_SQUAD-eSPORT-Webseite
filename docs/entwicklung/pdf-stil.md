# PDF-Stil: ein Schema für alle PDFs, Premium-Urkunde (#3089)

Vorgabe vom Design für jedes PDF, das die Website selbst erzeugt (`backend/pdf_service.py`). Die Musterseiten zeichnet
`scripts/make_pdf_style_samples.py` mit genau den Werten unten.

**Stand der Umsetzung** (alle Werte in `backend/services/pdf_style.py`, Kennung „PDF-Stil 2“):

- Umgesetzt: Vereinsschriften in allen PDFs (kein Helvetica/Courier mehr), Kopf mit Papier-Wortmarke und Dokumentart,
  Titelblock, Fuß mit „Seite x von y“, Tabellen (`list_table`), Sponsorenband mit Logos, Hinweis-Kasten,
  Kennzahl-Kacheln, Türkis-Änderungskante im Regelwerk, Spielplan mit Zwischenkopf je Runde.
- Schilder und die Check-in-Sonderregeln (Notiz-Spalte, 9-mm-Zeilen, kein Band) kamen mit #3151; die Check-in-Liste
  trägt jetzt zusätzlich Kopf, Titelblock und gesperrte Spaltenköpfe dieses Stils. Das Mediadaten-Blatt (#3145) hat
  Kopf und Fuß wie der Sponsorbericht, ohne Band. Das Vereinsjahr in Zahlen (#3165) ebenso.
- Premium-Urkunde (`pdf_certificates`, Teil 2a) kam mit #3153.
- Die Tabellen im Vereinsjahr nutzen `list_table`; zu lange Bezeichnungen werden in der Spalte verkleinert, dann mit „…“
  gekürzt (`test_club_year_flow.py`). Rendering: ![Vereinsjahr](../assets/pdf-stil/umgesetzt-vereinsjahr.png)
- `test_pdf_style_unit.py` prüft Kennung, Schriften, Dokumentart und „Seite x von y“ auf jeder Seite, wo das Band
  hingehört, die Papier-Wortmarke und die Tabellenregeln.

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

| Stationsschild hoch | QR-Schild |
|---|---|
| ![Stationsschild hoch](../assets/pdf-stil/schild-station-hoch.png) | ![QR-Schild](../assets/pdf-stil/schild-qr.png) |

![Stationsschild quer](../assets/pdf-stil/schild-station-quer.png)

## Welches PDF nimmt welches Muster

Jedes PDF, das die Website erzeugt, gehört zu genau einem von fünf Mustern: **Tabelle**, **Textdokument**,
**Bericht** (alle mit Kopf und Fuß), **Urkunde** oder **Schild** (je eigener Rahmen, kein Kopf/Fuß). Routen ohne
Zusatz unter `/api/exports/…`, Funktionen in `backend/pdf_service.py`.

| PDF | Route | Funktion | Muster | Sonderregel |
|---|---|---|---|---|
| Teilnehmerliste | `tournaments/{t}/participants.pdf` | `pdf_participants` | Tabelle, A4 hoch | – |
| Check-in-Liste | `tournaments/{t}/checkin.pdf` | `pdf_checkin` | Tabelle, A4 hoch | Abhak-Spalte vorn: leeres Kästchen 4 mm, Rahmen 0,6 pt Tinte. Rechts eine Spalte „Notiz“ mit Schreiblinie statt Zebra. Zeilen 9 mm (zum Schreiben). Kein Sponsorenband. |
| Spielplan / Matches | `tournaments/{t}/matches.pdf` | `pdf_matches` | Tabelle, A4 quer ab 6 Spalten | Je Runde ein Zwischenkopf (Hauch-Zeile, Rajdhani 9 pt gesperrt, Türkis-Tinte), danach Kopfzeile neu. Ergebnis mittig in Rajdhani (`3 : 1`), Sieger fett, offene Spiele `– : –` in Tinte blass. Keine Rangpunkte. |
| Tabelle / Stand | `tournaments/{t}/standings.pdf` | `pdf_standings` | Tabelle | Zonen und Rangpunkte wie oben. |
| Liga-Gesamtwertung | `/api/leagues/{liga}/{staffel}/overall.pdf` | `pdf_league_overall` | Tabelle | Mehrere Abschnitte: Abschnittstitel nach „Abschnitt“ (Asap Bold 13 pt), jede Tabelle mit eigener Kopfzeile. Hinweis als Hinweis-Kasten. |
| F1 / Fast-Lap-Rangliste | `f1/{c}/leaderboard.pdf` | `pdf_f1_leaderboard` | Tabelle | Zeit `m:ss.000` in Rajdhani rechtsbündig, Abstand zur Bestzeit (`+0.412`) daneben in Tinte weich. Strecke im Kicker. |
| F1-Championship | `f1/{c}/championship.pdf` | `pdf_standings` (mitbenutzt) | Tabelle | Spaltenköpfe passend benennen (`SIEGE`, `RENNEN`, `PUNKTE`), nicht die Turnierköpfe übernehmen. |
| Regelwerk (Liga, Staffel) | `/api/league-rules/…/versions/{id}/pdf` | `pdf_league_rules` | Textdokument | Kein Sponsorenband. Änderungsmarken als 1,2 mm Türkis-Kante links am Absatz. |
| Sponsorbericht | `/api/sponsoring/reports/{id}/pdf` (+ `/preview`) | `pdf_sponsor_report` | Bericht | **Kein Sponsorenband** (sonst stehen andere Sponsoren im Bericht). Logo des Empfängers rechts im Titelblock, höchstens 14 mm hoch, Originalfarben. |
| Vereinsjahr in Zahlen | `/api/admin/vereinsjahr/pdf?jahr=…` | `pdf_club_year` | Bericht | **Kein Sponsorenband**, nur Summen, mehrseitig mit „Seite x von y“. |
| Jahresbericht (Vorstand) | `/api/admin/vorstand/jahresbericht.pdf?jahr=…` | `pdf_club_year` (`doc_type="Jahresbericht"`) | Bericht | Wie das Vereinsjahr, mit Verlauf über fünf Jahre, Helferstunden und Einnahmen/Ausgaben (#1694). |
| Mediadaten-Blatt (geplant, #1956) | – | – | Bericht | **Kein Sponsorenband**, eine Seite, nur Summen. Vorgabe in [Mediadaten-Blatt](mediadaten.md). |
| Urkunde einzeln | `tournaments/{t}/certificates/{id}.pdf`, `f1/{c}/certificates/{id}.pdf`, `f1/{c}/championship-certificates/{id}.pdf` | `pdf_certificate` | Urkunde | – |
| Mehrfach-Urkunden | `tournaments/{t}/certificates.pdf`, `f1/{c}/certificates.pdf`, `f1/{c}/championship-certificates.pdf` | `pdf_certificates` | Urkunde | Siehe „Mehrfach-Urkunden“ unten. |
| Stationsschilder hoch/quer | `tournaments/{t}/stations.pdf?orientation=…` | `pdf_station_signs` | Schild | Siehe „Schilder und Aushänge“. |
| QR-Schild | `qr/sign.pdf` | `pdf_qr_sign` | Schild (QR) | – |
| Anmelde-QR eines Turniers | `tournaments/{t}/registration-qr.pdf` | `pdf_qr_sign` | Schild (QR) | Kicker `TURNIER-ANMELDUNG`, Titel = Turniername. |

Nicht in diesem Stil (siehe „Was nicht dazugehört“): Flyer, Plakate und Stations-Aufsteller für die Druckerei
(`/api/print/…`, `services/print_layouts.py` auf `services/print_kit.py`), die Bildschirm-Fassung davon
(`print_render.screen_pdf`, nur gerastert), Rechnungen und Dokumente aus Dolibarr, das hochgeladene
Sponsoring-Angebot.

**Doppelt:** Stationsschilder gibt es zweimal, fürs Büro (`pdf_station_signs`, dieses Schild-Schema) und für die
Druckerei (`print_layouts.station_stands`, Baukasten). Beide bleiben. Der Aufsteller übernimmt seit #2781 die
Schilder-Regel für „Quer“: Kante oben, Wortmarke mittig (14 mm), Kicker `SPIELSTATION`, Name in Asap Bold (84 pt bis
40 pt, höchstens 2 Zeilen), Trennstrich, „Gerät · Spiel“, Hinweis (höchstens 3 Zeilen), QR rechts (62 mm) mit Aufruf
und Adresse, unten Sponsor oder Vereinszeile und `Station x von y`. Anders sind nur der dunkle Grund mit Lichtschein
und Bergen, CMYK mit 3 mm Beschnitt und der Sponsor: nur der der Station, sonst der erste des Events. Der Aufruf lautet
„Scannen und anmelden“, weil der Code auf dem Turniertag zur Anmeldung führt (Entscheidung vom 07.12.2026).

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

## Schilder und Aushänge

Stationsschilder und QR-Schilder hängen an der Wand oder stehen am Tisch und werden aus 2–5 m gelesen. Kopf und Fuß
der Listen (11-mm-Logo, Dokumentart, „Seite x von y“, Erstellt-Zeit) helfen dort nicht. Deshalb ein eigenes Schema,
mit denselben Farben und Schriften:

| Element | Hoch (A4) | Quer (A4) |
|---|---|---|
| Rand | 12 mm rundum (Bürodrucker) | gleich |
| Kante oben | 4 mm Türkis, volle Breite | gleich |
| Wortmarke | Papier-Fassung, 14 mm hoch, **mittig**, Oberkante 12 mm | gleich |
| Kicker | `SPIELSTATION`, `TURNIER-ANMELDUNG`, `CHECK-IN` … Rajdhani 18 pt (QR-Schild 16 pt), +3 pt gesperrt, Türkis-Tinte | gleich, über dem Namen |
| Hauptwort | Asap Bold, auf die Breite eingepasst: 96 pt bis 40 pt, höchstens 2 Zeilen, dann kürzen | 84 pt bis 40 pt, Textspalte = 62 % der Breite |
| Trennstrich | 40 mm Türkis, 1,2 pt, 9 mm unter dem Hauptwort | gleich |
| Zweitzeile | Gerät · Spiel, Rajdhani 24 pt gesperrt, Tinte weich | gleich |
| Hinweis | Asap 13 pt, höchstens 3 Zeilen, höchstens 150 mm breit | gleich |
| QR (optional) | unten mittig, **mind. 70 mm** (Muster 80 mm), Ruhezone 4 Module; darüber Aufruf in Rajdhani 10 pt (`ERGEBNIS MELDEN`, `SCANNEN UND ANMELDEN`), darunter die Adresse ohne `https://` in Asap 9 pt | rechts, mind. 60 mm, Text rückt nach links. Ohne QR steht der Text mittig. |
| Unten | Sponsorenband: Linie, `UNTERSTÜTZT VON` mittig, höchstens 4 Logos, 11 mm hoch, Felder höchstens 45 mm breit. Ohne Sponsoren: `THE LION SQUAD - eSPORTS · LIONSQUAD.AT` (Rajdhani 8 pt, blass) | gleich |
| Zähler | `Station 3 von 8` rechts unten, Asap 6,5 pt blass (zum Sortieren des Stapels). Keine Erstellt-Zeit. | gleich |

QR-Schild: Titel (Asap Bold 44 pt bis 24 pt), Untertitel Asap 13 pt weich, QR 110 mm in einem Rahmen (0,6 pt Linie,
6 mm Abstand, 3 mm Radius), darunter Aufruf Rajdhani 14 pt und Adresse Asap 11 pt.

Farbe auch hier nur als Kante und Linie. QR immer Tinte auf Weiß, nie Türkis und nie mit Logo in der Mitte.

## Premium-Urkunde

| Platz 1 | Platz 2 |
|---|---|
| ![Urkunde Platz 1](../assets/pdf-stil/urkunde-platz-1.png) | ![Urkunde Platz 2](../assets/pdf-stil/urkunde-platz-2.png) |
| **Platz 3** | **Teilnahme** |
| ![Urkunde Platz 3](../assets/pdf-stil/urkunde-platz-3.png) | ![Urkunde Teilnahme](../assets/pdf-stil/urkunde-teilnahme.png) |

Ein Layout, vier Farbsätze (Rangfarben oben). Alles Vektor, kein Foto.

Umgesetzt (`pdf_certificates`, Testdaten; Platz 4 nimmt den Teilnahme-Farbsatz mit Ziffer):

| Platz 1 | Platz 2 | Platz 3 | Platz 4 | Teilnahme |
|---|---|---|---|---|
| ![Umgesetzt Platz 1](../assets/pdf-stil/umgesetzt-urkunde-platz-1.png) | ![Umgesetzt Platz 2](../assets/pdf-stil/umgesetzt-urkunde-platz-2.png) | ![Umgesetzt Platz 3](../assets/pdf-stil/umgesetzt-urkunde-platz-3.png) | ![Umgesetzt Platz 4](../assets/pdf-stil/umgesetzt-urkunde-platz-4.png) | ![Umgesetzt Teilnahme](../assets/pdf-stil/umgesetzt-urkunde-teilnahme.png) |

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
| Ort, Datum, Nr. | 29 mm von unten | `<Ort>, 20.12.2026 · Urkunden-Nr. TLS-2026-0142` (Asap 8 pt); Ort aus den Vereinsdaten, siehe unten. Ohne Ort nur das Datum, ohne Nummer entfällt sie. |
| Sponsoren | 22,5 mm von unten | eine Zeile `MIT UNTERSTÜTZUNG VON · …` (Rajdhani 6,5 pt), höchstens 3 Namen; ohne Sponsoren entfällt sie |

Daten der Urkunde (Stand Umsetzung, `pdf_certificates` in `backend/pdf_service.py`):

- **Ort** der Ausstellung aus den Vereinsdaten, nie fest im Code: `registered_seat` (Vereinssitz), sonst `city` der
  Vereinsadresse – dieselbe Quelle wie die Website (`build_public_legal_settings` aus Branding und Vereinsmodul,
  `_certificate_issue` in `export_routes.py`). Fehlt beides, steht nur das Datum (`issue_place()`, `issue_line()`).
- **Unterschriften:** unter `VORSTAND` steht die vertretungsbefugte Person aus den Vereinsdaten
  (`representative_name`). Unter `TURNIERLEITUNG` bleibt die Linie vorerst leer zum händischen Unterschreiben – die
  Leitung eines Events ist noch nicht als ein Name hinterlegt.
- **Urkunden-Nummer:** entfällt, solange es keine Seite zum Prüfen gibt.
- **Teilnahme:** „1 von N“ erscheint nur, wenn der Aufrufer `participant_count` mitgibt; heute werden nur die Top 4
  ausgestellt.
- **Kennzahlen:** die ersten drei; bei der Fast-Lap-Streckenwertung entfällt damit „Versuche“.

### Mehrfach-Urkunden

`pdf_certificates` baut alle Urkunden eines Turniers oder einer Challenge in ein PDF:

- Eine Seite je Urkunde, gleiches Layout, die Rangfarbe richtet sich nach der Seite. Heute sind das die Top 4:
  Platz 1–3 mit Gold, Silber, Bronze; Platz 4 mit dem Teilnahme-Farbsatz, aber Ziffer `4` + `PLATZ` und
  „für den vierten Platz beim“. Weitere Teilnahme-Urkunden (falls später gewünscht) danach, nach Namen.
- Reihenfolge nach Platz, so liegt der Stapel in Übergabe-Reihenfolge.
- Ausstellungsdatum, Ort und Unterschriftsnamen gelten für den ganzen Satz, Urkunden-Nummern laufen durch.
- Kein Deckblatt und keine Seitenzahl auf den Urkunden. PDF-Titel: `Urkunden – <Event>`.
- Team-Turniere: Teamname als Name (gleiche Einpassung 34 pt bis 20 pt).

## Was nicht dazugehört

- **Rechnungen, Satzung und Mitgliederdokumente** erzeugt Dolibarr, nicht die Website (`invoice_routes.py`,
  `document_routes.py`, `contact_board_routes.py` reichen die Datei nur durch). Ihr Aussehen kommt aus der
  Dolibarr-Vorlage. Pflichtangaben bleiben unberührt.
- **Sponsoring-Angebot** ist ein hochgeladenes PDF (`sponsoring_routes.py`).
- **Druck-Baukasten** (`services/print_kit.py`, Flyer und Plakate für die Druckerei) hat eigene CMYK-Regeln und den
  dunklen Auftritt. Gleiche Schriften und gleiches Türkis. Wie Flyer und Plakat die Ordnung der Schilder übernehmen,
  steht im Entwurf [Druck-Stil](druck-stil.md).
