"""Der gemeinsame Stil aller PDFs der Website (#3089) - eine Stelle für Farben, Schriften, Maße, Kopf und Fuß.

Jedes PDF, das die Website selbst baut, läuft hierüber: die Listen und Urkunden in ``pdf_service`` ebenso wie die
Druck-PDFs aus ``services/print_kit``. Wer den Stil ändert (etwa nach einer neuen Design-Vorgabe), ändert die Werte in
den Abschnitten **Farben**, **Schriften** und **Maße** - die PDFs ziehen nach. ``tests/test_pdf_style_unit.py`` hält
eigene Farben, Schriftnamen und Seitenrahmen aus den übrigen Modulen fern und prüft an jedem PDF die Kennung
``STYLE_MARK`` im Feld „Creator“.

Nicht hier: Rechnungen, Belege und Statuten - die baut Dolibarr; die Website reicht sie unverändert durch.
"""

from __future__ import annotations

from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, StyleSheet1, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas
from reportlab.platypus import Flowable, SimpleDocTemplate, TableStyle

from services.brand_colors import BRAND_HEX
from services.club_name import CLUB_NAME

# Kennung im Feld „Creator“ jedes PDFs. Neue Fassung des Stils -> Zahl erhöhen.
STYLE_MARK = "lionsquad.at PDF-Stil 1"
CLUB_LINE = "THE LION SQUAD - eSPORTS"
CLUB_TZ = ZoneInfo("Europe/Vienna")

# ---------------------------------------------------------------- Farben
# Bildschirm-Akzente (schmale Linien und Flächen, nie Text auf hellem Grund).
ACCENT_HEX = BRAND_HEX
GOLD_HEX = "#D6B45F"
BLACK_HEX = "#0A0A0A"
# Papier und Schrift. Diese Dateien landen auf Papier: heller Grund, dunkle Schrift, Akzente als schmale Linien statt
# als Flächen - eine ganzseitig schwarze A4 kostet Toner und liest sich ausgedruckt schlechter.
PAPER_HEX = "#FFFFFF"
INK_HEX = "#14181D"
INK_SOFT_HEX = "#5A6472"
INK_FAINT_HEX = "#8B95A3"
RULE_HEX = "#D7DDE4"
TINT_HEX = "#F3F6F9"
# Das Vereinsblau hat auf hellem Grund zu wenig Kontrast: Text nimmt die dunklere Fassung, Linien die helle.
ACCENT_INK_HEX = "#125B7B"
GOLD_INK_HEX = "#8A6D22"

CYAN = colors.HexColor(ACCENT_HEX)
GOLD = colors.HexColor(GOLD_HEX)
BLACK = colors.HexColor(BLACK_HEX)
WHITE = colors.white
PAPER = colors.HexColor(PAPER_HEX)
INK = colors.HexColor(INK_HEX)
INK_SOFT = colors.HexColor(INK_SOFT_HEX)
INK_FAINT = colors.HexColor(INK_FAINT_HEX)
RULE = colors.HexColor(RULE_HEX)
TINT = colors.HexColor(TINT_HEX)
CYAN_INK = colors.HexColor(ACCENT_INK_HEX)
GOLD_INK = colors.HexColor(GOLD_INK_HEX)
# Markierung geänderter Regel-Abschnitte.
MARK_INK = GOLD_INK

# Urkunde (#3089): ein Farbsatz je Rang - Akzent (Linien, Siegel), Tinte (Text), Hauch (Guilloche, Rosette). Platz 4
# und Teilnahme nehmen den Teilnahme-Satz in Vereinsfarbe.
_RANK_HEX = {
    1: ("#B8912F", "#7A5F1C", "#E6D7AB"),  # Gold
    2: ("#8E98A5", "#4E5864", "#D9DEE4"),  # Silber
    3: ("#A96B3F", "#6E4222", "#E8D2C0"),  # Bronze
    0: (ACCENT_HEX, ACCENT_INK_HEX, "#C9E8F5"),  # Teilnahme
}
RANK_PALETTES = {rank: tuple(colors.HexColor(value) for value in hexes) for rank, hexes in _RANK_HEX.items()}


