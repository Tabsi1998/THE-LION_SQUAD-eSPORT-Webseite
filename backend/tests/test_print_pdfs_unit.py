"""Druck-PDFs aus Events (#2781): Maße mit Beschnitt, nur CMYK, eingebettete Schriften, QR, Warnungen, Texte.

Geprüft wird die erzeugte Datei selbst (PyMuPDF liest sie wie ein Prüfprogramm der Druckerei), nicht nur, dass ein
PDF herauskommt.
"""

from __future__ import annotations

import io
import pathlib
import re
import sys
from datetime import datetime, timezone

import pymupdf
import pytest
from PIL import Image
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import print_kit as kit  # noqa: E402
from services import print_layouts, print_sources  # noqa: E402
from services.club_name import CLUB_NAME  # noqa: E402

URL = "https://lionsquad.at/events/weberei-lions-cup-1"


def photo(width=2400, height=1600) -> Image.Image:
    image = Image.new("RGB", (width, height), (30, 110, 160))
    for x in range(0, width, 120):
        image.paste((220, 80, 40), (x, 0, x + 60, height))
    return image


def data(**overrides) -> dict:
    base = {
        "title": "Weberei Lions Cup #1",
        "kicker": "Mario Kart 8 Deluxe",
        "label": "Turnier",
        "date_line": "So 31.01.2027",
        "time_line": "ab 13:30",
        "place_line": "Kulturweberei, Telfs",
        "message": "Ein Nachmittag voller Rennen – anmelden, mitfahren, gewinnen.",
        "program": [("13:00", "Check-in"), ("13:30", "Start"), ("16:00", "Finale")],
        "url": URL,
        "url_label": print_sources.url_label(URL),
        "socials": ["Instagram", "Discord"],
        "sponsors": [
            {"name": "Sponsor Eins", "path": None},
            {"name": "Partner Zwei", "path": None},
        ],
        "photo": photo(),
        "facts": [
            ("So 31.01.", "Datum"),
            ("13:30", "Start"),
            ("Telfs", "Ort"),
            ("32", "Plätze"),
        ],
    }
    base.update(overrides)
    return base


def pages(pdf: bytes) -> pymupdf.Document:
    return pymupdf.open(stream=pdf, filetype="pdf")


def size_mm(rect) -> tuple[float, float]:
    return round(rect.width / mm, 1), round(rect.height / mm, 1)


@pytest.mark.parametrize(
    "build, fmt, trim, count",
    [
        (print_layouts.event_flyer, "a6", (105, 148), 2),
        (print_layouts.event_flyer, "a5", (148, 210), 2),
        (print_layouts.poster, "a3", (297, 420), 1),
        (print_layouts.poster, "a2", (420, 594), 1),
    ],
)
def test_format_mit_beschnitt_und_druckboxen(build, fmt, trim, count):
    pdf, _ = build(data(), fmt)
    doc = pages(pdf)
    assert doc.page_count == count
    for page in doc.pages():
        assert size_mm(page.mediabox) == (trim[0] + 6, trim[1] + 6)
        assert size_mm(page.bleedbox) == (trim[0] + 6, trim[1] + 6)
        assert size_mm(page.trimbox) == trim
        # Die TrimBox sitzt 3 mm innen.
        assert round(page.trimbox.x0 / mm, 1) == 3.0


def test_aufsteller_eine_seite_je_station_a4_quer():
    stations = [
        {"name": "1"},
        {"name": "2", "notes": "Controller bitte zurücklegen"},
        {"name": "PC-12"},
    ]
    pdf, _ = print_layouts.station_stands(data(), stations)
    doc = pages(pdf)
    assert doc.page_count == 3
    assert {size_mm(page.trimbox) for page in doc.pages()} == {(297.0, 210.0)}
    text = doc[1].get_text()
    assert "Controller bitte zurücklegen" in text and "STATION" in text.replace(" ", "")


