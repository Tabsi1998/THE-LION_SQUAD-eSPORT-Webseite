"""Musterseiten für das Mediadaten-Blatt (#1956): volle Fassung und Fassung mit wenigen Daten.

Nur Entwurf und Vorlage für die Umsetzung - die Website nutzt dieses Skript nicht. Maße, Farben, Kopf und Fuß kommen
aus dem gemeinsamen PDF-Stil (#3089, ``scripts/make_pdf_style_samples.py``). Inhalt und Regeln stehen in
``docs/entwicklung/mediadaten.md``. Alle Zahlen sind erfunden.

    python scripts/make_mediadaten_samples.py             # PNGs nach docs/assets/mediadaten/
    python scripts/make_mediadaten_samples.py --out /tmp/x

Braucht reportlab, pypdfium2 und Pillow (stehen in ``backend/requirements.txt``).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.units import mm  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402

import make_pdf_style_samples as base  # noqa: E402
from make_pdf_style_samples import (  # noqa: E402
    BOLD, CYAN, CYAN_INK, INK, INK_FAINT, INK_SOFT, MARGIN, NUM, PAGE_H, PAGE_W, ROOT, RULE, TEXT, TINT,
    page_frame, paper_logo, render, spaced, title_block, wrap,
)

CONTENT_W = PAGE_W - 2 * MARGIN


# --- Runden: nur Summen, nie scheinbar genaue Zahlen ------------------------------------------------------------
def round_step(value: int) -> int:
    """Schrittweite fürs Abrunden. Unter 100 bleibt die Zahl genau, sie verrät dort nichts über Personen."""
    if value < 100:
        return 1
    if value < 1_000:
        return 50
    if value < 10_000:
        return 500
    if value < 100_000:
        return 1_000
    return 10_000


def de_int(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def rounded(value: int) -> tuple[str, str]:
    """(Kachel, Fließtext): 1.284 -> ("1.000+", "über 1.000"); 37 -> ("37", "37"). Abgerundet, nie aufgerundet."""
    step = round_step(value)
    floor = value // step * step
    if floor == value:
        return de_int(value), de_int(value)
    return f"{de_int(floor)}+", f"über {de_int(floor)}"


# --- Bausteine --------------------------------------------------------------------------------------------------
def section(c, title: str, y: float, note: str = "") -> float:
    c.setFillColor(INK)
    c.setFont(BOLD, 13)
    c.drawString(MARGIN, y, title)
    if note:
        c.setFillColor(INK_SOFT)
        c.setFont(TEXT, 8.5)
        c.drawRightString(PAGE_W - MARGIN, y, note)
    return y - 7 * mm


def kpi_row(c, items: list[tuple[str, int, str]], y: float) -> float:
    """Kennzahl-Kacheln wie im Bericht: Zahl Rajdhani 26 pt, Label gesperrt, darunter der Zeitraum blass.
    Drei oder vier Kacheln je Reihe; mehr als vier werden zwei Reihen."""
    if not items:
        return y
    rows = [items[i:i + 4] for i in range(0, len(items), 4)]
    gap = 4 * mm
    for row in rows:
        n = max(3, len(row))
        w = (CONTENT_W - gap * (n - 1)) / n
        for i, (label, value, period) in enumerate(row):
            x = MARGIN + i * (w + gap)
            c.setStrokeColor(RULE)
            c.setLineWidth(0.6)
            c.rect(x, y - 27 * mm, w, 27 * mm, fill=0, stroke=1)
            c.setFillColor(CYAN)
            c.rect(x, y - 0.8 * mm, w, 0.8 * mm, fill=1, stroke=0)
            c.setFillColor(INK)
            c.setFont(NUM, 26)
            c.drawString(x + 4 * mm, y - 13 * mm, rounded(value)[0])
            c.setFillColor(INK_SOFT)
            spaced(c, label.upper(), x + 4 * mm, y - 19 * mm, NUM, 7.5, 1.0)
            c.setFillColor(INK_FAINT)
            c.setFont(TEXT, 7)
            c.drawString(x + 4 * mm, y - 23.5 * mm, period)
        y -= 27 * mm + gap
    return y - 5 * mm


def reach_table(c, rows: list[tuple[str, int, str, str]], y: float) -> float:
    """Reichweite als ruhige Liste: Kanal links, Zahl rechts (Rajdhani), Messart und Zeitraum in der Mitte.
    Keine fremden Logos - die Kanäle stehen nur als Wort da."""
    if not rows:
        return y
    cols = [("Kanal", 52 * mm, "l"), ("Was gezählt wird", 78 * mm, "l"), ("Wert", CONTENT_W - 130 * mm, "r")]
    row_h = 6.6 * mm  # etwas enger als Listen (7,5 mm), damit das Blatt auf eine Seite passt
    c.setFillColor(TINT)
    c.rect(MARGIN, y - row_h, CONTENT_W, row_h, fill=1, stroke=0)
    x = MARGIN
    c.setFillColor(CYAN_INK)
    for name, w, align in cols:
        if align == "r":
            spaced(c, name.upper(), x + w - 2 * mm, y - 4.5 * mm, NUM, 8.5, 1.2, align="right")
        else:
            spaced(c, name.upper(), x + 2 * mm, y - 4.5 * mm, NUM, 8.5, 1.2)
        x += w
    y -= row_h
    c.setStrokeColor(INK)
    c.setLineWidth(0.8)
    c.line(MARGIN, y, PAGE_W - MARGIN, y)
    for idx, (channel, value, what, period) in enumerate(rows):
        if idx % 2:
            c.setFillColorRGB(0xF8 / 255, 0xFA / 255, 0xFB / 255)
            c.rect(MARGIN, y - row_h, CONTENT_W, row_h, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont(BOLD, 9.5)
        c.drawString(MARGIN + 2 * mm, y - 4.5 * mm, channel)
        c.setFont(TEXT, 9)
        c.setFillColor(INK_SOFT)
        c.drawString(MARGIN + 54 * mm, y - 4.5 * mm, f"{what} · {period}" if period else what)
        c.setFillColor(INK)
        c.setFont(NUM, 10.5)
        c.drawRightString(PAGE_W - MARGIN - 2 * mm, y - 4.6 * mm, rounded(value)[1])
        y -= row_h
        c.setStrokeColor(RULE)
        c.setLineWidth(0.4)
        c.line(MARGIN, y, PAGE_W - MARGIN, y)
    return y - 9 * mm


def year_bars(c, years: list[tuple[str, int, int]], x: float, y: float, w: float, h: float = 30 * mm) -> float:
    """Events und Turniere je Jahr: Balken Türkis, Wert darüber, Teilnehmer blass darunter. Erst ab zwei Jahren,
    höchstens die letzten fünf."""
    years = years[-5:]
    if len(years) < 2:
        return y
    top = max(v for _, v, _ in years)
    bw = w / len(years)
    c.setStrokeColor(RULE)
    c.setLineWidth(0.4)
    for k in range(4):
        gy = y - h + k * h / 3
        c.line(x, gy, x + w, gy)
    for i, (label, events, people) in enumerate(years):
        bh = (h - 6 * mm) * events / top
        cx = x + i * bw + bw / 2
        c.setFillColor(CYAN)
        c.rect(cx - bw * 0.22, y - h, bw * 0.44, bh, fill=1, stroke=0)
        c.setFillColor(INK)
        c.setFont(NUM, 10)
        c.drawCentredString(cx, y - h + bh + 1.5 * mm, str(events))
        c.setFont(TEXT, 8.5)
        c.drawCentredString(cx, y - h - 4.5 * mm, label)
        c.setFillColor(INK_FAINT)
        c.setFont(TEXT, 6.5)
        c.drawCentredString(cx, y - h - 8 * mm, f"{rounded(people)[0]} Teiln.")
    return y - h - 8 * mm


def chips(c, words: list[str], x: float, y: float, max_w: float) -> float:
    """Spiele als schlichte Wort-Marken (Linie, kein Spiel-Logo). Bricht in die nächste Zeile um."""
    cx, size, pad, gap, h = x, 8.5, 2.6 * mm, 2 * mm, 6 * mm
    for word in words:
        w = pdfmetrics.stringWidth(word, TEXT, size) + 2 * pad
        if cx + w > x + max_w:
            cx, y = x, y - h - gap
        c.setStrokeColor(RULE)
        c.setLineWidth(0.6)
        c.roundRect(cx, y - h, w, h, 1.5 * mm, stroke=1, fill=0)
        c.setFillColor(INK)
        c.setFont(TEXT, size)
        c.drawString(cx + pad, y - h + 2 * mm, word)
        cx += w + gap
    return y - h


def facts_column(c, label: str, lines: list[str], x: float, y: float, w: float) -> float:
    c.setFillColor(CYAN_INK)
    spaced(c, label.upper(), x, y, NUM, 8.5, 1.4)
    y -= 6 * mm
    for line in lines:
        for part in wrap(line, TEXT, 9.5, w):
            c.setFillColor(INK)
            c.setFont(TEXT, 9.5)
            c.drawString(x, y, part)
            y -= 4.8 * mm
        y -= 1 * mm
    return y


def info_box(c, label: str, text: str, y: float, w: float) -> float:
    lines = wrap(text, TEXT, 8.5, w - 10 * mm)
    h = 9 * mm + len(lines) * 4.2 * mm
    c.setFillColor(TINT)
    c.rect(MARGIN, y - h, w, h, fill=1, stroke=0)
    c.setFillColor(CYAN)
    c.rect(MARGIN, y - h, 1.2 * mm, h, fill=1, stroke=0)
    c.setFillColor(CYAN_INK)
    spaced(c, label.upper(), MARGIN + 5 * mm, y - 5.5 * mm, NUM, 8, 1.3)
    ty = y - 10.5 * mm
    for line in lines:
        c.setFillColor(INK_SOFT)
        c.setFont(TEXT, 8.5)
        c.drawString(MARGIN + 5 * mm, ty, line)
        ty -= 4.2 * mm
    return y - h


def contact_block(c, contact: dict, y: float) -> None:
    """Kontakt rechts unten neben dem Hinweis: Ansprechperson-Funktion, Mail, QR auf die Vereinsseite."""
    x = PAGE_W - MARGIN - 62 * mm
    c.setFillColor(CYAN_INK)
    spaced(c, "KONTAKT", x, y - 5.5 * mm, NUM, 8, 1.3)
    c.setFillColor(INK)
    c.setFont(BOLD, 10)
    c.drawString(x, y - 11 * mm, contact["role"])
    c.setFont(TEXT, 9)
    c.setFillColor(INK_SOFT)
    c.drawString(x, y - 15.5 * mm, contact["mail"])
    c.drawString(x, y - 20 * mm, "lionsquad.at")
    if contact.get("qr"):
        base.qr(c, contact["qr"], PAGE_W - MARGIN - 22 * mm, y - 24 * mm, 22 * mm)


# --- Musterdaten (erfunden) -------------------------------------------------------------------------------------
FULL = {
    "stand": "16.12.2026",
    "period": "01.01.–16.12.2026",
    "intro": ("Gemeinnütziger eSports-Verein mit Turnieren vor Ort und online, eigener Liga, Fast-Lap-Challenges "
              "und einer offenen Community. Alle Zahlen kommen automatisch aus unseren eigenen Systemen."),
    "kpis": [
        ("Mitglieder", 138, "Stand 16.12.2026"),
        ("Discord-Community", 1284, "Stand 16.12.2026"),
        ("Events und Turniere", 36, "2026"),
        ("Teilnehmer vor Ort", 1215, "2026, per Check-in"),
    ],
    "reach": [
        ("Website", 48_730, "Seitenaufrufe, ohne Cookies", "2026"),
        ("Google-Suche", 212_400, "Einblendungen in Suchergebnissen", "2026"),
        ("Sponsorenflächen", 96_300, "Logo-Einblendungen Website und TV", "2026"),
        ("TV bei Events", 18_900, "Sichtminuten auf den Vereins-Bildschirmen", "2026"),
        ("LionsAPP", 214, "Geräte mit Benachrichtigungen", "Stand"),
        ("Stream", 2_310, "Follower, von Hand gepflegt", "Stand 01.12."),
        ("Instagram", 1_160, "Follower, von Hand gepflegt", "Stand 01.12."),
        ("TikTok", 3_480, "Follower, von Hand gepflegt", "Stand 01.12."),
    ],
    "years": [("2023", 9, 260), ("2024", 17, 540), ("2025", 28, 910), ("2026", 36, 1215)],
    "games": ["EA SPORTS FC 26", "Rocket League", "Mario Kart", "F1 25", "Valorant", "Super Smash Bros.",
              "Tekken 8", "Fast Lap (Sim-Racing)"],
    "honours": ["12 Podestplätze bei externen Turnieren", "3 Titel in der Vereinsliga", "2 Landesmeisterschaften"],
    "contact": {"role": "Sponsoring im Vorstand", "mail": "sponsoring@beispiel.at", "qr": "https://lionsquad.at"},
}

SPARSE = {
    "stand": "16.12.2026",
    "period": "01.01.–16.12.2026",
    "intro": "Gemeinnütziger eSports-Verein mit Turnieren vor Ort und online.",
    "kpis": [
        ("Mitglieder", 42, "Stand 16.12.2026"),
        ("Events und Turniere", 6, "2026"),
        ("Teilnehmer vor Ort", 118, "2026, per Check-in"),
    ],
    "reach": [
        ("Google-Suche", 8_900, "Einblendungen in Suchergebnissen", "erfasst seit 01.10."),
    ],
    "years": [("2026", 6, 118)],
    "games": ["EA SPORTS FC 26", "Mario Kart"],
    "honours": [],
    "contact": {"role": "Vorstand", "mail": "kontakt@beispiel.at", "qr": ""},
}


def mediadaten(c, logo, data: dict):
    # Kein Sponsorenband: Das Blatt geht an neue Partner, bestehende Sponsoren stehen nicht ungefragt darauf.
    page_frame(c, logo, doc_type="Mediadaten", page=1, pages=1, sponsors=None)
    y = title_block(c, f"Mediadaten · Stand {data['stand']}", "THE LION SQUAD - eSPORTS in Zahlen",
                    f"Zeitraum {data['period']} · nur Summen, gerundet, keine Personen", PAGE_H - 36 * mm)
    y -= 2 * mm
    for line in wrap(data["intro"], TEXT, 10, CONTENT_W):
        c.setFillColor(INK)
        c.setFont(TEXT, 10)
        c.drawString(MARGIN, y, line)
        y -= 14.5  # Zeilenabstand 14,5 pt wie im Fließtext
    y -= 6 * mm
    y = kpi_row(c, data["kpis"], y)
    if data["reach"]:
        y = section(c, "Reichweite", y, f"Zeitraum {data['period']}")
        y = reach_table(c, data["reach"], y)
    # Unterer Teil in zwei Spalten: links das Diagramm (falls es zwei Jahre gibt), rechts Spiele und Erfolge.
    col_w = (CONTENT_W - 10 * mm) / 2
    right_x = MARGIN + col_w + 10 * mm
    blocks = []
    if len(data["years"]) >= 2:
        blocks.append("chart")
    if data["games"]:
        blocks.append("games")
    if data["honours"]:
        blocks.append("honours")
    top, bottom = y, y
    cols = {b: (MARGIN if i == 0 else right_x) for i, b in enumerate(blocks)}
    if "chart" in blocks and len(blocks) == 3:
        cols["honours"] = right_x  # Spiele und Erfolge teilen sich die rechte Spalte
    right_top = top
    for b in blocks:
        x = cols[b]
        by = right_top if x == right_x else top
        c.setFillColor(CYAN_INK)
        if b == "chart":
            spaced(c, "EVENTS UND TURNIERE JE JAHR", x, by, NUM, 8.5, 1.4)
            end_y = year_bars(c, data["years"], x, by - 4 * mm, col_w)
        elif b == "games":
            spaced(c, "GESPIELT WIRD", x, by, NUM, 8.5, 1.4)
            end_y = chips(c, data["games"], x, by - 3.5 * mm, col_w)
        else:
            end_y = facts_column(c, "Erfolge", data["honours"], x, by, col_w)
        if x == right_x:
            right_top = end_y - 7 * mm
        bottom = min(bottom, end_y)
    # Abnahme „A4 ohne Abschneiden“: Der Inhalt darf den Kasten unten nie berühren. Reicht der Platz nicht,
    # fallen in der Umsetzung zuerst die Erfolge weg, dann das Diagramm (siehe docs/entwicklung/mediadaten.md).
    # Unten: Hinweis zur Herkunft der Zahlen links, Kontakt rechts. Feste Lage über dem Fuß.
    box_y = 44 * mm
    assert bottom > box_y + 6 * mm, f"Inhalt reicht in den Fußbereich ({bottom / mm:.1f} mm)"
    info_box(c, "So entstehen die Zahlen",
             "Alle Werte sind Summen aus den Systemen des Vereins, ohne Namen und ohne Cookies. "
             "Große Zahlen sind abgerundet. Social-Zahlen trägt der Vorstand von Hand ein. "
             "Werte ohne Daten lässt das Blatt weg.",
             box_y, CONTENT_W - 70 * mm)
    contact_block(c, data["contact"], box_y)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "assets" / "mediadaten")
    ap.add_argument("--width", type=int, default=1240, help="Breite der PNGs in Bildpunkten")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    logo = paper_logo("tls-wordmark.png")
    for name, data in (("mediadaten-voll", FULL), ("mediadaten-wenig", SPARSE)):
        render(lambda c, d=data: mediadaten(c, logo, d), args.out / f"{name}.png", args.width, A4)
        print(args.out / f"{name}.png")


if __name__ == "__main__":
    main()
