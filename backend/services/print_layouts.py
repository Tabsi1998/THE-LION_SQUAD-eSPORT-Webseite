"""Layouts der Druck-PDFs (#2781): Event-Flyer A6/A5, Plakat A3/A2, Stations-Aufsteller A4 quer.

Stil wie Cup-Aushang und Social-Vorlagen („Tirol Luxe“): Anthrazit, Türkis, Asap und Rajdhani, offizielles Quer-Logo,
Bergkante unten. Alle Maße in mm des Grundformats (Flyer A6, Plakat A3, Aufsteller A4 quer); größere Formate skalieren.
Text bleibt im Sicherheitsabstand, Grund und Fotos laufen bis in den Beschnitt.

``data`` kommt aus ``services/print_sources`` - hier wird nichts nachgeladen.
"""

from __future__ import annotations

import io

from services import print_kit as kit

FLYER_FORMATS = ("a6", "a5")
POSTER_FORMATS = ("a3", "a2")
STAND_FORMATS = ("a4-quer",)


def _header(
    c, sheet: kit.Sheet, width: float, height: float, right: str, *, logo_h: float
) -> None:
    margin = kit.safe_margin(sheet)
    kit.draw_wordmark(c, margin - logo_h * 0.08, height - margin - logo_h, logo_h)
    if right:
        size = logo_h * 0.9
        kit.draw_lines(
            c,
            [kit.caps(right)],
            width - margin,
            height - margin - logo_h * 0.38,
            kit.FONT_NUM,
            size,
            kit.TEXT_SOFT,
            align="right",
            tracking=0.22,
            max_width=width * 0.5,
        )


def _facts(
    c,
    x: float,
    y: float,
    w: float,
    h: float,
    facts: list[tuple[str, str]],
    *,
    value_pt: float,
    label_pt: float,
) -> None:
    """Fakten-Zeile (Wert groß, Beschriftung klein) in einer Fläche; leere Werte fallen weg."""
    facts = [(value, label) for value, label in facts if value][:4]
    if not facts:
        return
    kit.draw_panel(c, x, y, w, h)
    cell = w / len(facts)
    for index, (value, label) in enumerate(facts):
        cx = x + cell * index + cell / 2
        lines, size = kit.fit_lines(
            value,
            kit.FONT_NUM,
            kit.pt(value_pt),
            kit.pt(value_pt) * 0.45,
            cell * 0.9,
            1,
        )
        kit.draw_lines(
            c,
            lines,
            cx,
            y + h * 0.78,
            kit.FONT_NUM,
            size / 0.3528,
            kit.WHITE,
            align="center",
        )
        kit.draw_lines(
            c,
            [kit.caps(label)],
            cx,
            y + h * 0.32,
            kit.FONT_NUM,
            label_pt,
            kit.TEXT_MUTED,
            align="center",
            tracking=0.2,
            max_width=cell * 0.9,
        )


# ---------- Flyer ----------


