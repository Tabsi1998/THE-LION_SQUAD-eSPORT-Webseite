"""Gespeicherte Zeitwerte zählen (#1568): in welcher Form liegen sie in der Datenbank?

Seit #1568 schreibt der Server jeden Zeitpunkt mit Zone (``models.ClubDateTime``, ``date_text.to_utc_iso``). Gelesen
wird nach ``date_text.as_utc``: Text ohne Zone ist Wiener Uhr, ein ``datetime`` ohne Zone UTC, ein reiner Tag
Mitternacht UTC. Altwerte ohne Zone liegen aber noch in der Datenbank. Bevor über eine Umstellung entschieden wird,
zählt dieses Modul nur - es schreibt nie (kein insert/update/delete, kein Index), es liest mit ``find`` und Projektion.

Formen je Wert:
- ``mit_zone``: Text mit „Z“ oder „±hh:mm“, ``datetime`` mit Zone
- ``ohne_zone_text``: Text mit Uhrzeit ohne Zone - die eigentlichen Altwerte
- ``nur_tag``: „JJJJ-MM-TT“
- ``datetime_naiv``: BSON-Datum (kommt ohne Zone aus dem Treiber, gilt als UTC - unkritisch)
- ``leer``: fehlt, ``None`` oder leerer Text
- ``unlesbar``: alles andere

Beispiele nennen nur die ``id`` eines Dokuments - nie Namen, Titel oder andere Inhalte.
Aufruf: ``backend/scripts/zeitwerte_zaehlen.py``.
"""
from __future__ import annotations

import json
import re
from datetime import date, datetime

from services.date_text import as_utc

FORMS = ("mit_zone", "ohne_zone_text", "nur_tag", "datetime_naiv", "leer", "unlesbar")
MAX_EXAMPLES = 3
BATCH_SIZE = 500

# Sammlung → Feldpfade. „feld[]“ läuft durch eine Liste, „a.b“ geht in ein Unterobjekt. Leicht erweiterbar: einfach
# einen Pfad oder eine Sammlung ergänzen. Fehlende Sammlungen werden gemeldet, nicht angelegt.
TIME_FIELDS: dict[str, tuple[str, ...]] = {
    "events": (
        "start_date", "end_date", "door_time", "registration_opens_at", "registration_closes_at",
        "locations[].start_date", "locations[].end_date", "locations[].door_time",
        "locations[].plans[].start_date", "locations[].plans[].end_date", "locations[].plans[].door_time",
        "min_registrations.deadline",
    ),
    "tournaments": (
        "registration_open_from", "registration_open_until", "check_in_from", "check_in_until", "start_date",
        "end_date",
    ),
    "matches_v2": ("scheduled_at",),
    "match_schedule_proposals": ("scheduled_at",),
    "f1_challenges": ("registration_open_from", "registration_open_until", "start_date", "end_date"),
    "league_seasons": ("start_date", "application_opens_at", "application_closes_at"),
    "seasons": ("start_date", "end_date"),
    "news_posts": ("published_at",),
    "access_links": ("expires_at",),
    "reference_rounds": ("starts_at", "original_starts_at"),
    "gallery_albums": ("taken_at",),
    "prize_pickups": ("pickup_deadline",),
}

_PURE_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def classify(value) -> str:
    """Die Form eines gespeicherten Werts - wirft nie."""
    if value is None:
        return "leer"
    if isinstance(value, datetime):
        return "mit_zone" if value.tzinfo is not None and value.utcoffset() is not None else "datetime_naiv"
    if isinstance(value, date):
        return "nur_tag"
    if not isinstance(value, str):
        return "unlesbar"
    text = value.strip()
    if not text:
        return "leer"
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return "unlesbar"
    if _PURE_DAY.match(text):
        return "nur_tag"
    return "mit_zone" if parsed.tzinfo is not None else "ohne_zone_text"


def _segments(path: str) -> list[tuple[str, bool]]:
    return [(part[:-2], True) if part.endswith("[]") else (part, False) for part in path.split(".")]


def projection_path(path: str) -> str:
    """Der Pfad für die Mongo-Projektion: „locations[].plans[].start_date“ → „locations.plans.start_date“."""
    return path.replace("[]", "")


def values_at(doc, path: str) -> list:
    """Alle Werte unter ``path`` in einem Dokument. Ein fehlendes Feld ohne Liste davor ist ein Wert ``None`` (leer);
    eine fehlende oder leere Liste liefert keine Werte. Steht statt einer Liste oder eines Unterobjekts etwas anderes
    da, wird daraus ein Platzhalter, der als ``unlesbar`` zählt."""
    current = [doc]
    for name, is_list in _segments(path):
        nxt = []
        for item in current:
            if item is None:
                nxt.append(None)
                continue
            if not isinstance(item, dict):
                nxt.append(_Unreadable())
                continue
            child = item.get(name, None)
            if is_list:
                if child is None:
                    continue
                if isinstance(child, list):
                    nxt.extend(child)
                else:
                    nxt.append(_Unreadable())
            else:
                nxt.append(child)
        current = nxt
    return current