def rank_palette(rank: int) -> tuple:
    """Akzent, Tinte und Hauch für einen Platz; ab Platz 4 und ohne Platz der Teilnahme-Satz."""
    return RANK_PALETTES[rank if rank in (1, 2, 3) else 0]


# Tabellen-Zonen (Auf-/Abstieg). Nie nur über die Farbe - der Text sagt es auch.
ZONE_COLORS = {
    "promotion": colors.HexColor("#1FD08E"),
    "playoff_promotion": colors.HexColor("#8FE8C7"),
    "playoff_relegation": colors.HexColor("#FFCFA1"),
    "relegation": colors.HexColor("#FF9F43"),
}

# Sponsoring-Stufen: Balken von - bis, Rahmen, Fähnchen, Schrift auf dem Balken, Schrift auf dem Fähnchen.
_TIER_HEX = {
    "bronze": ("#93603A", "#D08A45", "#CD7F32", "#8C5A33"),
    "silver": ("#A9A9A9", "#E6E6E6", "#D4D4D4", "#A3A3A3"),
    "gold": ("#C39410", "#FFD84A", "#F2C200", "#C39410"),
    "platinum": ("#BCD4E2", "#EAF2F8", "#CFE0EC", "#BCD4E2"),
    "main": (ACCENT_INK_HEX, ACCENT_HEX, ACCENT_HEX, ACCENT_INK_HEX),
}
_TIER_FLAG_TEXT = {"bronze": WHITE, "main": WHITE}
TIER_COLORS = {
    tier: (
        *(colors.HexColor(value) for value in hexes),
        INK,
        _TIER_FLAG_TEXT.get(tier, INK),
    )
    for tier, hexes in _TIER_HEX.items()
}

# Druck (CMYK, dunkler Grund): Ausgangswerte in RGB, ``print_kit`` rechnet sie nach CMYK um.
PRINT_INK_RGB = (22, 25, 29)  # Anthrazit #16191D
PRINT_INK_LIGHT_RGB = (33, 39, 47)
PRINT_ACCENT_DEEP_RGB = (16, 58, 80)
PRINT_TEXT_SOFT_RGB = (214, 219, 224)
PRINT_TEXT_MUTED_RGB = (140, 150, 160)
PRINT_LINE_RGB = (62, 72, 84)
PRINT_PAPER_TEXT_RGB = (70, 80, 92)
# Vereinsblau #23AAE1 nach Markenvorgabe der Druckerei, als CMYK (0..1).
PRINT_ACCENT_CMYK = (0.73, 0.13, 0.0, 0.0)

# ---------------------------------------------------------------- Schriften
# Eingebettete Schriften: Asap und Rajdhani (SIL OFL, ``backend/assets/print``), angemeldet von ``register_fonts``.
PRINT_FONT = "TLSPrint-Asap"
PRINT_FONT_BOLD = "TLSPrint-Asap-Bold"
PRINT_FONT_NUM = "TLSPrint-Rajdhani-Bold"
FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "print"
PRINT_FONT_FILES = {
    PRINT_FONT: "Asap-Regular.ttf",
    PRINT_FONT_BOLD: "Asap-Bold.ttf",
    PRINT_FONT_NUM: "Rajdhani-Bold.ttf",
}
# Bildschirm-PDFs: die eingebauten PDF-Schriften (keine Einbettung, kleine Dateien). Für Asap: ``FONT = PRINT_FONT``,
# ``FONT_BOLD = PRINT_FONT_BOLD``.
FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
FONT_ITALIC = "Helvetica-Oblique"
FONT_MONO = "Courier"