def event_flyer(data: dict, fmt: str = "a6") -> tuple[bytes, list[str]]:
    """Doppelseitiger Flyer: vorn Bild, Name, Datum, Ort und Kernbotschaft; hinten Programm, QR, Socials, Sponsoren."""
    if fmt not in FLYER_FORMATS:
        raise ValueError(fmt)
    sheet = kit.Sheet(fmt, "a6")
    width, height = kit.FORMATS["a6"]
    margin = kit.safe_margin(sheet)
    b = kit.bleed_units(sheet)
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Flyer {fmt.upper()} – {data['title']}")

    # Vorderseite
    kit.begin_page(c, sheet)
    photo_top = height + b
    photo_bottom = height * 0.36
    if not kit.draw_cover_photo(
        c,
        sheet,
        data.get("photo"),
        -b,
        photo_bottom,
        width + 2 * b,
        photo_top - photo_bottom,
        focus=data.get("focus") or (50, 50),
        label="Titelbild",
    ):
        kit.draw_glow(c, width / 2, height * 0.64, width * 0.62)
    kit.draw_mountains(c, sheet, width, height, top=height * 0.22)
    _header(c, sheet, width, height, "", logo_h=9.5)
    y = height * 0.47
    if data.get("kicker"):
        y = (
            kit.draw_lines(
                c,
                [kit.caps(data["kicker"])],
                margin,
                y,
                kit.FONT_NUM,
                7.2,
                kit.BLUE,
                tracking=0.2,
                max_width=width - 2 * margin,
            )
            - 1.6
        )
    lines, size = kit.fit_lines(
        data["title"], kit.FONT_BOLD, kit.pt(24), kit.pt(13), width - 2 * margin, 3
    )
    y = (
        kit.draw_lines(
            c, lines, margin, y, kit.FONT_BOLD, size / 0.3528, kit.WHITE, leading=1.04
        )
        - 2.4
    )
    when = " · ".join(
        part for part in (data.get("date_line"), data.get("time_line")) if part
    )
    if when:
        y = kit.draw_lines(c, [when], margin, y, kit.FONT_NUM, 10.5, kit.WHITE) - 0.8
    if data.get("place_line"):
        y = (
            kit.draw_lines(
                c,
                kit.wrap(
                    data["place_line"], kit.FONT_TEXT, kit.pt(8), width - 2 * margin, 2
                ),
                margin,
                y,
                kit.FONT_TEXT,
                8,
                kit.TEXT_SOFT,
            )
            - 2.2
        )
    if data.get("message"):
        lines = kit.wrap(
            data["message"],
            kit.FONT_TEXT,
            kit.pt(7.6),
            width - 2 * margin,
            max(1, int((y - margin - 6) / 3.4)),
        )
        kit.draw_lines(
            c, lines, margin, y, kit.FONT_TEXT, 7.6, kit.TEXT_SOFT, leading=1.3
        )
    kit.draw_lines(
        c,
        [kit.caps(data.get("site_label", "lionsquad.at"))],
        width - margin,
        margin + 2.4,
        kit.FONT_NUM,
        6.8,
        kit.BLUE,
        align="right",
        tracking=0.16,
        max_width=width - 2 * margin,
    )
    kit.end_page(c)

    # Rückseite
    kit.begin_page(c, sheet)
    kit.draw_glow(c, width * 0.8, height * 0.72, width * 0.55)
    band_h = 25.0 if data.get("sponsors") else 0.0
    _header(c, sheet, width, height, data.get("kicker") or "", logo_h=7.5)
    y = height - margin - 15
    y = (
        kit.draw_lines(
            c, ["PROGRAMM"], margin, y, kit.FONT_NUM, 8, kit.BLUE, tracking=0.3
        )
        - 2
    )
    rows = data.get("program") or []
    qr_size = 30.0
    qr_y = band_h + margin + 6
    list_bottom = qr_y + qr_size + 6
    if rows:
        row_h = 7.0
        max_rows = max(1, int((y - list_bottom) // row_h))
        shown = rows[:max_rows]
        kit.draw_panel(
            c,
            margin,
            y - row_h * len(shown) - 2,
            width - 2 * margin,
            row_h * len(shown) + 2,
        )
        row_y = y - 1.4
        for time_text, label in shown:
            if time_text:
                kit.draw_lines(
                    c, [time_text], margin + 3, row_y - 1.2, kit.FONT_NUM, 8.6, kit.BLUE
                )
            text_x = margin + (17 if any(t for t, _ in shown) else 3)
            lines = kit.wrap(
                label, kit.FONT_TEXT, kit.pt(7.6), width - margin - 3 - text_x, 1
            )
            kit.draw_lines(c, lines, text_x, row_y - 1.4, kit.FONT_TEXT, 7.6, kit.WHITE)
            row_y -= row_h
        if len(rows) > len(shown):
            kit.draw_lines(
                c,
                [f"+ {len(rows) - len(shown)} weitere – alles online"],
                margin,
                row_y - 2.6,
                kit.FONT_TEXT,
                6.6,
                kit.TEXT_MUTED,
            )
    else:
        kit.draw_lines(
            c,
            kit.wrap(
                "Programm und Zeiten stehen auf der Event-Seite.",
                kit.FONT_TEXT,
                kit.pt(8),
                width - 2 * margin,
                2,
            ),
            margin,
            y,
            kit.FONT_TEXT,
            8,
            kit.TEXT_SOFT,
        )
    # QR mit Aufruf
    kit.check_qr_size(sheet, data["url"], qr_size)
    kit.draw_qr(c, data["url"], margin, qr_y, qr_size)
    text_x = margin + qr_size + 5
    text_w = width - margin - text_x
    ty = qr_y + qr_size
    ty = (
        kit.draw_lines(
            c,
            kit.wrap(
                data.get("cta") or "Jetzt anmelden",
                kit.FONT_BOLD,
                kit.pt(11),
                text_w,
                2,
            ),
            text_x,
            ty,
            kit.FONT_BOLD,
            11,
            kit.WHITE,
            leading=1.05,
        )
        - 1.4
    )
    ty = (
        kit.draw_lines(
            c,
            kit.wrap(
                "QR scannen – alle Infos, Zeiten und Anmeldung.",
                kit.FONT_TEXT,
                kit.pt(7),
                text_w,
                3,
            ),
            text_x,
            ty,
            kit.FONT_TEXT,
            7,
            kit.TEXT_SOFT,
            leading=1.25,
        )
        - 1.6
    )
    kit.draw_lines(
        c,
        kit.wrap(data["url_label"], kit.FONT_NUM, kit.pt(7), text_w, 2),
        text_x,
        ty,
        kit.FONT_NUM,
        7,
        kit.BLUE,
    )
    socials = data.get("socials") or []
    if socials:
        kit.draw_lines(
            c,
            [" · ".join(socials)],
            margin,
            qr_y - 3.4,
            kit.FONT_NUM,
            6.6,
            kit.TEXT_SOFT,
            tracking=0.06,
            max_width=width - 2 * margin,
        )
    kit.footer_band(
        c,
        sheet,
        width,
        band_h,
        [(s["name"], s.get("path")) for s in data.get("sponsors") or []],
    )
    kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings


# ---------- Plakat ----------


def poster(data: dict, fmt: str = "a3") -> tuple[bytes, list[str]]:
    """Plakat für Event oder Turnier: großes Bild, Spiel bzw. Art, Titel, Fakten, Anmeldung per QR, Sponsoren."""
    if fmt not in POSTER_FORMATS:
        raise ValueError(fmt)
    sheet = kit.Sheet(fmt, "a3")
    width, height = kit.FORMATS["a3"]
    margin = kit.safe_margin(sheet)
    b = kit.bleed_units(sheet)
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Plakat {fmt.upper()} – {data['title']}")
    kit.begin_page(c, sheet)
    # Von unten nach oben: Sponsorenband, QR mit Aufruf, Fakten, Titel, Spiel - darüber das Bild.
    band_h = 46.0 if data.get("sponsors") else 0.0
    qr_size = 66.0
    qr_y = band_h + margin + 4
    facts = [(value, label) for value, label in data.get("facts") or [] if value]
    facts_h = 27.0 if facts else 0.0
    facts_y = qr_y + qr_size + 12
    title_bottom = facts_y + facts_h + (10 if facts else 0)
    title_lines, title_size = kit.fit_lines(
        data["title"], kit.FONT_BOLD, kit.pt(86), kit.pt(40), width - 2 * margin, 3
    )
    title_pt = title_size / 0.3528
    title_top = title_bottom + kit.block_height(len(title_lines), title_pt, 1.0)
    kicker_top = title_top + (5 + kit.block_height(1, 26) if data.get("kicker") else 0)
    photo_bottom = max(title_bottom - 20, band_h)
    if not kit.draw_cover_photo(
        c,
        sheet,
        data.get("photo"),
        -b,
        photo_bottom,
        width + 2 * b,
        height + b - photo_bottom,
        focus=data.get("focus") or (50, 50),
        # Der Verlauf reicht bis über die Spielzeile - Text steht nie auf hellem Foto.
        fade_bottom=min(
            0.9,
            max(0.55, (kicker_top + 30 - photo_bottom) / (height + b - photo_bottom)),
        ),
        label="Bild",
    ):
        kit.draw_glow(c, width / 2, (kicker_top + height) / 2, width * 0.55)
        kit.draw_mascot(
            c,
            width * 0.25,
            kicker_top + 8,
            max(height - kicker_top - 60, 60),
            opacity=0.06,
        )
    kit.draw_mountains(c, sheet, width, height, top=band_h + 70)
    _header(c, sheet, width, height, data.get("label") or "", logo_h=22)
    if data.get("kicker"):
        kit.draw_lines(
            c,
            [kit.caps(data["kicker"])],
            margin,
            kicker_top,
            kit.FONT_NUM,
            26,
            kit.BLUE,
            tracking=0.2,
            max_width=width - 2 * margin,
        )
    kit.draw_lines(
        c,
        title_lines,
        margin,
        title_top,
        kit.FONT_BOLD,
        title_pt,
        kit.WHITE,
        leading=1.0,
    )
    if facts:
        _facts(
            c,
            margin,
            facts_y,
            width - 2 * margin,
            facts_h,
            facts,
            value_pt=34,
            label_pt=10,
        )

    kit.check_qr_size(sheet, data["url"], qr_size)
    kit.draw_qr(c, data["url"], margin, qr_y, qr_size)
    text_x = margin + qr_size + 10
    text_w = width - margin - text_x
    ty = qr_y + qr_size
    ty = (
        kit.draw_lines(
            c,
            kit.wrap(
                data.get("cta") or "Jetzt anmelden",
                kit.FONT_BOLD,
                kit.pt(36),
                text_w,
                1,
            ),
            text_x,
            ty,
            kit.FONT_BOLD,
            36,
            kit.WHITE,
        )
        - 4
    )
    if data.get("message"):
        # Der Link unten steht fest an der Unterkante des QR-Codes - der Text braucht keine Fortsetzung.
        kit.draw_lines(
            c,
            kit.wrap(data["message"], kit.FONT_TEXT, kit.pt(16), text_w, 3),
            text_x,
            ty,
            kit.FONT_TEXT,
            16,
            kit.TEXT_SOFT,
            leading=1.25,
        )
    kit.draw_lines(
        c,
        kit.wrap(data["url_label"], kit.FONT_NUM, kit.pt(17), text_w, 1),
        text_x,
        qr_y + 6.5,
        kit.FONT_NUM,
        17,
        kit.BLUE,
    )
    kit.footer_band(
        c,
        sheet,
        width,
        band_h,
        [(s["name"], s.get("path")) for s in data.get("sponsors") or []],
    )
    kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings


# ---------- Stations-Aufsteller ----------


# Stations-Aufsteller nach der Schilder-Regel (docs/entwicklung/pdf-stil.md, „Schilder und Aushänge“): gleicher
# Inhalt in gleicher Reihenfolge wie das Büro-Schild ``pdf_service.pdf_station_signs`` quer, nur dunkler Grund
# und CMYK. Rand rundum 12 mm (liegt über dem Sicherheitsabstand der Druckerei).
STAND_MARGIN = 12.0
STAND_EDGE = 4.0  # Kante oben in Türkis
STAND_LOGO_H = 14.0  # Wortmarke mittig, Oberkante beim Rand
STAND_QR_MM = 62.0  # rechts, mindestens 60 mm
STAND_TEXT_SHARE = 0.62  # Textspalte links
STAND_SPONSOR_H = 11.0
STAND_SPONSOR_SLOT = 45.0
STAND_SPONSOR_BAND = 18.0  # Linie über dem Sponsor, vom unteren Rand aus
STAND_COUNTER_BASE = 6.0


def _stand_stack(station: dict, name_pt: float, text_w: float) -> list[tuple]:
    """Der Textblock als (Art, Zeilen, Schrift, Größe in pt, Sperrung, Abstand davor in mm, Farbe)."""
    name = kit.clean_text(station.get("name")).upper()
    second = " · ".join(
        part
        for part in (
            kit.clean_text(station.get("device_type")),
            kit.clean_text(station.get("game")),
        )
        if part
    ).upper()
    note = kit.clean_text(station.get("notes"))
    stack: list[tuple] = [
        ("kicker", ["SPIELSTATION"], kit.FONT_NUM, 18, 3 / 18, 0.0, kit.BLUE)
    ]
    if name:
        lines, size = kit.fit_lines(
            name, kit.FONT_BOLD, kit.pt(name_pt), kit.pt(40), text_w, 2
        )
        stack.append(("name", lines, kit.FONT_BOLD, size / 0.3528, 0, 5.0, kit.WHITE))
    else:
        stack.append(("blank", [], "", 0, 0, 5.0, None))
    stack.append(("rule", [], "", 0, 0, 6.0, None))
    if second:
        second_pt = 24.0
        while (
            second_pt > 14
            and kit.tracked_width(second, kit.FONT_NUM, kit.pt(second_pt), 1.5 / 24)
            > text_w
        ):
            second_pt -= 1
        stack.append(
            ("second", [second], kit.FONT_NUM, second_pt, 1.5 / 24, 6.0, kit.TEXT_SOFT)
        )
    if note:
        note_lines = kit.wrap(note, kit.FONT_TEXT, kit.pt(13), min(text_w, 150), 3)
        stack.append(("note", note_lines, kit.FONT_TEXT, 13, 0, 7.0, kit.WHITE))
    return stack


def _stand_leading(kind: str) -> float:
    return 1.02 if kind == "name" else 1.3


def _stand_height(stack: list[tuple]) -> float:
    total = 0.0
    for kind, lines, _font, size, _track, gap, _color in stack:
        total += gap
        if kind == "blank":
            total += 50.0
        elif lines:
            total += kit.block_height(len(lines), size, _stand_leading(kind))
    return total


def _draw_stand_stack(c, stack: list[tuple], cx: float, top: float) -> None:
    y = top
    for kind, lines, font, size, tracking, gap, color in stack:
        y -= gap
        if kind == "rule":
            c.setStrokeColor(kit.BLUE)
            c.setLineWidth(1.2 * 0.3528)
            c.line(cx - 20, y, cx + 20, y)
        elif kind == "blank":
            # Leeres Schild zum Beschriften.
            c.setStrokeColor(kit.LINE)
            c.setLineWidth(0.5)
            c.setDash(3, 2)
            c.roundRect(cx - 60, y - 50, 120, 50, 3, stroke=1, fill=0)
            c.setDash()
            y -= 50
        else:
            y = kit.draw_lines(
                c,
                lines,
                cx,
                y,
                font,
                size,
                color,
                align="center",
                tracking=tracking,
                leading=_stand_leading(kind),
            )


def _stand_bottom(c, width: float, sponsor: dict | None, counter: str) -> float:
    """Unten: Sponsor der Station (oder die Vereinszeile) und der Zähler. Gibt die Unterkante der freien Fläche."""
    margin = STAND_MARGIN
    if sponsor:
        top = margin + STAND_SPONSOR_BAND
        c.setStrokeColor(kit.LINE)
        c.setLineWidth(0.6 * 0.3528)
        c.line(margin, top, width - margin, top)
        kit.draw_lines(
            c,
            ["UNTERSTÜTZT VON"],
            width / 2,
            top - 2.5,
            kit.FONT_NUM,
            7.5,
            kit.TEXT_MUTED,
            align="center",
            tracking=0.18,
        )
        slot = STAND_SPONSOR_SLOT
        x, y = (width - slot) / 2, margin - 1.5
        c.setFillColor(kit.WHITE)
        c.roundRect(x, y, slot, STAND_SPONSOR_H + 3, 1.5, stroke=0, fill=1)
        if not kit.draw_logo_tile(
            c, sponsor.get("path"), x + 2, y + 1.5, slot - 4, STAND_SPONSOR_H
        ):
            # Ohne Logo steht der Name - nie ein leeres Feld.
            kit.draw_lines(
                c,
                kit.wrap(
                    sponsor.get("name") or "", kit.FONT_BOLD, kit.pt(9), slot - 6, 1
                ),
                width / 2,
                y + (STAND_SPONSOR_H + 3) / 2 + 1.6,
                kit.FONT_BOLD,
                9,
                kit.PAPER_TEXT,
                align="center",
            )
        bottom = top + 6
    else:
        kit.draw_lines(
            c,
            [kit.caps(f"{kit.CLUB_NAME} · lionsquad.at")],
            width / 2,
            margin + 4,
            kit.FONT_NUM,
            8,
            kit.TEXT_MUTED,
            align="center",
            tracking=0.18,
        )
        bottom = margin + 10
    kit.draw_lines(
        c,
        [counter],
        width - margin,
        STAND_COUNTER_BASE + 2,
        kit.FONT_TEXT,
        6.5,
        kit.TEXT_MUTED,
        align="right",
    )
    return bottom


def station_stands(
    data: dict, stations: list[dict], fmt: str = "a4-quer"
) -> tuple[bytes, list[str]]:
    """Je Station eine Seite A4 quer (Tischaufsteller oder Aushang), als Sammel-PDF.

    Aufbau wie das Büro-Schild quer: Kante oben, Wortmarke mittig, links Kicker, Name, Gerät · Spiel und Hinweis,
    rechts der QR mit Aufruf und Adresse, unten der Sponsor der Station (sonst der erste des Events) und der Zähler.
    """
    if fmt not in STAND_FORMATS:
        raise ValueError(fmt)
    sheet = kit.Sheet(fmt, "a4-quer")
    width, height = kit.FORMATS["a4-quer"]
    margin = STAND_MARGIN
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Stationen – {data['title']}")
    rows = stations or [{"name": "", "notes": ""}]
    qr_size = STAND_QR_MM
    kit.check_qr_size(sheet, data["url"], qr_size)
    bleed = kit.bleed_units(sheet)
    for number, station in enumerate(rows, 1):
        kit.begin_page(c, sheet)
        kit.draw_glow(c, width * 0.32, height * 0.52, height * 0.5)
        kit.draw_mountains(c, sheet, width, height, top=40)
        c.setFillColor(kit.BLUE)
        c.rect(
            -bleed,
            height - STAND_EDGE,
            width + 2 * bleed,
            STAND_EDGE + bleed,
            stroke=0,
            fill=1,
        )
        logo_w = kit.wordmark_width(STAND_LOGO_H)
        logo_y = height - margin - STAND_LOGO_H
        kit.draw_wordmark(c, (width - logo_w) / 2, logo_y, STAND_LOGO_H)

        sponsor = station.get("sponsor") or (data.get("sponsors") or [None])[0]
        area_top = logo_y - 8
        area_bottom = _stand_bottom(
            c, width, sponsor, f"Station {number} von {len(rows)}"
        )

        # Rechts der QR, mittig in der freien Fläche; darüber der Aufruf, darunter die Adresse ohne „https://“.
        qr_x = width - margin - qr_size - 8
        qr_y = (area_top + area_bottom) / 2 - qr_size / 2 - 2
        kit.draw_qr(c, data["url"], qr_x, qr_y, qr_size)
        kit.draw_lines(
            c,
            [kit.caps(data.get("cta") or "Scannen und anmelden")],
            qr_x + qr_size / 2,
            qr_y + qr_size + 6,
            kit.FONT_NUM,
            10,
            kit.BLUE,
            align="center",
            tracking=0.16,
            max_width=qr_size + 20,
        )
        kit.draw_lines(
            c,
            [data.get("url_label") or data["url"].split("://", 1)[-1].rstrip("/")],
            qr_x + qr_size / 2,
            qr_y - 2.5,
            kit.FONT_TEXT,
            9,
            kit.TEXT_SOFT,
            align="center",
            max_width=qr_size + 20,
        )

        # Name so groß wie möglich (84 pt bis 40 pt), solange der Block in die freie Fläche passt.
        text_w = width * STAND_TEXT_SHARE - 2 * margin
        cx = margin + text_w / 2 + 4
        size = 84.0
        stack = _stand_stack(station, size, text_w)
        while size > 40 and _stand_height(stack) > area_top - area_bottom:
            size -= 2
            stack = _stand_stack(station, size, text_w)
        block = _stand_height(stack)
        top = min(area_top, (area_top + area_bottom) / 2 + block / 2)
        _draw_stand_stack(c, stack, cx, top)
        kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings
