"""Entwurf „Druck-Stil“ (#2781): Event-Flyer und Plakat in der Ordnung der Schilder aus der PDF-Stilvorgabe (#3089).

Nur Entwurf und Vorlage für die Umsetzung in ``backend/services/print_layouts.py`` - die Website nutzt dieses Skript
nicht. Es zeichnet mit dem echten Druck-Baukasten (``services/print_kit``): CMYK, 3 mm Beschnitt, TrimBox/BleedBox,
eingebettete Schriften, QR als Vektor. Alle Maße stehen in ``docs/entwicklung/druck-stil.md``.

    python scripts/make_print_style_samples.py              # PDFs + PNGs nach docs/assets/druck-stil/
    python scripts/make_print_style_samples.py --out /tmp/x

Braucht die Backend-Abhängigkeiten (reportlab, Pillow, pypdfium2, opencv für die QR-Prüfung).
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from services import print_kit as kit  # noqa: E402
from services import print_layouts, print_render  # noqa: E402

# ---------- Vorgabe (Werte aus docs/entwicklung/druck-stil.md, mm im Grundformat) ----------

FLYER = {  # Grundformat A6, A5 skaliert
    "edge": 2.0,
    "logo_h": 9.0,
    "logo_top": 6.0,
    "photo_share": 0.62,  # Foto füllt die oberen 62 %, läuft unten in Anthrazit aus
    "kicker_pt": 7.5,
    "title_pt": (26, 14),
    "title_lines": 3,
    "rule_w": 20.0,
    "second_pt": 11,
    "place_pt": 8,
    "message_pt": 7.6,
    "message_lines": 3,
    "site_pt": 6.8,
    "qr": 30.0,
    "call_pt": 7.5,
    "url_pt": 6.6,
    "band_h": 17.0,
    "tile_h": 8.0,
    "tile_w": 24.0,
    "tiles": 4,
}
POSTER = {  # Grundformat A3, A2 skaliert
    "edge": 4.0,
    "logo_h": 20.0,
    "logo_top": 12.0,
    "photo_share": 0.60,
    "kicker_pt": 22,
    "title_pt": (120, 56),
    "title_lines": 3,
    "rule_w": 50.0,
    "facts_value_pt": 44,
    "facts_label_pt": 14,
    "message_pt": 26,
    "qr": 66.0,
    "call_pt": 20,
    "url_pt": 14,
    "band_h": 40.0,
    "tile_h": 20.0,
    "tile_w": 58.0,
    "tiles": 6,
}
CALL = "SCANNEN UND ANMELDEN"
TRACK_KICKER = 0.2
TRACK_LABEL = 0.18


# ---------- Testdaten (keine echten Personen, keine fremden Marken) ----------


def sample_photo(width: int = 3000, height: int = 2000) -> Image.Image:
    """Ein erfundenes „Foto“: Bergsilhouetten mit Licht, damit Ausschnitt und Verlauf sichtbar werden."""
    image = Image.new("RGB", (width, height), (16, 26, 38))
    draw = ImageDraw.Draw(image)
    for row in range(height):
        t = row / height
        draw.line(
            [(0, row), (width, row)],
            fill=(int(20 + 30 * t), int(40 + 50 * t), int(70 + 60 * t)),
        )
    draw.ellipse(
        (width * 0.66, height * 0.06, width * 0.90, height * 0.42), fill=(120, 205, 240)
    )
    for layer, (shade, base) in enumerate(((40, 0.55), (28, 0.68), (18, 0.80))):
        points = [(0, height)]
        for i in range(13):
            x = width * i / 12
            peak = (
                base
                - (0.18 if (i + layer) % 3 == 0 else 0.07)
                + 0.03 * ((i * 7 + layer) % 4)
            )
            points.append((x, height * peak))
        points.append((width, height))
        draw.polygon(points, fill=(shade, shade + 18, shade + 34))
    return image.filter(ImageFilter.GaussianBlur(3))


def sample_logo(text: str, color: tuple[int, int, int]) -> Path:
    """Ein erfundenes Sponsorenlogo (Kreis + Name) als PNG mit Transparenz."""
    from PIL import ImageFont

    image = Image.new("RGBA", (900, 300), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((20, 40, 240, 260), fill=color + (255,))
    font = ImageFont.truetype(str(kit.ASSETS / "Asap-Bold.ttf"), 120)
    draw.text((280, 70), text, font=font, fill=(40, 44, 52, 255))
    path = Path(_TMP) / f"logo-{text.lower().replace(' ', '-')}.png"
    image.save(path)
    return path


_TMP = Path("/tmp")


def sample_data(**overrides) -> dict:
    url = "https://lionsquad.at/events/winter-cup-2027"
    base = {
        "title": "Winter Cup 2027",
        "label": "Turnier",
        "kicker": "Rennspiel",
        "date_line": "Sa 30.01.2027",
        "time_line": "ab 13:30",
        "place_line": "Vereinsheim, Musterstadt",
        "message": "Ein Nachmittag voller Rennen – anmelden, mitfahren, gewinnen.",
        "program": [
            ("13:00", "Check-in"),
            ("13:30", "Gruppenphase"),
            ("16:00", "Finale"),
            ("17:00", "Siegerehrung"),
        ],
        "url": url,
        "url_label": url.replace("https://", ""),
        "socials": ["Instagram", "Discord", "Twitch"],
        "sponsors": [
            {"name": "Beispiel Bau", "path": sample_logo("Beispiel", (35, 170, 225))},
            {"name": "Muster Café", "path": sample_logo("Muster", (230, 120, 40))},
            {"name": "Partner Drei", "path": None},
        ],
        "photo": sample_photo(),
        "facts": [
            ("Sa 30.01.", "Datum"),
            ("13:30", "Start"),
            ("Musterstadt", "Ort"),
            ("32", "Plätze"),
        ],
    }
    base.update(overrides)
    return base


# ---------- Bausteine ----------


def edge(c, sheet, width, height, h):
    """Türkis-Kante oben, läuft in den Beschnitt."""
    b = kit.bleed_units(sheet)
    c.setFillColor(kit.BLUE)
    c.rect(-b, height - h, width + 2 * b, h + b, stroke=0, fill=1)


def wordmark_center(c, width, height, top, h):
    w = kit.wordmark_width(h)
    kit.draw_wordmark(c, (width - w) / 2, height - top - h, h)


def rule(c, cx, y, w, pt_width):
    c.setStrokeColor(kit.BLUE)
    c.setLineWidth(pt_width * 0.3528)
    c.line(cx - w / 2, y, cx + w / 2, y)


def kicker_text(data) -> str:
    return " · ".join(p for p in (data.get("label"), data.get("kicker")) if p).upper()


def stack_height(items) -> float:
    total = 0.0
    for item in items:
        total += item["gap"] + item["h"]
    return total


def draw_stack(c, items, cx, top):
    y = top
    for item in items:
        y -= item["gap"]
        item["draw"](c, cx, y)
        y -= item["h"]
    return y


def text_item(
    lines, font, size_pt, color, *, gap, tracking=0.0, leading=1.12, max_width=None
):
    def _draw(c, cx, y):
        kit.draw_lines(
            c,
            lines,
            cx,
            y,
            font,
            size_pt,
            color,
            align="center",
            tracking=tracking,
            leading=leading,
            max_width=max_width,
        )

    return {
        "gap": gap,
        "h": kit.block_height(len(lines), size_pt, leading),
        "draw": _draw,
    }


def rule_item(w, pt_width, *, gap):
    return {"gap": gap, "h": 0.0, "draw": lambda c, cx, y: rule(c, cx, y, w, pt_width)}


def sponsor_band(c, width, margin, sponsors, spec, *, label_pt, club_pt):
    """Linie, „UNTERSTÜTZT VON“ mittig, gleich hohe weiße Felder - wie der Aufsteller. Ohne Sponsoren: Vereinszeile.
    Gibt die Oberkante zurück (darüber beginnt der Inhalt)."""
    shown = [s for s in sponsors or []][: spec["tiles"]]
    if not shown:
        kit.draw_lines(
            c,
            [kit.caps(f"{kit.CLUB_NAME} · lionsquad.at")],
            width / 2,
            margin + kit.pt(club_pt) * 1.4,
            kit.FONT_NUM,
            club_pt,
            kit.TEXT_MUTED,
            align="center",
            tracking=TRACK_LABEL,
            max_width=width - 2 * margin,
        )
        return margin + kit.pt(club_pt) * 2.4
    top = margin + spec["band_h"]
    c.setStrokeColor(kit.LINE)
    c.setLineWidth(0.6 * 0.3528)
    c.line(margin, top, width - margin, top)
    kit.draw_lines(
        c,
        ["UNTERSTÜTZT VON"],
        width / 2,
        top - spec["band_h"] * 0.12,
        kit.FONT_NUM,
        label_pt,
        kit.TEXT_MUTED,
        align="center",
        tracking=TRACK_LABEL,
    )
    gap = spec["tile_w"] * 0.12
    tile_w = min(
        spec["tile_w"], (width - 2 * margin - gap * (len(shown) - 1)) / len(shown)
    )
    pad = spec["tile_h"] * 0.16
    total = tile_w * len(shown) + gap * (len(shown) - 1)
    x = (width - total) / 2
    y = margin
    for sponsor in shown:
        c.setFillColor(kit.WHITE)
        c.roundRect(
            x, y, tile_w, spec["tile_h"], spec["tile_h"] * 0.12, stroke=0, fill=1
        )
        if not kit.draw_logo_tile(
            c,
            sponsor.get("path"),
            x + pad,
            y + pad,
            tile_w - 2 * pad,
            spec["tile_h"] - 2 * pad,
        ):
            lines, size = kit.fit_lines(
                sponsor["name"],
                kit.FONT_BOLD,
                spec["tile_h"] * 0.34,
                spec["tile_h"] * 0.2,
                tile_w - 2 * pad,
                1,
            )
            kit.draw_lines(
                c,
                lines,
                x + tile_w / 2,
                y + spec["tile_h"] / 2 + size * 0.45,
                kit.FONT_BOLD,
                size / 0.3528,
                kit.PAPER_TEXT,
                align="center",
            )
        x += tile_w + gap
    return top


def qr_block(c, sheet, url, url_label, cx, bottom, spec):
    """Aufruf über dem QR, Adresse ohne https:// darunter - wie Schild und Aufsteller. Gibt die Oberkante zurück."""
    size = spec["qr"]
    url_h = kit.block_height(1, spec["url_pt"])
    qr_y = bottom + url_h + size * 0.08
    kit.check_qr_size(sheet, url, size)
    kit.draw_qr(c, url, cx - size / 2, qr_y, size)
    kit.draw_lines(
        c,
        [url_label],
        cx,
        qr_y - size * 0.05,
        kit.FONT_TEXT,
        spec["url_pt"],
        kit.TEXT_SOFT,
        align="center",
        max_width=size * 2.2,
    )
    call_top = qr_y + size + size * 0.06 + kit.block_height(1, spec["call_pt"])
    kit.draw_lines(
        c,
        [CALL],
        cx,
        call_top,
        kit.FONT_NUM,
        spec["call_pt"],
        kit.BLUE,
        align="center",
        tracking=TRACK_LABEL,
    )
    return call_top