# ---------------------------------------------------------------- Maße
MARGIN = 2 * cm  # links und rechts, dort beginnen Kopf, Fuß und Text
TOP_MARGIN = 3.0 * cm  # unter dem Kopf mit Logo
BOTTOM_MARGIN = 3.35 * cm  # über dem Partnerband
ACCENT_BAR = 3  # Höhe der Akzentlinie ganz oben, pt
FOOTER_SIZE = 7.0
FOOTER_LEADING = 0.31 * cm
FOOTER_BASE = 0.72 * cm  # Grundlinie der untersten Fußzeile

# Schilder und Aushänge (Stationsschild, QR-Schild): eigener Rahmen ohne Kopf und Fuß, aus 2-5 m lesbar
# (docs/entwicklung/pdf-stil.md, „Schilder und Aushänge“).
SIGN_MARGIN = 12 * mm  # rundum, Bürodrucker
SIGN_ACCENT_BAR = 4 * mm  # Kante oben in Vereinsblau
SIGN_LOGO_H = 14 * mm  # Wortmarke mittig, Oberkante bei SIGN_MARGIN
SIGN_SPONSOR_MAX = 4
SIGN_SPONSOR_H = 11 * mm
SIGN_SPONSOR_SLOT = 45 * mm  # höchstens so breit je Logo
SIGN_SPONSOR_BAND = 18 * mm  # Linie über den Logos, vom unteren Rand aus
SIGN_COUNTER_BASE = 6 * mm
# Check-in-Liste: Zeilen hoch genug zum Schreiben, Kästchen zum Abhaken.
CHECKIN_ROW_H = 9 * mm
CHECKIN_BOX = 4 * mm


def club_now() -> datetime:
    """Jetzt am Ort des Vereins - der Server läuft in UTC, auf dem Papier steht die Zeit an der Wand."""
    return datetime.now(CLUB_TZ)


def created_line() -> str:
    """Fußzeile der Ausdrucke: wann die Datei entstanden ist, in Vereinszeit."""
    return f"{CLUB_LINE} - Erstellt am " + club_now().strftime("%d.%m.%Y, %H:%M")


# ---------------------------------------------------------------- Dokumente
def register_fonts() -> None:
    """Die eingebetteten Schriften (Asap, Rajdhani; SIL OFL, ``backend/assets/print``) einmal anmelden. Läuft vor jedem
    Dokument - stellt ``FONT``/``FONT_BOLD`` auf ``PRINT_FONT``/``PRINT_FONT_BOLD``, und auch die Bildschirm-PDFs
    nehmen Asap."""
    registered = set(pdfmetrics.getRegisteredFontNames())
    for name, filename in PRINT_FONT_FILES.items():
        if name not in registered:
            pdfmetrics.registerFont(TTFont(name, str(FONT_DIR / filename)))
    # Familie für <b>/<i> im Absatz-Markup - ohne sie fiele fetter Text in Asap auf Helvetica zurück. Asap liegt ohne
    # Kursiv bei: kursiv bleibt aufrecht.
    pdfmetrics.registerFontFamily(
        PRINT_FONT,
        normal=PRINT_FONT,
        bold=PRINT_FONT_BOLD,
        italic=PRINT_FONT,
        boldItalic=PRINT_FONT_BOLD,
    )


def embedded_name(font: str) -> str:
    """Unter welchem Namen eine Schrift im PDF steht (eingebettete heißen nach der Datei, ohne Teilmengen-Präfix)."""
    return Path(PRINT_FONT_FILES[font]).stem if font in PRINT_FONT_FILES else font


def new_document(
    buffer,
    title: str,
    pagesize=A4,
    *,
    author: str = "",
    top: float = TOP_MARGIN,
    bottom: float = BOTTOM_MARGIN,
) -> SimpleDocTemplate:
    """Ein Fließtext-PDF (Listen, Regelwerk, Bericht) mit den Rändern des Stils und der Kennung."""
    register_fonts()
    return SimpleDocTemplate(
        buffer,
        pagesize=pagesize,
        title=title,
        author=author or CLUB_NAME,
        creator=STYLE_MARK,
        initialFontName=FONT,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=top,
        bottomMargin=bottom,
    )


