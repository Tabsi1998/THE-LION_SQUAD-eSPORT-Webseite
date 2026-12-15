"""Musterseiten für den einheitlichen PDF-Stil (#3089): Listen-, Text- und Berichtsseite plus Urkunden Platz 1/2/3/Teilnahme.

Nur Entwurf und Vorlage für die Umsetzung in ``backend/pdf_service.py`` - die Website nutzt dieses Skript nicht.
Alle Maße und Farben stehen in ``docs/entwicklung/pdf-stil.md``; dieses Skript zeichnet genau diese Werte.

    python scripts/make_pdf_style_samples.py              # PDFs + PNGs nach docs/assets/pdf-stil/
    python scripts/make_pdf_style_samples.py --out /tmp/x

Braucht reportlab, pypdfium2 und Pillow (stehen in ``backend/requirements.txt``).
"""

from __future__ import annotations

import argparse
import io
import math
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image
from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "backend" / "assets" / "print"
CLUB = "THE LION SQUAD - eSPORTS"

# Vereinsdaten für die Muster. In der Website kommen sie aus den Vereinsangaben (build_public_legal_settings):
# Vereinssitz ``registered_seat``, sonst ``city``. Bewusst kein echter Ort - die Muster zeigen nur Platzhalter.
SAMPLE_LEGAL = {"registered_seat": "Musterstadt", "city": ""}


def issue_place(legal: dict) -> str:
    """Ort auf der Urkunde: Vereinssitz, sonst Ort der Vereinsadresse. Kein fester Ort im Code."""
    return str(legal.get("registered_seat") or legal.get("city") or "").strip()


def issue_line(legal: dict, date: str, number: str = "") -> str:
    """„Ort, Datum · Urkunden-Nr. …“ - fehlt der Ort, steht nur das Datum; fehlt die Nummer, entfällt sie."""
    place = issue_place(legal)
    line = f"{place}, {date}" if place else date
    return f"{line} · Urkunden-Nr. {number}" if number else line

# --- Schriften -------------------------------------------------------------------------------------------------
TEXT, BOLD, NUM = "TLSPdf-Asap", "TLSPdf-Asap-Bold", "TLSPdf-Rajdhani-Bold"
for _name, _file in ((TEXT, "Asap-Regular.ttf"), (BOLD, "Asap-Bold.ttf"), (NUM, "Rajdhani-Bold.ttf")):
    pdfmetrics.registerFont(TTFont(_name, str(ASSETS / _file)))

# --- Farben (Papier) -------------------------------------------------------------------------------------------
INK = HexColor("#14181D")
INK_SOFT = HexColor("#5A6472")
INK_FAINT = HexColor("#8B95A3")
RULE = HexColor("#D7DDE4")
TINT = HexColor("#F3F6F9")
CYAN = HexColor("#23AAE1")
CYAN_INK = HexColor("#125B7B")

# Je Urkunde eine Rangfarbe: Akzent (Linien, Siegel), Tinte (Text), Hauch (Guilloche, Rosette).
RANKS = {
    1: {"accent": "#B8912F", "ink": "#7A5F1C", "light": "#E6D7AB", "word": "Gold"},
    2: {"accent": "#8E98A5", "ink": "#4E5864", "light": "#D9DEE4", "word": "Silber"},
    3: {"accent": "#A96B3F", "ink": "#6E4222", "light": "#E8D2C0", "word": "Bronze"},
    0: {"accent": "#23AAE1", "ink": "#125B7B", "light": "#C9E8F5", "word": "Teilnahme"},
}

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm


# --- Logo auf Papier -------------------------------------------------------------------------------------------
def paper_logo(name: str, ink=(20, 24, 29)) -> ImageReader:
    """Die Vereinslogos sind weiß auf transparent (für den dunklen Auftritt). Auf Papier wird Weiß zu Tinte,
    das Türkis bleibt. Ohne diesen Schritt verschwinden Löwe und „E-SPORTS“ auf jedem Ausdruck."""
    im = Image.open(ASSETS / name).convert("RGBA")
    im = im.crop(im.getbbox())
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            r, g, b, a = px[x, y]
            if a and r > 200 and g > 200 and b > 200:
                px[x, y] = (*ink, a)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    buf.seek(0)
    return ImageReader(buf)


def white_logo(name: str) -> ImageReader:
    im = Image.open(ASSETS / name).convert("RGBA")
    return ImageReader(im.crop(im.getbbox()))


def draw_image_h(c, img: ImageReader, x: float, y: float, h: float, *, center: bool = False) -> float:
    iw, ih = img.getSize()
    w = h * iw / ih
    if center:
        x -= w / 2
    c.drawImage(img, x, y, w, h, mask="auto")
    return w


