"""Zeiten im Dienstplan (#2635): Event-Tag plus Uhrzeit als Zeitpunkt in UTC - reine Rechnung ohne Datenbank.

Eingegeben wird wie bei den Tagen eines Events (``services/event_days.py``): ein Tag des Events und „von–bis“ in Wiener Uhr.
Ein Ende vor oder gleich dem Beginn heißt „nach Mitternacht“ (Sa 22:00 – 02:00). Gespeichert werden die Zeitpunkte in UTC
(``start_at``, ``end_at``); die Dauer kommt immer aus UTC - in der Nacht der Zeitumstellung hat ein Dienst von 22:00 bis 06:00
im Oktober 9 Stunden, im März 7.

Zeitumstellung wie überall (``date_text.as_utc``, ``fromViennaInput`` im Web): eine Uhrzeit, die es nicht gibt (29.03. 02:30),
rückt um die fehlende Stunde vor; eine doppelte (25.10. 02:30) meint die erste.

Nachtdienst eines Tages, der über Mitternacht geht (Sa 20:00 – So 02:00): ein Beginn vor dem Tagesbeginn und spätestens zum
Tagesende (01:00) gehört in dieselbe Nacht, also auf den nächsten Kalendertag. Ein Beginn vor dem Tagesbeginn, aber nach dem
Tagesende (08:00 Aufbau) bleibt am Tag selbst.

Die Tage eines Events: mehrtägig aus ``days`` (``event_days.stored_days``), sonst aus Beginn und Ende - bis 24 Stunden ein Tag
(auch über Mitternacht), länger je Kalendertag einer. Ohne Beginn hat das Event keinen Tag; ohne Ende hat der Tag kein Ende.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from services.date_text import as_utc

VIENNA = ZoneInfo("Europe/Vienna")
_CLOCK = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ONE_DAY = timedelta(days=1)


class TimeError(ValueError):
    """Ein Satz für das Formular - die Route macht daraus 400."""


def clock(value, what: str = "Die Uhrzeit") -> tuple[int, int]:
    match = _CLOCK.match(str(value or "").strip())
    if not match:
        raise TimeError(f"{what} fehlt oder ist keine Uhrzeit (HH:MM).")
    return int(match.group(1)), int(match.group(2))


def clock_text(value: tuple[int, int]) -> str:
    return f"{value[0]:02d}:{value[1]:02d}"


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat()


def _local(day: date, at: tuple[int, int]) -> datetime:
    """Die Wiener Wanduhr als Zeitpunkt in UTC. ``fold=0``: in der doppelten Stunde die erste, in der Lücke rückt die Uhr vor."""
    return datetime(day.year, day.month, day.day, at[0], at[1], tzinfo=VIENNA).astimezone(timezone.utc)


def _vienna_clock(moment: datetime) -> str:
    return moment.astimezone(VIENNA).strftime("%H:%M")


def event_days(event: dict | None) -> list[dict]:
    """Die Tage, an denen eingeteilt wird: ``date`` (Wiener Kalendertag), ``start``/``end`` (HH:MM), ``start_at``/``end_at`` (UTC,
    ``end_at`` kann fehlen), ``title`` und ``door_at`` (Einlass, falls bekannt)."""
    from services.event_days import stored_days

    days = stored_days(event)
    if days:
        return [{"date": day["date"], "start": day.get("start"), "end": day.get("end"), "start_at": day["start_at"],
                 "end_at": day["end_at"], "door_at": day.get("door_at") or None, "title": day.get("title") or ""} for day in days]
    start = as_utc((event or {}).get("start_date"))
    if not start:
        return []
    end = as_utc((event or {}).get("end_date"))
    door = as_utc((event or {}).get("door_time"))
    if end is not None and end <= start:
        end = None
    local_start = start.astimezone(VIENNA)
    first = {"date": local_start.date().isoformat(), "start": _vienna_clock(start), "title": "",
             "start_at": _iso(start), "door_at": _iso(door) if door and door <= start else None}
    if end is None:
        return [{**first, "end": None, "end_at": None}]
    if end - start <= ONE_DAY:
        return [{**first, "end": _vienna_clock(end), "end_at": _iso(end)}]
    # Länger als ein Tag ohne eigene Tage: je Kalendertag einer, von Mitternacht bis Mitternacht dazwischen.
    rows: list[dict] = []
    current = local_start.date()
    last = end.astimezone(VIENNA).date()
    while current <= last:
        day_start = start if current == local_start.date() else _local(current, (0, 0))
        day_end = end if current == last else _local(current + ONE_DAY, (0, 0))
        if day_end > day_start:
            rows.append({"date": current.isoformat(), "start": _vienna_clock(day_start), "end": _vienna_clock(day_end), "title": "",
                         "start_at": _iso(day_start), "end_at": _iso(day_end),
                         "door_at": first["door_at"] if current == local_start.date() else None})
        current += ONE_DAY
    return rows


EVENT = "event"
SETUP = "setup"
TEARDOWN = "teardown"
EXTRA_LABELS = {SETUP: "Aufbau", TEARDOWN: "Abbau"}
EXTRA_DAYS_MAX = 3


def plan_days(event: dict | None, setup_days: int = 0, teardown_days: int = 0) -> list[dict]:
    """Die Tage des Dienstplans: die Tage des Events (``kind: event``) und davor bzw. danach bis zu drei Aufbau- und Abbau-Tage
    (``kind: setup``/``teardown``, Titel „Aufbau“/„Abbau“) - ohne Event-Zeiten; dort gilt „außerhalb der Event-Zeiten“ nicht.

    ``key`` (#2718): der Tag relativ zum Event - ``event:<n>`` (n-ter Event-Tag), ``setup:<k>`` (k Tage vor dem ersten Event-Tag),
    ``teardown:<k>`` (k Tage nach dem letzten). Daran hängen die Tage einer Schicht, damit sie einer Verschiebung folgen."""
    days = [{**day, "kind": EVENT, "key": f"{EVENT}:{index}"} for index, day in enumerate(event_days(event), start=1)]
    if not days:
        return []
    first, last = date.fromisoformat(days[0]["date"]), date.fromisoformat(days[-1]["date"])
    setup = min(max(0, int(setup_days or 0)), EXTRA_DAYS_MAX)
    teardown = min(max(0, int(teardown_days or 0)), EXTRA_DAYS_MAX)
    extra = {"start": None, "end": None, "start_at": None, "end_at": None, "door_at": None}
    before = [{**extra, "date": (first - ONE_DAY * offset).isoformat(), "title": EXTRA_LABELS[SETUP], "kind": SETUP, "key": f"{SETUP}:{offset}"}
              for offset in range(setup, 0, -1)]
    after = [{**extra, "date": (last + ONE_DAY * offset).isoformat(), "title": EXTRA_LABELS[TEARDOWN], "kind": TEARDOWN,
              "key": f"{TEARDOWN}:{offset}"} for offset in range(1, teardown + 1)]
    return before + days + after


def find_day(days: list[dict], value) -> dict | None:
    text = str(value or "").strip()
    return next((day for day in days if day.get("date") == text), None)


def crosses_midnight(day: dict) -> bool:
    """Endet der Tag erst am nächsten Kalendertag (Sa 20:00 – So 02:00)? Ein Tag bis genau 24:00 zählt nicht."""
    end = as_utc(day.get("end_at"))
    if not end:
        return False
    local_end = end.astimezone(VIENNA)
    return local_end.date().isoformat() > str(day.get("date")) and local_end.strftime("%H:%M") != "00:00"


def base_date(day: dict, start: tuple[int, int]) -> date:
    """Der Kalendertag, an dem ein Beginn liegt - in der Nacht eines Tages über Mitternacht der nächste (siehe oben)."""
    calendar_day = date.fromisoformat(str(day["date"]))
    if crosses_midnight(day) and day.get("start") and day.get("end"):
        day_start, day_end = clock(day["start"]), clock(day["end"])
        if start < day_start and start <= day_end:
            return calendar_day + ONE_DAY
    return calendar_day


def resolve(day: dict, start_value, end_value) -> tuple[datetime, datetime]:
    """„Tag + von–bis“ als Zeitpunkte in UTC. Ende vor oder gleich dem Beginn: nach Mitternacht."""
    if not day or not _DATE.match(str(day.get("date") or "")):
        raise TimeError("Diesen Tag gibt es im Event nicht.")
    start = clock(start_value, "Der Beginn")
    end = clock(end_value, "Das Ende")
    if start == end:
        raise TimeError("Beginn und Ende sind gleich.")
    first = base_date(day, start)
    start_at = _local(first, start)
    end_at = _local(first + ONE_DAY if end < start else first, end)
    if end_at <= start_at:
        # Nur in der Nacht der Zeitumstellung möglich (29.03. 02:30–03:00: 02:30 gibt es nicht und wird 03:30).
        raise TimeError("Diese Uhrzeit gibt es in der Nacht der Zeitumstellung nicht – bitte Beginn oder Ende anpassen.")
    return start_at, end_at


def minutes(start, end) -> int:
    """Die Dauer in Minuten aus den UTC-Zeitpunkten - über die Zeitumstellung richtig."""
    first, last = as_utc(start), as_utc(end)
    if not first or not last:
        return 0
    return int((last - first).total_seconds() // 60)


def zone_word(moment) -> str:
    """In der doppelten Stunde der Umstellung im Oktober (02:00–02:59 gibt es zweimal): „Sommerzeit“ bzw. „Winterzeit“ - sonst leer
    (Review #2718, L3). Für Meldungen, damit „02:30“ eindeutig ist."""
    value = as_utc(moment)
    if not value:
        return ""
    # Nicht ``local.fold`` lesen: Welche der beiden Stunden gemeint ist, entscheidet der Zeitpunkt in UTC. ``fold`` aus
    # ``astimezone`` geht unterwegs leicht verloren (freezegun in der Zeitreise-Probe, #2672) - dann hieße alles „Sommerzeit“.
    wall = value.astimezone(VIENNA).replace(tzinfo=None)
    first, second = wall.replace(tzinfo=VIENNA, fold=0), wall.replace(tzinfo=VIENNA, fold=1)
    if first.utcoffset() == second.utcoffset():
        return ""
    return "Sommerzeit" if first.astimezone(timezone.utc) == value.astimezone(timezone.utc) else "Winterzeit"


def clock_range(start, end) -> str:
    """„10:00–14:00“ in Wiener Uhr; in der doppelten Stunde mit „(Sommerzeit)“/„(Winterzeit)“ - einmal, wenn beide gleich sind."""
    first, last = as_utc(start), as_utc(end)
    if not first or not last:
        return ""
    words = (zone_word(first), zone_word(last))
    begin, finish = _vienna_clock(first), _vienna_clock(last)
    if words[0] and words[0] == words[1]:
        return f"{begin}–{finish} ({words[0]})"
    begin += f" ({words[0]})" if words[0] else ""
    finish += f" ({words[1]})" if words[1] else ""
    return f"{begin}–{finish}"


def wall_clocks(start, end) -> tuple[str, str]:
    """„von“ und „bis“ in Wiener Uhr für Formular und Texte."""
    first, last = as_utc(start), as_utc(end)
    return (_vienna_clock(first) if first else "", _vienna_clock(last) if last else "")
