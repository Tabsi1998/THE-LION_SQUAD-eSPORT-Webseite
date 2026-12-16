"""Ein Logo-Paar plus Maskottchen, der Rest entsteht von selbst (#2073).

Der Admin lädt das Logo für dunklen Hintergrund (am besten als SVG), das Maskottchen und auf Wunsch ein Logo „quer“
und „hoch“ hoch. Daraus leitet die Website ab:

- Standard-Logo = das Logo für dunklen Hintergrund,
- Logo für hellen Hintergrund = dasselbe SVG mit ersetzter Linienfarbe (``#fff`` → ``logo_light_ink``),
- Favicon dunkel = das Maskottchen, Favicon hell = das umgefärbte Maskottchen,
- Standard-Favicon und QR-Logo = das Maskottchen auf einem Kreis in der Vereinsfarbe (``brand_favicon``),
- PNG-Größen des Standard-Favicons (16/32/180/192/512, 180 ist das ``apple-touch-icon``),
- Teilen-Banner 1200×630 aus Logo und Vereinsfarbe.

Jedes abgeleitete Feld bleibt ein normales Feld (Mails, PDF, Druck, TV und App lesen es wie bisher). Was automatisch
kam, steht zusätzlich in ``brand_auto``: Ein Feld ist **automatisch**, wenn es leer ist oder genau den Wert aus
``brand_auto`` trägt - jeder andere Wert ist eine eigene Datei und hat Vorrang. „Zurück auf automatisch“ heißt: Feld
leeren und speichern. Erzeugt wird nur neu, wenn sich die Quellen ändern (``brand_auto_key``).

Umfärben und Bereinigen sind der gemeinsame Baustein ``svg_safe`` (auch für die Shop-Motive, #2069).
"""
from __future__ import annotations

import hashlib
import json
import logging
from pathlib import Path
from urllib.parse import urlparse

from PIL import Image, ImageDraw

from services import brand_favicon, svg_logo, svg_safe
from services.brand_colors import brand_or_default

logger = logging.getLogger(__name__)

# Was der Admin hochlädt.
SOURCE_FIELDS = ("logo_dark_url", "mascot_url", "logo_wide_url", "logo_tall_url")
# Was daraus entsteht (und sich einzeln überschreiben lässt).
AUTO_FIELDS = (
    "logo_url", "logo_light_url", "favicon_url", "favicon_light_url", "favicon_dark_url", "qr_logo_url",
    "share_banner_url",
)
# Ändert sich eins davon, wird neu abgeleitet.
TRIGGER_FIELDS = frozenset({*SOURCE_FIELDS, *AUTO_FIELDS, "primary_color", "logo_light_ink"})

DEFAULT_INK = "#0a0a0a"
ICON_SIZES = (16, 32, 180, 192, 512)
APPLE_TOUCH_SIZE = 180
BANNER_SIZE = (1200, 630)
BANNER_BACKGROUND = (10, 10, 10)
BANNER_STRIPE = 14
BANNER_LOGO_BOX = (960, 380)


def ink(branding: dict | None) -> str:
    """Die Linienfarbe der Hell-Variante - eine gültige Farbe aus ``logo_light_ink``, sonst Fast-Schwarz."""
    value = str((branding or {}).get("logo_light_ink") or "").strip()
    return svg_safe.normalize_color(value) if value.startswith("#") and svg_safe.normalize_color(value) else DEFAULT_INK


def _value(branding: dict, key: str) -> str:
    return str(branding.get(key) or "").strip()


def is_auto(branding: dict | None, field: str) -> bool:
    """Automatisch, wenn leer oder genau der zuletzt erzeugte Wert - sonst eine eigene Datei."""
    branding = branding or {}
    current = _value(branding, field)
    return not current or current == str((branding.get("brand_auto") or {}).get(field) or "")


def source_key(branding: dict) -> str:
    parts = {key: _value(branding, key) for key in SOURCE_FIELDS}
    parts["color"] = brand_or_default(branding.get("primary_color"))
    parts["ink"] = ink(branding)
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode("utf-8")).hexdigest()[:24]


