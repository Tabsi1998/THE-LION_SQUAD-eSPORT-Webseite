# PDF-Stil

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
python scripts/pdf_previews.py /tmp/pdf-vorschau --only urkunde qr-schild
```

## Wächter

`backend/tests/test_pdf_style_unit.py` prüft

- an jedem PDF aus `backend/tests/pdf_catalog.py` die Kennung `STYLE_MARK` im Feld „Creator“ und dass nur die Schriften
  des Stils vorkommen (Bildschirm: Helvetica-Familie und Courier; Druck: Asap und Rajdhani),
- dass jeder PDF-Baustein (`pdf_service.pdf_*`, die Layouts in `print_layouts`) im Katalog steht,
- dass kein Modul mit reportlab außerhalb von `pdf_style.py` eigene Farbwerte, Schriftnamen, `Canvas(` oder
  `SimpleDocTemplate(` mitbringt.

Ein neues PDF: Baustein bauen, mit `pdf_style.new_document` bzw. `pdf_style.new_canvas` anfangen, Farben und Schriften
aus `pdf_style` nehmen und einen Eintrag in `pdf_catalog.builders()` ergänzen.
