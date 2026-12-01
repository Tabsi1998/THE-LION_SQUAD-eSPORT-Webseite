"""Schichten im Dienstplan (#2718): Früh, Spät, Nacht je Event, je Bereich anpassbar - reine Rechnung ohne Datenbank.

Gespeichert am Plan unter ``rules.shifts`` (Liste, höchstens ``DEFS_MAX``):

- ``id``, ``name`` (eindeutig im Event, ohne Groß- und Kleinschreibung), ``start``/``end`` als Wiener Uhrzeit (HH:MM; ein Ende vor
  oder gleich dem Beginn heißt „nach Mitternacht“ wie überall im Dienstplan), ``days``: ``None`` heißt an allen Tagen des Plans -
  auch an Aufbau- und Abbau-Tagen -, sonst die Liste der Tage **relativ zum Event** (Review #2718): ``event:<n>``, ``setup:<k>``
  (k Tage vor dem ersten Event-Tag), ``teardown:<k>`` (k Tage nach dem letzten). Verschiebt sich das Event, gilt die Schicht an den
  neuen Tagen; fällt ein Tag weg, sagt ``lost_days`` welcher (Hinweis „Schicht ohne Tag“ am Plan).
- Je Bereich ``shift_overrides`` (Liste): ``{"shift_id", "start", "end"}`` eigene Zeiten oder ``{"shift_id", "off": true}`` „gilt
  hier nicht“.

Eine Zelle des Schicht-Rasters ist Bereich × Schicht an einem Tag. Ihre Zeitpunkte rechnet ``duty_time.resolve`` aus Tag und Uhrzeit
- dieselbe Regel wie beim freien Einteilen (Nacht eines Tages über Mitternacht, Zeitumstellung). Ein Block mit ``shift_id`` trägt
diese Zeitpunkte als ``start_at``/``end_at`` in UTC; alles, was mit Blöcken rechnet (Prüfungen, Pausen-Vorschlag, Erinnerungen,
Kalender, Druck, Wünsche), bleibt so unverändert.

„Halber Tag frei“ (``day_free``): Hat eine Person an einem Tag mit mindestens zwei Schichten Dienst, aber mindestens eine Schicht
nicht berührt, ist der Rest frei - „ab 13:00 frei“, „bis 13:00 frei“.
"""
from __future__ import annotations

import re
from datetime import datetime

from models import new_id
from services import duty_checks, duty_time
from services.date_text import as_utc, format_clock, format_date

DEFS_MAX = 12
NAME_MAX = 40
OVERRIDES_MAX = DEFS_MAX
# Mindestens so lang muss ein freies Stück sein, damit es „frei“ heißt.
FREE_MIN_MINUTES = 30


class DefError(ValueError):
    """Ein Satz für das Formular - der Plan macht daraus 400."""


def _clean_name(value) -> str:
    return " ".join(str(value or "").split())[:NAME_MAX]


def _key(name: str) -> str:
    return " ".join(str(name or "").split()).casefold()


def defs_of(roster: dict | None) -> list[dict]:
    """Die Schichten des Plans - ohne gespeicherte Schichten eine leere Liste (Altbestand)."""
    rows = ((roster or {}).get("rules") or {}).get("shifts") or []
    return [row for row in rows if isinstance(row, dict) and row.get("id")]


def def_by_id(defs: list[dict], shift_id) -> dict | None:
    return next((row for row in defs if row.get("id") == shift_id), None)


def _clock(value, label: str, what: str) -> str:
    try:
        return duty_time.clock_text(duty_time.clock(value, what))
    except duty_time.TimeError as exc:
        raise DefError(f"{label}: {exc}") from None


