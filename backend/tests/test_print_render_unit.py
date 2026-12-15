"""Bildschirm-Fassungen der Druck-PDFs (#2781, Teil 2): PNG-Vorschau, Bildschirm-PDF und QR-Prüfung durch Dekodieren."""

from __future__ import annotations

import io
import pathlib
import sys

import pymupdf
import pytest
from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from services import print_layouts, print_render, print_sources  # noqa: E402
from test_print_pdfs_unit import URL, data  # noqa: E402


def test_vorschau_ist_ein_png_im_endformat_ohne_beschnitt():
    pdf, _ = print_layouts.event_flyer(data(), "a6")
    image = Image.open(io.BytesIO(print_render.preview_png(pdf, 2)))
    assert image.format == "PNG" and image.mode == "RGB"
    assert (
        abs(image.width - print_render.PREVIEW_WIDTH) <= 2
    )  # PDFium rundet die Ränder
    # A6 ist 105 × 148 mm - ohne die 3 mm Beschnitt rundum.
    assert image.height / image.width == pytest.approx(148 / 105, abs=0.01)
    with pytest.raises(IndexError):
        print_render.preview_png(pdf, 3)


def test_bildschirm_pdf_ist_rgb_im_endformat():
    pdf, _ = print_layouts.poster(data(), "a3")
    screen = print_render.screen_pdf(pdf, "Plakat")
    doc = pymupdf.open(stream=screen, filetype="pdf")
    assert doc.page_count == 1
    page = doc[0]
    assert (
        round(page.rect.width / 72 * 25.4) == 297
        and round(page.rect.height / 72 * 25.4) == 420
    )
    for image in page.get_images(full=True):
        assert doc.xref_get_key(image[0], "ColorSpace") == ("name", "/DeviceRGB")
    # Klein genug zum Anhängen an eine Mail, auch beim Plakat.
    assert len(screen) < 400_000


@pytest.mark.parametrize(
    "build, fmt",
    [
        (print_layouts.event_flyer, "a6"),
        (print_layouts.event_flyer, "a5"),
        (print_layouts.poster, "a3"),
        (print_layouts.poster, "a2"),
    ],
)
def test_qr_code_wird_dekodiert(build, fmt):
    pdf, _ = build(data(), fmt)
    assert URL in print_render.decode_qr(pdf)
    assert print_render.check_qr(pdf, URL, "Flyer") is None


def test_qr_code_auf_dem_aufsteller_wird_dekodiert():
    pdf, _ = print_layouts.station_stands(data(), [{"name": "1"}, {"name": "2"}])
    assert print_render.decode_qr(pdf, [1]) == [URL]


def test_falscher_oder_unlesbarer_qr_code_warnt():
    pdf, _ = print_layouts.poster(data(), "a3")
    warning = print_render.check_qr(pdf, "https://lionsquad.at/anders", "Plakat A3")
    assert warning and warning.startswith("Plakat A3:") and "führt nicht" in warning
    # Ein Blatt ohne lesbaren Code (hier: nur die Vorderseite des Flyers).
    flyer, _ = print_layouts.event_flyer(data(), "a6")
    warning = print_render.check_qr(flyer, URL, "Flyer A6", pages=[1])
    assert warning and "nicht lesen" in warning


def test_eigene_drucktexte_ueberschreiben_nur_gefuellte_felder():
    assert print_sources.text_overrides({"title": "  ", "kicker": None}) == {}
    out = print_sources.text_overrides(
        {
            "title": "Sommer-Cup",
            "message": "**Fett** und kurz",
            "cta": "Jetzt dabei sein",
            "photo_url": "x",
        }
    )
    assert out == {
        "title": "Sommer-Cup",
        "message": "Fett und kurz",
        "cta": "Jetzt dabei sein",
    }


def test_qr_code_ohne_foto_auf_plakat_a2_und_aufsteller():
    # Hier übersah der klassische Mehrfach-Detektor von OpenCV den Code - die Prüfung darf das nicht.
    url = "https://lionsquad.at/tournaments/turnier"
    plain = data(url=url, photo=None, kicker="")
    for pdf in (
        print_layouts.poster(plain, "a2")[0],
        print_layouts.station_stands(plain, [{"name": "Station 1"}])[0],
    ):
        assert print_render.decode_qr(pdf) == [url]