def test_aufsteller_ohne_stationen_ist_ein_leeres_schild():
    pdf, _ = print_layouts.station_stands(data(), [])
    assert pages(pdf).page_count == 1


def _flat(page) -> str:
    return "".join(page.get_text().split())


def test_aufsteller_nach_schilder_regel_inhalt_und_reihenfolge():
    """Wie das Büro-Schild (pdf-stil.md, „Schilder und Aushänge“): Kicker, Name, Gerät · Spiel, Hinweis, QR mit
    Aufruf und Adresse, unten Sponsor und Zähler - nur dunkel und in CMYK."""
    stations = [
        {
            "name": "Station 1",
            "device_type": "switch",
            "game": "Mario Kart 8 Deluxe",
            "notes": "Bitte leise",
        },
        {"name": "Station 2", "sponsor": {"name": "Stations-Sponsor", "path": None}},
    ]
    doc = pages(
        print_layouts.station_stands(data(cta="Scannen und anmelden"), stations)[0]
    )
    first = _flat(doc[0])
    order = ["SPIELSTATION", "STATION1", "SWITCH·MARIOKART8DELUXE", "Bitteleise"]
    assert all(part in first for part in order), first
    assert [first.index(part) for part in order] == sorted(
        first.index(part) for part in order
    )
    assert (
        "SCANNENUNDANMELDEN" in first
        and "lionsquad.at/events/weberei-lions-cup-1" in first
    )
    assert "https://" not in doc[0].get_text()
    assert "Station1von2" in first and "Station2von2" in _flat(doc[1])
    # Ohne eigenen Sponsor gilt der erste des Events, mit eigenem nur dieser.
    assert "UNTERSTÜTZTVON" in first and "SponsorEins" in first
    second = _flat(doc[1])
    assert "Stations-Sponsor" in second and "SponsorEins" not in second


def test_aufsteller_ohne_sponsor_zeigt_die_vereinszeile():
    doc = pages(print_layouts.station_stands(data(sponsors=[]), [{"name": "1"}])[0])
    text = _flat(doc[0])
    assert "UNTERSTÜTZTVON" not in text
    assert f"{CLUB_NAME}·LIONSQUAD.AT".replace(" ", "") in text


def _spans(page):
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            yield from line["spans"]


def test_aufsteller_name_in_asap_bold_in_der_textspalte():
    long_name = "Riesengroße Spielstation mit einem viel zu langen Namen für jedes Schild der Welt"
    doc = pages(print_layouts.station_stands(data(), [{"name": long_name}])[0])
    page = doc[0]
    bleed = 3 * mm
    name_spans = [span for span in _spans(page) if span["size"] >= 39]
    assert name_spans and len(name_spans) <= 2
    for span in name_spans:
        assert "Asap" in span["font"] and "Bold" in span["font"]
        # Textspalte: 62 % der Breite, der QR steht rechts daneben.
        assert span["bbox"][2] - bleed <= 297 * mm * 0.62
    assert name_spans[-1]["text"].endswith("…")


def test_aufsteller_qr_mindestens_60_mm():
    pdf, warnings = print_layouts.station_stands(data(), [{"name": "1"}])
    assert warnings == []
    assert print_layouts.STAND_QR_MM >= 60


def _all_pdfs():
    yield print_layouts.event_flyer(data(), "a6")[0]
    yield print_layouts.poster(data(photo=None), "a3")[0]
    yield print_layouts.station_stands(data(), [{"name": "1"}])[0]


