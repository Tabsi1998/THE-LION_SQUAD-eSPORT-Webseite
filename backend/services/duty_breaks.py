"""Pausen-Vorschlag im Dienstplan (#2635, Stufe 2) - reine Rechnung ohne Datenbank.

Für jeden Dienst, der die Vorgaben des Plans reißt (``duty_checks``: länger als ``max_block_minutes`` am Stück, oder an einem Tag
mehr als ``break_after_minutes`` Dienst mit weniger als ``break_minutes`` Pause), schlägt der Plan eine Pause vor. Nur ein Vorschlag:
Die Leitung übernimmt ihn einzeln oder alle auf einmal, oder legt die Pause im Formular anders - nie geschieht etwas von selbst.

Wo die Pause liegt:

- im längsten Stück Arbeit ohne Pause, auf dem Raster des Plans (``grid_minutes``), nicht ganz am Anfang oder Ende;
- zuerst so, dass jeder Bereich, in dem die Person in dieser Zeit Dienst hat, seine Mindestbesetzung hält - schon vorgeschlagene
  Pausen zählen mit, so liegen die Pausen im selben Bereich versetzt;
- dann so, dass beide Stücke höchstens ``max_block_minutes`` lang sind, und möglichst in der Mitte.

Hält kein Zeitpunkt die Mindestbesetzung, kommt der mit der kleinsten Lücke - mit ``staffing_ok: false`` und einem Satz dazu.
Je Person und Tag höchstens drei Vorschläge. Die Kennung eines Vorschlags ist fest (Person und Beginn): Übernehmen rechnet am
Server neu und nimmt nur, was dann noch genau so vorgeschlagen wird.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from services import duty_checks
from services.date_text import format_clock, format_date

MAX_PER_DAY = 3
PREFIX = "pause"


def _span(item: dict) -> tuple[datetime, datetime] | None:
    return duty_checks._span(item)


def _ceil(moment: datetime, grid: int) -> datetime:
    """Auf das Raster aufrunden. Wien weicht um ganze Stunden von UTC ab, und jedes Raster teilt die Stunde - also stimmt die
    Wanduhr."""
    seconds = int(moment.timestamp())
    step = grid * 60
    return datetime.fromtimestamp(-(-seconds // step) * step, tz=timezone.utc)


def _round_up(minutes_value: int, grid: int) -> int:
    return max(grid, -(-int(minutes_value) // grid) * grid)


def suggestion_id(user_id: str, start: datetime) -> str:
    return f"{PREFIX}:{user_id}:{start.astimezone(timezone.utc).isoformat()}"


def _need(own: list[dict], rules: dict, grid: int) -> dict | None:
    """Braucht dieser Tag der Person eine Pause? Wie ``duty_checks.evaluate``: zu lang am Stück vor zu wenig Pause."""
    duties = duty_checks._union([_span(s) for s in own if s.get("kind", "duty") == "duty"])
    if not duties:
        return None
    pauses = [_span(s) for s in own if s.get("kind") == "break"]
    work = duty_checks._subtract(duties, pauses)
    if not work:
        return None
    longest = max(work, key=lambda span: (span[1] - span[0], -span[0].timestamp()))
    length = duty_checks._length([longest])
    if length > rules["max_block_minutes"]:
        return {"why": "no_break", "stretch": longest, "minutes": _round_up(max(rules["break_minutes"], grid), grid), "length": length}
    worked = duty_checks._length(work)
    rested = duty_checks._length([(duties[0][0], duties[-1][1])]) - worked
    if worked > rules["break_after_minutes"] and rested < rules["break_minutes"]:
        return {"why": "break_short", "stretch": longest, "minutes": _round_up(rules["break_minutes"] - rested, grid),
                "worked": worked, "rested": rested}
    return None


def _deficit(area_ids: set[str], areas: dict[str, dict], day: dict, pool: list[dict], window: tuple[datetime, datetime]) -> dict[str, int]:
    """Je betroffenem Bereich: wie viele Personen in ``window`` unter der Mindestbesetzung fehlen (0: hält)."""
    out: dict[str, int] = {}
    for area_id in sorted(area_ids):
        area = areas.get(area_id)
        if not area:
            continue
        covered = duty_checks.coverage([area], pool, [day])
        worst = 0
        for segment in covered.get(area_id, {}).get(day["date"], []):
            if not segment.get("staffed"):
                continue
            span = _span(segment)
            if span and duty_checks.overlaps(span, window):
                worst = max(worst, int(segment["min"]) - int(segment["count"]))
        out[area_id] = worst
    return out


def _candidates(stretch: tuple[datetime, datetime], length: timedelta, grid: int) -> list[datetime]:
    start, end = stretch
    step = timedelta(minutes=grid)
    found: list[datetime] = []
    moment = _ceil(start + step, grid)
    while moment + length <= end - step:
        found.append(moment)
        moment += step
    if not found:
        # Ein kurzes Stück: dann auch ganz am Anfang oder Ende.
        moment = _ceil(start, grid)
        while moment + length <= end:
            found.append(moment)
            moment += step
    return found


def _place(user_id: str, day: dict, need: dict, *, own: list[dict], pool: list[dict], areas: dict[str, dict], rules: dict,
           grid: int) -> dict | None:
    stretch = need["stretch"]
    length = timedelta(minutes=need["minutes"])
    candidates = _candidates(stretch, length, grid)
    if not candidates:
        return None
    middle = stretch[0] + (stretch[1] - stretch[0]) / 2
    max_block = timedelta(minutes=rules["max_block_minutes"])
    duties = [s for s in own if s.get("kind", "duty") == "duty"]
    best = None
    for start in candidates:
        window = (start, start + length)
        hit = [s for s in duties if duty_checks.overlaps(_span(s), window)]
        if not hit:
            continue
        holder = next((s for s in hit if _span(s)[0] <= start < _span(s)[1]), hit[0])
        shift = {"id": suggestion_id(user_id, start), "user_id": user_id, "area_id": holder.get("area_id"), "kind": "break",
                 "event_day": day["date"], "start_at": window[0].isoformat(), "end_at": window[1].isoformat()}
        deficits = _deficit({s.get("area_id") for s in hit}, areas, day, pool + [shift], window)
        missing = max(deficits.values(), default=0)
        over = 0
        if need["why"] == "no_break":
            longer = max(start - stretch[0], stretch[1] - window[1]) - max_block
            over = max(0, int(longer.total_seconds() // 60))
        score = (max(missing, 0), over, abs(((start + length / 2) - middle).total_seconds()), start.timestamp())
        if best is None or score < best[0]:
            short = sorted(area_id for area_id, value in deficits.items() if value > 0)
            best = (score, shift, short, holder)
    if best is None:
        return None
    return {"shift": best[1], "short": best[2], "holder": best[3]}


def _reason(need: dict) -> str:
    if need["why"] == "no_break":
        return f"sonst {duty_checks._hours(need['length'])} am Stück ohne Pause"
    rested = need.get("rested") or 0
    return f"{duty_checks._hours(need['worked'])} Dienst am Tag, bisher {duty_checks._hours(rested) if rested else 'keine'} Pause"


def _warning(short: list[str], area_names: dict[str, str]) -> str:
    if not short:
        return ""
    names = ", ".join(area_names.get(area_id) or "Bereich" for area_id in short)
    return f"Achtung: {names} ist dann unter der Mindestbesetzung."


def _text(name: str, need: dict, shift: dict, area_names: dict[str, str], short: list[str]) -> str:
    start, end = duty_checks._span(shift)
    where = area_names.get(shift.get("area_id")) or "Bereich"
    text = f"{name}: Pause {format_date(start, relative=False)} · {format_clock(start)}–{format_clock(end)} ({where}) – {_reason(need)}."
    warning = _warning(short, area_names)
    return f"{text} {warning}" if warning else text


def suggest(*, days: list[dict], rules: dict, areas: list[dict], shifts: list[dict], names: dict[str, str]) -> list[dict]:
    """Die Vorschläge für den ganzen Plan. ``shifts`` ohne entfernte Blöcke; ``rules`` aus ``duty_checks.rules_of``."""
    grid = int(rules.get("grid_minutes") or 15)
    live = [shift for shift in shifts if _span(shift) and shift.get("user_id")]
    by_area = {area["id"]: area for area in areas}
    area_names = {area["id"]: area.get("name") or "Bereich" for area in areas}
    order = {day["date"]: index for index, day in enumerate(days)}
    day_by_date = {day["date"]: day for day in days}
    users = sorted({s["user_id"] for s in live if s.get("kind", "duty") == "duty"}, key=lambda uid: ((names.get(uid) or "").casefold(), uid))
    virtual: list[dict] = []
    out: list[dict] = []
    for user_id in users:
        own_days = sorted({s.get("event_day") for s in live if s["user_id"] == user_id and s.get("kind", "duty") == "duty" and s.get("event_day")},
                          key=lambda date: (order.get(date, 99), date))
        for day_date in own_days:
            day = day_by_date.get(day_date) or {"date": day_date}
            for _round in range(MAX_PER_DAY):
                pool = live + virtual
                own = [s for s in pool if s.get("user_id") == user_id and s.get("event_day") == day_date]
                need = _need(own, rules, grid)
                if not need:
                    break
                placed = _place(user_id, day, need, own=own, pool=pool, areas=by_area, rules=rules, grid=grid)
                if not placed:
                    break
                shift = placed["shift"]
                virtual.append(shift)
                start, end = _span(shift)
                out.append({
                    "id": shift["id"], "user_id": user_id, "name": names.get(user_id) or "Unbekannt", "area_id": shift["area_id"],
                    "area_name": area_names.get(shift["area_id"]) or "Bereich", "event_day": day_date, "start_at": shift["start_at"],
                    "end_at": shift["end_at"], "start": format_clock(start), "end": format_clock(end), "minutes": need["minutes"],
                    "why": need["why"], "shift_id": placed["holder"].get("id"), "staffing_ok": not placed["short"],
                    "short_area_ids": placed["short"], "reason": _reason(need), "warning": _warning(placed["short"], area_names),
                    "text": _text(names.get(user_id) or "Jemand", need, shift, area_names, placed["short"]),
                })
    return sorted(out, key=lambda row: (order.get(row["event_day"], 99), row["start_at"], row["name"].casefold(), row["id"]))