# ---------- Flyer ----------


def flyer(data: dict, fmt: str = "a6") -> tuple[bytes, list[str]]:
    sheet = kit.Sheet(fmt, "a6")
    width, height = kit.FORMATS["a6"]
    margin = kit.safe_margin(sheet)
    b = kit.bleed_units(sheet)
    s = FLYER
    text_w = width - 2 * margin
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Flyer {fmt.upper()} – {data['title']}")

    # Vorderseite: Foto oben, Textblock mittig von unten aufgebaut
    kit.begin_page(c, sheet)
    photo_bottom = height * (1 - s["photo_share"])
    if not kit.draw_cover_photo(
        c,
        sheet,
        data.get("photo"),
        -b,
        photo_bottom,
        width + 2 * b,
        height + b - photo_bottom,
        focus=data.get("focus") or (50, 50),
        fade_bottom=0.6,
        label="Titelbild",
    ):
        # Ohne Foto nur der Lichtschein; die Bergkante bleibt dem Aufsteller (dort ist unten Platz)
        kit.draw_glow(c, width / 2, height * 0.66, width * 0.6)
    edge(c, sheet, width, height, s["edge"])
    wordmark_center(c, width, height, s["logo_top"], s["logo_h"])

    title_lines, title_size = kit.fit_lines(
        data["title"],
        kit.FONT_BOLD,
        kit.pt(s["title_pt"][0]),
        kit.pt(s["title_pt"][1]),
        text_w,
        s["title_lines"],
    )
    items = []
    if kicker_text(data):
        items.append(
            text_item(
                [kicker_text(data)],
                kit.FONT_NUM,
                s["kicker_pt"],
                kit.BLUE,
                gap=0,
                tracking=TRACK_KICKER,
                max_width=text_w,
            )
        )
    items.append(
        text_item(
            title_lines,
            kit.FONT_BOLD,
            title_size / 0.3528,
            kit.WHITE,
            gap=1.8,
            leading=1.02,
        )
    )
    items.append(rule_item(s["rule_w"], 1.0, gap=3.2))
    when = " · ".join(
        p for p in (data.get("date_line"), data.get("time_line")) if p
    ).upper()
    if when:
        items.append(
            text_item(
                [when],
                kit.FONT_NUM,
                s["second_pt"],
                kit.WHITE,
                gap=3.2,
                tracking=0.06,
                max_width=text_w,
            )
        )
    if data.get("place_line"):
        items.append(
            text_item(
                kit.wrap(
                    data["place_line"], kit.FONT_TEXT, kit.pt(s["place_pt"]), text_w, 1
                ),
                kit.FONT_TEXT,
                s["place_pt"],
                kit.TEXT_SOFT,
                gap=0.8,
            )
        )
    if data.get("message"):
        lines = kit.wrap(
            data["message"],
            kit.FONT_TEXT,
            kit.pt(s["message_pt"]),
            text_w * 0.86,
            s["message_lines"],
        )
        items.append(
            text_item(
                lines,
                kit.FONT_TEXT,
                s["message_pt"],
                kit.TEXT_SOFT,
                gap=2.6,
                leading=1.3,
            )
        )
    site_y = margin + 1.0
    kit.draw_lines(
        c,
        ["LIONSQUAD.AT"],
        width / 2,
        site_y + kit.block_height(1, s["site_pt"]),
        kit.FONT_NUM,
        s["site_pt"],
        kit.BLUE,
        align="center",
        tracking=TRACK_LABEL,
    )
    bottom = site_y + 9.0
    draw_stack(c, items, width / 2, bottom + stack_height(items))
    kit.end_page(c)

    # Rückseite: Kante, Wortmarke, Programm als Liste, QR mittig, Socials, Sponsorenband
    kit.begin_page(c, sheet)
    edge(c, sheet, width, height, s["edge"])
    wordmark_center(c, width, height, s["logo_top"], s["logo_h"] * 0.85)
    band_top = sponsor_band(
        c, width, margin, data.get("sponsors"), s, label_pt=5.6, club_pt=5.6
    )
    socials = " · ".join(data.get("socials") or []).upper()
    y_social = band_top + 3.0
    if not data.get("program"):
        # Ohne Programm steht der QR-Block mittig in der freien Fläche statt unten
        free = height - s["logo_top"] - s["logo_h"] - band_top
        y_social += max(0.0, (free - s["qr"] - 22) / 2)
    if socials:
        kit.draw_lines(
            c,
            [socials],
            width / 2,
            y_social + kit.block_height(1, 6.4),
            kit.FONT_NUM,
            6.4,
            kit.TEXT_MUTED,
            align="center",
            tracking=TRACK_LABEL,
            max_width=text_w,
        )
        y_social += 6.0
    qr_top = qr_block(
        c, sheet, data["url"], data["url_label"], width / 2, y_social + 1.0, s
    )

    program = (data.get("program") or [])[:8]
    top = height - s["logo_top"] - s["logo_h"] - 9.0
    if program:
        kit.draw_lines(
            c,
            ["PROGRAMM"],
            width / 2,
            top,
            kit.FONT_NUM,
            8,
            kit.BLUE,
            align="center",
            tracking=0.3,
        )
        y = top - 6.5
        list_w = min(text_w, 76.0)
        x0 = (width - list_w) / 2
        row_h = min(6.4, (y - qr_top - 6) / max(len(program), 1))
        c.setStrokeColor(kit.LINE)
        c.setLineWidth(0.4 * 0.3528)
        for time, label in program:
            kit.draw_lines(
                c,
                [time],
                x0,
                y - (row_h - kit.pt(10)) / 2 + 0.6,
                kit.FONT_NUM,
                10,
                kit.BLUE,
            )
            kit.draw_lines(
                c,
                kit.wrap(label, kit.FONT_TEXT, kit.pt(8.4), list_w - 17, 1),
                x0 + 16,
                y - (row_h - kit.pt(8.4)) / 2 + 0.4,
                kit.FONT_TEXT,
                8.4,
                kit.WHITE,
            )
            y -= row_h
            c.line(x0, y, x0 + list_w, y)
    kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings


# ---------- Plakat ----------


def poster(data: dict, fmt: str = "a3") -> tuple[bytes, list[str]]:
    sheet = kit.Sheet(fmt, "a3")
    width, height = kit.FORMATS["a3"]
    margin = kit.safe_margin(sheet)
    b = kit.bleed_units(sheet)
    s = POSTER
    text_w = width - 2 * (margin + 14)
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Plakat {fmt.upper()} – {data['title']}")
    kit.begin_page(c, sheet)

    photo_bottom = height * (1 - s["photo_share"])
    if not kit.draw_cover_photo(
        c,
        sheet,
        data.get("photo"),
        -b,
        photo_bottom,
        width + 2 * b,
        height + b - photo_bottom,
        focus=data.get("focus") or (50, 50),
        fade_bottom=0.7,
        label="Plakatbild",
    ):
        kit.draw_glow(c, width / 2, height * 0.68, width * 0.55)
    edge(c, sheet, width, height, s["edge"])
    wordmark_center(c, width, height, s["logo_top"], s["logo_h"])

    band_top = sponsor_band(
        c, width, margin, data.get("sponsors"), s, label_pt=9, club_pt=10
    )

    # Anmelde-Zeile: links Aufruf, Kernbotschaft, Adresse; rechts der QR (wie Aufsteller quer)
    zone_bottom = band_top + 10
    size = s["qr"]
    qr_x = width - margin - 8 - size
    kit.check_qr_size(sheet, data["url"], size)
    kit.draw_qr(c, data["url"], qr_x, zone_bottom, size)
    left_x = margin + 8
    left_w = qr_x - left_x - 12
    y = zone_bottom + size - 1
    y = (
        kit.draw_lines(
            c,
            [CALL],
            left_x,
            y,
            kit.FONT_NUM,
            s["call_pt"],
            kit.BLUE,
            tracking=TRACK_LABEL,
            max_width=left_w,
        )
        - 4
    )
    if data.get("message"):
        lines = kit.wrap(
            data["message"], kit.FONT_TEXT, kit.pt(s["message_pt"]), left_w, 3
        )
        y = (
            kit.draw_lines(
                c,
                lines,
                left_x,
                y,
                kit.FONT_TEXT,
                s["message_pt"],
                kit.WHITE,
                leading=1.28,
            )
            - 5
        )
    kit.draw_lines(
        c,
        [data["url_label"]],
        left_x,
        zone_bottom + kit.block_height(1, s["url_pt"]) + 1,
        kit.FONT_TEXT,
        s["url_pt"],
        kit.TEXT_SOFT,
        max_width=left_w,
    )
    zone_top = zone_bottom + size
    c.setStrokeColor(kit.LINE)
    c.setLineWidth(0.6 * 0.3528)
    c.line(margin + 8, zone_top + 12, width - margin - 8, zone_top + 12)

    # Fakten ohne Kasten: Label oben (gesperrt), Wert darunter, feine Trennstriche
    facts = [(v, l) for v, l in (data.get("facts") or []) if v][:4]
    facts_bottom = zone_top + 22
    facts_h = 0.0
    if facts:
        cell = (width - 2 * (margin + 8)) / len(facts)
        label_h = kit.block_height(1, s["facts_label_pt"])
        value_h = kit.block_height(1, s["facts_value_pt"])
        facts_h = label_h + 3 + value_h
        for i, (value, label) in enumerate(facts):
            cx = margin + 8 + cell * i + cell / 2
            kit.draw_lines(
                c,
                [label.upper()],
                cx,
                facts_bottom + facts_h,
                kit.FONT_NUM,
                s["facts_label_pt"],
                kit.TEXT_MUTED,
                align="center",
                tracking=TRACK_LABEL,
            )
            lines, vsize = kit.fit_lines(
                value,
                kit.FONT_NUM,
                kit.pt(s["facts_value_pt"]),
                kit.pt(s["facts_value_pt"] * 0.5),
                cell * 0.88,
                1,
            )
            kit.draw_lines(
                c,
                lines,
                cx,
                facts_bottom + value_h,
                kit.FONT_NUM,
                vsize / 0.3528,
                kit.WHITE,
                align="center",
            )
            if i:
                c.setStrokeColor(kit.LINE)
                c.line(
                    cx - cell / 2,
                    facts_bottom + 1,
                    cx - cell / 2,
                    facts_bottom + facts_h - 1,
                )

    # Titelblock darüber, von unten aufgebaut
    title_lines, title_size = kit.fit_lines(
        data["title"],
        kit.FONT_BOLD,
        kit.pt(s["title_pt"][0]),
        kit.pt(s["title_pt"][1]),
        text_w,
        s["title_lines"],
    )
    items = []
    if kicker_text(data):
        items.append(
            text_item(
                [kicker_text(data)],
                kit.FONT_NUM,
                s["kicker_pt"],
                kit.BLUE,
                gap=0,
                tracking=TRACK_KICKER,
                max_width=text_w,
            )
        )
    items.append(
        text_item(
            title_lines,
            kit.FONT_BOLD,
            title_size / 0.3528,
            kit.WHITE,
            gap=5,
            leading=1.0,
        )
    )
    items.append(rule_item(s["rule_w"], 2.0, gap=9))
    if data.get("place_line"):
        items.append(
            text_item(
                kit.wrap(data["place_line"], kit.FONT_TEXT, kit.pt(22), text_w, 1),
                kit.FONT_TEXT,
                22,
                kit.TEXT_SOFT,
                gap=9,
            )
        )
    draw_stack(c, items, width / 2, facts_bottom + facts_h + 18 + stack_height(items))
    kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings


