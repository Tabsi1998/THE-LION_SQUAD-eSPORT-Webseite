"""News-Entwurf aus den Daten (#1668, Schritt 2): die Grafiken - Podest, Karte des besten Vereinsmitglieds, Tabelle.

Gezeichnet mit den Werkzeugen der Teilen-Bilder (``services/share_image.py``: Schriften, Farben, Rahmen, Schildchen) aus
denselben Daten wie der Text (``services/news_report_sources.py``) - also nur öffentlich sichtbare Namen. Vereinsmitglieder
tragen ein goldenes Schild „VEREIN“ und eine goldene Kante; so sind sie auch im Bild markiert.

Die Zeichnungen sind reine Funktionen (Daten → PNG) und laufen in einem Thread (``draw_all``) - nie im Event-Loop.
``store_all`` legt sie als Uploads ab (Medienverwaltung, Bildprüfung). Gleiche Bilder werden nicht doppelt abgelegt: der
Entwurf merkt sich je Grafik die Prüfsumme und die Adresse (``report_images``); ist das Bild beim Auffrischen gleich, bleibt
die alte Adresse - der Text bleibt so gleich, und ein zweiter Klick legt keine neuen Dateien an.
"""
from __future__ import annotations

import asyncio
import hashlib

from PIL import ImageDraw

from services import share_image as art
from services.share_image_cache import draw_slots
from storage import PUBLIC_UPLOAD_DIR

WIDE = art.WIDE
GOLD = art.hex_color(art.GOLD)
CYAN = art.hex_color(art.CYAN)
SILVER = (192, 198, 206, 255)
BRONZE = (205, 127, 50, 255)
PLACE_COLORS = {1: GOLD, 2: SILVER, 3: BRONZE}
MEDIA_SCOPE = "admin"
TABLE_ROWS = 12
ROW_HEIGHT = 58
WHITE = (255, 255, 255, 255)
MUTED = (255, 255, 255, 150)
KIND_LABELS = {"tournament": "TURNIER", "fastlap": "FAST LAP", "series": "SERIE"}


def _name(value) -> str:
    return " ".join(str(value or "").split()) or "Spieler"


def _head(draw: ImageDraw.ImageDraw, facts: dict, label: str, width: int) -> int:
    """Kopf: Art und Abschnitt klein in Cyan, darunter der Name groß. Gibt die Höhe bis unter den Namen zurück."""
    small = art.font(26)
    draw.text((64, 58), f"{KIND_LABELS.get(facts.get('kind'), '')}{art.SEP}{label}".strip(), font=small, fill=CYAN)
    title_font = art.fit(draw, _name(facts.get("name")), 56, width - 128, min_size=30)
    draw.text((64, 92), art.ellipsis(draw, _name(facts.get("name")), title_font, width - 128), font=title_font, fill=WHITE)
    return 92 + 70


def _club_chip(draw: ImageDraw.ImageDraw, x: int, y: int, size: int = 20) -> int:
    return art.chip(draw, x, y, "VEREIN", art.font(size), color=GOLD, padding=(10, 5))


def _footer(draw: ImageDraw.ImageDraw, facts: dict, size: tuple[int, int]) -> None:
    text = _name(facts.get("club_name"))
    used = art.font(22, bold=False)
    draw.text((size[0] - 64 - draw.textlength(text, font=used), size[1] - 74), text, font=used, fill=MUTED)


def draw_podium(facts: dict) -> bytes | None:
    """Das Podest: Platz 2, 1, 3 als Stufen, der Name darüber; Mitglieder mit goldener Kante und Schild."""
    podium = [row for row in facts.get("podium") or [] if row.get("rank") in (1, 2, 3)][:3]
    if not podium:
        return None
    image = art.canvas(WIDE, CYAN)
    draw = ImageDraw.Draw(image)
    art.frame(draw, WIDE, CYAN)
    _head(draw, facts, "PODEST", WIDE[0])
    heights = {1: 220, 2: 175, 3: 145}
    columns = {2: 140, 1: 460, 3: 780}
    base = WIDE[1] - 96
    for row in podium:
        rank = row["rank"]
        x, color, height = columns[rank], PLACE_COLORS[rank], heights[rank]
        top = base - height
        draw.rounded_rectangle((x, top, x + 280, base), radius=10, fill=art.blend(color, 46),
                               outline=GOLD if row.get("member") else art.blend(color, 140), width=4 if row.get("member") else 2)
        number = art.font(72)
        label = str(rank)
        draw.text((x + 140 - draw.textlength(label, font=number) / 2, top + 14), label, font=number, fill=color)
        name = _name(row.get("name"))
        name_font = art.fit(draw, name, 34, 280, min_size=20)
        name_y = top - 54 - (34 if row.get("member") else 0)
        draw.text((x + 140 - draw.textlength(art.ellipsis(draw, name, name_font, 280), font=name_font) / 2, name_y),
                  art.ellipsis(draw, name, name_font, 280), font=name_font, fill=WHITE)
        if row.get("detail"):
            detail = art.ellipsis(draw, _name(row["detail"]), art.font(22, bold=False), 260)
            draw.text((x + 140 - draw.textlength(detail, font=art.font(22, bold=False)) / 2, base - 36), detail,
                      font=art.font(22, bold=False), fill=MUTED)
        if row.get("member"):
            chip_width = draw.textbbox((0, 0), "VEREIN", font=art.font(20))[2] + 20
            _club_chip(draw, int(x + 140 - chip_width / 2), name_y + 44)
    _footer(draw, facts, WIDE)
    return art.png(image)