def spaced(c, text: str, x: float, y: float, font: str, size: float, tracking: float, *, align: str = "left"):
    """Gesperrter Text (Versalien-Labels). tracking in pt je Zeichen."""
    width = pdfmetrics.stringWidth(text, font, size) + tracking * (len(text) - 1)
    if align == "center":
        x -= width / 2
    elif align == "right":
        x -= width
    c.saveState()  # Sperrung bleibt sonst am Canvas hängen und läuft in den nächsten Text
    t = c.beginText(x, y)
    t.setFont(font, size)
    t.setCharSpace(tracking)
    t.textOut(text)
    c.drawText(t)
    c.restoreState()
    return width


# --- Kopf, Fuß, Sponsorenband ----------------------------------------------------------------------------------
def page_frame(c, logo, *, doc_type: str, page: int, pages: int, sponsors: list[str] | None):
    # Kante oben: 2 mm Türkis über die ganze Breite - das eine Erkennungszeichen jeder Seite.
    c.setFillColor(CYAN)
    c.rect(0, PAGE_H - 2 * mm, PAGE_W, 2 * mm, fill=1, stroke=0)
    # Kopf: Logo links (11 mm hoch), Dokumentart rechts.
    draw_image_h(c, logo, MARGIN, PAGE_H - 21 * mm, 11 * mm)
    c.setFillColor(CYAN_INK)
    spaced(c, doc_type.upper(), PAGE_W - MARGIN, PAGE_H - 13.5 * mm, NUM, 9, 1.6, align="right")
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 7.5)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - 18.5 * mm, "lionsquad.at")
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.line(MARGIN, PAGE_H - 25 * mm, PAGE_W - MARGIN, PAGE_H - 25 * mm)

    # Sponsorenband (optional): 14 mm über dem Fuß, Logos gleich hoch, gleich verteilt, höchstens 6.
    if sponsors:
        band_y = 15 * mm
        c.setStrokeColor(RULE)
        c.line(MARGIN, band_y + 14 * mm, PAGE_W - MARGIN, band_y + 14 * mm)
        c.setFillColor(INK_FAINT)
        spaced(c, "UNTERSTÜTZT VON", MARGIN, band_y + 10.5 * mm, NUM, 6.5, 1.3)
        slots = sponsors[:6]
        slot_w = (PAGE_W - 2 * MARGIN - 32 * mm) / len(slots)
        for i, name in enumerate(slots):
            sx = MARGIN + 32 * mm + i * slot_w
            placeholder_logo(c, name, sx + 3 * mm, band_y + 3 * mm, slot_w - 6 * mm, 8 * mm)

    # Fuß: Verein links, Erstellt-Zeit Mitte, Seite rechts. Immer 7 pt, immer gleiche Höhe.
    c.setStrokeColor(RULE)
    c.line(MARGIN, 12 * mm, PAGE_W - MARGIN, 12 * mm)
    c.setFillColor(INK_FAINT)
    c.setFont(TEXT, 7)
    c.drawString(MARGIN, 8 * mm, f"{CLUB} · lionsquad.at")
    c.drawCentredString(PAGE_W / 2, 8 * mm, "Erstellt am 15.12.2026, 21:44")
    c.drawRightString(PAGE_W - MARGIN, 8 * mm, f"Seite {page} von {pages}")


def placeholder_logo(c, name: str, x: float, y: float, w: float, h: float):
    """Platzhalter statt echter Sponsorlogos (Musterseiten zeigen keine fremden Marken)."""
    c.setStrokeColor(RULE)
    c.setDash(2, 2)
    c.roundRect(x, y, w, h, 2, stroke=1, fill=0)
    c.setDash()
    c.setFillColor(INK_FAINT)
    c.setFont(BOLD, 6.5)
    c.drawCentredString(x + w / 2, y + h / 2 - 2.2, name)


def title_block(c, kicker: str, title: str, meta: str, top: float) -> float:
    c.setFillColor(CYAN_INK)
    spaced(c, kicker.upper(), MARGIN, top, NUM, 9, 1.6)
    c.setFillColor(INK)
    c.setFont(BOLD, 20)
    c.drawString(MARGIN, top - 9 * mm, title)
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 9)
    c.drawString(MARGIN, top - 15 * mm, meta)
    return top - 22 * mm