# ---------- Ausgabe ----------


def png(pdf: bytes, page: int, width: int, *, bleed: bool = False) -> Image.Image:
    """Endformat (wie die Admin-Vorschau) oder mit Beschnitt und eingezeichneter Schnitt- und Sicherheitslinie."""
    if not bleed:
        return Image.open(io.BytesIO(print_render.preview_png(pdf, page, width)))
    doc = pdfium.PdfDocument(pdf)
    pg = doc[page - 1]
    pw, ph = pg.get_size()
    scale = width / pw
    image = pg.render(scale=scale).to_pil().convert("RGB")
    draw = ImageDraw.Draw(image)
    b = kit.BLEED_MM * 72 / 25.4 * scale
    trim_w_mm = (pw * 25.4 / 72) - 2 * kit.BLEED_MM
    safe = (
        (5.0 if min(trim_w_mm, ph * 25.4 / 72 - 6) < 150 else 10.0) * 72 / 25.4 * scale
    )
    for inset, color in ((b, (230, 60, 60)), (b + safe, (35, 170, 225))):
        box = [inset, inset, image.width - inset, image.height - inset]
        for i in range(int(box[0]), int(box[2]), 14):
            draw.line([(i, box[1]), (min(i + 7, box[2]), box[1])], fill=color, width=2)
            draw.line([(i, box[3]), (min(i + 7, box[2]), box[3])], fill=color, width=2)
        for j in range(int(box[1]), int(box[3]), 14):
            draw.line([(box[0], j), (box[0], min(j + 7, box[3]))], fill=color, width=2)
            draw.line([(box[2], j), (box[2], min(j + 7, box[3]))], fill=color, width=2)
    return image


