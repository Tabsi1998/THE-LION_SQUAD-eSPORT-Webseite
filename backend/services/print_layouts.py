"""Layouts der Druck-PDFs (#2781): Event-Flyer A6/A5, Plakat A3/A2, Stations-Aufsteller A4 quer.

Alle Blätter in der Ordnung der Schilder (docs/entwicklung/druck-stil.md): Anthrazit, Türkis-Kante oben, offizielles
Quer-Logo weiß mittig, Asap und Rajdhani, QR-Block mit Aufruf, Sponsorenband mit Feldern. Die Bergkante hat nur der
Aufsteller. Alle Maße in mm des Grundformats (Flyer A6, Plakat A3, Aufsteller A4 quer); größere Formate skalieren.
Text bleibt im Sicherheitsabstand, Grund und Fotos laufen bis in den Beschnitt.

``data`` kommt aus ``services/print_sources`` - hier wird nichts nachgeladen.
"""

from __future__ import annotations

import io

from services import print_kit as kit

FLYER_FORMATS = ("a6", "a5")
POSTER_FORMATS = ("a3", "a2")
STAND_FORMATS = ("a4-quer",)


# Druck-Stil (docs/entwicklung/druck-stil.md): Flyer und Plakat in der Ordnung der Schilder - Kante oben, Wortmarke
# mittig, Text mittig, QR-Block mit Aufruf und Adresse, Sponsorenband mit gleich hohen Feldern. Maße in mm des
# Grundformats (Flyer A6, Plakat A3).
FLYER = {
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
    "program_rows": 8,
}
POSTER = {
    "edge": 4.0,
    "logo_h": 20.0,
    "logo_top": 12.0,
    "photo_share": 0.60,
    "kicker_pt": 22,
    "title_pt": (120, 56),
    "title_lines": 3,
    "rule_w": 50.0,
    "place_pt": 22,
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
# Der Aufruf über dem QR folgt dem Knopftext aus den Druck-Einstellungen; die beiden Vorgaben werden zum Aufruf
# der Schilder, ein eigener Text steht in Versalien.
CALLS = {"jetzt anmelden": CALL, "alle infos": "SCANNEN FÜR ALLE INFOS"}
SPONSOR_LABEL = "UNTERSTÜTZT VON"
TRACK_KICKER = 0.2
TRACK_LABEL = 0.18
PT_MM = 0.3528


def _base_size(sheet: kit.Sheet) -> tuple[float, float]:
    """Endformat in Einheiten des Grundlayouts. A5 ist nicht genau 1,41 × A6 hoch: Mit der echten Höhe reichen Kante
    und Foto oben bis in den Beschnitt, statt 1,4 mm davor zu enden."""
    trim_w, trim_h = sheet.trim
    return trim_w / sheet.scale, trim_h / sheet.scale


def _call(data: dict) -> str:
    cta = kit.clean_text(data.get("cta"))
    if not cta:
        return CALL
    return CALLS.get(cta.lower(), kit.caps(cta))


def _kicker(data: dict) -> str:
    """``ART · SPIEL``, z. B. ``TURNIER · MARIO KART 8 DELUXE``."""
    return kit.caps(" · ".join(p for p in (data.get("label"), data.get("kicker")) if p))


def _edge(c, sheet: kit.Sheet, width: float, height: float, h: float) -> None:
    """Türkis-Kante oben, läuft in den Beschnitt."""
    b = kit.bleed_units(sheet)
    c.setFillColor(kit.BLUE)
    c.rect(-b, height - h, width + 2 * b, h + b, stroke=0, fill=1)


def _wordmark_center(c, width: float, height: float, top: float, h: float) -> None:
    w = kit.wordmark_width(h)
    kit.draw_wordmark(c, (width - w) / 2, height - top - h, h)


def _rule(c, cx: float, y: float, w: float, pt_width: float) -> None:
    c.setStrokeColor(kit.BLUE)
    c.setLineWidth(pt_width * PT_MM)
    c.line(cx - w / 2, y, cx + w / 2, y)


def _stack_height(items: list[dict]) -> float:
    return sum(item["gap"] + item["h"] for item in items)


def _draw_stack(c, items: list[dict], cx: float, top: float) -> float:
    y = top
    for item in items:
        y -= item["gap"]
        item["draw"](c, cx, y)
        y -= item["h"]
    return y


def _text_item(
    lines, font, size_pt, color, *, gap, tracking=0.0, leading=1.12, max_width=None
) -> dict:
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


def _rule_item(w: float, pt_width: float, *, gap: float) -> dict:
    return {"gap": gap, "h": 0.0, "draw": lambda c, cx, y: _rule(c, cx, y, w, pt_width)}


def _title_items(
    data: dict,
    spec: dict,
    text_w: float,
    *,
    title_gap: float,
    title_leading: float,
    rule_pt: float,
    rule_gap: float,
) -> list[dict]:
    """Kicker, Titel (höchstens 3 Zeilen, dann gekürzt) und Trennstrich - mittig."""
    title_lines, title_size = kit.fit_lines(
        data["title"],
        kit.FONT_BOLD,
        kit.pt(spec["title_pt"][0]),
        kit.pt(spec["title_pt"][1]),
        text_w,
        spec["title_lines"],
    )
    items = []
    kicker = _kicker(data)
    if kicker:
        items.append(
            _text_item(
                [kicker],
                kit.FONT_NUM,
                spec["kicker_pt"],
                kit.BLUE,
                gap=0,
                tracking=TRACK_KICKER,
                max_width=text_w,
            )
        )
    items.append(
        _text_item(
            title_lines,
            kit.FONT_BOLD,
            title_size / PT_MM,
            kit.WHITE,
            gap=title_gap if kicker else 0,
            leading=title_leading,
            max_width=text_w,
        )
    )
    items.append(_rule_item(spec["rule_w"], rule_pt, gap=rule_gap))
    return items


def _sponsor_band(
    c,
    width: float,
    margin: float,
    sponsors,
    spec: dict,
    *,
    label_pt: float,
    club_pt: float,
) -> float:
    """Linie, ``UNTERSTÜTZT VON`` mittig und gleich hohe weiße Felder - wie der Aufsteller. Ohne Sponsoren steht die
    Vereinszeile. Gibt die Oberkante zurück (darüber beginnt der Inhalt)."""
    shown = list(sponsors or [])[: spec["tiles"]]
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
    c.setLineWidth(0.6 * PT_MM)
    c.line(margin, top, width - margin, top)
    kit.draw_lines(
        c,
        [SPONSOR_LABEL],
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
    tile_h = spec["tile_h"]
    pad = tile_h * 0.16
    total = tile_w * len(shown) + gap * (len(shown) - 1)
    x = (width - total) / 2
    for sponsor in shown:
        c.setFillColor(kit.WHITE)
        c.roundRect(x, margin, tile_w, tile_h, tile_h * 0.12, stroke=0, fill=1)
        if not kit.draw_logo_tile(
            c,
            sponsor.get("path"),
            x + pad,
            margin + pad,
            tile_w - 2 * pad,
            tile_h - 2 * pad,
        ):
            # Ohne Logo steht der Name - nie ein leeres Feld.
            lines, size = kit.fit_lines(
                sponsor.get("name") or "",
                kit.FONT_BOLD,
                tile_h * 0.34,
                tile_h * 0.2,
                tile_w - 2 * pad,
                1,
            )
            kit.draw_lines(
                c,
                lines,
                x + tile_w / 2,
                margin + tile_h / 2 + size * 0.45,
                kit.FONT_BOLD,
                size / PT_MM,
                kit.PAPER_TEXT,
                align="center",
            )
        x += tile_w + gap
    return top


def _qr_block(
    c, sheet: kit.Sheet, data: dict, cx: float, bottom: float, spec: dict
) -> float:
    """Aufruf über dem QR, Adresse ohne https:// darunter - wie Schild und Aufsteller. Gibt die Oberkante zurück."""
    size = spec["qr"]
    url_h = kit.block_height(1, spec["url_pt"])
    qr_y = bottom + url_h + size * 0.08
    kit.check_qr_size(sheet, data["url"], size)
    kit.draw_qr(c, data["url"], cx - size / 2, qr_y, size)
    kit.draw_lines(
        c,
        [data["url_label"]],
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
        [_call(data)],
        cx,
        call_top,
        kit.FONT_NUM,
        spec["call_pt"],
        kit.BLUE,
        align="center",
        tracking=TRACK_LABEL,
        max_width=size * 2.4,
    )
    return call_top


def _cover(
    c,
    sheet: kit.Sheet,
    data: dict,
    width: float,
    height: float,
    spec: dict,
    *,
    fade: float,
    label: str,
    glow: float,
) -> None:
    """Foto füllt oben die Fläche und läuft in Anthrazit aus; ohne Foto nur der Lichtschein (keine Bergkante)."""
    b = kit.bleed_units(sheet)
    photo_bottom = height * (1 - spec["photo_share"])
    if not kit.draw_cover_photo(
        c,
        sheet,
        data.get("photo"),
        -b,
        photo_bottom,
        width + 2 * b,
        height + b - photo_bottom,
        focus=data.get("focus") or (50, 50),
        fade_bottom=fade,
        label=label,
    ):
        kit.draw_glow(c, width / 2, height * 0.67, width * glow)


# ---------- Flyer ----------


def event_flyer(data: dict, fmt: str = "a6") -> tuple[bytes, list[str]]:
    """Doppelseitiger Flyer: vorn Bild, Name, Datum, Ort und Kernbotschaft; hinten Programm, QR, Socials, Sponsoren."""
    if fmt not in FLYER_FORMATS:
        raise ValueError(fmt)
    sheet = kit.Sheet(fmt, "a6")
    width, height = _base_size(sheet)
    margin = kit.safe_margin(sheet)
    s = FLYER
    text_w = width - 2 * margin
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Flyer {fmt.upper()} – {data['title']}")

    # Vorderseite: Foto oben, Textblock mittig von unten aufgebaut, damit der Text nie ins Foto rutscht
    kit.begin_page(c, sheet)
    _cover(c, sheet, data, width, height, s, fade=0.6, label="Titelbild", glow=0.6)
    _edge(c, sheet, width, height, s["edge"])
    _wordmark_center(c, width, height, s["logo_top"], s["logo_h"])
    items = _title_items(
        data, s, text_w, title_gap=1.8, title_leading=1.02, rule_pt=1.0, rule_gap=3.2
    )
    when = kit.caps(
        " · ".join(p for p in (data.get("date_line"), data.get("time_line")) if p)
    )
    if when:
        items.append(
            _text_item(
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
            _text_item(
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
            _text_item(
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
        [kit.caps(data.get("site_label") or "lionsquad.at")],
        width / 2,
        site_y + kit.block_height(1, s["site_pt"]),
        kit.FONT_NUM,
        s["site_pt"],
        kit.BLUE,
        align="center",
        tracking=TRACK_LABEL,
        max_width=text_w,
    )
    _draw_stack(c, items, width / 2, site_y + 9.0 + _stack_height(items))
    kit.end_page(c)

    # Rückseite: Kante, Wortmarke, Programm als Liste, QR mittig, Socials, Sponsorenband
    kit.begin_page(c, sheet)
    _edge(c, sheet, width, height, s["edge"])
    logo_h = s["logo_h"] * 0.85
    _wordmark_center(c, width, height, s["logo_top"], logo_h)
    band_top = _sponsor_band(
        c, width, margin, data.get("sponsors"), s, label_pt=5.6, club_pt=5.6
    )
    program = data.get("program") or []
    socials = kit.caps(" · ".join(data.get("socials") or []))
    y_social = band_top + 3.0
    if not program:
        # Ohne Programm steht der QR-Block mittig in der freien Fläche statt unten.
        free = height - s["logo_top"] - logo_h - band_top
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
    qr_top = _qr_block(c, sheet, data, width / 2, y_social + 1.0, s)

    if program:
        top = height - s["logo_top"] - logo_h - 7.0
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
        row_h = 6.4
        fits = max(1, int((y - qr_top - 6) // row_h))
        more = len(program) > min(fits, s["program_rows"])
        shown = program[
            : min(fits - (1 if more and fits > 1 else 0), s["program_rows"])
        ]
        list_w = min(text_w, 76.0)
        x0 = (width - list_w) / 2
        with_time = any(time for time, _ in shown)
        label_x = x0 + (16 if with_time else 0)
        # Nur waagrechte Linien, kein Kasten (Vorgabe Druck-Stil).
        c.setStrokeColor(kit.LINE)
        c.setLineWidth(0.4 * PT_MM)
        for time, label in shown:
            if time:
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
                kit.wrap(
                    label, kit.FONT_TEXT, kit.pt(8.4), x0 + list_w - label_x - 1, 1
                ),
                label_x,
                y - (row_h - kit.pt(8.4)) / 2 + 0.4,
                kit.FONT_TEXT,
                8.4,
                kit.WHITE,
            )
            y -= row_h
            c.line(x0, y, x0 + list_w, y)
        if len(program) > len(shown):
            kit.draw_lines(
                c,
                [f"+ {len(program) - len(shown)} weitere – alles online"],
                width / 2,
                y - 2.6,
                kit.FONT_TEXT,
                6.6,
                kit.TEXT_MUTED,
                align="center",
            )
    kit.end_page(c)
    c.save()
    return buffer.getvalue(), sheet.warnings


# ---------- Plakat ----------


def poster(data: dict, fmt: str = "a3") -> tuple[bytes, list[str]]:
    """Plakat für Event oder Turnier: großes Bild, Art und Spiel, Titel, Fakten, Anmeldung per QR, Sponsoren."""
    if fmt not in POSTER_FORMATS:
        raise ValueError(fmt)
    sheet = kit.Sheet(fmt, "a3")
    width, height = _base_size(sheet)
    margin = kit.safe_margin(sheet)
    s = POSTER
    inner = margin + 8
    text_w = width - 2 * (margin + 14)
    buffer = io.BytesIO()
    c = kit.new_canvas(buffer, sheet, f"Plakat {fmt.upper()} – {data['title']}")
    kit.begin_page(c, sheet)
    _cover(c, sheet, data, width, height, s, fade=0.7, label="Plakatbild", glow=0.55)
    _edge(c, sheet, width, height, s["edge"])
    _wordmark_center(c, width, height, s["logo_top"], s["logo_h"])
    band_top = _sponsor_band(
        c, width, margin, data.get("sponsors"), s, label_pt=9, club_pt=10
    )

    # Anmelde-Zeile wie beim Aufsteller quer: links Aufruf, Kernbotschaft und Adresse, rechts der QR.
    zone_bottom = band_top + 10
    size = s["qr"]
    qr_x = width - inner - size
    kit.check_qr_size(sheet, data["url"], size)
    kit.draw_qr(c, data["url"], qr_x, zone_bottom, size)
    left_w = qr_x - inner - 12
    y = (
        kit.draw_lines(
            c,
            [_call(data)],
            inner,
            zone_bottom + size - 1,
            kit.FONT_NUM,
            s["call_pt"],
            kit.BLUE,
            tracking=TRACK_LABEL,
            max_width=left_w,
        )
        - 4
    )
    url_top = zone_bottom + kit.block_height(1, s["url_pt"]) + 1
    if data.get("message"):
        # Höchstens drei Zeilen und nie über die Adresse an der Unterkante des QR-Codes.
        line_h = kit.pt(s["message_pt"]) * 1.28
        room = max(1, min(3, int((y - url_top - 4) // line_h) + 1))
        kit.draw_lines(
            c,
            kit.wrap(
                data["message"], kit.FONT_TEXT, kit.pt(s["message_pt"]), left_w, room
            ),
            inner,
            y,
            kit.FONT_TEXT,
            s["message_pt"],
            kit.WHITE,
            leading=1.28,
        )
    kit.draw_lines(
        c,
        [data["url_label"]],
        inner,
        url_top,
        kit.FONT_TEXT,
        s["url_pt"],
        kit.TEXT_SOFT,
        max_width=left_w,
    )
    zone_top = zone_bottom + size
    c.setStrokeColor(kit.LINE)
    c.setLineWidth(0.6 * PT_MM)
    c.line(inner, zone_top + 12, width - inner, zone_top + 12)

    # Fakten ohne Kasten: Label oben (gesperrt), Wert darunter, feine Trennstriche. Leere Werte fallen weg.
    facts = [(value, label) for value, label in (data.get("facts") or []) if value][:4]
    facts_bottom = zone_top + 22
    facts_h = 0.0
    if facts:
        cell = (width - 2 * inner) / len(facts)
        label_h = kit.block_height(1, s["facts_label_pt"])
        value_h = kit.block_height(1, s["facts_value_pt"])
        facts_h = label_h + 3 + value_h
        c.setLineWidth(0.6 * PT_MM)
        for index, (value, label) in enumerate(facts):
            cx = inner + cell * index + cell / 2
            kit.draw_lines(
                c,
                [kit.caps(label)],
                cx,
                facts_bottom + facts_h,
                kit.FONT_NUM,
                s["facts_label_pt"],
                kit.TEXT_MUTED,
                align="center",
                tracking=TRACK_LABEL,
                max_width=cell * 0.9,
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
                vsize / PT_MM,
                kit.WHITE,
                align="center",
            )
            if index:
                c.setStrokeColor(kit.LINE)
                c.line(
                    cx - cell / 2,
                    facts_bottom + 1,
                    cx - cell / 2,
                    facts_bottom + facts_h - 1,
                )

    # Titelblock darüber, von unten aufgebaut. Das Datum steht nur in den Fakten.
    items = _title_items(
        data, s, text_w, title_gap=5, title_leading=1.0, rule_pt=2.0, rule_gap=9
    )
    if data.get("place_line"):
        items.append(
            _text_item(
                kit.wrap(
                    data["place_line"], kit.FONT_TEXT, kit.pt(s["place_pt"]), text_w, 1
                ),
                kit.FONT_TEXT,
                s["place_pt"],
                kit.TEXT_SOFT,
                gap=9,
            )
        )
    _draw_stack(c, items, width / 2, facts_bottom + facts_h + 18 + _stack_height(items))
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
