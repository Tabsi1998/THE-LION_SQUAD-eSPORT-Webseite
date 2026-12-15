"""Druck-Baukasten (#2781): druckfertige PDFs für Flyeralarm aus Events, Turnieren und Stationen.

Jede Seite ist Endformat plus 3 mm Beschnitt rundum; TrimBox und BleedBox stehen im PDF. Farben sind DeviceCMYK
(Türkis #23AAE1 = C73 M13 Y0 K0), Fotos werden nach CMYK gewandelt, Schriften (Asap, Rajdhani) eingebettet, der
QR-Code ist ein Vektor in reinem Schwarz auf Weiß. Der Gesamtfarbauftrag bleibt unter 300 %.

Der Baukasten zeichnet nur - welche Daten auf das Blatt kommen, bestimmt ``services/print_sources``. Bilder, die im
Druck zu grob werden, landen in ``warnings`` statt still verpixelt auf dem Plakat.

PNG-Vorschau, Bildschirm-PDF und die QR-Prüfung durch Dekodieren stehen in ``services/print_render``. Noch offen:
PDF/X-4 mit Output-Intent (ISO Coated v2 300 %) - dafür fehlt das Farbprofil.
"""

from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageMath, ImageOps
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.lib.colors import CMYKColor
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from services.club_name import CLUB_NAME

ASSETS = Path(__file__).resolve().parents[1] / "assets" / "print"
BLEED_MM = 3.0

# Endformate in mm (Breite, Höhe). Die Layouts sind für ein Grundformat gezeichnet und skalieren mit dem Faktor.
FORMATS = {
    "a6": (105.0, 148.0),
    "a5": (148.0, 210.0),
    "a4": (210.0, 297.0),
    "a4-quer": (297.0, 210.0),
    "a3": (297.0, 420.0),
    "a2": (420.0, 594.0),
}

# Farben nur als CMYK (0..1). Die Grautöne entstehen mit derselben Rechnung wie die Fotos (``cmyk_values``), damit ein
# Foto, das in Anthrazit ausläuft, ohne Kante in den Grund übergeht.
INK_RGB = (22, 25, 29)  # Anthrazit #16191D


def cmyk_values(r: int, g: int, b: int) -> tuple[float, float, float, float]:
    """RGB (0..255) nach CMYK (0..1): voller Schwarzaufbau, darunter etwas Buntfarbe für ein tiefes Schwarz.

    Ohne Farbprofil gibt es keine „richtige“ Umrechnung; diese hält den Farbton, druckt Dunkles satt und bleibt beim
    Gesamtauftrag unter 300 % (reines Schwarz: C45 M30 Y30 K100 = 205 %).
    """
    c1, m1, y1 = 1 - r / 255, 1 - g / 255, 1 - b / 255
    k = min(c1, m1, y1)
    if k >= 1:
        c = m = y = 0.0
    else:
        c, m, y = ((v - k) / (1 - k) for v in (c1, m1, y1))
    rich = k**3
    return (
        min(c + 0.45 * rich, 1.0),
        min(m + 0.30 * rich, 1.0),
        min(y + 0.30 * rich, 1.0),
        k,
    )


def _cmyk(r: int, g: int, b: int) -> CMYKColor:
    return CMYKColor(*cmyk_values(r, g, b))


INK = _cmyk(*INK_RGB)
INK_LIGHT = _cmyk(33, 39, 47)
BLUE = CMYKColor(0.73, 0.13, 0, 0)  # Türkis #23AAE1 nach Markenvorgabe
BLUE_DEEP = _cmyk(16, 58, 80)
WHITE = CMYKColor(0, 0, 0, 0)
TEXT_SOFT = _cmyk(214, 219, 224)
TEXT_MUTED = _cmyk(140, 150, 160)
LINE = _cmyk(62, 72, 84)
QR_BLACK = CMYKColor(0, 0, 0, 1)
PAPER_TEXT = _cmyk(70, 80, 92)