def clean_defs(raw_list, days: list[dict], previous: list[dict] | None = None) -> list[dict]:
    """Die Schichten aus dem Formular: Name, Beginn, Ende, Tage - geprüft gegen die Tage des Plans und die Zeitumstellung."""
    if not isinstance(raw_list, list):
        raise DefError("Die Schichten müssen eine Liste sein.")
    if len(raw_list) > DEFS_MAX:
        raise DefError(f"Höchstens {DEFS_MAX} Schichten je Event.")
    known = {row.get("id") for row in previous or []}
    keys = day_keys(days)
    order = {key: index for index, key in enumerate(keys.values())}
    seen: set[str] = set()
    rows: list[dict] = []
    for position, raw in enumerate(raw_list, start=1):
        raw = raw if isinstance(raw, dict) else {}
        name = _clean_name(raw.get("name"))
        label = f"„{name}“" if name else f"Schicht {position}"
        if not name:
            raise DefError(f"Schicht {position}: Bitte einen Namen eingeben (z. B. Früh).")
        if _key(name) in seen:
            raise DefError(f"Den Namen {label} gibt es zweimal – jede Schicht braucht einen eigenen Namen.")
        seen.add(_key(name))
        start = _clock(raw.get("start"), label, "Der Beginn")
        end = _clock(raw.get("end"), label, "Das Ende")
        if start == end:
            raise DefError(f"{label}: Beginn und Ende sind gleich.")
        chosen = raw.get("days")
        if chosen is None:
            day_list = None
        else:
            if not isinstance(chosen, list):
                raise DefError(f"{label}: Die Tage müssen eine Liste sein.")
            # Ein Tag als Datum (aus dem Plan) oder schon relativ („event:2“) - gespeichert wird relativ (Review #2718).
            wanted = {keys.get(str(value).strip(), str(value).strip()) for value in chosen if str(value or "").strip()}
            if not wanted:
                raise DefError(f"{label}: Bitte mindestens einen Tag wählen.")
            # Ein Tag relativ zum Event, den es gerade nicht gibt (Event kürzer, weniger Aufbau-Tage), bleibt stehen - eine solche
            # Schicht hält das Speichern der anderen nie auf (Review #2718, N2); der Hinweis „Schicht ohne Tag“ nennt ihn. Nur ein
            # Datum, das nicht im Plan liegt, oder Unsinn lehnt der Plan ab.
            if any(value not in order and not _relative_key(value) for value in wanted):
                raise DefError(f"{label}: Diesen Tag gibt es im Plan nicht.")
            # Alle Tage gewählt heißt „an allen Tagen“ - so wandert die Schicht mit, wenn Aufbau- oder Abbau-Tage dazukommen.
            day_list = None if wanted == set(order) else sorted(wanted, key=lambda value: (order.get(value, len(order)), value))
        row_id = raw.get("id") if raw.get("id") in known else new_id()
        row = {"id": row_id, "name": name, "start": start, "end": end, "days": day_list}
        for day in days:
            if applies(row, day["date"], days):
                _check_span(day, start, end, label)
        rows.append(row)
    return rows


def _check_span(day: dict, start: str, end: str, label: str) -> None:
    try:
        duty_time.resolve(day, start, end)
    except duty_time.TimeError as exc:
        raise DefError(f"{label} am {format_date(as_utc(day.get('start_at')) or _noon(day['date']), relative=False)}: {exc}") from None


def _noon(date_text: str) -> datetime:
    return duty_time._local(datetime.fromisoformat(date_text).date(), (12, 0))