def side_by_side(
    images: list[Image.Image], height: int = 1100, gap: int = 24
) -> Image.Image:
    scaled = [
        im.resize(
            (int(im.width * height / im.height), height), Image.Resampling.LANCZOS
        )
        for im in images
    ]
    out = Image.new(
        "RGB",
        (sum(im.width for im in scaled) + gap * (len(scaled) - 1), height),
        (255, 255, 255),
    )
    x = 0
    for im in scaled:
        out.paste(im, (x, 0))
        x += im.width + gap
    return out


def save(image: Image.Image, path: Path) -> None:
    """Als PNG mit 256 Farben (Vorschau fürs Repo, klein genug für die Doku)."""
    image.convert("RGB").quantize(
        256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE
    ).save(path, optimize=True)


def main() -> None:
    global _TMP
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", default=str(ROOT / "docs" / "assets" / "druck-stil"))
    parser.add_argument("--pdf", action="store_true", help="auch die PDFs ablegen")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    _TMP = out
    data = sample_data()
    logos = [s["path"] for s in data["sponsors"] if s["path"]]

    results = {}
    results["flyer-a6"] = flyer(data, "a6")
    results["flyer-a5"] = flyer(data, "a5")
    results["plakat-a3"] = poster(data, "a3")
    results["plakat-a2"] = poster(data, "a2")
    long_title = "Großes Vereinsturnier der Bezirksmeisterschaft im Winter 2027"
    results["grenzfall-flyer"] = flyer(
        sample_data(title=long_title, photo=None, sponsors=[], program=[]), "a6"
    )
    results["grenzfall-plakat"] = poster(
        sample_data(title=long_title, photo=None, sponsors=[]), "a3"
    )
    stations = [
        {
            "name": "Station 1",
            "device_type": "Switch",
            "game": "Rennspiel",
            "notes": "Controller nach dem Rennen bitte zurücklegen.",
        }
    ]
    results["aufsteller-a4-quer"] = print_layouts.station_stands(
        dict(data, sponsor=data["sponsors"][0]),
        [dict(stations[0], sponsor=data["sponsors"][0])],
    )

    for name, (pdf, warnings) in results.items():
        if args.pdf:
            (out / f"{name}.pdf").write_bytes(pdf)
        codes = print_render.decode_qr(pdf)
        print(
            f"{name}: {print_render.page_count(pdf)} Seite(n), QR gelesen: {codes or '–'}, Warnungen: {warnings or '–'}"
        )

    old_flyer, _ = print_layouts.event_flyer(dict(data), "a6")
    old_poster, _ = print_layouts.poster(dict(data), "a3")
    save(
        side_by_side(
            [png(old_flyer, 1, 900), png(old_flyer, 2, 900), png(old_poster, 1, 1100)]
        ),
        out / "vorher-flyer-plakat.png",
    )
    save(
        side_by_side(
            [png(results["flyer-a6"][0], 1, 900), png(results["flyer-a6"][0], 2, 900)]
        ),
        out / "entwurf-flyer-a6.png",
    )
    save(png(results["plakat-a3"][0], 1, 1100), out / "entwurf-plakat-a3.png")
    save(
        side_by_side(
            [
                png(results["flyer-a6"][0], 1, 900),
                png(results["flyer-a6"][0], 2, 900),
                png(results["plakat-a3"][0], 1, 1100),
                png(results["aufsteller-a4-quer"][0], 1, 1400),
            ],
            height=900,
        ),
        out / "entwurf-familie.png",
    )
    save(
        side_by_side(
            [
                png(results["flyer-a6"][0], 1, 900, bleed=True),
                png(results["plakat-a3"][0], 1, 1100, bleed=True),
            ]
        ),
        out / "entwurf-beschnitt.png",
    )
    save(
        side_by_side(
            [
                png(results["grenzfall-flyer"][0], 1, 900),
                png(results["grenzfall-flyer"][0], 2, 900),
                png(results["grenzfall-plakat"][0], 1, 1100),
            ]
        ),
        out / "entwurf-grenzfaelle.png",
    )
    for logo in logos:
        Path(logo).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