def new_canvas(buffer, pagesize, title: str = "", **options) -> pdf_canvas.Canvas:
    """Ein frei gezeichnetes PDF (Urkunde, Schild, Druck) mit der Kennung."""
    register_fonts()
    options.setdefault("initialFontName", FONT)
    canvas = pdf_canvas.Canvas(buffer, pagesize=pagesize, pageCompression=1, **options)
    canvas.setCreator(STYLE_MARK)
    canvas.setAuthor(CLUB_NAME)
    if title:
        canvas.setTitle(title)
    return canvas


# ---------------------------------------------------------------- Seitenrahmen
def draw_page_ground(canvas, page_w: float, page_h: float) -> None:
    """Papier und die schmale Akzentlinie oben - der Grund jeder Bildschirm-Seite."""
    canvas.setFillColor(PAPER)
    canvas.rect(0, 0, page_w, page_h, fill=1, stroke=0)
    canvas.setFillColor(CYAN)
    canvas.rect(0, page_h - ACCENT_BAR, page_w, ACCENT_BAR, fill=1, stroke=0)


def footer_lines(text: str, width: float) -> list[str]:
    """Ein Fußtext in Zeilen dieser Breite - an Wortgrenzen umgebrochen, nichts gekürzt."""
    lines, current = [], ""
    for word in str(text or "").split(" "):
        trial = f"{current} {word}".strip()
        if current and stringWidth(trial, FONT, FOOTER_SIZE) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + ([current] if current else [])


def footer_room(page_w: float) -> float:
    """Breite für den linken Fußtext - rechts bleibt Platz für „Seite 999“."""
    return page_w - 2 * MARGIN - stringWidth("Seite 999", FONT, FOOTER_SIZE) - 0.4 * cm


def draw_footer(
    canvas,
    page_w: float,
    left: str | Iterable[str],
    right: str = "",
    *,
    rule: bool = False,
    color=INK_FAINT,
) -> None:
    """Der Fuß jeder Seite: links eine oder mehrere Zeilen (lange Texte brechen um, nie unter die rechte Angabe), rechts
    die Seitenangabe. ``rule`` zieht eine feine Linie darüber."""
    texts = [left] if isinstance(left, str) else list(left)
    lines = [line for text in texts for line in footer_lines(text, footer_room(page_w))]
    if rule:
        canvas.setStrokeColor(RULE)
        canvas.setLineWidth(0.4)
        y = FOOTER_BASE + len(lines) * FOOTER_LEADING + 0.05 * cm
        canvas.line(MARGIN, y, page_w - MARGIN, y)
    canvas.setFillColor(color)
    canvas.setFont(FONT, FOOTER_SIZE)
    for index, line in enumerate(reversed(lines)):
        canvas.drawString(MARGIN, FOOTER_BASE + index * FOOTER_LEADING, line)
    if right:
        canvas.drawRightString(page_w - MARGIN, FOOTER_BASE, right)


def footer_height(page_w: float, *texts: str) -> float:
    """Wie hoch der Fuß mit diesen Zeilen wird - für den unteren Rand."""
    count = sum(len(footer_lines(text, footer_room(page_w))) for text in texts)
    return FOOTER_BASE + count * FOOTER_LEADING


# ---------------------------------------------------------------- Absätze und Tabellen
def paragraph_styles() -> StyleSheet1:
    """Die Absatzstile: Titel, Dachzeile, Abschnitt, Text, Fuß. Abgeleitete Stile nehmen einen davon als ``parent``."""
    sheet = getSampleStyleSheet()
    sheet.add(
        ParagraphStyle(
            name="TLSTitle",
            fontName=FONT_BOLD,
            bulletFontName=FONT,
            fontSize=20,
            textColor=INK,
            leading=24,
            spaceAfter=8,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSSubtitle",
            fontName=FONT_BOLD,
            bulletFontName=FONT,
            fontSize=8.5,
            textColor=CYAN_INK,
            leading=12,
            letterSpacing=1,
            spaceAfter=10,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSSection",
            fontName=FONT_BOLD,
            bulletFontName=FONT,
            fontSize=12,
            textColor=CYAN_INK,
            leading=16,
            spaceBefore=12,
            spaceAfter=6,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSBody",
            fontName=FONT,
            bulletFontName=FONT,
            fontSize=9,
            textColor=INK,
            leading=12,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSFoot",
            fontName=FONT,
            bulletFontName=FONT,
            fontSize=7,
            textColor=INK_SOFT,
            leading=9,
        )
    )
    return sheet


