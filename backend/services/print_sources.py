"""Daten für die Druck-PDFs (#2781): aus Event, Turnier und Station die Zeilen, die aufs Blatt kommen.

Rein und ohne Datenbank - die Route lädt, hier wird nur geformt. Zeiten immer in Wiener Zeit (``date_text``); ein Event
ohne Uhrzeit (reiner Tag) bekommt keine erfundene „00:00“.
"""

from __future__ import annotations

import re
from datetime import date

from services import date_text
from services.print_kit import clean_text

WEEKDAYS = date_text.WEEKDAYS
PROGRAM_LIMIT = 12
_PROGRAM_LINE = re.compile(
    r"^\s*(?:[-*•]\s*)?(\d{1,2}[:.]\d{2})(?:\s*[-–]\s*\d{1,2}[:.]\d{2})?\s*(?:Uhr)?\s*[-–:|]?\s*(.+)$"
)


def _day(day: date, *, year: bool = True) -> str:
    """„So 31.01.2027“ bzw. „So 31.01.“ - die Zahlen aus der amtlichen Hilfe, davor der Wochentag."""
    official = date_text.format_official_date(day.isoformat())  # „31.01.2027“
    return f"{WEEKDAYS[day.weekday()]} {official if year else official[:6]}"


def date_line(start, end=None) -> str:
    """„Sa 31.01.2027“ oder über mehrere Tage „Fr 30.01. – So 01.02.2027“.

    Das Jahr steht nur am Ende, außer über den Jahreswechsel."""
    first = date_text.vienna_day(start)
    if not first:
        return ""
    last = date_text.vienna_day(end) or first
    if last <= first:
        return _day(first)
    return f"{_day(first, year=first.year != last.year)} – {_day(last)}"


def short_date(start) -> str:
    """Für die Fakten-Zeile: „Sa 31.01.“."""
    first = date_text.vienna_day(start)
    return _day(first, year=False) if first else ""


def clock(value) -> str:
    """Uhrzeit in Wien oder leer bei einem reinen Tag."""
    if not value or date_text.is_pure_day(value):
        return ""
    return date_text.format_clock(value)


def time_line(start, door=None) -> str:
    """„Einlass 12:30 · Beginn 13:00“, „ab 13:00“ oder leer."""
    begin, doors = clock(start), clock(door)
    if begin and doors and doors != begin:
        return f"Einlass {doors} · Beginn {begin}"
    return f"ab {begin}" if begin else ""


def place_line(doc: dict) -> str:
    """Ort und Stadt (ohne Doppelung), „Online“ bei Online-Events."""
    if doc.get("is_online") and not doc.get("is_hybrid"):
        return "Online"
    parts: list[str] = []
    for key in ("location", "city"):
        value = clean_text(doc.get(key), 80)
        if value and not any(value.lower() in part.lower() for part in parts):
            parts.append(value)
    return ", ".join(parts)


def short_place(doc: dict) -> str:
    if doc.get("is_online") and not doc.get("is_hybrid"):
        return "Online"
    return clean_text(doc.get("city") or doc.get("location"), 24)


def first_paragraph(text, limit: int = 220) -> str:
    """Die Kernbotschaft: der erste Absatz der Beschreibung ohne Markdown, gekürzt auf ganze Wörter."""
    for block in re.split(r"\n\s*\n", str(text or "")):
        cleaned = clean_text(block, limit)
        if cleaned:
            return cleaned
    return ""


def program_from_text(text) -> list[tuple[str, str]]:
    """Programmzeilen aus dem Freitext („13:00 Check-in“, „- 14:30 – Finale“); Zeilen ohne Uhrzeit bleiben ohne."""
    rows: list[tuple[str, str]] = []
    for raw in str(text or "").splitlines():
        if not raw.strip():
            continue
        match = _PROGRAM_LINE.match(raw)
        if match:
            rows.append(
                (
                    match.group(1).replace(".", ":").zfill(5),
                    clean_text(match.group(2), 80),
                )
            )
        else:
            line = clean_text(raw, 80)
            if line:
                rows.append(("", line))
        if len(rows) >= PROGRAM_LIMIT:
            break
    return [row for row in rows if row[1]]


def program_from_tournaments(
    tournaments: list[dict], games: dict[str, str]
) -> list[tuple[str, str]]:
    """Turniere des Events als Programm: Startzeit, Titel und Spiel; mehrtägig mit Tag vor der Zeit."""
    days = {
        date_text.vienna_day(t.get("start_date"))
        for t in tournaments
        if t.get("start_date")
    }
    rows = []
    for t in tournaments[:PROGRAM_LIMIT]:
        when = clock(t.get("start_date"))
        if len(days) > 1 and t.get("start_date"):
            day = date_text.vienna_day(t.get("start_date"))
            if day:
                when = f"{WEEKDAYS[day.weekday()]} {when}".strip()
        game = games.get(t.get("game_id") or "")
        title = clean_text(t.get("title"), 70)
        label = (
            f"{title} · {game}" if game and game.lower() not in title.lower() else title
        )
        rows.append((when, label))
    return rows


def url_label(url: str) -> str:
    """Der Link zum Abtippen: ohne „https://“ und ohne Schrägstrich am Ende."""
    return re.sub(r"^https?://", "", url or "").rstrip("/")


def social_labels(links: list[dict]) -> list[str]:
    """Die eingeschalteten Kanäle als Namen (höchstens fünf)."""
    labels = []
    for link in links or []:
        if link.get("enabled") is False or not link.get("url"):
            continue
        label = clean_text(link.get("label") or link.get("platform"), 20)
        if label and label not in labels:
            labels.append(label)
    return labels[:5]


def natural_key(name) -> tuple:
    """„Station 2“ vor „Station 10“."""
    return tuple(
        int(part) if part.isdigit() else part.casefold()
        for part in re.split(r"(\d+)", str(name or ""))
    )


TEXT_LIMITS = {"title": 120, "kicker": 60, "message": 220, "cta": 40}


def text_overrides(settings: dict) -> dict:
    """Eigene Drucktexte aus den Druck-Einstellungen; leere Felder fehlen, dann gilt der Text aus dem Event."""
    out = {}
    for key, limit in TEXT_LIMITS.items():
        value = clean_text(settings.get(key), limit)
        if value:
            out[key] = value
    return out
