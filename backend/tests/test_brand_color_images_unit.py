"""Gespeicherte Hilfe- und Doku-Bilder zeigen die Vereinsfarbe, nicht das alte Blau (#2733).

`contracts/bilder_altes_blau.txt` ist eine Ratsche: Dort stehen die Doku-Screenshots, für die es noch keine
wiederholbare Aufnahme gibt. Neue Bilder mit dem alten Ton schlagen fehl, und ein neu aufgenommenes Bild muss
aus der Liste raus. Neu aufnehmen mit scripts/render_doc_images.py, e2e/hilfe-bilder.spec.js bzw. e2e/doku-bilder/
(DOKU_BILDER=1), nicht umfärben.
"""
from __future__ import annotations

import pathlib

from PIL import Image, ImageChops, ImageColor

from services.brand_colors import BRAND_RGB, LEGACY_BRAND_HEX

ROOT = pathlib.Path(__file__).resolve().parents[2]
OLD = ImageColor.getrgb(LEGACY_BRAND_HEX)
FOLDERS = ("docs", "frontend/src/hilfe/bilder")
OPEN_LIST = pathlib.Path(__file__).parent / "contracts" / "bilder_altes_blau.txt"


def _pixels_near(image: Image.Image, colour: tuple[int, int, int]) -> int:
    """Zahl der Pixel, die in jedem Kanal höchstens 2 neben `colour` liegen (Kompression)."""
    difference = ImageChops.difference(image, Image.new("RGB", image.size, colour))
    red, green, blue = difference.split()
    worst = ImageChops.lighter(ImageChops.lighter(red, green), blue)
    return sum(worst.histogram()[:3])


def _shows_old_colour(path: pathlib.Path) -> bool:
    with Image.open(path) as source:
        image = source.convert("RGB")
    old = _pixels_near(image, OLD)
    # Einzelne Pixel entstehen an Kanten und in Verläufen von selbst.
    return old >= 40 and old > _pixels_near(image, BRAND_RGB)


def test_only_listed_images_still_show_the_old_blue():
    found = {
        path.relative_to(ROOT).as_posix()
        for folder in FOLDERS
        for path in (ROOT / folder).rglob("*")
        if path.suffix.lower() in {".png", ".webp", ".jpg", ".jpeg"} and _shows_old_colour(path)
    }
    listed = set(OPEN_LIST.read_text("utf-8").split())

    assert sorted(found - listed) == [], "Bild zeigt das alte Blau - neu aufnehmen"
    assert sorted(listed - found) == [], "Bild ist erledigt - aus contracts/bilder_altes_blau.txt streichen"