@pytest.mark.parametrize("pdf", list(_all_pdfs()))
def test_nur_cmyk_und_eingebettete_schriften(pdf):
    doc = pages(pdf)
    for page in doc.pages():
        fonts = page.get_fonts(full=True)
        assert fonts, "keine Schrift gefunden"
        for font in fonts:
            # (xref, ext, type, basefont, ...): eingebettet heißt, die Datei steckt drin (ext nicht „n/a“).
            assert font[1] != "n/a", f"Schrift nicht eingebettet: {font[3]}"
            assert "Asap" in font[3] or "Rajdhani" in font[3]
        content = page.read_contents().decode("latin-1")
        assert not re.search(r"(^|\s)(rg|RG)(\s|$)", content), "RGB-Farbe im Inhalt"
        for image in page.get_images(full=True):
            xref, smask = image[0], image[1]
            assert doc.xref_get_key(xref, "ColorSpace") == ("name", "/DeviceCMYK")
            if smask:
                assert doc.xref_get_key(smask, "ColorSpace") == ("name", "/DeviceGray")


def test_farben_unter_dem_gesamtfarbauftrag():
    for color in (
        kit.INK,
        kit.INK_LIGHT,
        kit.BLUE,
        kit.BLUE_DEEP,
        kit.TEXT_SOFT,
        kit.TEXT_MUTED,
        kit.LINE,
        kit.QR_BLACK,
    ):
        assert kit.color_tac(color) <= kit.MAX_TAC
    assert (kit.BLUE.cyan, kit.BLUE.magenta, kit.BLUE.yellow, kit.BLUE.black) == (
        0.73,
        0.13,
        0,
        0,
    )
    # Jeder Bildpunkt eines Fotos bleibt unter 300 %, auch reines Schwarz und satte Farben.
    probe = Image.new("RGB", (6, 1))
    for index, rgb in enumerate(
        [
            (0, 0, 0),
            (255, 0, 0),
            (0, 0, 255),
            (20, 20, 20),
            (35, 170, 225),
            (255, 255, 255),
        ]
    ):
        probe.putpixel((index, 0), rgb)
    for pixel in kit.to_cmyk(probe).get_flattened_data():
        assert sum(pixel) <= kit.MAX_TAC * 255


def test_foto_laeuft_ohne_kante_in_den_grund():
    # Der Anthrazit-Grund und ein anthrazitfarbener Bildpunkt ergeben dieselben CMYK-Werte.
    pixel = kit.to_cmyk(Image.new("RGB", (1, 1), kit.INK_RGB)).getpixel((0, 0))
    expected = tuple(
        round(value * 255)
        for value in (kit.INK.cyan, kit.INK.magenta, kit.INK.yellow, kit.INK.black)
    )
    assert all(abs(a - b) <= 1 for a, b in zip(pixel, expected))


def test_kleines_bild_warnt_mit_dpi():
    _, warnings = print_layouts.poster(data(photo=photo(600, 400)), "a2")
    assert any("dpi" in warning and "A2" in warning for warning in warnings)
    _, warnings = print_layouts.event_flyer(data(photo=photo(2400, 1600)), "a6")
    assert warnings == []


def test_ohne_foto_und_ohne_sponsoren_entsteht_trotzdem_ein_blatt():
    pdf, warnings = print_layouts.poster(
        data(photo=None, sponsors=[], facts=[], kicker="", message=""), "a3"
    )
    assert pages(pdf).page_count == 1
    assert warnings == []


def test_qr_raster_entspricht_der_kodierung_des_links():
    """Der gezeichnete QR ist genau die Kodierung des Links: jedes Modul an seinem Platz (Schwarz/Weiß abgetastet)."""
    buffer = io.BytesIO()
    size = 60.0
    c = pdf_canvas.Canvas(buffer, pagesize=(size * mm, size * mm))
    c.scale(mm, mm)
    kit.draw_qr(c, URL, 0, 0, size)
    c.save()
    page = pages(buffer.getvalue())[0]
    zoom = 8
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), colorspace=pymupdf.csGRAY)
    matrix = kit.qr_matrix(URL)
    count = len(matrix)
    quiet = size * 0.09
    module = (size - 2 * quiet) / count
    px_per_mm = pix.width / size
    for row in range(count):
        for col in range(count):
            x = int((quiet + (col + 0.5) * module) * px_per_mm)
            y = int((quiet + (row + 0.5) * module) * px_per_mm)
            dark = pix.pixel(x, y)[0] < 128
            assert dark == matrix[row][col], (row, col)