def table_style(*extra) -> TableStyle:
    """Tabelle mit Kopfzeile: helle Tönung, Linie in Vereinsblau, feines Gitter, Zeilen im Wechsel ganz hell."""
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), TINT),
            ("TEXTCOLOR", (0, 0), (-1, 0), CYAN_INK),
            ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("ALIGN", (0, 0), (-1, 0), "LEFT"),
            ("FONTNAME", (0, 1), (-1, -1), FONT),
            ("FONTSIZE", (0, 1), (-1, -1), 9),
            ("TEXTCOLOR", (0, 1), (-1, -1), INK),
            # Zeilenwechsel als ganz helle Tönung: am Bildschirm erkennbar, im Druck sparsam.
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PAPER, TINT]),
            ("LINEBELOW", (0, 0), (-1, 0), 1, CYAN_INK),
            ("GRID", (0, 1), (-1, -1), 0.25, RULE),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            *extra,
        ]
    )


def text_table_style(*extra) -> TableStyle:
    """Tabelle mit Absätzen in den Zellen (Regelwerk, Bericht): Kopf getönt, Zeilen nur mit feiner Linie getrennt."""
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, -1), FONT),
            ("BACKGROUND", (0, 0), (-1, 0), TINT),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, CYAN_INK),
            ("LINEBELOW", (0, 1), (-1, -1), 0.25, RULE),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            *extra,
        ]
    )


# ---------------------------------------------------------------- Bausteine
def draw_spaced(
    canvas,
    text: str,
    x: float,
    y: float,
    font: str,
    size: float,
    tracking: float,
    *,
    align: str = "left",
) -> float:
    """Gesperrter Text (Kicker, Labels in Versalien), ``tracking`` in pt je Zeichen. Gibt die Breite zurück."""
    width = spaced_width(text, font, size, tracking)
    if align == "center":
        x -= width / 2
    elif align == "right":
        x -= width
    canvas.saveState()  # die Sperrung bliebe sonst am Canvas hängen
    line = canvas.beginText(x, y)
    line.setFont(font, size)
    line.setCharSpace(tracking)
    line.textOut(text)
    canvas.drawText(line)
    canvas.restoreState()
    return width


def spaced_width(text: str, font: str, size: float, tracking: float) -> float:
    """Breite eines gesperrten Textes."""
    return stringWidth(text, font, size) + tracking * max(len(text) - 1, 0)


PAPER_WORDMARK_SOURCE = FONT_DIR / "tls-wordmark.png"


@lru_cache(maxsize=1)
def paper_wordmark() -> ImageReader | None:
    """Die Wortmarke für Papier: Die Vorlage ist weiß auf transparent (für den dunklen Auftritt) - auf Papier wird
    Weiß zu Tinte, das Vereinsblau bleibt. Ohne diesen Schritt verschwinden Löwe und „E-SPORTS“ auf dem Ausdruck."""
    from PIL import Image, ImageChops

    try:
        with Image.open(PAPER_WORDMARK_SOURCE) as source:
            image = source.convert("RGBA")
    except OSError:
        return None
    image = image.crop(image.getbbox())
    # Für 14 mm Höhe reichen gut 600 dpi - das Original wäre ein Vielfaches davon im PDF.
    image.thumbnail((image.width, 360 if image.height > 360 else image.height))
    # Weiß = alle drei Kanäle hell; diese Bildpunkte werden Tinte, die Deckkraft bleibt.
    light = [channel.point(lambda v: 255 if v > 200 else 0) for channel in image.split()[:3]]
    white = ImageChops.multiply(ImageChops.multiply(light[0], light[1]), light[2])
    ink = Image.new("RGBA", image.size, tuple(int(INK_HEX[i : i + 2], 16) for i in (1, 3, 5)) + (255,))
    ink.putalpha(image.getchannel("A"))
    return ImageReader(Image.composite(ink, image, white))