MAX_TAC = 3.0  # Vorgabe der Druckerei (ISO Coated v2 300 %)
# Unter dieser Auflösung (im Druck) warnt der Admin; 300 dpi ist das Ziel der Druckerei.
DPI_WARN = 150
DPI_TARGET = 300

FONT_TEXT = "TLSPrint-Asap"
FONT_BOLD = "TLSPrint-Asap-Bold"
FONT_NUM = "TLSPrint-Rajdhani-Bold"


def register_fonts() -> None:
    """Asap und Rajdhani (SIL OFL, liegen in ``assets/print``) einmal anmelden; reportlab bettet Teilmengen ein."""
    registered = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in (
        (FONT_TEXT, "Asap-Regular.ttf"),
        (FONT_BOLD, "Asap-Bold.ttf"),
        (FONT_NUM, "Rajdhani-Bold.ttf"),
    ):
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(ASSETS / filename)))


def color_tac(color: CMYKColor) -> float:
    """Gesamtfarbauftrag einer Farbe (1.0 = 100 %)."""
    return color.cyan + color.magenta + color.yellow + color.black


@dataclass
class Sheet:
    """Ein Druckbogen: Endformat in mm, Faktor gegenüber dem Grundlayout und gesammelte Warnungen."""

    fmt: str
    base: str
    warnings: list[str] = field(default_factory=list)

    @property
    def trim(self) -> tuple[float, float]:
        return FORMATS[self.fmt]

    @property
    def scale(self) -> float:
        return FORMATS[self.fmt][0] / FORMATS[self.base][0]

    @property
    def page_size(self) -> tuple[float, float]:
        w, h = self.trim
        return (w + 2 * BLEED_MM) * mm, (h + 2 * BLEED_MM) * mm

    def warn(self, text: str) -> None:
        if text not in self.warnings:
            self.warnings.append(text)


def new_canvas(buffer: io.BytesIO, sheet: Sheet, title: str) -> pdf_canvas.Canvas:
    register_fonts()
    c = pdf_canvas.Canvas(
        buffer,
        pagesize=sheet.page_size,
        pageCompression=1,
        enforceColorSpace="cmyk",
        initialFontName=FONT_TEXT,
        initialFontSize=10,
    )
    c.setTitle(title)
    c.setAuthor(CLUB_NAME)
    c.setCreator("lionsquad.at Druck-Baukasten")
    return c


def begin_page(c: pdf_canvas.Canvas, sheet: Sheet) -> None:
    """Druckboxen setzen, den Grund bis in den Beschnitt malen und das Koordinatensystem auf das Grundlayout stellen
    (Ursprung unten links im Endformat, Einheit mm des Grundformats)."""
    page_w, page_h = sheet.page_size
    bleed = BLEED_MM * mm
    c.setCropBox((0, 0, page_w, page_h))
    c.setBleedBox((0, 0, page_w, page_h))
    c.setTrimBox((bleed, bleed, page_w - bleed, page_h - bleed))
    c.setArtBox((bleed, bleed, page_w - bleed, page_h - bleed))
    c.setFillColor(INK)
    c.rect(0, 0, page_w, page_h, stroke=0, fill=1)
    c.saveState()
    c.translate(bleed, bleed)
    c.scale(sheet.scale * mm, sheet.scale * mm)


def end_page(c: pdf_canvas.Canvas) -> None:
    c.restoreState()
    c.showPage()


def bleed_units(sheet: Sheet) -> float:
    """3 mm Beschnitt in Einheiten des Grundlayouts."""
    return BLEED_MM / sheet.scale


# ---------- Text ----------