def _upload_svg(url: str) -> Path | None:
    """Die bereinigte SVG-Datei hinter einer Upload-Adresse (nur direkt im öffentlichen Upload-Ordner)."""
    path = urlparse(url).path
    match = svg_logo._UPLOAD_SVG.fullmatch(path)
    if not match:
        return None
    candidate = Path(svg_logo.PUBLIC_UPLOAD_DIR) / f"{match.group(1)}.svg"
    return candidate if candidate.is_file() else None


def _raster(url: str) -> Image.Image | None:
    """Das Bild hinter einer Markenbild-Adresse als RGBA (ein SVG über seine PNG-Fassung)."""
    path = brand_favicon.asset_path(url)
    if path is None:
        return None
    with Image.open(path) as image:
        return image.convert("RGBA")


def _png(image: Image.Image) -> bytes:
    return svg_safe.png_bytes(image)


def light_svg(data: bytes, color: str) -> bytes:
    """Die Fassung für hellen Hintergrund: nur Weiß wird zur Linienfarbe, alle anderen Farben bleiben."""
    return svg_safe.recolor(data, {"#ffffff": color}, strict=False)


def square(image: Image.Image) -> Image.Image:
    """Auf den sichtbaren Teil beschnitten und mittig in ein durchsichtiges Quadrat gesetzt."""
    bbox = image.getchannel("A").getbbox()
    mark = image.crop(bbox) if bbox else image
    side = max(mark.width, mark.height)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.alpha_composite(mark, ((side - mark.width) // 2, (side - mark.height) // 2))
    return canvas


def icon_sizes(image: Image.Image) -> dict[int, bytes]:
    """Das Standard-Favicon in allen PNG-Größen."""
    base = square(image.convert("RGBA"))
    return {size: _png(base.resize((size, size), Image.Resampling.LANCZOS)) for size in ICON_SIZES}


def banner(logo: Image.Image, color_hex: str | None) -> Image.Image:
    """Teilen-Banner 1200×630: dunkler Grund, das Logo mittig, unten ein Streifen in der Vereinsfarbe."""
    width, height = BANNER_SIZE
    canvas = Image.new("RGBA", BANNER_SIZE, (*BANNER_BACKGROUND, 255))
    ImageDraw.Draw(canvas).rectangle((0, height - BANNER_STRIPE, width, height),
                                     fill=(*brand_favicon.hex_to_rgb(color_hex), 255))
    mark = logo.convert("RGBA")
    bbox = mark.getchannel("A").getbbox()
    if bbox:
        mark = mark.crop(bbox)
    scale = min(BANNER_LOGO_BOX[0] / mark.width, BANNER_LOGO_BOX[1] / mark.height)
    mark = mark.resize((max(1, round(mark.width * scale)), max(1, round(mark.height * scale))), Image.Resampling.LANCZOS)
    canvas.alpha_composite(mark, ((width - mark.width) // 2, (height - BANNER_STRIPE - mark.height) // 2))
    return canvas


class _Files:
    """Sammelt, was beim Ableiten abgelegt wird - die Route trägt es in die Medienliste ein."""

    def __init__(self):
        self.stored: list[dict] = []

    def png(self, data: bytes, name: str, size: tuple[int, int]) -> str:
        url, path = brand_favicon.store_png(data)
        self.stored.append({"url": url, "path": path, "size": len(data), "width": size[0], "height": size[1],
                            "original_filename": name, "mime": "image/png", "ext": "png"})
        return url

    def svg(self, data: bytes, name: str) -> str:
        stored = svg_logo.store(data, trim=False, directory=Path(svg_logo.PUBLIC_UPLOAD_DIR))
        url = f"/api/static/uploads/{stored['filename']}"
        self.stored.append({"url": url, "path": stored["path"], "size": stored["size"], "width": stored["width"],
                            "height": stored["height"], "original_filename": name, "mime": "image/svg+xml",
                            "ext": "svg"})
        return url


def _attempt(notes: list[str], label: str, make):
    try:
        return make()
    except svg_safe.SvgRejected as rejected:
        notes.append(f"{label}: {rejected.message}")
    except Exception as exc:  # ein kaputtes Bild darf das Speichern nie aufhalten
        logger.warning("[brand] %s nicht erzeugt: %s", label, type(exc).__name__)
        notes.append(f"{label}: ließ sich nicht erzeugen.")
    return None


def build_auto(branding: dict, files: _Files, notes: list[str]) -> dict[str, str | None]:
    """Die automatischen Werte aus den Quellen - legt dabei die neuen Dateien ab."""
    dark, mascot, wide = (_value(branding, key) for key in ("logo_dark_url", "mascot_url", "logo_wide_url"))
    color = brand_or_default(branding.get("primary_color"))
    line = ink(branding)
    auto: dict[str, str | None] = {field: None for field in AUTO_FIELDS}
    if dark:
        auto["logo_url"] = dark
        source = _upload_svg(dark)
        if source:
            auto["logo_light_url"] = _attempt(notes, "Logo für hellen Hintergrund",
                                              lambda: files.svg(light_svg(source.read_bytes(), line), "logo-light.svg"))
        else:
            notes.append("Logo für hellen Hintergrund: entsteht nur aus einem SVG - bitte eigene Datei hochladen.")
    if mascot:
        auto["favicon_dark_url"] = mascot
        source = _upload_svg(mascot)
        if source:
            auto["favicon_light_url"] = _attempt(notes, "Favicon hell",
                                                 lambda: files.svg(light_svg(source.read_bytes(), line), "favicon-light.svg"))
        else:
            notes.append("Favicon hell: entsteht nur aus einem SVG-Maskottchen - bitte eigene Datei hochladen.")
        image = _raster(mascot)
        if image is not None:
            size = brand_favicon.SIZE
            circle = _attempt(notes, "Standard-Favicon",
                              lambda: files.png(_png(brand_favicon.compose(image, brand_favicon.hex_to_rgb(color))),
                                                "favicon-universal.png", (size, size)))
            auto["favicon_url"] = circle
            auto["qr_logo_url"] = circle
    banner_source = wide or dark
    if banner_source:
        image = _raster(banner_source)
        if image is not None:
            auto["share_banner_url"] = _attempt(notes, "Teilen-Banner",
                                                lambda: files.png(_png(banner(image, color)), "share-banner.png", BANNER_SIZE))
    return auto


def _icons(favicon_url: str, files: _Files, notes: list[str]) -> dict[str, str] | None:
    image = _raster(favicon_url)
    if image is None:
        return None
    sizes = _attempt(notes, "Favicon-Größen", lambda: icon_sizes(image))
    if not sizes:
        return None
    return {str(size): files.png(data, f"favicon-{size}.png", (size, size)) for size, data in sizes.items()}


def derive(branding: dict | None, *, force: bool = False) -> dict:
    """Was im Branding zu setzen ist: ``updates`` (Felder plus ``brand_auto``, ``brand_auto_key``, ``brand_icons``),
    ``files`` (neu abgelegt) und ``notes`` (was nicht ging). Überschriebene Felder bleiben, wie sie sind."""
    branding = dict(branding or {})
    files, notes = _Files(), []
    previous = dict(branding.get("brand_auto") or {})
    key = source_key(branding)
    regenerate = force or key != branding.get("brand_auto_key")
    auto = build_auto(branding, files, notes) if regenerate else {field: previous.get(field) for field in AUTO_FIELDS}
    updates: dict = {}
    for field in AUTO_FIELDS:
        current = _value(branding, field)
        if not current or current == str(previous.get(field) or ""):
            if (auto.get(field) or None) != (branding.get(field) or None):
                updates[field] = auto.get(field)
    if regenerate:
        updates["brand_auto"] = auto
        updates["brand_auto_key"] = key
    favicon = updates.get("favicon_url", branding.get("favicon_url")) or ""
    if favicon != (branding.get("brand_icons_source") or "") or (force and favicon):
        updates["brand_icons"] = _icons(favicon, files, notes) if favicon else None
        updates["brand_icons_source"] = favicon
    return {"updates": updates, "files": files.stored, "notes": notes}

