"""Ein Datumsformat für Mails, Discord, Teilen-Bilder und Kalender-Texte (#1307).

Dieselbe Regel wie die Website (``frontend/src/lib/datetime.js``) und die App, geprüft mit denselben Fällen
(``docs/date-cases.json``):

- ``format_when``: „Sa 23. Mai · 18:00“ - Wochentag kurz, Monat ausgeschrieben („Jänner“ wie in Österreich), das
  Jahr nur, wenn es nicht das laufende ist. Nahes heißt „heute 18:00“ und „morgen 18:00“. ``relative=False`` lässt
  „heute“ und „morgen“ weg - für Sätze wie „Gesendet am Mi 20. Mai · 18:00“.
- ``format_range``: Zeiträume nach Wiener Tagen, „Fr 19. – Sa 20. Juni“, „Mo 30. November – Mi 2. Dezember“.
- ``format_ago``: Vergangenes in Listen, „gerade eben“, „vor 12 Min.“, „vor 3 Std.“, „gestern“, danach der Tag.
- ``format_moment``: wie ``format_when``, aber ohne „heute“/„morgen“ - für alles, was später gelesen wird (Mail, Discord,
  Bild, Kalender-Abo, gespeicherte Benachrichtigung). Der Server schreibt fast nur solche Texte.
- ``format_clock``: nur die Uhrzeit, „18:00“.
- ``format_official_date``: das amtliche „23.05.2026“ - allein für Rechnungen, Urkunden und PDF-Listen.

Gerechnet wird in Wiener Zeit. Werte kommen, wie sie kommen: ein ``datetime`` mit Zone so, wie er ist, ohne Zone als
UTC (so liefert die Datenbank); ein Text mit Zone so, wie er dasteht, ohne Zone als Wiener Uhr (so trägt der Verein
ein, wie auf der Website); ein reiner Tag (``date`` oder „2026-05-23“) bleibt dieser Tag und hat keine Uhrzeit.
Wer mit einem gespeicherten Wert rechnet (vergleicht, sortiert, Kalender, Erinnerung), liest ihn über ``as_utc`` - nach
derselben Regel (#1568), damit Altwerte ohne Zone überall dieselbe Wiener Uhrzeit meinen.
Andere Datumsformen schreibt der Server nicht selbst - das prüft ``tests/test_date_text_inventory_unit.py``.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

VIENNA = ZoneInfo("Europe/Vienna")
WEEKDAYS = ("Mo", "Di", "Mi", "Do", "Fr", "Sa", "So")
MONTHS = ("Jänner", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November",
          "Dezember")
_PURE_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def now_utc() -> datetime:
    """Jetzt in UTC - eigene Uhr statt ``models.now_utc``: date_text ist ein Blatt-Modul ohne Importe aus der App
    (sonst Import-Kreis über models → scoring_rules → series_identity)."""
    return datetime.now(timezone.utc)


def is_pure_day(value) -> bool:
    """Ein Kalendertag ohne Uhrzeit: ``date`` (nicht ``datetime``) oder Text „JJJJ-MM-TT“."""
    if isinstance(value, datetime):
        return False
    if isinstance(value, date):
        return True
    return isinstance(value, str) and bool(_PURE_DAY.match(value.strip()))


def as_utc(value) -> datetime | None:
    """Ein gespeicherter Wert als Zeitpunkt in UTC - zum Rechnen: Vergleiche mit „jetzt“, Sortierung, Kalender-Abo,
    Erinnerungen, Zeitfenster (#1568). Dieselbe Regel wie ``as_vienna`` und ``asInstant`` im Web: ein ``datetime`` ohne
    Zone ist UTC (so liefert die Datenbank), ein Text ohne Zone die Wiener Uhr (so trägt der Verein ein - auch Altwerte
    aus der Zeit, bevor die Schreibwege die Zone mitgaben), ein reiner Tag („2026-05-23“) Mitternacht UTC wie im Web -
    in Wien derselbe Tag. ``None`` ohne gültigen Wert.

    Zeitumstellung wie ``fromViennaInput`` im Web: eine Uhrzeit, die es nicht gibt (29.03. 02:30), rückt um die fehlende
    Stunde vor (03:30); eine doppelte (25.10. 02:30) meint die erste. Ein Zeitpunkt am Rand des Kalenders, der in UTC aus
    dem Jahr 1 fällt („0001-01-01T00:30“ in Wien), ist kein gültiger Wert."""
    if value is None or value == "":
        return None
    try:
        return _as_utc(value)
    except OverflowError:
        return None


def _as_utc(value) -> datetime | None:
    if isinstance(value, datetime):
        return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day, tzinfo=timezone.utc)
    text = str(value).strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo:
        return parsed.astimezone(timezone.utc)
    if _PURE_DAY.match(text):
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.replace(tzinfo=VIENNA, fold=0).astimezone(timezone.utc)


def from_input(value) -> datetime | None:
    """Ein Wert aus einer Eingabe (API, Formular, App) als Zeitpunkt in UTC (#1568). Wie ``as_utc`` - nur ein
    ``datetime`` ohne Zone ist hier die Wiener Uhr: So liefert Pydantic einen Text ohne Zone („2026-07-04T18:00“).
    Web und App schicken mit Zone; für sie ändert sich nichts."""
    if isinstance(value, datetime) and value.tzinfo is None:
        value = value.isoformat()
    return as_utc(value)


def to_utc_iso(value) -> str | None:
    """Ein Eingabewert zum Speichern: UTC mit Zone als ISO-Text (``from_input``) - ``None`` ohne gültigen Wert. So liegt
    jeder neue Zeitpunkt in einer Schreibweise in der Datenbank, und Vergleiche als Text stimmen."""
    moment = from_input(value)
    return moment.isoformat() if moment else None


def as_vienna(value) -> datetime | None:
    """Ein Wert als Zeitpunkt in Wiener Zeit - ``None`` ohne gültigen Wert. Ein reiner Tag steht auf seinem Mittag."""
    if value is None or value == "":
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return datetime(value.year, value.month, value.day, 12, tzinfo=VIENNA)
    if isinstance(value, str) and _PURE_DAY.match(value.strip()):
        try:
            day = date.fromisoformat(value.strip())
        except ValueError:
            return None
        return datetime(day.year, day.month, day.day, 12, tzinfo=VIENNA)
    if not isinstance(value, (str, datetime)):
        return None
    moment = as_utc(value)
    return moment.astimezone(VIENNA) if moment else None


def vienna_day(value) -> date | None:
    """Der Kalendertag in Wien."""
    local = as_vienna(value)
    return local.date() if local else None


def _current(now) -> datetime:
    """Der Bezugszeitpunkt in Wien - ohne oder mit unlesbarem ``now`` die echte Uhr."""
    return (as_vienna(now) if now is not None else None) or as_vienna(now_utc())


def _today(now) -> date:
    return _current(now).date()


def _day_text(day: date, *, with_month: bool = True, with_year: bool = False) -> str:
    text = f"{WEEKDAYS[day.weekday()]} {day.day}."
    if with_month:
        text += f" {MONTHS[day.month - 1]}"
        if with_year:
            text += f" {day.year}"
    return text


def format_clock(value) -> str:
    """Nur die Uhrzeit in Wien: „18:00“. Leer ohne gültigen Wert."""
    local = as_vienna(value)
    return f"{local:%H:%M}" if local else ""


def format_when(value, *, now=None, time: bool = True, relative: bool = True, fallback: str = "") -> str:
    """Wann etwas ist: „Sa 23. Mai · 18:00“, „heute 18:00“, „morgen 18:00“, „Sa 23. Mai 2027 · 18:00“.

    ``time=False`` nur der Tag („Sa 23. Mai“, „heute“); ein reiner Tag steht immer ohne Uhrzeit. ``now`` ist der
    Bezugszeitpunkt (Standard: jetzt).
    """
    local = as_vienna(value)
    if not local:
        return fallback
    with_clock = time and not is_pure_day(value)
    clock = f"{local:%H:%M}"
    day = local.date()
    today = _today(now)
    if relative and day == today:
        return f"heute {clock}" if with_clock else "heute"
    if relative and day == today + timedelta(days=1):
        return f"morgen {clock}" if with_clock else "morgen"
    text = _day_text(day, with_year=day.year != today.year)
    return f"{text} · {clock}" if with_clock else text


def format_moment(value, *, now=None, time: bool = True, fallback: str = "") -> str:
    """Für Texte, die später gelesen werden - Mail, Discord, Teilen-Bild, Kalender, Benachrichtigung: dieselbe Form wie
    ``format_when``, aber nie „heute“ oder „morgen“ („Sa 23. Mai · 18:00“). Eine Mail von gestern sagt sonst „morgen“.
    ``now`` bestimmt das laufende Jahr (Standard: jetzt)."""
    return format_when(value, now=now, time=time, relative=False, fallback=fallback)


def format_date(value, *, now=None, relative: bool = True, fallback: str = "") -> str:
    """Nur der Tag: „Sa 23. Mai“ (wie ``format_when`` mit ``time=False``)."""
    return format_when(value, now=now, time=False, relative=relative, fallback=fallback)


def format_range(start, end, *, now=None, fallback: str = "") -> str:
    """Ein Zeitraum nach Wiener Tagen: „Fr 19. – Sa 20. Juni“, „Mo 30. November – Mi 2. Dezember“.

    Über den Jahreswechsel mit beiden Jahren, ganz in einem anderen Jahr mit dem Jahr am Ende. An einem Tag oder ohne
    Ende nur der Tag. Ein Ende um 00:30 ist in Wien schon der nächste Tag.
    """
    first = vienna_day(start)
    if not first:
        return fallback
    last = vienna_day(end) or first
    this_year = _today(now).year
    if last <= first:
        return _day_text(first, with_year=first.year != this_year)
    same_year = first.year == last.year
    same_month = same_year and first.month == last.month
    head = _day_text(first, with_month=not same_month, with_year=not same_year)
    tail = _day_text(last, with_year=not same_year or last.year != this_year)
    return f"{head} – {tail}"


def format_ago(value, *, now=None, fallback: str = "") -> str:
    """Vergangenes in Listen: „gerade eben“, „vor 12 Min.“, am selben Wiener Tag „vor 3 Std.“, „gestern“, danach
    der Tag („Sa 16. Mai“). Was deutlich in der Zukunft liegt, steht wie bei ``format_when``."""
    moment = as_vienna(value)
    if not moment:
        return fallback
    current = _current(now)
    if is_pure_day(value):
        # Ein reiner Tag hat keine Uhrzeit, also auch kein „vor 3 Std.“: heute, gestern, sonst der Tag.
        if moment.date() == current.date() - timedelta(days=1):
            return "gestern"
        return format_when(value, now=current, time=False)
    seconds = (current - moment).total_seconds()
    if seconds < -60:
        return format_when(value, now=current)
    if seconds < 60:
        return "gerade eben"
    if seconds < 3600:
        return f"vor {int(seconds // 60)} Min."
    if moment.date() == current.date():
        return f"vor {int(seconds // 3600)} Std."
    if moment.date() == current.date() - timedelta(days=1):
        return "gestern"
    return format_when(value, now=current, time=False)


def format_official_date(value) -> str:
    """Das amtliche Datum „23.05.2026“ in Wiener Zeit - nur für Rechnungen, Urkunden und PDF-Listen."""
    day = vienna_day(value)
    return f"{day.day:02d}.{day.month:02d}.{day.year}" if day else ""


def format_official_moment(value) -> str:
    """Amtlich mit Uhrzeit, „14.03.2026 18:05“ in Wiener Zeit - für CSV-Ausfuhren (sortierbar, mit Jahr). Ein reiner Tag
    ohne Uhrzeit."""
    day = format_official_date(value)
    if not day or is_pure_day(value):
        return day
    return f"{day} {format_clock(value)}"
