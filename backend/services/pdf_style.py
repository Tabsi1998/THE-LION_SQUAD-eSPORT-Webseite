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
STYLE_MARK = "lionsquad.at PDF-Stil 2"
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
ZEBRA_HEX = "#F8FAFB"  # jede zweite Tabellenzeile
# Rangfarben (Punkt vor Platz 1-3 in Tabellen): Akzent, nie für Text.
RANK_ACCENT_HEX = {1: "#B8912F", 2: "#8E98A5", 3: "#A96B3F"}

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
ZEBRA = colors.HexColor(ZEBRA_HEX)
RANK_ACCENT = {rank: colors.HexColor(value) for rank, value in RANK_ACCENT_HEX.items()}
# Markierung geänderter Regel-Abschnitte: Türkis-Kante links am Absatz, 1,2 mm.
MARK_INK = CYAN
MARK_WIDTH = 1.2 * 72 / 25.4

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
# Alle PDFs nehmen die Vereinsschriften (Stil 2): Asap für Text, Rajdhani für Zahlen, Labels und Spaltenköpfe. Asap
# liegt ohne Kursiv und ohne Festbreite bei - beides bleibt Asap, kein Helvetica und kein Courier mehr.
FONT = PRINT_FONT
FONT_BOLD = PRINT_FONT_BOLD
FONT_NUM = PRINT_FONT_NUM
FONT_ITALIC = PRINT_FONT
FONT_MONO = PRINT_FONT

# ---------------------------------------------------------------- Logo
# Papier-Fassung der Vereinslogos: Weiß ist Tinte, Türkis bleibt (``docs/entwicklung/pdf-stil.md``, Abschnitt Logo).
# Die weißen Originale (dunkler Auftritt) verschwinden auf Papier - Löwe und „E-SPORTS“ fehlten auf jedem Ausdruck.
PAPER_WORDMARK = FONT_DIR / "tls-wordmark-paper.png"
PAPER_MASCOT = FONT_DIR / "tls-mascot-paper.png"

# ---------------------------------------------------------------- Maße
MARGIN = 18 * mm  # links und rechts, dort beginnen Kopf, Fuß und Text
HEAD_EDGE = 2 * mm  # Türkis-Kante ganz oben
HEAD_LOGO_TOP = 10 * mm  # Oberkante der Wortmarke, von oben
HEAD_LOGO_H = 11 * mm
HEAD_RULE = 25 * mm  # Trennlinie unter dem Kopf, von oben
TOP_MARGIN = 32 * mm  # Inhalt beginnt unter dem Kopf
FOOT_RULE = 12 * mm  # Linie über dem Fuß, von unten
FOOT_TEXT = 8 * mm  # Grundlinie des Fußes
BAND_BOTTOM = 15 * mm  # Sponsorenband: Unterkante ...
BAND_H = 14 * mm  # ... und Höhe, oben eine Linie
BAND_LOGO_H = 8 * mm  # alle Sponsorlogos gleich hoch
BAND_MAX = 6
BOTTOM_MARGIN = BAND_BOTTOM + BAND_H + 4 * mm  # über dem Sponsorenband
BOTTOM_MARGIN_PLAIN = FOOT_RULE + 4 * mm  # ohne Band: über dem Fuß
ROW_H = 7.5 * mm  # Tabellenzeile
FRAME_PAD = 6  # Innenrand des Textrahmens (reportlab), pt - ``new_document`` gleicht ihn aus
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


def spaced_width(text: str, font: str, size: float, tracking: float) -> float:
    return stringWidth(text, font, size) + tracking * max(len(text) - 1, 0)


def draw_spaced(canvas, text: str, x: float, y: float, font: str, size: float, tracking: float, *, align: str = "left") -> float:
    """Gesperrter Text (Versalien-Labels, Kicker, Spaltenköpfe); ``tracking`` in pt je Zeichen."""
    width = spaced_width(text, font, size, tracking)
    if align == "center":
        x -= width / 2
    elif align == "right":
        x -= width
    text_object = canvas.beginText(x, y)
    text_object.setFont(font, size)
    text_object.setCharSpace(tracking)
    text_object.textOut(text)
    text_object.setCharSpace(0)  # sonst bleibt die Sperrung am Canvas hängen
    canvas.drawText(text_object)
    return width


