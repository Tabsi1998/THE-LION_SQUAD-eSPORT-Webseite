# PDF-Basis

Alle PDFs, die die Website selbst baut, laufen über einen gemeinsamen Stil: `backend/services/pdf_style.py` (#3089).
Dort stehen Farben, Schriften, Ränder, der Seitenrahmen (Grund, Akzentlinie, Fuß), die Absatz- und Tabellenstile und
kleine Bausteine (QR-Code, Kästchen zum Abhaken).

## Bestandsaufnahme

| PDF | Baustein | Art |
| --- | --- | --- |
| Teilnehmerliste, Check-in, Matchplan, Tabelle | `pdf_service.pdf_participants`, `pdf_checkin`, `pdf_matches`, `pdf_standings` | Liste, A4 |
| Liga-Gesamtwertung | `pdf_service.pdf_league_overall` | Liste, A4 quer |
| Fast-Lap-Rangliste | `pdf_service.pdf_f1_leaderboard` | Liste, A4 |
| Stationsschilder | `pdf_service.pdf_station_signs` | Schild, A4 |
| Urkunden (Turnier, Fast Lap) | `pdf_service.pdf_certificates` / `pdf_certificate` | Urkunde, A4 |
| QR-Schilder (Anmeldung, Check-in, Anzeigen) | `pdf_service.pdf_qr_sign` | Schild, A4 |
| Liga-Regelwerk | `pdf_service.pdf_league_rules` | Fließtext, A4 |
| Sponsoring-Bericht | `pdf_service.pdf_sponsor_report` | Fließtext, A4 |
| Flyer, Plakat, Stations-Aufsteller (Druckerei) | `services/print_layouts` über `services/print_kit` | Druck, CMYK mit Beschnitt |

Nicht von der Website gebaut und deshalb nicht im Stil:

- **Rechnungen und Belege** – baut Dolibarr; die Website reicht die Datei unverändert durch (`services/dolibarr_invoices`).
  Pflichtangaben und Aussehen bestimmt die Vorlage im Vereinsmodul.
- **Statuten** – kommen aus der Vereinsakte in Dolibarr, geprüft gegen die Prüfsumme.
- **Sponsoring-Mappe** – eine hochgeladene Datei.

## Den Stil ändern

Werte in `pdf_style.py` in den Abschnitten **Farben**, **Schriften** und **Maße** ändern – alle PDFs ziehen nach. Eine neue
Fassung des Stils bekommt eine neue Zahl in `STYLE_MARK`.

Vorschau aller PDFs mit Probedaten (keine Datenbank, keine echten Namen):

```bash
python scripts/pdf_previews.py /tmp/pdf-vorschau            # alle, je PDF höchstens 2 Seiten als PNG
python scripts/pdf_previews.py /tmp/pdf-vorschau --only urkunde schild-qr
```

## Wächter

`backend/tests/test_pdf_style_unit.py` prüft

- an jedem PDF aus `backend/tests/pdf_catalog.py` die Kennung `STYLE_MARK` im Feld „Creator“ und dass nur die Schriften
  des Stils vorkommen (Bildschirm: Helvetica-Familie und Courier; Druck und Schilder `schild-…`: Asap und Rajdhani),
- an den Schildern den eigenen Rahmen ohne Kopf und Fuß (keine Seitenzahl, keine Erstellt-Zeit, 4-mm-Kante, Wortmarke,
  Sponsorenband) und an der Check-in-Liste die Spalte „Notiz“ ohne Sponsorenband,
- dass jeder PDF-Baustein (`pdf_service.pdf_*`, die Layouts in `print_layouts`) im Katalog steht,
- dass kein Modul mit reportlab außerhalb von `pdf_style.py` eigene Farbwerte, Schriftnamen, `Canvas(` oder
  `SimpleDocTemplate(` mitbringt.

Ein neues PDF: Baustein bauen, mit `pdf_style.new_document` bzw. `pdf_style.new_canvas` anfangen, Farben und Schriften
aus `pdf_style` nehmen und einen Eintrag in `pdf_catalog.builders()` ergänzen.

## Die Designvorgabe übernehmen

Die Vorgabe aus #3089 (Designer-PR „PDF-Stilvorgabe und Premium-Urkunde“) lässt sich größtenteils über Werte in `pdf_style.py` übernehmen:

| Vorgabe | Stelle in `pdf_style.py` |
| --- | --- |
| Asap/Rajdhani statt Helvetica | `FONT`, `FONT_BOLD` auf `PRINT_FONT`, `PRINT_FONT_BOLD` stellen – `register_fonts()` läuft schon vor jedem Dokument |
| Ränder 18 mm | `MARGIN` |
| Kante oben 2 mm | `ACCENT_BAR` |
| Farben (Tinte, Linie, Hauch, Türkis-Tinte) | Abschnitt **Farben** – die Werte stimmen schon überein |
| Tabellen ohne senkrechte Linien, Zebra, Kopflinie in Tinte | `table_style()`, `text_table_style()` |
| Fuß mit Linie und drei Feldern | `draw_footer()` |

**Schilder und Aushänge** (Stationsschild hoch/quer, QR-Schild, Anmelde-QR) sind umgesetzt: eigener Rahmen in
`pdf_service._draw_sign_frame` mit den Maßen `SIGN_*` aus `pdf_style.py`, Vereinsschriften, Wortmarke in der
Papier-Fassung (`pdf_style.paper_wordmark()`, aus `assets/print/tls-wordmark.png` errechnet), QR ohne Logo in der Mitte.
Das Stationsschild verlinkt per QR die Turnierseite („Ergebnis melden“) und nennt „Gerät · Spiel“ (Spiel der Station,
sonst des Turniers). Der Druck-Aufsteller (`print_layouts.station_stands`) folgt seit #2781 demselben Aufbau wie das
Schild quer, auf dunklem Grund in CMYK, mit dem Aufruf „Scannen und anmelden“. Die Check-in-Liste hat vorn das Abhak-Kästchen (4 mm), rechts
„Unterschrift“ und „Notiz“ als Schreiblinie, 9-mm-Zeilen und kein Sponsorenband.

Mit Aufbau verbunden und darum nicht nur Werte: der neue Kopf (Dokumentart rechts), der Titelblock, das Sponsorenband und die
Premium-Urkunde. Diese Teile kommen in eigenen PRs, wenn die Vorgabe abgenommen ist.
