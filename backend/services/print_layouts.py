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


def station_stands(
    data: dict, stations: list[dict], fmt: str = "a4-quer"
) -> tuple[bytes, list[str]]:
    """Je Station eine Seite A4 quer (Tischaufsteller oder Aushang): Name groß, Spiel, Hinweis, QR, Sponsor."""
    if fmt not in STAND_FORMATS:
        raise ValueError(fmt)
    sheet = kit.Sheet(fmt, "a4-quer")
    width, height = kit.FORMATS["a4-quer"]
    margin = kit.safe_margin(sheet)
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Stationen – {data['title']}")
    rows = stations or [{"name": "", "notes": ""}]
    qr_size = 52.0
    kit.check_qr_size(sheet, data["url"], qr_size)
    for station in rows:
        kit.begin_page(c, sheet)
        kit.draw_glow(c, width * 0.40, height * 0.55, height * 0.48)
        kit.draw_mascot(c, -14, height * 0.22, height * 0.52, opacity=0.06)
        kit.draw_mountains(c, sheet, width, height, top=48)
        _header(c, sheet, width, height, data["title"], logo_h=15)

        left_w = width - 2 * margin - qr_size - 12
        cx = margin + left_w / 2
        y = height - 52
        y = (
            kit.draw_lines(
                c,
                ["STATION"],
                cx,
                y,
                kit.FONT_NUM,
                26,
                kit.BLUE,
                align="center",
                tracking=0.45,
            )
            - 2
        )
        name = kit.clean_text(station.get("name"), 40)
        game = station.get("game") or data.get("kicker")
        note = kit.clean_text(station.get("notes"), 140)
        note_lines = (
            kit.wrap(note, kit.FONT_TEXT, kit.pt(13), left_w - 16, 2) if note else []
        )
        # Platz für Spiel und Hinweis bleibt frei; die Nummer nimmt sich, was darüber übrig ist.
        reserved = (
            margin
            + 14
            + 6
            + (10 if game else 0)
            + (8 + len(note_lines) * 6.2 + 3 if note_lines else 0)
        )
        if name:
            lines, size = kit.fit_lines(
                name,
                kit.FONT_NUM,
                kit.pt(200 if len(name) <= 3 else 110),
                kit.pt(40),
                left_w,
                2,
            )
            while (
                size > kit.pt(40)
                and kit.block_height(len(lines), size / 0.3528, 0.92) > y - reserved
            ):
                lines, size = kit.fit_lines(
                    name, kit.FONT_NUM, size - 1, kit.pt(40), left_w, 2
                )
            y = (
                kit.draw_lines(
                    c,
                    lines,
                    cx,
                    y,
                    kit.FONT_NUM,
                    size / 0.3528,
                    kit.WHITE,
                    align="center",
                    leading=0.92,
                )
                - 4
            )
        else:
            # Leeres Schild zum Beschriften.
            c.setStrokeColor(kit.LINE)
            c.setLineWidth(0.5)
            c.setDash(3, 2)
            c.roundRect(cx - 55, y - 62, 110, 58, 3, stroke=1, fill=0)
            c.setDash()
            y -= 68
        if game:
            y = (
                kit.draw_lines(
                    c,
                    [kit.caps(game)],
                    cx,
                    y,
                    kit.FONT_NUM,
                    18,
                    kit.TEXT_SOFT,
                    align="center",
                    tracking=0.12,
                    max_width=left_w,
                )
                - 3
            )
        if note_lines:
            box_h = 8 + len(note_lines) * 6.2
            kit.draw_panel(c, cx - left_w / 2, y - box_h, left_w, box_h)
            kit.draw_lines(
                c,
                note_lines,
                cx,
                y - 4,
                kit.FONT_TEXT,
                13,
                kit.WHITE,
                align="center",
                leading=1.25,
            )

        qr_x = width - margin - qr_size
        qr_y = height * 0.36
        kit.draw_qr(c, data["url"], qr_x, qr_y, qr_size)
        kit.draw_lines(
            c,
            kit.wrap(
                data.get("cta") or "Turnierseite & Check-in",
                kit.FONT_BOLD,
                kit.pt(12),
                qr_size,
                2,
            ),
            qr_x + qr_size / 2,
            qr_y - 3,
            kit.FONT_BOLD,
            12,
            kit.WHITE,
            align="center",
        )
        sponsor = station.get("sponsor") or (data.get("sponsors") or [None])[0]
        footer = " · ".join(
            part
            for part in (
                data.get("kicker"),
                data.get("place_line"),
                data.get("date_line"),
            )
            if part
        )
        bar_h = 14.0
        kit.draw_panel(c, margin, margin, width - 2 * margin, bar_h)
        if sponsor:
            tile_w = 34.0
            c.setFillColor(kit.WHITE)
            c.roundRect(
                width - margin - tile_w - 3,
                margin + 2,
                tile_w,
                bar_h - 4,
                1.5,
                stroke=0,
                fill=1,
            )
            if not kit.draw_logo_tile(
                c,
                sponsor.get("path"),
                width - margin - tile_w - 1.5,
                margin + 3,
                tile_w - 3,
                bar_h - 6,
            ):
                kit.draw_lines(
                    c,
                    kit.wrap(sponsor["name"], kit.FONT_BOLD, kit.pt(8), tile_w - 4, 1),
                    width - margin - 3 - tile_w / 2,
                    margin + bar_h / 2 + 1.6,
                    kit.FONT_BOLD,
                    8,
                    kit.PAPER_TEXT,
                    align="center",
                )
            kit.draw_lines(
                c,
                ["PRÄSENTIERT VON"],
                width - margin - tile_w - 7,
                margin + bar_h / 2 + 1.2,
                kit.FONT_NUM,
                7.5,
                kit.TEXT_MUTED,
                align="right",
                tracking=0.18,
            )
        if footer:
            kit.draw_lines(
                c,
                kit.wrap(footer, kit.FONT_TEXT, kit.pt(11), width * 0.5, 1),
                margin + 6,
                margin + bar_h / 2 + 2,
                kit.FONT_TEXT,
                11,
                kit.TEXT_SOFT,
            )
        kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings
