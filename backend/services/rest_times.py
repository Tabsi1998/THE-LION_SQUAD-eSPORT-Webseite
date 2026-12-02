"""Ruhezeiten der Spieler-Fristen einer Staffel (#2766) - ein Blatt-Modul ohne Rück-Importe.

Die Dauer einer zurückgenommenen Absage steht am Turnier in ``deadline_rests`` (je ``{from, to}``). Spieltag-Plan
(``matchday_schedule.response_deadline``), Check-in (``checkin_rules``) und die Zeit-Jobs rechnen ihre Spieler-Fristen darüber;
hier liegt nur die Rechnung, damit keines dieser Module ein anderes nach oben importieren muss.
"""
from __future__ import annotations

from datetime import datetime

from services.date_text import as_utc

DEADLINE_RESTS = "deadline_rests"


def deadline_rests(tournament: dict | None) -> list[tuple[datetime, datetime]]:
    """Zeiten, in denen keine Frist der Staffel lief (#2766): die Dauer einer Absage, die zurückgenommen wurde (``deadline_rests``,
    je ``{from, to}``). Aufsteigend, nur vollständige; überlappende zu einer vereinigt - keine Zeit zählt doppelt."""
    rows = []
    for row in (tournament or {}).get(DEADLINE_RESTS) or []:
        begin, end = as_utc((row or {}).get("from")), as_utc((row or {}).get("to"))
        if begin and end and end > begin:
            rows.append((begin, end))
    out: list[tuple[datetime, datetime]] = []
    for begin, end in sorted(rows):
        if out and begin <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((begin, end))
    return out


def after_rests(tournament: dict | None, due, since=None) -> datetime | None:
    """Eine Frist der Spieler, die in einer Ruhezeit (``deadline_rests``) nicht weiterlief: Jede Ruhezeit, die vor der Frist beginnt,
    schiebt sie um ihre Dauer - ab ``since`` gezählt, wenn die Frist erst in der Ruhezeit zu laufen begann. Ohne Ruhezeiten genau
    ``due``. Welche Fristen das sind, entscheidet jeder Aufrufer ausdrücklich (Fabian, 02.12.2026: Spieler-Fristen ja, Fristen der Leitung
    nein - siehe ``matchday_schedule.response_deadline``)."""
    moment = as_utc(due)
    if moment is None:
        return None
    begin = as_utc(since)
    for start, end in deadline_rests(tournament):
        start = max(start, begin) if begin else start
        if start < moment and end > start:
            moment += end - start
    return moment