class _Unreadable:
    """Platzhalter für eine Stelle, an der die Struktur nicht passt (etwa ein Text statt einer Liste)."""


def empty_field(collection: str, path: str, present: bool) -> dict:
    return {
        "sammlung": collection, "feld": path, "sammlung_vorhanden": present,
        **{form: 0 for form in FORMS},
        "beispiele_ohne_zone": [], "beispiele_unlesbar": [],
        "aeltester_ohne_zone": None, "juengster_ohne_zone": None,
    }


def _doc_id(doc) -> str:
    if doc.get("id") not in (None, ""):
        return str(doc["id"])
    return str(doc.get("_id", "?"))


def add_value(row: dict, value, doc_id: str, extremes: dict) -> None:
    form = "unlesbar" if isinstance(value, _Unreadable) else classify(value)
    row[form] += 1
    if form == "ohne_zone_text":
        if len(row["beispiele_ohne_zone"]) < MAX_EXAMPLES and doc_id not in row["beispiele_ohne_zone"]:
            row["beispiele_ohne_zone"].append(doc_id)
        moment = as_utc(value)
        if moment is not None:
            oldest, youngest = extremes.get("min"), extremes.get("max")
            if oldest is None or moment < oldest[0]:
                extremes["min"] = (moment, value)
            if youngest is None or moment > youngest[0]:
                extremes["max"] = (moment, value)
    elif form == "unlesbar":
        if len(row["beispiele_unlesbar"]) < MAX_EXAMPLES and doc_id not in row["beispiele_unlesbar"]:
            row["beispiele_unlesbar"].append(doc_id)


async def count(db, fields: dict[str, tuple[str, ...]] | None = None) -> dict:
    """Zählt die Formen je Sammlung und Feld. Liest nur: ``list_collection_names`` und ``find`` mit Projektion."""
    fields = TIME_FIELDS if fields is None else fields
    existing = set(await db.list_collection_names())
    rows: list[dict] = []
    for collection, paths in fields.items():
        present = collection in existing
        coll_rows = {path: empty_field(collection, path, present) for path in paths}
        extremes = {path: {} for path in paths}
        if present:
            projection = {"_id": 1, "id": 1}
            for path in paths:
                projection[projection_path(path)] = 1
            # Überlappende Pfade (a und a.b) mag Mongo nicht in einer Projektion - dann den kürzeren behalten.
            keys = sorted(projection)
            projection = {key: 1 for key in keys
                          if not any(key != other and key.startswith(other + ".") for other in keys)}
            cursor = db[collection].find({}, projection).batch_size(BATCH_SIZE)
            async for doc in cursor:
                doc_id = _doc_id(doc)
                for path in paths:
                    for value in values_at(doc, path):
                        add_value(coll_rows[path], value, doc_id, extremes[path])
        for path in paths:
            row = coll_rows[path]
            if extremes[path].get("min"):
                row["aeltester_ohne_zone"] = extremes[path]["min"][1]
                row["juengster_ohne_zone"] = extremes[path]["max"][1]
            rows.append(row)
    affected = [row for row in rows if row["ohne_zone_text"]]
    return {
        "felder": rows,
        "fehlende_sammlungen": sorted({row["sammlung"] for row in rows if not row["sammlung_vorhanden"]}),
        "summe": {form: sum(row[form] for row in rows) for form in FORMS},
        "betroffen": {"werte": sum(row["ohne_zone_text"] for row in affected), "felder": len(affected)},
    }


def render_table(report: dict) -> str:
    """Die Tabelle für stderr: Sammlung.Feld und die Zahl je Form, am Ende die Zeile „Betroffen: …“."""
    heads = ("Sammlung.Feld",) + FORMS
    lines = []
    for row in report["felder"]:
        name = f"{row['sammlung']}.{row['feld']}" + ("" if row["sammlung_vorhanden"] else " (Sammlung fehlt)")
        lines.append((name,) + tuple(str(row[form]) for form in FORMS))
    widths = [max(len(head), *(len(line[i]) for line in lines)) if lines else len(head) for i, head in enumerate(heads)]

    def fmt(cells) -> str:
        first = cells[0].ljust(widths[0])
        rest = "  ".join(cell.rjust(width) for cell, width in zip(cells[1:], widths[1:]))
        return f"{first}  {rest}".rstrip()

    out = [fmt(heads), fmt(tuple("-" * width for width in widths))]
    out.extend(fmt(line) for line in lines)
    hit = report["betroffen"]
    out.append("")
    out.append(f"Betroffen: {hit['werte']} Werte ohne Zone in {hit['felder']} Feldern")
    return "\n".join(out) + "\n"


def report_json(report: dict) -> str:
    return json.dumps(report, ensure_ascii=False, indent=2, default=str)