def clean_overrides(raw_list, defs: list[dict], days: list[dict]) -> list[dict]:
    """Eigene Zeiten bzw. „gilt hier nicht“ eines Bereichs - nur für Schichten, die es gibt; je Schicht höchstens ein Eintrag."""
    if raw_list is None:
        return []
    if not isinstance(raw_list, list):
        raise DefError("Die Schicht-Zeiten des Bereichs müssen eine Liste sein.")
    if len(raw_list) > OVERRIDES_MAX:
        raise DefError(f"Höchstens {OVERRIDES_MAX} eigene Schicht-Zeiten je Bereich.")
    by_id = {row["id"]: row for row in defs}
    out: dict[str, dict] = {}
    for raw in raw_list:
        raw = raw if isinstance(raw, dict) else {}
        defn = by_id.get(raw.get("shift_id"))
        if not defn:
            raise DefError("Diese Schicht gibt es nicht (mehr).")
        label = f"„{defn['name']}“"
        if raw.get("off"):
            out[defn["id"]] = {"shift_id": defn["id"], "off": True}
            continue
        start = _clock(raw.get("start"), label, "Der Beginn")
        end = _clock(raw.get("end"), label, "Das Ende")
        if start == end:
            raise DefError(f"{label}: Beginn und Ende sind gleich.")
        if (start, end) == (defn["start"], defn["end"]):
            continue  # wie die Schicht selbst - kein eigener Eintrag
        for day in days:
            if applies(defn, day["date"], days):
                _check_span(day, start, end, label)
        out[defn["id"]] = {"shift_id": defn["id"], "start": start, "end": end}
    return [out[row["id"]] for row in defs if row["id"] in out]


def day_keys(days: list[dict]) -> dict[str, str]:
    """Datum → Tag relativ zum Event (``event:<n>``, ``setup:<k>`` vor dem ersten, ``teardown:<k>`` nach dem letzten Event-Tag) - aus
    ``key`` der Plan-Tage (``duty_time.plan_days``) oder aus Art und Lage gerechnet."""
    out: dict[str, str] = {}
    event_dates = [day["date"] for day in days if (day.get("kind") or duty_time.EVENT) == duty_time.EVENT]
    first = datetime.fromisoformat(event_dates[0]).date() if event_dates else None
    last = datetime.fromisoformat(event_dates[-1]).date() if event_dates else None
    for day in days:
        if day.get("key"):
            out[day["date"]] = day["key"]
            continue
        kind = day.get("kind") or duty_time.EVENT
        current = datetime.fromisoformat(day["date"]).date()
        if kind == duty_time.SETUP and first:
            out[day["date"]] = f"{duty_time.SETUP}:{(first - current).days}"
        elif kind == duty_time.TEARDOWN and last:
            out[day["date"]] = f"{duty_time.TEARDOWN}:{(current - last).days}"
        else:
            out[day["date"]] = f"{duty_time.EVENT}:{event_dates.index(day['date']) + 1}"
    return out


def applies(defn: dict, date: str, days: list[dict] | None = None) -> bool:
    """Gilt die Schicht an diesem Tag? ``None``: an allen Tagen. Sonst über den Tag relativ zum Event - feste Daten (frühe Fassung
    dieser Schichten) gelten nur an genau diesem Datum."""
    chosen = defn.get("days")
    if chosen is None:
        return True
    if date in chosen:
        return True
    return bool(days) and day_keys(days).get(date) in chosen


_RELATIVE = re.compile(r"^(event|setup|teardown):([1-9]\d?)$")


def _relative_key(value: str) -> bool:
    """„event:n“ (n bis 99) oder „setup:k“/„teardown:k“ (k bis 3) - ein Tag relativ zum Event, auch wenn es ihn gerade nicht gibt."""
    match = _RELATIVE.match(str(value or ""))
    if not match:
        return False
    return match.group(1) == duty_time.EVENT or int(match.group(2)) <= duty_time.EXTRA_DAYS_MAX


KEY_WORDS = {duty_time.EVENT: "Event-Tag {n}", duty_time.SETUP: "Aufbau-Tag {n} vor dem Event", duty_time.TEARDOWN: "Abbau-Tag {n} nach dem Event"}


def key_label(key: str) -> str:
    """„Event-Tag 2“, „Aufbau-Tag 1 vor dem Event“ - für Hinweise zu Tagen, die es nicht mehr gibt."""
    kind, _, number = str(key).partition(":")
    return KEY_WORDS[kind].format(n=number) if kind in KEY_WORDS and number.isdigit() else str(key)