def test_qr_zu_klein_warnt():
    sheet = kit.Sheet("a6", "a6")
    kit.check_qr_size(sheet, URL + "?" + "x" * 400, 20)
    assert sheet.warnings and "QR-Code" in sheet.warnings[0]
    sheet = kit.Sheet("a6", "a6")
    kit.check_qr_size(sheet, URL, 30)
    assert sheet.warnings == []


def test_lange_namen_werden_gekuerzt_statt_ueber_den_rand():
    long_title = "Ein sehr langer Turniername " * 12
    pdf, _ = print_layouts.poster(data(title=long_title, kicker="Ü" * 80), "a3")
    page = pages(pdf)[0]
    trim = page.trimbox
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            x0, _, x1, _ = line["bbox"]
            assert x0 >= trim.x0 - 0.5 and x1 <= trim.x1 + 0.5, line["spans"][0]["text"]


def test_vereinsname_bleibt_exakt_in_versalien():
    assert kit.caps(f"Cup von {CLUB_NAME}") == f"CUP VON {CLUB_NAME}"


def test_markdown_weg_inhalt_bleibt():
    assert (
        kit.clean_text("## **Weberei** Lions Cup #1 – [Infos](https://x.at)")
        == "Weberei Lions Cup #1 – Infos"
    )
    assert kit.clean_text("Team_A ist dabei") == "Team_A ist dabei"
    assert kit.clean_text("Wort " * 100, 30).endswith("…")


# ---------- Daten ----------


def test_datum_und_zeit_in_wiener_zeit():
    start = datetime(2027, 1, 31, 12, 30, tzinfo=timezone.utc)  # 13:30 in Wien
    assert print_sources.date_line(start) == "So 31.01.2027"
    assert print_sources.time_line(start) == "ab 13:30"
    assert (
        print_sources.time_line(
            start, datetime(2027, 1, 31, 12, 0, tzinfo=timezone.utc)
        )
        == "Einlass 13:00 · Beginn 13:30"
    )
    assert (
        print_sources.date_line(start, datetime(2027, 2, 1, 15, 0, tzinfo=timezone.utc))
        == "So 31.01. – Mo 01.02.2027"
    )
    assert (
        print_sources.date_line(
            datetime(2026, 12, 31, 12, 0, tzinfo=timezone.utc),
            datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc),
        )
        == "Do 31.12.2026 – Fr 01.01.2027"
    )
    # Ein reiner Tag bekommt keine erfundene Uhrzeit.
    assert print_sources.time_line("2027-01-31") == ""
    assert print_sources.short_date(start) == "So 31.01."


def test_programm_aus_freitext():
    text = "## Ablauf\n- 13:00 Check-in\n13.30 – Start der Gruppen\n\n16:00-17:00 Finale\nSiegerehrung danach"
    assert print_sources.program_from_text(text) == [
        ("", "Ablauf"),
        ("13:00", "Check-in"),
        ("13:30", "Start der Gruppen"),
        ("16:00", "Finale"),
        ("", "Siegerehrung danach"),
    ]


def test_programm_aus_turnieren_mit_spiel():
    tournaments = [
        {
            "title": "Mario Kart Cup",
            "game_id": "mk",
            "start_date": "2027-01-31T12:30:00+00:00",
        },
        {
            "title": "FIFA Abend",
            "game_id": "fc",
            "start_date": "2027-01-31T17:00:00+00:00",
        },
    ]
    rows = print_sources.program_from_tournaments(
        tournaments, {"mk": "Mario Kart 8 Deluxe", "fc": "EA Sports FC 26"}
    )
    assert rows == [
        ("13:30", "Mario Kart Cup · Mario Kart 8 Deluxe"),
        ("18:00", "FIFA Abend · EA Sports FC 26"),
    ]