def _stats(member: dict) -> list[tuple[str, str]]:
    rows = []
    if member.get("points") is not None:
        rows.append(("Punkte", str(member["points"])))
    if member.get("wins"):
        rows.append(("Siege", str(member["wins"])))
    if member.get("podiums"):
        rows.append(("Podien", str(member["podiums"])))
    if member.get("rounds_played") and member.get("rounds_total"):
        rows.append((member.get("rounds_word") or "Rennen", f"{member['rounds_played']} von {member['rounds_total']}"))
    if member.get("retirements") is not None and member.get("rounds_played"):
        rows.append(("Ausfälle", "keine" if member["retirements"] == 0 else str(member["retirements"])))
    previous = member.get("previous_rank")
    if previous and member.get("rank") and member.get("previous_season"):
        diff = previous - member["rank"]
        rows.append((f"Vorsaison {_name(member['previous_season'])}", f"P{previous} ({'+' if diff > 0 else ''}{diff})" if diff else f"P{previous}"))
    return rows[:5]


def draw_member_card(facts: dict) -> bytes | None:
    """Die Karte des besten Mitglieds (``spotlight``): Platz groß in Gold, Name mit Schild, Team, rechts die Zahlen."""
    member = facts.get("spotlight")
    if not member or not member.get("rank"):
        return None
    image = art.canvas(WIDE, GOLD)
    draw = ImageDraw.Draw(image)
    art.frame(draw, WIDE, GOLD)
    draw.text((64, 58), f"{KIND_LABELS.get(facts.get('kind'), '')}{art.SEP}IM BLICK".strip(), font=art.font(26), fill=GOLD)
    sub = art.ellipsis(draw, _name(facts.get("name")), art.font(26, bold=False), 1000)
    draw.text((64, 94), sub, font=art.font(26, bold=False), fill=MUTED)
    place = art.font(150)
    draw.text((64, 150), f"P{member['rank']}", font=place, fill=GOLD)
    if member.get("of"):
        draw.text((70, 330), f"von {member['of']}", font=art.font(30, bold=False), fill=MUTED)
    name = _name(member.get("name"))
    name_font = art.fit(draw, name, 56, 520, min_size=28)
    draw.text((64, 392), art.ellipsis(draw, name, name_font, 520), font=name_font, fill=WHITE)
    x = 64 + _club_chip(draw, 64, 472, 22) + 12
    if member.get("team_name"):
        art.chip(draw, x, 472, art.ellipsis(draw, _name(member["team_name"]), art.font(22), 330), art.font(22), color=CYAN, padding=(10, 5))
    y = 160
    for label, value in _stats(member):
        y += art.row(draw, 640, y, 496, label, value, art.font(30), mark=GOLD, height=68) + 12
    _footer(draw, facts, WIDE)
    return art.png(image)