def lost_days(defs: list[dict], days: list[dict]) -> dict[str, list[str]]:
    """Je Schicht die gewählten Tage, die es im Plan nicht (mehr) gibt - etwa nach einem kürzeren Event (Review #2718)."""
    present = set(day_keys(days).values()) | {day["date"] for day in days}
    out: dict[str, list[str]] = {}
    for defn in defs:
        missing = [value for value in defn.get("days") or [] if value not in present]
        if missing:
            out[defn["id"]] = missing
    return out


def override_for(area: dict | None, shift_id: str) -> dict | None:
    return next((row for row in (area or {}).get("shift_overrides") or [] if row.get("shift_id") == shift_id), None)


def cell_clocks(defn: dict, area: dict | None) -> tuple[str, str] | None:
    """Beginn und Ende der Schicht in diesem Bereich - ``None``, wenn sie dort nicht gilt."""
    own = override_for(area, defn["id"])
    if own and own.get("off"):
        return None
    if own and own.get("start") and own.get("end"):
        return own["start"], own["end"]
    return defn["start"], defn["end"]


def cell_span(days: list[dict], defs: list[dict], area: dict | None, date: str, shift_id) -> tuple[datetime, datetime] | None:
    """Die Zeitpunkte (UTC) einer Zelle - ``None``, wenn es Tag, Schicht oder Bereich so nicht gibt."""
    defn = def_by_id(defs, shift_id)
    day = duty_time.find_day(days, date)
    if not defn or not day or not area or not applies(defn, date, days):
        return None
    clocks = cell_clocks(defn, area)
    if not clocks:
        return None
    try:
        return duty_time.resolve(day, *clocks)
    except duty_time.TimeError:
        return None


def day_defs(days: list[dict], defs: list[dict], date: str) -> list[dict]:
    """Die Schichten eines Tages mit ihren Zeiten (ohne Bereich) - in der Reihenfolge der Liste."""
    day = duty_time.find_day(days, date)
    if not day:
        return []
    out = []
    for defn in defs:
        if not applies(defn, date, days):
            continue
        try:
            start, end = duty_time.resolve(day, defn["start"], defn["end"])
        except duty_time.TimeError:
            continue
        out.append({**defn, "start_at": start, "end_at": end})
    return out


def _range_text(start: datetime, end: datetime) -> str:
    return f"{format_clock(start)}–{format_clock(end)}"


def _covers_most(window: dict, span: tuple[datetime, datetime]) -> bool:
    """Deckt ein Zeitraum der Besetzung mehr als die Hälfte der Schicht ab?"""
    own = duty_checks._span(window)
    if not own or not duty_checks.overlaps(own, span):
        return False
    shared = (min(own[1], span[1]) - max(own[0], span[0])).total_seconds()
    return shared * 2 > (span[1] - span[0]).total_seconds()