def embedded_name(font: str) -> str:
    """Unter welchem Namen eine Schrift im PDF steht (eingebettete heißen nach der Datei, ohne Teilmengen-Präfix)."""
    return Path(PRINT_FONT_FILES[font]).stem if font in PRINT_FONT_FILES else font


class PagedCanvas(pdf_canvas.Canvas):
    """Merkt sich jede Seite und schreibt beim Speichern „Seite x von y“ rechts in den Fuß - die Gesamtzahl steht erst
    am Ende fest."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._held_pages: list[dict] = []

    def showPage(self):
        self._held_pages.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total = len(self._held_pages)
        for number, state in enumerate(self._held_pages, 1):
            self.__dict__.update(state)
            self.saveState()
            self.setFillColor(INK_FAINT)
            self.setFont(FONT, FOOTER_SIZE)
            self.drawRightString(self._pagesize[0] - MARGIN, FOOT_TEXT, f"Seite {number} von {total}")
            self.restoreState()
            super().showPage()
        super().save()


class StyledDocument(SimpleDocTemplate):
    """Fließtext-PDF des Stils: zählt die Seiten für „Seite x von y“ (``PagedCanvas``)."""

    def build(self, flowables, onFirstPage=lambda canvas, doc: None, onLaterPages=lambda canvas, doc: None,
              canvasmaker=PagedCanvas):
        super().build(flowables, onFirstPage=onFirstPage, onLaterPages=onLaterPages, canvasmaker=canvasmaker)


def new_document(
    buffer,
    title: str,
    pagesize=A4,
    *,
    author: str = "",
    top: float = TOP_MARGIN,
    bottom: float = BOTTOM_MARGIN,
) -> SimpleDocTemplate:
    """Ein Fließtext-PDF (Listen, Regelwerk, Bericht) mit den Rändern des Stils und der Kennung. Der Fuß trägt
    „Seite x von y“ von selbst."""
    register_fonts()
    return StyledDocument(
        buffer,
        pagesize=pagesize,
        title=title,
        author=author or CLUB_NAME,
        creator=STYLE_MARK,
        initialFontName=FONT,
        # Der Textrahmen hat innen 6 pt Rand: so beginnt der Inhalt genau bei ``MARGIN``, bündig mit Kopf und Fuß.
        leftMargin=MARGIN - FRAME_PAD,
        rightMargin=MARGIN - FRAME_PAD,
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


# ---------------------------------------------------------------- Kopf, Fuß, Sponsorenband (Tabelle, Text, Bericht)
def _image_reader(path):
    """Ein Bild ohne transparenten Rand (sonst steht das Logo kleiner und versetzt) - ``None``, wenn es nicht lesbar ist."""
    from PIL import Image
    from reportlab.lib.utils import ImageReader

    try:
        with Image.open(str(path)) as source:
            image = source.convert("RGBA")
        box = image.getchannel("A").getbbox()
        return ImageReader(image.crop(box) if box else image)
    except Exception:
        return None


def draw_image_fit(canvas, path, x: float, y: float, max_w: float, max_h: float, *, align: str = "left") -> float:
    """Ein Bild auf Höhe ``max_h`` (schmaler, wenn es sonst breiter als ``max_w`` würde), unten bei ``y``, mittig in
    der Höhe. Gibt die gezeichnete Breite zurück, 0 wenn nichts gezeichnet wurde."""
    image = _image_reader(path) if path else None
    if image is None:
        return 0.0
    width, height = image.getSize()
    if not width or not height:
        return 0.0
    scale = min(max_h / height, max_w / width)
    draw_w, draw_h = width * scale, height * scale
    left = {"left": x, "center": x + (max_w - draw_w) / 2, "right": x + max_w - draw_w}[align]
    canvas.drawImage(image, left, y + (max_h - draw_h) / 2, draw_w, draw_h, mask="auto")
    return draw_w


def draw_page_head(canvas, page_w: float, page_h: float, *, doc_type: str, domain: str = "lionsquad.at", logo=None) -> None:
    """Der Kopf jeder Seite: Türkis-Kante, Wortmarke (Papier-Fassung) links, Dokumentart und Adresse rechts, Linie."""
    canvas.saveState()
    canvas.setFillColor(CYAN)
    canvas.rect(0, page_h - HEAD_EDGE, page_w, HEAD_EDGE, fill=1, stroke=0)
    logo_y = page_h - HEAD_LOGO_TOP - HEAD_LOGO_H
    paths = [path for path in (logo, PAPER_WORDMARK) if path]
    if not any(draw_image_fit(canvas, path, MARGIN, logo_y, 70 * mm, HEAD_LOGO_H) for path in paths):
        canvas.setFillColor(INK)
        canvas.setFont(FONT_BOLD, 13)
        canvas.drawString(MARGIN, logo_y + 4 * mm, CLUB_NAME)
    canvas.setFillColor(CYAN_INK)
    draw_spaced(canvas, str(doc_type or "").upper(), page_w - MARGIN, page_h - 13.5 * mm, FONT_NUM, 9, 1.6, align="right")
    canvas.setFillColor(INK_SOFT)
    canvas.setFont(FONT, 7.5)
    canvas.drawRightString(page_w - MARGIN, page_h - 18.5 * mm, domain)
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.6)
    canvas.line(MARGIN, page_h - HEAD_RULE, page_w - MARGIN, page_h - HEAD_RULE)
    canvas.restoreState()


def foot_left(domain: str = "lionsquad.at") -> str:
    return f"{CLUB_LINE} · {domain}"


def created_text() -> str:
    """Mitte des Fußes: wann die Datei entstanden ist, in Vereinszeit."""
    return "Erstellt am " + club_now().strftime("%d.%m.%Y, %H:%M")


def draw_page_foot(canvas, page_w: float, left: str, center: str = "") -> None:
    """Der Fuß jeder Seite: Linie, links der Verein, in der Mitte ``center`` (Erstellt-Zeit oder Stand), rechts schreibt
    ``PagedCanvas`` „Seite x von y“. Passt die Mitte nicht zwischen links und rechts, wird sie kleiner und bricht
    notfalls in eine zweite Zeile darunter um - gekürzt wird nichts."""
    canvas.saveState()
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.6)
    canvas.line(MARGIN, FOOT_RULE, page_w - MARGIN, FOOT_RULE)
    canvas.setFillColor(INK_FAINT)
    canvas.setFont(FONT, FOOTER_SIZE)
    canvas.drawString(MARGIN, FOOT_TEXT, left)
    if center:
        side = max(stringWidth(left, FONT, FOOTER_SIZE), stringWidth("Seite 999 von 999", FONT, FOOTER_SIZE))
        room = page_w - 2 * MARGIN - 2 * side - 8 * mm
        size = FOOTER_SIZE
        while size > 6 and stringWidth(center, FONT, size) > room:
            size -= 0.5
        if stringWidth(center, FONT, size) <= room:
            canvas.setFont(FONT, size)
            canvas.drawCentredString(page_w / 2, FOOT_TEXT, center)
        else:
            canvas.setFont(FONT, 6)
            lines, current = [], ""
            for word in center.split(" "):
                trial = f"{current} {word}".strip()
                if current and stringWidth(trial, FONT, 6) > page_w - 2 * MARGIN:
                    lines.append(current)
                    current = word
                else:
                    current = trial
            for index, line in enumerate([*lines, current][:2]):
                canvas.drawCentredString(page_w / 2, FOOT_TEXT - (index + 1) * 2.6 * mm, line)
    canvas.restoreState()


def draw_sponsor_band(canvas, page_w: float, sponsors: list[tuple[str, object]]) -> None:
    """Sponsorenband über dem Fuß: Linie, links „UNTERSTÜTZT VON“, höchstens sechs Logos in gleich breiten Feldern, alle
    gleich hoch, Originalfarben. ``sponsors``: ``(Name, Pfad zum Logo oder None)``; ohne lesbares Logo steht der Name."""
    sponsors = [(name, path) for name, path in sponsors if name or path][:BAND_MAX]
    if not sponsors:
        return
    canvas.saveState()
    top = BAND_BOTTOM + BAND_H
    canvas.setStrokeColor(RULE)
    canvas.setLineWidth(0.6)
    canvas.line(MARGIN, top, page_w - MARGIN, top)
    canvas.setFillColor(INK_FAINT)
    draw_spaced(canvas, SPONSOR_BAND_LABEL, MARGIN, top - 3.5 * mm, FONT_NUM, 6.5, 1.3)
    start = MARGIN + 32 * mm
    slot_w = (page_w - MARGIN - start) / len(sponsors)
    logo_y = BAND_BOTTOM + 3 * mm
    for index, (name, path) in enumerate(sponsors):
        x = start + index * slot_w + 3 * mm
        width = slot_w - 6 * mm
        if draw_image_fit(canvas, path, x, logo_y, width, BAND_LOGO_H, align="center"):
            continue
        text = str(name or "")
        size = 8.0
        while size > 6 and stringWidth(text, FONT_BOLD, size) > width:
            size -= 0.5
        while text and stringWidth(text, FONT_BOLD, size) > width:
            text = text[:-2] + "…"
        canvas.setFillColor(INK)
        canvas.setFont(FONT_BOLD, size)
        canvas.drawCentredString(x + width / 2, logo_y + BAND_LOGO_H / 2 - size * 0.35, text)
    canvas.restoreState()


SPONSOR_BAND_LABEL = "UNTERSTÜTZT VON"


class SpacedText(Flowable):
    """Gesperrte Zeile als Baustein (Kicker im Titelblock, Spaltenkopf, Zwischenkopf): nimmt die ganze Breite, steht
    links, mittig oder rechts darin."""

    def __init__(self, text: str, *, font: str = None, size: float = 9, tracking: float = 1.6, color=None,
                 align: str = "left", space_after: float = 0):
        super().__init__()
        self.text = str(text or "").upper()
        self.font, self.size, self.tracking = font or FONT_NUM, size, tracking
        self.color, self.align, self.space_after = color or CYAN_INK, align, space_after
        self.avail = 0.0

    def wrap(self, avail_width, avail_height):
        self.avail = avail_width
        return avail_width, self.size * 1.2 + self.space_after

    def draw(self):
        x = {"left": 0, "center": self.avail / 2, "right": self.avail}[self.align]
        self.canv.setFillColor(self.color)
        draw_spaced(self.canv, self.text, x, self.space_after + self.size * 0.25, self.font, self.size, self.tracking,
                    align=self.align)


def content_width(doc) -> float:
    """Breite des Inhalts: von Rand zu Rand, ohne den Innenrand des Rahmens."""
    return doc.width - 2 * FRAME_PAD


def note_box(label: str, text: str, width: float) -> list:
    """Hinweis-Kasten: Hauch-Fläche, 1,2 mm Türkis-Kante links, Label in Rajdhani, Text Asap 9,5 pt."""
    from reportlab.platypus import Paragraph, Table
    from xml.sax.saxutils import escape

    style = ParagraphStyle("TLSNote", parent=paragraph_styles()["TLSBody"], fontSize=9.5, leading=13)
    box = Table([[[SpacedText(label, size=8.5, tracking=1.4, space_after=1.5 * mm), Paragraph(escape(text), style)]]],
                colWidths=[width])
    box.setStyle(layout_table_style(
        ("BACKGROUND", (0, 0), (-1, -1), TINT), ("LINEBEFORE", (0, 0), (0, -1), 1.2 * mm, CYAN),
        ("LEFTPADDING", (0, 0), (-1, -1), 6 * mm), ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
        ("TOPPADDING", (0, 0), (-1, -1), 3 * mm), ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
    ))
    box.hAlign = "LEFT"
    return [box]


def title_block(kicker: str, title: str, meta: str = "") -> list:
    """Titelblock der ersten Seite: Kicker (Event · Spiel), Titel, Meta-Zeile (Stand, Anzahl), dann Abstand zum Inhalt."""
    from reportlab.platypus import Paragraph, Spacer
    from xml.sax.saxutils import escape

    styles = paragraph_styles()
    out: list = []
    if kicker:
        out += [SpacedText(kicker), Spacer(1, 2 * mm)]
    out.append(Paragraph(escape(str(title or "")), styles["TLSTitle"]))
    if meta:
        out.append(Paragraph(escape(str(meta)), styles["TLSMeta"]))
    out.append(Spacer(1, 7 * mm))
    return out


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
            spaceAfter=2,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSMeta",
            fontName=FONT,
            bulletFontName=FONT,
            fontSize=9,
            textColor=INK_SOFT,
            leading=12,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSSubtitle",
            fontName=FONT_NUM,
            bulletFontName=FONT,
            fontSize=9,
            textColor=CYAN_INK,
            leading=12,
            spaceAfter=10,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSSection",
            fontName=FONT_BOLD,
            bulletFontName=FONT,
            fontSize=13,
            textColor=INK,
            leading=17,
            spaceBefore=12,
            spaceAfter=6,
        )
    )
    sheet.add(
        ParagraphStyle(
            name="TLSBody",
            fontName=FONT,
            bulletFontName=FONT,
            fontSize=10,
            textColor=INK,
            leading=14.5,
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


CELL_SIZE = 9.5
CELL_MIN_SIZE = 8.0
NUM_SIZE = 10.5
CELL_PAD = 2 * mm


def table_style(*extra) -> TableStyle:
    """Tabelle nach Vorgabe: Kopf auf Hauch mit einer kräftigen Linie darunter, Zeilen 7,5 mm mit Zebra und nur
    waagrechten Linien - keine senkrechten. Zahlen setzt ``list_table`` rechtsbündig in Rajdhani."""
    return TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), TINT),
            ("FONTNAME", (0, 0), (-1, -1), FONT),
            ("FONTSIZE", (0, 1), (-1, -1), CELL_SIZE),
            ("TEXTCOLOR", (0, 1), (-1, -1), INK),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PAPER, ZEBRA]),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 0),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ("LEFTPADDING", (0, 0), (-1, -1), CELL_PAD),
            ("RIGHTPADDING", (0, 0), (-1, -1), CELL_PAD),
            *extra,
        ]
    )


class RankCell(Flowable):
    """Platz in der Tabelle: Zahl rechtsbündig in Rajdhani, bei Platz 1-3 davor ein Punkt in der Rangfarbe."""

    def __init__(self, text: str):
        super().__init__()
        self.text = str(text or "")
        self.avail = 0.0

    def wrap(self, avail_width, avail_height):
        self.avail = avail_width
        return avail_width, NUM_SIZE

    def draw(self):
        rank = int(self.text) if self.text.isdigit() else 0
        if rank in RANK_ACCENT:
            self.canv.setFillColor(RANK_ACCENT[rank])
            self.canv.circle(1.1 * mm, NUM_SIZE * 0.36, 1.1 * mm, fill=1, stroke=0)
        self.canv.setFillColor(INK)
        self.canv.setFont(FONT_NUM, NUM_SIZE)
        self.canv.drawRightString(self.avail, NUM_SIZE * 0.08, self.text)


def fit_cell(text: str, width: float, font: str = FONT) -> tuple[str, float]:
    """Langer Text in einer Spalte: erst verkleinern (bis 8 pt), dann kürzen - nie in die Nachbarspalte."""
    text = str(text or "")
    size = CELL_SIZE
    while size > CELL_MIN_SIZE and stringWidth(text, font, size) > width:
        size -= 0.5
    if stringWidth(text, font, size) > width:
        while len(text) > 1 and stringWidth(text + "…", font, size) > width:
            text = text[:-1]
        text = text.rstrip() + "…"
    return text, size


def list_table(headers: list[str], rows: list[list], widths: list[float], *, numbers=(), rank: int | None = None,
               name: int | None = None, soft=(), center=(), zones: list | None = None, row_height: float = ROW_H,
               extra=()):
    """Eine Tabelle nach Vorgabe (Teilnehmer, Spielplan, Tabelle, Gesamtwertung, Fast Lap).

    ``numbers``: Spalten mit Zahlen (rechtsbündig, Rajdhani); ``rank``: Spalte mit dem Platz (Punkt bei 1-3, dazu der
    Name in ``name`` fett); ``soft``: Spalten in Tinte weich; ``center``: mittig (Ergebnis); ``zones``: je Zeile eine
    Zone aus ``ZONE_COLORS`` oder ``None`` - unter der letzten Zeile einer Zone eine farbige Linie. Zellen dürfen auch
    Bausteine sein (Kästchen)."""
    from reportlab.platypus import Table

    numbers, soft, center = set(numbers), set(soft), set(center)
    right = numbers | ({rank} if rank is not None else set())
    head = [SpacedText(text, size=8.5, tracking=1.0, align="right" if index in right else
                       "center" if index in center else "left")
            for index, text in enumerate(headers)]
    commands: list = []
    body = []
    for r, row in enumerate(rows, start=1):
        line = []
        top = False
        if rank is not None and str(row[rank]).isdigit() and int(row[rank]) in RANK_ACCENT:
            top = True
        for c, cell in enumerate(row):
            if not isinstance(cell, str) and cell is not None and not isinstance(cell, (int, float)):
                line.append(cell)
                continue
            if c == rank:
                line.append(RankCell(str(cell if cell is not None else "")))
                continue
            font = FONT_NUM if c in numbers or c in center else (FONT_BOLD if top and c == name else FONT)
            text, size = fit_cell("" if cell is None else str(cell), widths[c] - 2 * CELL_PAD, font)
            if c in numbers or c in center:
                size = NUM_SIZE
            line.append(text)
            if font != FONT:
                commands.append(("FONTNAME", (c, r), (c, r), font))
            if size != CELL_SIZE:
                commands.append(("FONTSIZE", (c, r), (c, r), size))
        body.append(line)
    for c in numbers:
        commands.append(("ALIGN", (c, 1), (c, -1), "RIGHT"))
    for c in center:
        commands.append(("ALIGN", (c, 1), (c, -1), "CENTER"))
    for c in soft:
        commands.append(("TEXTCOLOR", (c, 1), (c, -1), INK_SOFT))
    zones = list(zones or [])
    for index, zone in enumerate(zones):
        following = zones[index + 1] if index + 1 < len(zones) else None
        if zone in ZONE_COLORS and following != zone:
            commands.append(("LINEBELOW", (0, index + 1), (-1, index + 1), 1.2, ZONE_COLORS[zone]))
    table = Table([head, *body], colWidths=widths, rowHeights=[row_height] * (len(body) + 1), repeatRows=1)
    table.setStyle(table_style(*commands, *extra))
    table.hAlign = "LEFT"
    return table


def text_table_style(*extra) -> TableStyle:
    """Tabelle mit Absätzen in den Zellen (Regelwerk, Bericht): Kopf getönt, Zeilen nur mit feiner Linie getrennt."""
    return TableStyle(
        [
            ("FONTNAME", (0, 0), (-1, -1), FONT),
            ("BACKGROUND", (0, 0), (-1, 0), TINT),
            ("LINEBELOW", (0, 1), (-1, -1), 0.4, RULE),
            ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            *extra,
        ]
    )


# ---------------------------------------------------------------- Bausteine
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


# Die Schriften stehen ab dem Laden bereit - Breitenrechnungen (``stringWidth``) brauchen sie vor dem ersten Dokument.
register_fonts()