def clean_text(value, limit: int = 0) -> str:
    """Eine Zeile ohne Markdown, Steuerzeichen und doppelte Leerzeichen."""
    text = str(value or "")
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # Nur Markdown-Zeichen, keine Inhalte: „Cup #1“ und „Team_A“ bleiben, Überschriften und Fett verschwinden.
    text = re.sub(r"(?m)^\s*(?:#{1,6}|>|[-*+]|\d+\.)\s+", "", text)
    text = re.sub(r"(\*\*|__|`|~~)", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,.;:–-") + "…"
    return text


def caps(text: str) -> str:
    """Versalien für Beschriftungen - der Vereinsname bleibt exakt (aus „eSPORTS“ würde sonst „ESPORTS“)."""
    parts = str(text or "").split(CLUB_NAME)
    return CLUB_NAME.join(part.upper() for part in parts)


def text_width(text: str, font: str, size: float) -> float:
    register_fonts()
    return pdfmetrics.stringWidth(text, font, size)


def wrap(
    text: str, font: str, size: float, max_width: float, max_lines: int
) -> list[str]:
    """Umbruch nach Wörtern; was nicht passt, endet mit „…“. Ein zu langes Wort wird hart gekürzt."""
    words = clean_text(text).split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        if not word:
            continue
        candidate = f"{current} {word}".strip()
        if text_width(candidate, font, size) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
        current = word
        while text_width(current, font, size) > max_width and len(current) > 1:
            # Ein Wort breiter als die Zeile (lange Namen, Links): hart teilen.
            cut = len(current)
            while cut > 1 and text_width(current[:cut], font, size) > max_width:
                cut -= 1
            lines.append(current[:cut])
            current = current[cut:]
    if current:
        lines.append(current)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and text_width(last + "…", font, size) > max_width:
            last = last[:-1].rstrip()
        lines = lines[: max_lines - 1] + [last + "…"]
    return lines


def fit_lines(
    text: str, font: str, start: float, minimum: float, max_width: float, max_lines: int
) -> tuple[list[str], float]:
    """Die größte Schrift zwischen ``start`` und ``minimum``, bei der der Text ganz und ohne geteilte Wörter passt."""
    whole = clean_text(text)
    size = start
    while size > minimum:
        lines = wrap(whole, font, size, max_width, max_lines)
        if " ".join(lines) == whole:
            return _no_orphan(
                whole, font, lines, size, max(minimum, size * 0.8), max_width, max_lines
            )
        size -= 0.5
    return wrap(whole, font, minimum, max_width, max_lines), minimum


def _no_orphan(whole, font, lines, size, floor, max_width, max_lines):
    """Ein Kurzwort allein in der letzten Zeile („Cup / #1“) sieht verloren aus: bis zu 20 % kleiner, wenn es dann
    eine Zeile weniger wird."""
    if len(lines) < 2 or len(lines[-1]) > 3:
        return lines, size
    smaller = size - 0.5
    while smaller >= floor:
        candidate = wrap(whole, font, smaller, max_width, max_lines)
        if " ".join(candidate) == whole and len(candidate) < len(lines):
            return candidate, smaller
        smaller -= 0.5
    return lines, size


def pt(value_mm: float) -> float:
    """Schriftgröße in mm des Grundlayouts aus Punkt (die Seite ist in mm skaliert)."""
    return value_mm * 0.3528


def tracked_width(text: str, font: str, size: float, tracking: float) -> float:
    return text_width(text, font, size) + tracking * size * max(len(text) - 1, 0)


def shorten(
    text: str, font: str, size: float, max_width: float, tracking: float = 0
) -> str:
    """Eine Zeile auf ``max_width`` kürzen (mit „…“), Sperrung eingerechnet."""
    if tracked_width(text, font, size, tracking) <= max_width:
        return text
    while text and tracked_width(text + "…", font, size, tracking) > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def draw_lines(
    c,
    lines: list[str],
    x: float,
    top: float,
    font: str,
    size_pt: float,
    color,
    *,
    leading: float = 1.12,
    align: str = "left",
    tracking: float = 0,
    max_width: float | None = None,
) -> float:
    """Zeilen ab ``top`` (Oberkante) zeichnen; gibt die Unterkante zurück. ``size_pt`` in Punkt. Mit ``max_width``
    wird jede Zeile notfalls gekürzt - für gesperrte Beschriftungen, die nicht umbrechen.
    """
    size = pt(size_pt)
    if max_width is not None:
        lines = [shorten(line, font, size, max_width, tracking) for line in lines]
    c.setFillColor(color)
    y = top - size * 0.80
    for line in lines:
        if tracking:
            obj = c.beginText()
            obj.setFont(font, size)
            obj.setCharSpace(tracking * size)
            width = tracked_width(line, font, size, tracking)
            start = (
                x - width / 2
                if align == "center"
                else (x - width if align == "right" else x)
            )
            obj.setTextOrigin(start, y)
            obj.textOut(line)
            obj.setCharSpace(0)  # Tc gilt im PDF über den Textblock hinaus
            c.drawText(obj)
        else:
            c.setFont(font, size)
            if align == "center":
                c.drawCentredString(x, y, line)
            elif align == "right":
                c.drawRightString(x, y, line)
            else:
                c.drawString(x, y, line)
        y -= size * leading
    return (
        y + size * leading - size * 0.22
    )  # Grundlinie der letzten Zeile minus Unterlänge


def block_height(lines: int, size_pt: float, leading: float = 1.12) -> float:
    """Höhe eines Blocks aus ``draw_lines`` - für Layouts, die von unten nach oben gebaut werden."""
    size = pt(size_pt)
    return size * 0.80 + max(lines - 1, 0) * size * leading + size * 0.22


# ---------- Bilder ----------


class _CmykWithAlpha(ImageReader):
    """CMYK-Bild mit eigener Alphamaske (SMask): Logos mit freiem Rand bleiben CMYK und frei gestellt."""

    def __init__(self, cmyk: Image.Image, alpha: Image.Image):
        super().__init__(cmyk)
        self._alpha = alpha

    def getRGBData(self):
        data = super().getRGBData()
        self._dataA = ImageReader(self._alpha)
        return data


def to_cmyk(image: Image.Image) -> Image.Image:
    """Ein Foto nach CMYK - dieselbe Rechnung wie ``cmyk_values``, je Bildpunkt."""
    r, g, b = image.convert("RGB").split()

    def channels(args):
        c1, m1, y1 = 1 - args["r"] / 255.0, 1 - args["g"] / 255.0, 1 - args["b"] / 255.0
        k = args["min"](args["min"](c1, m1), y1)
        room = args["max"](1 - k, 1e-6)
        rich = k * k * k
        return [
            ((c1 - k) / room + 0.45 * rich) * 255,
            ((m1 - k) / room + 0.30 * rich) * 255,
            ((y1 - k) / room + 0.30 * rich) * 255,
            k * 255,
        ]

    bands = ImageMath.lambda_eval(channels, r=r, g=g, b=b)
    # F nach L schneidet auf 0..255 ab; +0,5 rundet.
    return Image.merge(
        "CMYK", [band.im.point(lambda v: v + 0.5).convert("L") for band in bands]
    )


@lru_cache(maxsize=8)
def _asset(name: str, max_px: int) -> Image.Image:
    with Image.open(ASSETS / name) as source:
        image = source.convert("RGBA")
    image.thumbnail((max_px, max_px), Image.Resampling.LANCZOS)
    return image


def alpha_image(image: Image.Image) -> ImageReader:
    rgba = image.convert("RGBA")
    flat = Image.new("RGB", rgba.size, INK_RGB)
    flat.paste(rgba, mask=rgba.split()[3])
    return _CmykWithAlpha(to_cmyk(flat), rgba.split()[3])


def draw_wordmark(c, x: float, y: float, height: float) -> float:
    """Das offizielle Quer-Logo (wie im Website-Kopf), Unterkante bei ``y``; gibt die Breite zurück."""
    image = _asset("tls-wordmark.png", 1600)
    width = height * image.width / image.height
    c.drawImage(alpha_image(image), x, y, width=width, height=height, mask="auto")
    return width


def draw_mascot(
    c, x: float, y: float, height: float, *, opacity: float = 0.07, mirror: bool = False
) -> None:
    """Der Löwe als ruhiges Wasserzeichen: ein Hauch heller als der Grund, die Form kommt aus der Maske."""
    image = _asset("tls-mascot.png", 900)
    mix = tuple(int(ink + (240 - ink) * opacity) for ink in INK_RGB)
    alpha = image.split()[3]
    if mirror:
        alpha = ImageOps.mirror(alpha)
    width = height * image.width / image.height
    c.drawImage(
        _CmykWithAlpha(to_cmyk(Image.new("RGB", image.size, mix)), alpha),
        x,
        y,
        width=width,
        height=height,
        mask="auto",
    )


def open_photo(path: Path | None) -> Image.Image | None:
    if not path:
        return None
    try:
        with Image.open(path) as source:
            return (ImageOps.exif_transpose(source) or source).convert("RGB")
    except Exception:  # noqa: BLE001 - ein kaputtes Bild darf das PDF nicht verhindern
        return None


def effective_dpi(px_w: int, px_h: int, width_mm: float, height_mm: float) -> int:
    """Auflösung eines Bildes, das (beschnitten) eine Fläche füllt: die schwächere Achse zählt."""
    if width_mm <= 0 or height_mm <= 0:
        return 0
    scale = max(width_mm / px_w, height_mm / px_h)  # mm je Bildpunkt beim Füllen
    return int(25.4 / scale)


def draw_cover_photo(
    c,
    sheet: Sheet,
    photo: Image.Image | None,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    focus: tuple[int, int] = (50, 50),
    fade_bottom: float = 0.55,
    label: str = "Bild",
) -> bool:
    """Ein Foto füllt die Fläche (Grundlayout-Einheiten), unten läuft es in Anthrazit aus. Prüft die Auflösung."""
    if photo is None:
        return False
    w_mm, h_mm = w * sheet.scale, h * sheet.scale
    dpi = effective_dpi(photo.width, photo.height, w_mm, h_mm)
    if dpi < DPI_WARN:
        sheet.warn(
            f"{label}: nur {dpi} dpi im Druck ({sheet.fmt.upper()}), empfohlen {DPI_TARGET} dpi – "
            "größeres Bild hochladen."
        )
    target_ratio = w / h
    ratio = photo.width / photo.height
    if ratio > target_ratio:
        crop_w = int(photo.height * target_ratio)
        left = int((photo.width - crop_w) * focus[0] / 100)
        box = (left, 0, left + crop_w, photo.height)
    else:
        crop_h = int(photo.width / target_ratio)
        top = int((photo.height - crop_h) * focus[1] / 100)
        box = (0, top, photo.width, top + crop_h)
    image = photo.crop(box)
    # Nie hochrechnen; höchstens 300 dpi einbetten, damit das PDF handlich bleibt.
    max_w = int(w_mm / 25.4 * DPI_TARGET)
    if image.width > max_w:
        image = image.resize(
            (max_w, int(max_w / target_ratio)), Image.Resampling.LANCZOS
        )
    image = _fade(image, fade_bottom)
    reader = ImageReader(to_cmyk(image))
    c.drawImage(reader, x, y, width=w, height=h)
    return True


def _fade(image: Image.Image, fade_bottom: float) -> Image.Image:
    """Etwas abdunkeln (Text bleibt lesbar) und unten in Anthrazit auslaufen lassen."""
    width, height = image.size
    ink = Image.new("RGB", image.size, INK_RGB)
    mask = Image.new("L", (1, height))
    start = int(height * (1 - fade_bottom))
    for row in range(height):
        base = 70  # leichte Abdunklung überall
        if row >= start:
            t = (row - start) / max(height - start - 1, 1)
            base = int(70 + (255 - 70) * (t**1.4))
        top_band = int(height * 0.18)
        if row < top_band:  # oben etwas dunkler, damit das Logo trägt
            base = max(base, int(150 * (1 - row / top_band)))
        mask.putpixel((0, row), min(base, 255))
    return Image.composite(ink, image, mask.resize(image.size))


def draw_logo_tile(
    c, path: Path | None, x: float, y: float, w: float, h: float
) -> bool:
    """Ein Sponsorenlogo (helle Fassung) auf Weiß, eingepasst und nach CMYK gewandelt."""
    if not path:
        return False
    try:
        with Image.open(path) as source:
            image = source.convert("RGBA")
    except Exception:  # noqa: BLE001
        return False
    bbox = image.split()[3].getbbox()
    if bbox:
        image = image.crop(bbox)
    image.thumbnail((900, 900), Image.Resampling.LANCZOS)
    flat = Image.new("RGB", image.size, (255, 255, 255))
    flat.paste(image, mask=image.split()[3])
    ratio = image.width / image.height
    draw_w, draw_h = (w, w / ratio) if ratio > w / h else (h * ratio, h)
    c.drawImage(
        ImageReader(to_cmyk(flat)),
        x + (w - draw_w) / 2,
        y + (h - draw_h) / 2,
        width=draw_w,
        height=draw_h,
    )
    return True


# ---------- Formen ----------


def draw_glow(c, cx: float, cy: float, radius: float) -> None:
    """Türkiser Schein hinter dem Hauptelement - Verlauf von Blau-Anthrazit zu Anthrazit, ohne Transparenz."""
    c.saveState()
    path = c.beginPath()
    path.circle(cx, cy, radius)
    c.clipPath(path, stroke=0, fill=0)
    c.radialGradient(
        cx,
        cy,
        radius,
        [BLUE_DEEP, INK_LIGHT, INK],
        positions=[0, 0.45, 1],
        extend=False,
    )
    c.restoreState()


def draw_mountains(c, sheet: Sheet, width: float, height: float, *, top: float) -> None:
    """Die Tiroler Bergkante am unteren Rand (Linien wie in den Social-Vorlagen)."""
    b = bleed_units(sheet)
    ridges = [
        (
            [
                (0, 0.42),
                (0.11, 0.56),
                (0.19, 0.48),
                (0.31, 0.69),
                (0.42, 0.52),
                (0.52, 0.63),
                (0.63, 0.50),
                (0.74, 0.71),
                (0.86, 0.54),
                (1, 0.65),
            ],
            LINE,
        ),
        (
            [
                (0, 0.27),
                (0.14, 0.38),
                (0.24, 0.31),
                (0.36, 0.46),
                (0.48, 0.33),
                (0.59, 0.42),
                (0.71, 0.29),
                (0.83, 0.44),
                (1, 0.33),
            ],
            BLUE_DEEP,
        ),
    ]
    c.saveState()
    c.setLineWidth(0.35)
    for points, color in ridges:
        c.setStrokeColor(color)
        path = c.beginPath()
        first = True
        for px, py in points:
            x = -b + px * (width + 2 * b)
            y = py * top
            if first:
                path.moveTo(x, y)
                first = False
            else:
                path.lineTo(x, y)
        c.drawPath(path, stroke=1, fill=0)
    c.restoreState()


def draw_panel(
    c,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    accent: bool = True,
    radius: float = 2.5,
) -> None:
    """Die „Glas“-Fläche der Vorlagen als deckende Fläche mit feiner Kante und türkisem Lichtstrich oben."""
    c.setFillColor(INK_LIGHT)
    c.setStrokeColor(LINE)
    c.setLineWidth(0.25)
    c.roundRect(x, y, w, h, radius, stroke=1, fill=1)
    if accent:
        c.setStrokeColor(BLUE)
        c.setLineWidth(0.45)
        c.line(x + w * 0.12, y + h, x + w * 0.42, y + h)


def draw_qr(c, url: str, x: float, y: float, size: float, *, caption: str = "") -> None:
    """QR-Code als Vektor: reines Schwarz (K100) auf weißer Fläche mit Ruhezone; ``size`` ist die weiße Fläche."""
    c.setFillColor(WHITE)
    c.roundRect(x, y, size, size, size * 0.05, stroke=0, fill=1)
    matrix = qr_matrix(url)
    count = len(matrix)
    quiet = size * 0.09
    module = (size - 2 * quiet) / count
    c.setFillColor(QR_BLACK)
    for row, cells in enumerate(matrix):
        y_row = y + size - quiet - (row + 1) * module
        col = 0
        while col < count:
            if not cells[col]:
                col += 1
                continue
            start_col = col
            while col < count and cells[col]:
                col += 1
            # Ein Streifen je Lauf; minimal überlappen, damit zwischen Modulen keine Haarlinien entstehen.
            c.rect(
                x + quiet + start_col * module,
                y_row,
                (col - start_col) * module,
                module * 1.002,
                stroke=0,
                fill=1,
            )
    if caption:
        draw_lines(
            c,
            [caption],
            x + size / 2,
            y - 1.6,
            FONT_NUM,
            6.2,
            TEXT_SOFT,
            align="center",
            tracking=0.12,
        )


def qr_matrix(url: str) -> list[list[bool]]:
    """Die Module des QR-Codes (Fehlerkorrektur M), Zeile für Zeile von oben."""
    widget = QrCodeWidget(url, barLevel="M", barBorder=0)
    qr = widget.qr
    qr.make()
    count = qr.getModuleCount()
    return [[bool(qr.isDark(row, col)) for col in range(count)] for row in range(count)]


def qr_modules(url: str) -> int:
    """Anzahl Module je Seite des QR-Codes (für die Mindestgröße im Druck)."""
    return len(qr_matrix(url))


def check_qr_size(sheet: Sheet, url: str, size: float, label: str = "QR-Code") -> None:
    """Ein Modul sollte im Druck mindestens 0,4 mm groß sein, sonst scannen ältere Handys schlecht."""
    inner_mm = size * sheet.scale * (1 - 2 * 0.09)
    module_mm = inner_mm / max(qr_modules(url), 1)
    if module_mm < 0.4:
        sheet.warn(
            f"{label}: Punkte nur {module_mm:.2f} mm groß – kürzerer Link oder größeres Format."
        )


def footer_band(
    c,
    sheet: Sheet,
    width: float,
    height: float,
    logos: list[tuple[str, Path | None]],
    *,
    label: str = "Mit Unterstützung von",
) -> None:
    """Weißes Sponsorenband über die ganze Breite (bis in den Beschnitt), Logos in Reihenfolge, höchstens sechs."""
    if not logos:
        return
    b = bleed_units(sheet)
    c.setFillColor(WHITE)
    c.rect(-b, -b, width + 2 * b, height + b, stroke=0, fill=1)
    margin = width * 0.06
    draw_lines(
        c,
        [caps(label)],
        margin,
        height - height * 0.14,
        FONT_NUM,
        5.4 if width < 120 else 9,
        PAPER_TEXT,
        tracking=0.18,
        max_width=width - 2 * margin,
    )
    shown = logos[:6]
    gap = width * 0.03
    tile_w = (width - 2 * margin - gap * (len(shown) - 1)) / len(shown)
    tile_w = min(tile_w, width * 0.22)
    tile_h = height * 0.46
    total = tile_w * len(shown) + gap * (len(shown) - 1)
    x = (width - total) / 2
    for name, path in shown:
        if not draw_logo_tile(c, path, x, height * 0.14, tile_w, tile_h):
            # Ohne Logo steht der Name - nie ein leeres Feld.
            lines, size = fit_lines(
                name, FONT_BOLD, pt(9 if width < 120 else 18), pt(5), tile_w, 2
            )
            draw_lines(
                c,
                lines,
                x + tile_w / 2,
                height * 0.14 + tile_h * 0.75,
                FONT_BOLD,
                size / 0.3528,
                PAPER_TEXT,
                align="center",
            )
        x += tile_w + gap


def safe_margin(sheet: Sheet) -> float:
    """Sicherheitsabstand im Endformat: 5 mm bei Flyern, 10 mm ab A4 - in Einheiten des Grundlayouts."""
    small = min(sheet.trim) < 150
    return (5.0 if small else 10.0) / sheet.scale