def cells(days: list[dict], defs: list[dict], areas: list[dict], shifts: list[dict], covered: dict | None = None) -> list[dict]:
    """Das Schicht-Raster: je Tag, Schicht und Bereich eine Zelle mit Zeit, Eingeteilten und Besetzung. ``shifts`` ohne entfernte
    Blöcke. Mindest- und Wunschbesetzung kommen aus der Besetzung des Bereichs (``staffing``, die einzige Quelle) - das Höchste der
    Zeiträume, die die Schicht **überwiegend** abdecken (Review #2718: ein kurzes Berühren zählt nicht). „Besetzung je Schicht“ am
    Bereich legt genau solche Zeiträume an. ``gaps``: Stücke darin, in denen die Mindestbesetzung fehlt (etwa wegen einer Pause)."""
    out: list[dict] = []
    for day in days:
        for defn in defs:
            if not applies(defn, day["date"], days):
                continue
            for area in areas:
                clocks = cell_clocks(defn, area)
                if not clocks:
                    continue
                try:
                    start, end = duty_time.resolve(day, *clocks)
                except duty_time.TimeError:
                    continue
                span = (start, end)
                here = [shift for shift in shifts if shift.get("shift_id") == defn["id"] and shift.get("area_id") == area["id"]
                        and shift.get("event_day") == day["date"] and shift.get("kind", "duty") == "duty"]
                windows = [row for row in area.get("staffing") or [] if row.get("event_day") == day["date"] and _covers_most(row, span)]
                need = max((int(row.get("min") or 0) for row in windows), default=0)
                want = max((int(row.get("want") or 0) for row in windows), default=0)
                users = sorted({shift.get("user_id") for shift in here if shift.get("user_id")})
                count = len(users)
                state = "free" if not windows else "short" if count < need else "over" if want and count > want else (
                    "partial" if count < want else "ok")
                gaps = []
                for segment in ((covered or {}).get(area["id"]) or {}).get(day["date"]) or []:
                    seg = (as_utc(segment["start_at"]), as_utc(segment["end_at"]))
                    if segment.get("state") == "short" and seg[0] and seg[1] and duty_checks.overlaps(seg, span):
                        gaps.append({"start_at": max(seg[0], start).isoformat(), "end_at": min(seg[1], end).isoformat(),
                                     "count": segment["count"], "min": segment["min"]})
                out.append({
                    "event_day": day["date"], "shift_id": defn["id"], "area_id": area["id"], "start": clocks[0], "end": clocks[1],
                    "start_at": start.isoformat(), "end_at": end.isoformat(), "minutes": duty_time.minutes(start, end),
                    "overridden": clocks != (defn["start"], defn["end"]),
                    "block_ids": [shift["id"] for shift in sorted(here, key=lambda row: (row.get("start_at") or "", row["id"]))],
                    "user_ids": users, "count": count, "min": need, "want": max(want, need), "state": state,
                    # Nur wenn die Zelle selbst passt, sagt eine Lücke darin etwas Neues (z. B. eine Pause).
                    "gaps": gaps if state != "short" else [],
                })
    return out


def day_free(days: list[dict], defs: list[dict], date: str, duties: list[dict]) -> dict | None:
    """„Halber Tag frei“: An einem Tag mit mindestens zwei Schichten hat die Person Dienst, aber mindestens eine Schicht nicht
    berührt. ``duties``: ihre Dienste dieses Tages (ohne Pausen). Antwort: ``text`` („ab 13:00 frei“) und die freien Schichten."""
    spans = day_defs(days, defs, date)
    own = [duty_checks._span(row) for row in duties if duty_checks._span(row)]
    if len(spans) < 2 or not own:
        return None
    untouched = [row for row in spans if not any(duty_checks.overlaps((row["start_at"], row["end_at"]), span) for span in own)]
    if not untouched:
        return None
    low = min(row["start_at"] for row in spans)
    high = max(row["end_at"] for row in spans)
    free = [part for part in duty_checks._subtract([(low, high)], own)
            if (part[1] - part[0]).total_seconds() >= FREE_MIN_MINUTES * 60]
    if not free:
        return None
    parts = []
    for start, end in free:
        if start <= low and end < high:
            parts.append(f"bis {format_clock(end)} frei")
        elif end >= high and start > low:
            parts.append(f"ab {format_clock(start)} frei")
        else:
            parts.append(f"{_range_text(start, end)} frei")
    return {"text": " und ".join(parts), "free_shifts": [row["name"] for row in untouched]}


def snapshot(defs: list[dict]) -> list[dict]:
    """Das Abbild der Schichten beim Veröffentlichen - für die Namen in „Mein Dienst“ und den Nachrichten."""
    return [{key: row.get(key) for key in ("id", "name", "start", "end", "days")} for row in defs]


def names(roster: dict | None, *, published: bool = False) -> dict[str, str]:
    """Kennung → Name der Schicht. ``published``: aus dem veröffentlichten Abbild (sonst die aktuellen), mit den aktuellen als
    Rückfall für Schichten, die erst danach dazukamen."""
    current = {row["id"]: row.get("name") or "Schicht" for row in defs_of(roster)}
    if not published:
        return current
    stored = {row["id"]: row.get("name") or "Schicht" for row in (roster or {}).get("published_shift_defs") or [] if row.get("id")}
    return {**current, **stored}