def qr_matrix(value: str, level: str = "M") -> list[list[bool]]:
    """Die Module eines QR-Codes, Zeile für Zeile von oben (Fehlerkorrektur ``level``: L, M, Q oder H)."""
    from reportlab.graphics.barcode.qr import QrCodeWidget

    code = QrCodeWidget(value, barLevel=level, barBorder=0).qr
    code.make()
    count = code.getModuleCount()
    return [
        [bool(code.isDark(row, col)) for col in range(count)] for row in range(count)
    ]


def draw_qr_matrix(
    canvas,
    matrix: list[list[bool]],
    x: float,
    y: float,
    size: float,
    *,
    quiet: float = 0.0,
    color=INK,
) -> None:
    """Die dunklen Module als Vektor-Streifen in ein Quadrat ``size`` (``quiet`` = Ruhezone je Seite). Ohne Schrift
    und ohne Zeichnungs-Objekt - reportlab legte dafür sonst eine fremde Schrift ins PDF.
    """
    count = len(matrix)
    module = (size - 2 * quiet) / max(count, 1)
    canvas.setFillColor(color)
    for row, cells in enumerate(matrix):
        y_row = y + size - quiet - (row + 1) * module
        col = 0
        while col < count:
            if not cells[col]:
                col += 1
                continue
            start = col
            while col < count and cells[col]:
                col += 1
            # Ein Streifen je Lauf; minimal überlappen, damit zwischen Modulen keine Haarlinien entstehen.
            canvas.rect(
                x + quiet + start * module,
                y_row,
                (col - start) * module,
                module * 1.002,
                stroke=0,
                fill=1,
            )


class CheckBox(Flowable):
    """Ein Kästchen zum Abhaken - gezeichnet statt ☐/☑: die kennt die Standardschrift nicht (beide wurden zu ■)."""

    def __init__(self, checked: bool, size: float = 9, *, color=INK_SOFT, line: float = 0.8):
        super().__init__()
        self.checked, self.size, self.color, self.line = checked, size, color, line

    def wrap(self, avail_width, avail_height):
        return self.size, self.size

    def draw(self):
        c, size = self.canv, self.size
        c.setStrokeColor(self.color)
        c.setLineWidth(self.line)
        c.rect(0, 0, size, size, stroke=1, fill=0)
        if self.checked:
            c.setStrokeColor(CYAN_INK)
            c.setLineWidth(1.4)
            c.lines(
                [
                    (size * 0.2, size * 0.5, size * 0.42, size * 0.24),
                    (size * 0.42, size * 0.24, size * 0.82, size * 0.8),
                ]
            )


class WriteLine(Flowable):
    """Eine Schreiblinie über die Breite der Zelle - zum händischen Ausfüllen (Notiz, Unterschrift)."""

    def __init__(self, height: float = 12):
        super().__init__()
        self.height = height
        self.width = 0.0

    def wrap(self, avail_width, avail_height):
        self.width = avail_width
        return avail_width, self.height

    def draw(self):
        self.canv.setStrokeColor(INK_FAINT)
        self.canv.setLineWidth(0.5)
        self.canv.line(0, 0, self.width, 0)


def layout_table_style(*commands) -> TableStyle:
    """Tabelle nur zum Anordnen (Kästen, Kacheln, Kopf mit Logo). Nennt die Schrift des Stils - sonst setzt reportlab
    in jeder Zelle seine eigene (Helvetica)."""
    return TableStyle([("FONTNAME", (0, 0), (-1, -1), FONT), *commands])