def draw_table(facts: dict) -> bytes | None:
    """Die Tabelle als Bild: die ersten Plätze und jedes Mitglied weiter hinten, Mitglieder in Gold mit Schild."""
    table = facts.get("table") or {}
    rows = table.get("rows") or []
    if not rows:
        return None
    shown = rows[:TABLE_ROWS] + [row for row in rows[TABLE_ROWS:] if row.get("member")]
    gap = 36 if len(shown) > TABLE_ROWS else 0
    height = 210 + ROW_HEIGHT * len(shown) + gap + 70
    size = (WIDE[0], height)
    image = art.canvas(size, CYAN)
    draw = ImageDraw.Draw(image)
    art.frame(draw, size, CYAN)
    _head(draw, facts, _name(table.get("title") or "Endstand").upper(), size[0])
    used = art.font(28)
    y = 186
    for index, row in enumerate(shown):
        cells = [cell.get("text") if isinstance(cell, dict) else cell for cell in row.get("cells") or []]
        place, name, value = (cells + ["", "", ""])[:3]
        if index == TABLE_ROWS and gap:
            # Lücke: dazwischen stehen Plätze ohne Mitglied.
            for dot in range(3):
                draw.ellipse((86 + dot * 16, y + 8, 92 + dot * 16, y + 14), fill=MUTED)
            y += gap
        member = bool(row.get("member"))
        fill = art.blend(GOLD, 40) if member else art.blend(CYAN, 14 if index % 2 else 6)
        draw.rounded_rectangle((56, y, size[0] - 56, y + ROW_HEIGHT - 8), radius=8, fill=fill,
                               outline=art.blend(GOLD, 150) if member else None, width=2)
        text_y = y + 10
        draw.text((76, text_y), str(place or ""), font=used, fill=GOLD if member else MUTED)
        name_x = 170
        chip_space = 120 if member else 0
        draw.text((name_x, text_y), art.ellipsis(draw, _name(name), used, 700 - chip_space), font=used, fill=WHITE)
        if member:
            name_width = draw.textlength(art.ellipsis(draw, _name(name), used, 700 - chip_space), font=used)
            _club_chip(draw, int(name_x + name_width + 16), y + 10, 18)
        value_text = str(value or "")
        draw.text((size[0] - 80 - draw.textlength(value_text, font=used), text_y), value_text, font=used, fill=WHITE)
        y += ROW_HEIGHT
    _footer(draw, facts, size)
    return art.png(image)


DRAWINGS = (("podium", draw_podium), ("member", draw_member_card), ("table", draw_table))


def draw_everything(facts: dict) -> dict[str, bytes]:
    out = {}
    for key, drawing in DRAWINGS:
        data = drawing(facts)
        if data:
            out[key] = data
    return out


async def draw_all(facts: dict) -> dict[str, bytes]:
    """Alle Grafiken in einem Thread - mit derselben Begrenzung gleichzeitiger Zeichnungen wie die Teilen-Bilder."""
    async with draw_slots():
        return await asyncio.to_thread(draw_everything, facts)


async def store_png(db, data: bytes, *, owner: dict, name: str) -> str:
    """Ein PNG wie ein Upload ablegen (Prüfung, Fassungen, Medienverwaltung) und die Adresse zurückgeben."""
    from services.image_store import store_public_image
    from services.image_upload import _encode_image_bytes

    encoded = await asyncio.to_thread(_encode_image_bytes, data, "image/png", ".png", name)
    stored = await store_public_image(db, encoded, owner=owner, media_scope=MEDIA_SCOPE, filename_hint=name,
                                      directory=PUBLIC_UPLOAD_DIR)
    return stored["url"]


async def store_all(db, drawings: dict[str, bytes], known: dict | None, *, owner: dict, slug: str) -> dict[str, dict]:
    """Je Grafik ``{sha256, url}`` - ein unverändertes Bild behält seine alte Adresse (``known`` aus dem Entwurf)."""
    known = known or {}
    out = {}
    for key, data in drawings.items():
        digest = hashlib.sha256(data).hexdigest()
        previous = known.get(key) or {}
        if previous.get("sha256") == digest and previous.get("url"):
            out[key] = previous
            continue
        out[key] = {"sha256": digest, "url": await store_png(db, data, owner=owner, name=f"news-{slug}-{key}.png")}
    return out


async def copy_original(db, series_id: str, image_id: str, *, owner: dict) -> str | None:
    """Ein öffentliches Bild des Veranstalters als eigenen Upload ablegen (Schritt 2): Die Datei liegt privat und geht
    sonst nur über die Serienseite hinaus - der Beitrag soll nicht davon abhängen, ob die Saison später verborgen wird.
    Ob das Bild öffentlich ist, prüft der Aufrufer (``news_report_sources.series_originals``)."""
    from services import reference_originals
    from services.image_store import store_public_image
    from services.image_upload import _encode_image_bytes

    doc = await db.reference_round_originals.find_one({"id": image_id, "series_id": series_id}, {"_id": 0})
    found = reference_originals.file_for(doc, None) if doc else None
    if not found:
        return None
    path, mime = found
    data = await asyncio.to_thread(path.read_bytes)
    encoded = await asyncio.to_thread(_encode_image_bytes, data, mime, path.suffix or ".webp", f"veranstalter-{image_id}")
    stored = await store_public_image(db, encoded, owner=owner, media_scope=MEDIA_SCOPE,
                                      filename_hint=f"veranstalter-{image_id}", directory=PUBLIC_UPLOAD_DIR)
    return stored["url"]