def test_ort_kanaele_link_und_reihenfolge():
    assert (
        print_sources.place_line({"location": "Kulturweberei", "city": "Telfs"})
        == "Kulturweberei, Telfs"
    )
    assert print_sources.place_line({"location": "Telfs", "city": "Telfs"}) == "Telfs"
    assert print_sources.place_line({"is_online": True}) == "Online"
    assert (
        print_sources.url_label("https://lionsquad.at/events/x/")
        == "lionsquad.at/events/x"
    )
    links = [
        {"label": "Instagram", "url": "https://i"},
        {"label": "TikTok", "url": "https://t", "enabled": False},
        {"label": "Discord", "url": ""},
    ]
    assert print_sources.social_labels(links) == ["Instagram"]
    names = ["Station 10", "Station 2", "Station 1"]
    assert sorted(names, key=print_sources.natural_key) == [
        "Station 1",
        "Station 2",
        "Station 10",
    ]
    assert (
        print_sources.first_paragraph("\n\n**Willkommen** beim Cup!\n\nZweiter Absatz")
        == "Willkommen beim Cup!"
    )


def test_kein_kurzwort_allein_in_der_letzten_zeile():
    width = kit.text_width("Weberei Lions Cup", kit.FONT_BOLD, kit.pt(86)) + 1
    lines, size = kit.fit_lines(
        "Weberei Lions Cup #1", kit.FONT_BOLD, kit.pt(86), kit.pt(40), width, 3
    )
    assert lines == ["Weberei Lions Cup #1"] and size < kit.pt(86)


# ---------- Druck-Stil (docs/entwicklung/druck-stil.md): Flyer und Plakat in der Ordnung der Schilder ----------

STYLE_SHEETS = [
    (print_layouts.event_flyer, "a6", 2.0),
    (print_layouts.event_flyer, "a5", 2.0),
    (print_layouts.poster, "a3", 4.0),
    (print_layouts.poster, "a2", 4.0),
]


@pytest.mark.parametrize("build, fmt, edge_mm", STYLE_SHEETS)
def test_druck_stil_kante_oben_und_wortmarke_mittig(build, fmt, edge_mm):
    doc = pages(build(data(), fmt)[0])
    scale = kit.Sheet(fmt, "a6" if build is print_layouts.event_flyer else "a3").scale
    for page in doc.pages():
        width = page.mediabox.width
        # Türkise Kante über die ganze Breite, oben bis in den Beschnitt (3 mm + Kante).
        edges = [
            d["rect"]
            for d in page.get_drawings()
            if d.get("fill")
            and d["fill"][2] > 0.8
            and d["fill"][0] < 0.2
            and d["rect"].y0 <= 0.5
            and d["rect"].width >= width - 0.5
        ]
        assert edges, fmt
        assert round(edges[0].height / mm, 1) == round(3.0 + edge_mm * scale, 1)
        # Die Wortmarke (das letzte Bild, über dem Foto) steht mittig.
        x0, y0, x1, _ = page.get_image_info()[-1]["bbox"]
        assert abs((x0 + x1) / 2 - width / 2) < 1.0 and y0 > edges[0].y1


def test_druck_stil_kicker_art_und_spiel_und_aufruf_wie_beim_aufsteller():
    flyer = pages(print_layouts.event_flyer(data(cta="Jetzt anmelden"), "a6")[0])
    front, back = _flat(flyer[0]), _flat(flyer[1])
    assert "TURNIER·MARIOKART8DELUXE" in front
    assert "SO31.01.2027·AB13:30" in front and "LIONSQUAD.AT" in front
    assert "SCANNENUNDANMELDEN" in back and "https://" not in flyer[1].get_text()
    poster = _flat(pages(print_layouts.poster(data(), "a3")[0])[0])
    assert "SCANNENUNDANMELDEN" in poster and "TURNIER·MARIOKART8DELUXE" in poster
    # Das Datum steht beim Plakat nur in den Fakten.
    assert "SO31.01.2027" not in poster and "DATUM" in poster and "So31.01." in poster
    # Ohne Anmeldung („Alle Infos“) verspricht der Aufruf keine; eigener Text steht in Versalien.
    infos = _flat(pages(print_layouts.event_flyer(data(cta="Alle Infos"), "a6")[0])[1])
    assert "SCANNENFÜRALLEINFOS" in infos and "ANMELDEN" not in infos
    own = _flat(pages(print_layouts.poster(data(cta="Gleich dabei sein"), "a3")[0])[0])
    assert "GLEICHDABEISEIN" in own


@pytest.mark.parametrize("build, fmt", [(b, f) for b, f, _ in STYLE_SHEETS])
def test_druck_stil_sponsoren_in_feldern_ohne_band_und_ohne_kasten(
    build, fmt, monkeypatch
):
    """``UNTERSTÜTZT VON`` wie Aufsteller und Schilder; kein weißer Streifen, kein Kasten, keine Bergkante."""

    def forbidden(*_args, **_kwargs):
        raise AssertionError("gehört nicht auf Flyer und Plakat")

    # Weißes Band, Glasfläche und Wasserzeichen-Löwe gibt es im Baukasten nicht mehr; die Bergkante hat nur der
    # Aufsteller.
    for name in ("footer_band", "draw_panel", "draw_mascot"):
        assert not hasattr(kit, name), name
    monkeypatch.setattr(kit, "draw_mountains", forbidden)
    doc = pages(build(data(photo=None), fmt)[0])
    for page in doc.pages():
        # Kein weißer Streifen über die ganze Breite (der alte Sponsorenstreifen).
        assert not [
            d
            for d in page.get_drawings()
            if d.get("fill")
            and min(d["fill"]) > 0.95
            and d["rect"].width >= page.mediabox.width * 0.9
        ], fmt
    text = "".join(_flat(page) for page in doc.pages())
    assert "UNTERSTÜTZTVON" in text and "SponsorEins" in text and "PartnerZwei" in text
    assert "MITUNTERSTÜTZUNG" not in text
    without = pages(build(data(sponsors=[]), fmt)[0])
    last = _flat(without[without.page_count - 1])
    assert "UNTERSTÜTZTVON" not in last
    assert f"{CLUB_NAME}·LIONSQUAD.AT".replace(" ", "") in last


def test_flyer_programm_hoechstens_acht_zeilen_rest_online():
    program = [(f"{10 + i}:00", f"Punkt {i}") for i in range(11)]
    back = _flat(pages(print_layouts.event_flyer(data(program=program), "a6")[0])[1])
    assert "PROGRAMM" in back and "Punkt0" in back
    assert "Punkt10" not in back and "weitere–allesonline" in back
    # Ohne Programm entfällt die Überschrift, der QR-Block bleibt.
    empty = _flat(pages(print_layouts.event_flyer(data(program=[]), "a6")[0])[1])
    assert "PROGRAMM" not in empty and "SCANNENUNDANMELDEN" in empty


@pytest.mark.parametrize("build, fmt", [(b, f) for b, f, _ in STYLE_SHEETS])
def test_druck_stil_text_bleibt_im_sicherheitsabstand(build, fmt):
    long = data(
        title="Ein sehr langer Turniername " * 8,
        message="Viel zu viel Text für eine Kernbotschaft " * 8,
        place_line="Ein Ort mit einem wirklich sehr langen Namen " * 4,
    )
    sheet = kit.Sheet(fmt, "a6" if build is print_layouts.event_flyer else "a3")
    safe = 5.0 if min(sheet.trim) < 150 else 10.0
    for page in pages(build(long, fmt)[0]).pages():
        trim = page.trimbox
        for span in _spans(page):
            x0, y0, x1, y1 = span["bbox"]
            assert x0 >= trim.x0 + safe * mm - 1.5, span["text"]
            assert x1 <= trim.x1 - safe * mm + 1.5, span["text"]
            assert y1 <= trim.y1 - safe * mm + 1.5, span["text"]