# --- Musterseite 1: Tabelle ------------------------------------------------------------------------------------
def sample_table(c, logo):
    page_frame(c, logo, doc_type="Tabelle", page=1, pages=1, sponsors=["Sponsor A", "Sponsor B", "Sponsor C", "Sponsor D"])
    y = title_block(c, "Lion Cup Winter 2026 · EA SPORTS FC 26", "Abschlusstabelle Gruppe A",
                    "Stand nach 7 Spieltagen · 12 Teilnehmer · 20.12.2026", PAGE_H - 36 * mm)
    cols = [("#", 10 * mm, "r"), ("Spieler", 64 * mm, "l"), ("Sp", 14 * mm, "r"), ("S", 14 * mm, "r"),
            ("U", 14 * mm, "r"), ("N", 14 * mm, "r"), ("Tore", 22 * mm, "r"), ("Pkt", 22 * mm, "r")]
    names = ["LionHeart", "Max Mustermann", "NightOwl_93", "Erika Beispiel", "K. Kowalczyk-Brandstätter", "Rookie",
             "TabsiFan", "Sarah M.", "Pixelkönig", "J. Huber", "Glitch", "Lukas Lang"]
    row_h = 7.5 * mm
    # Kopfzeile: Hauch-Fläche, Versalien in Rajdhani, Türkis-Tinte.
    c.setFillColor(TINT)
    c.rect(MARGIN, y - row_h, PAGE_W - 2 * MARGIN, row_h, fill=1, stroke=0)
    c.setStrokeColor(INK)
    c.setLineWidth(0.8)
    c.line(MARGIN, y - row_h, PAGE_W - MARGIN, y - row_h)
    x = MARGIN
    for label, w, al in cols:
        c.setFillColor(CYAN_INK)
        if al == "r":
            spaced(c, label.upper(), x + w - 2 * mm, y - row_h + 2.6 * mm, NUM, 8.5, 1.0, align="right")
        else:
            spaced(c, label.upper(), x + 2 * mm, y - row_h + 2.6 * mm, NUM, 8.5, 1.0)
        x += w
    y -= row_h
    medal = {1: RANKS[1]["accent"], 2: RANKS[2]["accent"], 3: RANKS[3]["accent"]}
    for i, name in enumerate(names, 1):
        if i % 2 == 0:
            c.setFillColor(HexColor("#F8FAFB"))
            c.rect(MARGIN, y - row_h, PAGE_W - 2 * MARGIN, row_h, fill=1, stroke=0)
        vals = [str(i), name, "7", str(max(0, 7 - i // 2)), str(i % 3), str(i // 2), f"{18 - i}:{4 + i}", str(22 - i * 2 + (i % 3))]
        x = MARGIN
        for j, ((_, w, al), v) in enumerate(zip(cols, vals)):
            base = y - row_h + 2.5 * mm
            if j == 0 and i in medal:
                c.setFillColor(HexColor(medal[i]))
                c.circle(x + 3 * mm, y - row_h / 2, 1.1 * mm, fill=1, stroke=0)
            font, size, col = (NUM, 10.5, INK) if al == "r" else (BOLD if i <= 3 else TEXT, 9.5, INK)
            if j == len(cols) - 1:
                font = NUM
            c.setFillColor(col)
            c.setFont(font, size)
            if al == "r":
                c.drawRightString(x + w - 2 * mm, base, v)
            else:
                c.drawString(x + 2 * mm, base, v)
            x += w
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.line(MARGIN, y - row_h, PAGE_W - MARGIN, y - row_h)
        y -= row_h
        if i == 2:  # Zonen-Grenze: farbige Linie statt Flächenfarbe
            c.setStrokeColor(HexColor("#1FD08E"))
            c.setLineWidth(1.2)
            c.line(MARGIN, y, PAGE_W - MARGIN, y)
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 8)
    c.drawString(MARGIN, y - 6 * mm, "Grüne Linie: direkter Aufstieg. Punkte, Tore und Zahlen stehen rechtsbündig in Rajdhani.")


# --- Musterseite 2: Textdokument (Regeln) ----------------------------------------------------------------------
def wrap(text: str, font: str, size: float, width: float) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        test = f"{cur} {word}".strip()
        if pdfmetrics.stringWidth(test, font, size) <= width:
            cur = test
        else:
            lines.append(cur)
            cur = word
    return lines + [cur] if cur else lines


def sample_text(c, logo):
    page_frame(c, logo, doc_type="Regelwerk", page=1, pages=4, sponsors=None)
    y = title_block(c, "Liga · Saison 2026/27", "Regelwerk Lion Liga", "Fassung 3 · gültig ab 01.01.2027", PAGE_H - 36 * mm)
    width = PAGE_W - 2 * MARGIN
    body = ("Diese Regeln gelten für alle Spiele der Lion Liga. Wer sich anmeldet, akzeptiert sie. Die Turnierleitung "
            "kann in begründeten Fällen abweichen und hält das im Spielbericht fest. Fragen gehen vor dem Spiel an die "
            "Turnierleitung, nicht während des Spiels an den Gegner.")
    sections = [("§ 1", "Teilnahme", body), ("§ 2", "Spielablauf", body + " " + body), ("§ 3", "Ergebnisse melden", body)]
    for num, head, txt in sections:
        c.setFillColor(CYAN_INK)
        c.setFont(NUM, 13)
        c.drawString(MARGIN, y, num)
        c.setFillColor(INK)
        c.setFont(BOLD, 13)
        c.drawString(MARGIN + 12 * mm, y, head)
        y -= 7 * mm
        c.setFont(TEXT, 10)
        for line in wrap(txt, TEXT, 10, width):
            c.drawString(MARGIN, y, line)
            y -= 14.5
        y -= 6 * mm
    # Hinweis-Kasten: Linie links in Türkis, Hauch-Fläche. Keine vollen Farbflächen.
    box_h = 18 * mm
    c.setFillColor(TINT)
    c.rect(MARGIN, y - box_h, width, box_h, fill=1, stroke=0)
    c.setFillColor(CYAN)
    c.rect(MARGIN, y - box_h, 1.2 * mm, box_h, fill=1, stroke=0)
    c.setFillColor(CYAN_INK)
    spaced(c, "HINWEIS", MARGIN + 6 * mm, y - 6 * mm, NUM, 8.5, 1.4)
    c.setFillColor(INK)
    c.setFont(TEXT, 9.5)
    c.drawString(MARGIN + 6 * mm, y - 12 * mm, "Änderungen gegenüber Fassung 2 sind am Rand mit einem Strich markiert.")


# --- Musterseite 3: Bericht (Sponsorenbericht) -----------------------------------------------------------------
def sample_report(c, logo):
    page_frame(c, logo, doc_type="Bericht", page=1, pages=6, sponsors=["Sponsor A", "Sponsor B", "Sponsor C"])
    y = title_block(c, "Sponsorenbericht · Saison 2026", "Reichweite und Auftritte", "Zeitraum 01.07.–15.12.2026",
                    PAGE_H - 36 * mm)
    kpis = [("Turniere", "18"), ("Teilnehmer", "412"), ("Zuschauer live", "9.840"), ("Logo-Einblendungen", "126")]
    gap = 4 * mm
    w = (PAGE_W - 2 * MARGIN - gap * 3) / 4
    for i, (label, value) in enumerate(kpis):
        x = MARGIN + i * (w + gap)
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.rect(x, y - 24 * mm, w, 24 * mm, fill=0, stroke=1)
        c.setFillColor(CYAN)
        c.rect(x, y - 0.8 * mm, w, 0.8 * mm, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont(NUM, 26)
        c.drawString(x + 4 * mm, y - 14 * mm, value)
        c.setFillColor(INK_SOFT)
        spaced(c, label.upper(), x + 4 * mm, y - 20 * mm, NUM, 7.5, 1.0)
    y -= 36 * mm
    c.setFillColor(INK)
    c.setFont(BOLD, 13)
    c.drawString(MARGIN, y, "Auftritte je Monat")
    y -= 8 * mm
    months = [("Jul", 8), ("Aug", 14), ("Sep", 22), ("Okt", 31), ("Nov", 27), ("Dez", 24)]
    chart_h = 45 * mm
    bw = (PAGE_W - 2 * MARGIN) / len(months)
    c.setStrokeColor(RULE)
    c.setLineWidth(0.4)
    for k in range(5):
        gy = y - chart_h + k * chart_h / 4
        c.line(MARGIN, gy, PAGE_W - MARGIN, gy)
    for i, (m, v) in enumerate(months):
        h = chart_h * v / 32
        bx = MARGIN + i * bw + bw * 0.28
        c.setFillColor(CYAN)
        c.rect(bx, y - chart_h, bw * 0.44, h, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont(NUM, 10)
        c.drawCentredString(bx + bw * 0.22, y - chart_h + h + 1.5 * mm, str(v))
        c.setFillColor(INK_SOFT)
        c.setFont(TEXT, 8)
        c.drawCentredString(bx + bw * 0.22, y - chart_h - 4.5 * mm, m)


# --- Urkunde ---------------------------------------------------------------------------------------------------
def guilloche_band(c, inset: float, band: float, color, *, curves: int = 7, waves_per_cm: float = 0.55):
    """Feines Linienmuster im Rahmen (wie auf Wertpapieren). Vektor, kein Bild, wiederholt kein Foto.
    Jede Seite hat eine ganze Zahl Wellen, deshalb treffen sich alle Linien sauber in den Ecken."""
    c.setStrokeColor(color)
    c.setLineWidth(0.4)
    mid = band / 2
    amp = band / 2 * 0.92
    sides = [  # (Start x, Start y, Richtung x, Richtung y, Normale x, Normale y, Länge)
        (inset, inset, 1, 0, 0, 1, PAGE_W - 2 * inset),
        (PAGE_W - inset, inset, 0, 1, -1, 0, PAGE_H - 2 * inset),
        (PAGE_W - inset, PAGE_H - inset, -1, 0, 0, -1, PAGE_W - 2 * inset),
        (inset, PAGE_H - inset, 0, -1, 1, 0, PAGE_H - 2 * inset),
    ]
    for sx, sy, dx, dy, nx, ny, length in sides:
        waves = max(1, round(length / 10 / mm * waves_per_cm * 10 / 10))
        for k in range(curves):
            phase = math.pi * k / curves
            p = c.beginPath()
            steps = int(length / (0.6 * mm))
            for s in range(steps + 1):
                t = s / steps
                off = mid + amp * math.sin(2 * math.pi * waves * t + phase) * math.sin(math.pi * t) ** 0.15
                x = sx + dx * length * t + nx * off
                y = sy + dy * length * t + ny * off
                (p.moveTo if s == 0 else p.lineTo)(x, y)
            c.drawPath(p, stroke=1, fill=0)


def rosette(c, cx: float, cy: float, r: float, color, *, loops: int = 36):
    """Spirograph-Rosette hinter der Platzierung: ein einziges Ornament, kein Muster über die Seite."""
    c.setStrokeColor(color)
    c.setLineWidth(0.3)
    R, rr, d = r, r * 0.31, r * 0.62
    p = c.beginPath()
    steps = 2400
    for s in range(steps + 1):
        t = 2 * math.pi * 31 * s / steps
        x = cx + (R - rr) * math.cos(t) + d * math.cos((R - rr) / rr * t)
        y = cy + (R - rr) * math.sin(t) - d * math.sin((R - rr) / rr * t)
        (p.moveTo if s == 0 else p.lineTo)(x * 1, y)
    c.drawPath(p, stroke=1, fill=0)


def circle_text(c, text: str, cx: float, cy: float, r: float, font: str, size: float, *, start_deg: float = 90):
    """Umschrift im Uhrzeigersinn über den ganzen Kreis; der Rest wird gleichmäßig als Sperrung verteilt."""
    total = sum(pdfmetrics.stringWidth(ch, font, size) for ch in text)
    gap = max(0.0, (2 * math.pi * r - total) / len(text))
    angle = math.radians(start_deg) + pdfmetrics.stringWidth(text[0], font, size) / 2 / r
    for ch in text:
        w = pdfmetrics.stringWidth(ch, font, size) + gap
        angle -= w / 2 / r
        c.saveState()
        c.translate(cx + r * math.cos(angle), cy + r * math.sin(angle))
        c.rotate(math.degrees(angle) - 90)
        c.setFont(font, size)
        c.drawCentredString(0, 0, ch)
        c.restoreState()
        angle -= w / 2 / r


def seal(c, cx: float, cy: float, r: float, accent, ink, mascot_white: ImageReader, year: str):
    # Zackenrand (Rosette wie bei einem geprägten Siegel)
    c.setFillColor(accent)
    p = c.beginPath()
    teeth = 48
    for i in range(teeth * 2 + 1):
        a = math.pi * i / teeth
        rad = r if i % 2 == 0 else r * 0.94
        x, y = cx + rad * math.cos(a), cy + rad * math.sin(a)
        (p.moveTo if i == 0 else p.lineTo)(x, y)
    p.close()
    c.drawPath(p, fill=1, stroke=0)
    c.setFillColor(ink)
    c.circle(cx, cy, r * 0.88, fill=1, stroke=0)
    c.setStrokeColor(white)
    c.setLineWidth(0.5)
    c.circle(cx, cy, r * 0.84, fill=0, stroke=1)
    c.circle(cx, cy, r * 0.58, fill=0, stroke=1)
    c.setFillColor(white)
    circle_text(c, f"THE LION SQUAD · eSPORTS · {year} · ", cx, cy, r * 0.66, NUM, r * 0.16, start_deg=180)
    draw_image_h(c, mascot_white, cx, cy - r * 0.40, r * 0.80, center=True)


def certificate(c, wordmark, mascot_white, rank: int):
    pal = RANKS[rank]
    accent, ink, light = HexColor(pal["accent"]), HexColor(pal["ink"]), HexColor(pal["light"])
    cx = PAGE_W / 2

    # Rahmen: Guilloche-Band, darin eine kräftige und eine feine Linie.
    guilloche_band(c, 9 * mm, 8 * mm, light)
    c.setStrokeColor(accent)
    c.setLineWidth(1.6)
    c.rect(9 * mm, 9 * mm, PAGE_W - 18 * mm, PAGE_H - 18 * mm)
    c.setLineWidth(0.5)
    c.setStrokeColor(ink)
    c.rect(19 * mm, 19 * mm, PAGE_W - 38 * mm, PAGE_H - 38 * mm)
    for ex, ey in ((9, 9), (PAGE_W / mm - 9, 9), (9, PAGE_H / mm - 9), (PAGE_W / mm - 9, PAGE_H / mm - 9)):
        c.saveState()
        c.translate(ex * mm, ey * mm)
        c.rotate(45)
        c.setFillColor(accent)
        c.rect(-2.2 * mm, -2.2 * mm, 4.4 * mm, 4.4 * mm, fill=1, stroke=0)
        c.setFillColor(white)
        c.rect(-1 * mm, -1 * mm, 2 * mm, 2 * mm, fill=1, stroke=0)
        c.restoreState()

    # Kopf: Logo, Titel, Zierlinie
    draw_image_h(c, wordmark, cx, PAGE_H - 44 * mm, 15 * mm, center=True)
    headline = {1: "SIEGERURKUNDE", 2: "URKUNDE", 3: "URKUNDE", 0: "TEILNAHMEURKUNDE"}[rank]
    c.setFillColor(INK)
    spaced(c, headline, cx, PAGE_H - 62 * mm, NUM, 30, 5, align="center")
    c.setStrokeColor(accent)
    c.setLineWidth(0.8)
    c.line(cx - 40 * mm, PAGE_H - 67 * mm, cx - 4 * mm, PAGE_H - 67 * mm)
    c.line(cx + 4 * mm, PAGE_H - 67 * mm, cx + 40 * mm, PAGE_H - 67 * mm)
    c.saveState()
    c.translate(cx, PAGE_H - 67 * mm)
    c.rotate(45)
    c.setFillColor(accent)
    c.rect(-1.3 * mm, -1.3 * mm, 2.6 * mm, 2.6 * mm, fill=1, stroke=0)
    c.restoreState()

    # Name
    c.setFillColor(INK_SOFT)
    spaced(c, "VERLIEHEN AN", cx, PAGE_H - 80 * mm, NUM, 9, 2.4, align="center")
    name = "Max Mustermann"
    size = 34
    while size > 20 and pdfmetrics.stringWidth(name, BOLD, size) > 140 * mm:
        size -= 1
    c.setFillColor(INK)
    c.setFont(BOLD, size)
    c.drawCentredString(cx, PAGE_H - 95 * mm, name)
    c.setStrokeColor(accent)
    c.setLineWidth(0.6)
    c.line(cx - 65 * mm, PAGE_H - 99 * mm, cx + 65 * mm, PAGE_H - 99 * mm)

    # Platzierung: groß, in der Rangfarbe, Rosette dahinter
    py = PAGE_H - 141 * mm
    rosette(c, cx, py, 25 * mm, light)  # Außenmaß ≈ 1,31 × r = 33 mm
    c.setFillColor(white)
    c.circle(cx, py, 19 * mm, fill=1, stroke=0)
    c.setStrokeColor(accent)
    c.setLineWidth(1.2)
    c.circle(cx, py, 19 * mm, fill=0, stroke=1)
    c.setLineWidth(0.4)
    c.circle(cx, py, 17.6 * mm, fill=0, stroke=1)
    c.setFillColor(ink)
    if rank:
        c.setFont(NUM, 74)
        c.drawCentredString(cx, py - 9 * mm, str(rank))
        spaced(c, "PLATZ", cx, py - 14.5 * mm, NUM, 9, 3, align="center")
    else:
        c.setFont(NUM, 15)
        spaced(c, "TEILNAHME", cx, py - 1.5 * mm, NUM, 13, 1.8, align="center")
        c.setFillColor(INK_SOFT)
        spaced(c, "1 VON 64", cx, py - 8 * mm, NUM, 8, 1.6, align="center")

    # Anlass
    lead = {1: "für den Sieg beim", 2: "für den zweiten Platz beim", 3: "für den dritten Platz beim",
            0: "für die erfolgreiche Teilnahme am"}[rank]
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 11)
    c.drawCentredString(cx, PAGE_H - 186 * mm, lead)
    c.setFillColor(INK)
    c.setFont(BOLD, 18)
    c.drawCentredString(cx, PAGE_H - 195 * mm, "Lion Cup Winter 2026")
    c.setFillColor(ink)
    spaced(c, "EA SPORTS FC 26 · GESAMTWERTUNG", cx, PAGE_H - 202 * mm, NUM, 9.5, 1.6, align="center")

    # Kennzahlen: ohne Kästen, mit feinen Trennstrichen
    metrics = [("Punkte", "42"), ("Spiele", "7"), ("Tordifferenz", "+19")] if rank else [("Spiele", "5")]
    slot = 34 * mm
    left = cx - slot * len(metrics) / 2
    my = PAGE_H - 219 * mm
    for i, (label, value) in enumerate(metrics):
        mx = left + slot * (i + 0.5)
        c.setFillColor(INK)
        c.setFont(NUM, 17)
        c.drawCentredString(mx, my, value)
        c.setFillColor(INK_FAINT)
        spaced(c, label.upper(), mx, my - 5 * mm, NUM, 7, 1.3, align="center")
        if i:
            c.setStrokeColor(RULE)
            c.setLineWidth(0.5)
            c.line(left + slot * i, my - 6 * mm, left + slot * i, my + 6 * mm)

    # Unterschriften links und rechts, Siegel in der Mitte
    sy = 46 * mm
    for sx, role, who in ((52 * mm, "TURNIERLEITUNG", "Vorname Nachname"), (PAGE_W - 52 * mm, "VORSTAND", "Vorname Nachname")):
        c.setStrokeColor(INK)
        c.setLineWidth(0.5)
        c.line(sx - 28 * mm, sy, sx + 28 * mm, sy)
        c.setFillColor(INK)
        c.setFont(TEXT, 8.5)
        c.drawCentredString(sx, sy - 4.5 * mm, who)
        c.setFillColor(INK_FAINT)
        spaced(c, role, sx, sy - 8.5 * mm, NUM, 7, 1.4, align="center")
    seal(c, cx, sy + 2 * mm, 15 * mm, accent, ink, mascot_white, "2026")
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 8)
    c.drawCentredString(cx, 29 * mm, issue_line(SAMPLE_LEGAL, "20.12.2026", "TLS-2026-0142"))
    # Sponsoren (optional): eine Zeile innerhalb des Rahmens, ganz unten, klein.
    c.setFillColor(INK_FAINT)
    spaced(c, "MIT UNTERSTÜTZUNG VON  ·  SPONSOR A  ·  SPONSOR B  ·  SPONSOR C", cx, 22.5 * mm, NUM, 6.5, 1.2,
           align="center")


# --- Schilder: Stationsschild (hoch/quer), QR-Schild -----------------------------------------------------------
# Schilder hängen an der Wand oder stehen am Tisch und werden aus 2-5 m gelesen. Sie haben deshalb keinen Kopf
# und Fuß wie die Listen, sondern ein eigenes Schema (Doku: „Schilder und Aushänge“).
SIGN_MARGIN = 12 * mm


def qr(c, url: str, x: float, y: float, size: float):
    """QR-Code als Vektor, Ruhezone (4 Module) ist im Widget enthalten."""
    widget = QrCodeWidget(url, barBorder=4)
    x0, y0, x1, y1 = widget.getBounds()
    d = Drawing(size, size, transform=[size / (x1 - x0), 0, 0, size / (y1 - y0), 0, 0])
    d.add(widget)
    renderPDF.draw(d, c, x, y)


def fit_size(text: str, font: str, start: float, floor: float, width: float) -> float:
    size = start
    while size > floor and pdfmetrics.stringWidth(text, font, size) > width:
        size -= 1
    return size


def sign_frame(c, logo, w: float, h: float, *, sponsors: list[str] | None, counter: str = ""):
    # Kante oben 4 mm (aus der Ferne sichtbar), Wortmarke mittig, unten Sponsoren oder Vereinszeile.
    c.setFillColor(CYAN)
    c.rect(0, h - 4 * mm, w, 4 * mm, fill=1, stroke=0)
    draw_image_h(c, logo, w / 2, h - 26 * mm, 14 * mm, center=True)
    if sponsors:
        top = SIGN_MARGIN + 18 * mm
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.line(SIGN_MARGIN, top, w - SIGN_MARGIN, top)
        c.setFillColor(INK_FAINT)
        spaced(c, "UNTERSTÜTZT VON", w / 2, top - 5 * mm, NUM, 7.5, 1.4, align="center")
        slots = sponsors[:4]
        slot_w = min(45 * mm, (w - 2 * SIGN_MARGIN) / len(slots))
        x0 = (w - slot_w * len(slots)) / 2
        for i, name in enumerate(slots):
            placeholder_logo(c, name, x0 + i * slot_w + 3 * mm, SIGN_MARGIN, slot_w - 6 * mm, 11 * mm)
    else:
        c.setFillColor(INK_FAINT)
        spaced(c, f"{CLUB} · LIONSQUAD.AT", w / 2, SIGN_MARGIN + 2 * mm, NUM, 8, 1.4, align="center")
    if counter:
        c.setFillColor(INK_FAINT)
        c.setFont(TEXT, 6.5)
        c.drawRightString(w - SIGN_MARGIN, 6 * mm, counter)


def station_sign(c, logo, *, landscape_mode: bool):
    w, h = c._pagesize
    sign_frame(c, logo, w, h, sponsors=["Sponsor A", "Sponsor B", "Sponsor C"], counter="Station 3 von 8")
    url = "lionsquad.at/t/beispiel-cup"
    if landscape_mode:
        # Quer: Text links (Mitte bei 38 % der Breite), QR rechts. Ohne QR rückt der Text in die Mitte.
        tx, text_w = w * 0.38, w * 0.62 - 2 * SIGN_MARGIN
        mid = h / 2 + 6 * mm
        qr_size = 62 * mm
        qx = w - SIGN_MARGIN - qr_size - 8 * mm
        qr(c, "https://" + url, qx, mid - qr_size / 2 - 4 * mm, qr_size)
        c.setFillColor(INK_SOFT)
        c.setFont(TEXT, 9)
        c.drawCentredString(qx + qr_size / 2, mid - qr_size / 2 - 9 * mm, url)
        c.setFillColor(CYAN_INK)
        spaced(c, "ERGEBNIS MELDEN", qx + qr_size / 2, mid + qr_size / 2, NUM, 10, 1.6, align="center")
    else:
        tx, text_w = w / 2, w - 2 * SIGN_MARGIN
        mid = h / 2 + 55 * mm
    c.setFillColor(CYAN_INK)
    spaced(c, "SPIELSTATION", tx, mid + 34 * mm, NUM, 18, 3, align="center")
    name = "STATION 3"
    size = fit_size(name, BOLD, 96 if not landscape_mode else 84, 40, text_w)
    c.setFillColor(INK)
    c.setFont(BOLD, size)
    c.drawCentredString(tx, mid, name)
    c.setStrokeColor(CYAN)
    c.setLineWidth(1.2)
    c.line(tx - 20 * mm, mid - 9 * mm, tx + 20 * mm, mid - 9 * mm)
    c.setFillColor(INK_SOFT)
    spaced(c, "KONSOLE · FUSSBALL 1 GEGEN 1", tx, mid - 22 * mm, NUM, 24, 1.5, align="center")
    c.setFillColor(INK)
    c.setFont(TEXT, 13)
    for i, line in enumerate(wrap("Controller bitte nach dem Spiel zurück in die Ladeschale legen.", TEXT, 13,
                                  min(text_w, 150 * mm))[:3]):
        c.drawCentredString(tx, mid - 36 * mm - i * 6 * mm, line)
    if not landscape_mode:
        qr_size = 80 * mm
        qy = SIGN_MARGIN + 44 * mm
        qr(c, "https://" + url, w / 2 - qr_size / 2, qy, qr_size)
        c.setFillColor(CYAN_INK)
        spaced(c, "ERGEBNIS MELDEN", w / 2, qy + qr_size + 3 * mm, NUM, 10, 1.6, align="center")
        c.setFillColor(INK_SOFT)
        c.setFont(TEXT, 9)
        c.drawCentredString(w / 2, qy - 4 * mm, url)


def qr_sign(c, logo):
    w, h = c._pagesize
    sign_frame(c, logo, w, h, sponsors=None)
    c.setFillColor(CYAN_INK)
    spaced(c, "TURNIER-ANMELDUNG", w / 2, h - 46 * mm, NUM, 16, 3, align="center")
    title = "Beispiel-Cup 2026"
    size = fit_size(title, BOLD, 44, 24, w - 2 * SIGN_MARGIN)
    c.setFillColor(INK)
    c.setFont(BOLD, size)
    c.drawCentredString(w / 2, h - 66 * mm, title)
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 13)
    c.drawCentredString(w / 2, h - 76 * mm, "Anmeldung, Check-in und Turnierinfos")
    qr_size = 110 * mm
    qy = h - 92 * mm - qr_size
    c.setStrokeColor(RULE)
    c.setLineWidth(0.6)
    c.roundRect(w / 2 - qr_size / 2 - 6 * mm, qy - 6 * mm, qr_size + 12 * mm, qr_size + 12 * mm, 3 * mm)
    qr(c, "https://lionsquad.at/t/beispiel-cup", w / 2 - qr_size / 2, qy, qr_size)
    c.setFillColor(INK)
    spaced(c, "SCANNEN UND ANMELDEN", w / 2, qy - 16 * mm, NUM, 14, 2.4, align="center")
    c.setFillColor(INK_SOFT)
    c.setFont(TEXT, 11)
    c.drawCentredString(w / 2, qy - 23 * mm, "lionsquad.at/t/beispiel-cup")


# --- Ausgabe ---------------------------------------------------------------------------------------------------
def render(draw, path: Path, png_width: int, pagesize=A4):
    buf = io.BytesIO()
    c = pdf_canvas.Canvas(buf, pagesize=pagesize, pageCompression=1)
    c.setTitle(path.stem)
    draw(c)
    c.showPage()
    c.save()
    doc = pdfium.PdfDocument(buf.getvalue())
    page = doc[0]
    page.render(scale=png_width / page.get_width()).to_pil().convert("RGB").save(path.with_suffix(".png"), optimize=True)
    doc.close()
    return buf.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "assets" / "pdf-stil")
    ap.add_argument("--width", type=int, default=1240, help="Breite der PNGs in Bildpunkten")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    wordmark = paper_logo("tls-wordmark.png")
    mascot_white = white_logo("tls-mascot.png")
    pages = {
        "muster-tabelle": lambda c: sample_table(c, wordmark),
        "muster-text": lambda c: sample_text(c, wordmark),
        "muster-bericht": lambda c: sample_report(c, wordmark),
        "urkunde-platz-1": lambda c: certificate(c, wordmark, mascot_white, 1),
        "urkunde-platz-2": lambda c: certificate(c, wordmark, mascot_white, 2),
        "urkunde-platz-3": lambda c: certificate(c, wordmark, mascot_white, 3),
        "urkunde-teilnahme": lambda c: certificate(c, wordmark, mascot_white, 0),
        "schild-station-hoch": lambda c: station_sign(c, wordmark, landscape_mode=False),
        "schild-station-quer": (lambda c: station_sign(c, wordmark, landscape_mode=True), landscape(A4)),
        "schild-qr": lambda c: qr_sign(c, wordmark),
    }
    for name, entry in pages.items():
        draw, size = entry if isinstance(entry, tuple) else (entry, A4)
        render(draw, args.out / f"{name}.png", args.width, size)
        print(args.out / f"{name}.png")


if __name__ == "__main__":
    main()
