"""Prüfungen im Dienstplan (#2635): Besetzung je Bereich und die Hinweisliste - reine Rechnung ohne Datenbank.

Gesperrt ist nur eine Überschneidung bei einer Person (``overlap``, prüft ``services/duty_roster.py`` beim Speichern): zwei
Dienste oder zwei Pausen derselben Person zur selben Zeit. Eine Pause innerhalb eines Dienstes ist gewollt - sie unterbricht ihn.

Alles andere ist nur ein Hinweis (Vorgaben je Event in ``rules``, Fabian 30.11.2026):

- ``tournament_match`` / ``tournament_registration``: eigenes Turnierspiel bzw. Turnier-Anmeldung beim Event im Zeitfenster,
- ``no_break``: länger als ``max_block_minutes`` am Stück ohne Pause,
- ``break_short``: an einem Tag mehr als ``break_after_minutes`` Dienst, aber weniger als ``break_minutes`` Pause,
- ``rest``: weniger als ``rest_minutes`` Ruhe zwischen zwei Tagen,
- ``outside``: außerhalb der Zeiten des Event-Tags (Einlass bis Ende) oder an einem Tag, den das Event nicht mehr hat,
- ``understaffed``: ein Bereich unter der Mindestbesetzung.

Besetzung (``coverage``): je Bereich und Tag Abschnitte mit gleicher Zahl - wer im Dienst ist und nicht gerade Pause hat - samt
Mindest- und Wunschbesetzung. ``state``: ``short`` (unter Mindest), ``partial`` (unter Wunsch), ``ok``, ``over`` (mehr als gewünscht),
``free`` (ohne Vorgabe).
"""
from __future__ import annotations

from datetime import datetime

from services.date_text import as_utc, format_clock, format_date

DEFAULT_RULES = {
    "break_minutes": 30,
    "break_after_minutes": 360,
    "max_block_minutes": 360,
    "rest_minutes": 660,
    "grid_minutes": 15,
    # Aufbau- und Abbau-Tage vor bzw. nach dem Event (Review #2635, Fabian): je 0–3, Vorgabe 0.
    "setup_days": 0,
    "teardown_days": 0,
}
GRID_CHOICES = (5, 10, 15, 30, 60)
RULE_LIMITS = {
    "break_minutes": (0, 240),
    "break_after_minutes": (30, 24 * 60),
    "max_block_minutes": (30, 24 * 60),
    "rest_minutes": (0, 24 * 60),
}
DAY_LIMITS = {"setup_days": (0, 3), "teardown_days": (0, 3)}
# Die Namen der Vorgaben in Fehlermeldungen - wie die Felder im Web heißen.
RULE_LABELS = {
    "break_minutes": "Pause (Minuten)", "break_after_minutes": "Pause ab (Minuten Dienst am Tag)",
    "max_block_minutes": "Höchstens am Stück (Minuten)", "rest_minutes": "Ruhe zwischen zwei Tagen (Minuten)", "grid_minutes": "Raster",
    "setup_days": "Aufbau-Tage vor dem Event", "teardown_days": "Abbau-Tage nach dem Event",
}
EXTRA_DAY_KINDS = ("setup", "teardown")
# Die Art eines Tages in Hinweisen („liegt jetzt auf einem Aufbau-Tag statt auf einem Event-Tag“).
DAY_KIND_WORDS = {"event": "Event-Tag", "setup": "Aufbau-Tag", "teardown": "Abbau-Tag"}
WARN = "warn"
INFO = "info"


def rules_of(roster: dict | None) -> dict:
    stored = (roster or {}).get("rules") or {}
    return {key: int(stored.get(key, default)) if isinstance(stored.get(key, default), (int, float)) else default
            for key, default in DEFAULT_RULES.items()}


def _hours(minutes_value: int) -> str:
    """Eine Dauer in Worten wie im Web (``formatDuration``, #1304): „6 Std.“, „6 Std. 30 Min.“, „45 Min.“."""
    hours, rest = divmod(max(int(minutes_value), 0), 60)
    if not hours:
        return f"{rest} Min."
    return f"{hours} Std. {rest} Min." if rest else f"{hours} Std."


def _sentence(text: str) -> str:
    """Ein Satz mit genau einem Punkt am Ende - auch nach „6 Std.“ (sonst stünde „6 Std..“ da)."""
    return text if text.endswith(".") else f"{text}."


def _range(start: datetime, end: datetime) -> str:
    """„Sa 14. März · 10:00–14:00“ - ohne „heute“, weil die Liste später gelesen wird."""
    return f"{format_date(start, relative=False)} · {format_clock(start)}–{format_clock(end)}"


def _span(item: dict) -> tuple[datetime, datetime] | None:
    start, end = as_utc(item.get("start_at")), as_utc(item.get("end_at"))
    return (start, end) if start and end and end > start else None


def overlaps(first: tuple[datetime, datetime], second: tuple[datetime, datetime]) -> bool:
    """Echte Überschneidung - aneinander anschließen (bis 14:00, ab 14:00) ist keine."""
    return first[0] < second[1] and second[0] < first[1]


def conflict(shift: dict, others: list[dict]) -> dict | None:
    """Die Sperre: ein anderer Dienst (bzw. eine andere Pause) derselben Person zur selben Zeit."""
    span = _span(shift)
    if not span:
        return None
    for other in others:
        if other.get("id") == shift.get("id") or other.get("removed") or other.get("user_id") != shift.get("user_id"):
            continue
        if other.get("kind", "duty") != shift.get("kind", "duty"):
            continue
        other_span = _span(other)
        if other_span and overlaps(span, other_span):
            return other
    return None


def _union(spans: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    merged: list[list[datetime]] = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return [(start, end) for start, end in merged]


def _subtract(spans: list[tuple[datetime, datetime]], holes: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    rest = list(spans)
    for hole_start, hole_end in _union(holes):
        next_rest = []
        for start, end in rest:
            if hole_end <= start or hole_start >= end:
                next_rest.append((start, end))
                continue
            if start < hole_start:
                next_rest.append((start, hole_start))
            if hole_end < end:
                next_rest.append((hole_end, end))
        rest = next_rest
    return rest


def _length(spans) -> int:
    return int(sum((end - start).total_seconds() for start, end in spans) // 60)


def coverage(areas: list[dict], shifts: list[dict], days: list[dict]) -> dict[str, dict[str, list[dict]]]:
    """Je Bereich und Event-Tag die Abschnitte der Besetzung (siehe oben). Pausen gelten für die Person, egal in welchem Bereich."""
    breaks: dict[str, list[tuple[datetime, datetime]]] = {}
    for shift in shifts:
        span = _span(shift)
        if span and shift.get("kind") == "break":
            breaks.setdefault(shift.get("user_id"), []).append(span)
    day_dates = [day["date"] for day in days]
    out: dict[str, dict[str, list[dict]]] = {}
    for area in areas:
        per_day: dict[str, list[dict]] = {}
        dates = sorted(set(day_dates) | {s.get("event_day") for s in shifts if s.get("area_id") == area["id"] and s.get("event_day")}
                       | {w.get("event_day") for w in area.get("staffing") or [] if w.get("event_day")})
        for day_date in dates:
            duties = [(shift.get("user_id"), _span(shift)) for shift in shifts
                      if shift.get("kind", "duty") == "duty" and shift.get("area_id") == area["id"] and shift.get("event_day") == day_date and _span(shift)]
            windows = [(w, _span(w)) for w in area.get("staffing") or [] if w.get("event_day") == day_date and _span(w)]
            points: set[datetime] = set()
            for _user, (start, end) in duties:
                points.update((start, end))
            for _window, (start, end) in windows:
                points.update((start, end))
            people = {user for user, _span_value in duties}
            for user in people:
                for start, end in breaks.get(user, []):
                    points.update((start, end))
            ordered = sorted(points)
            segments: list[dict] = []
            for start, end in zip(ordered, ordered[1:]):
                present = {user for user, (a, b) in duties if a <= start and b >= end}
                present = {user for user in present if not any(a <= start and b >= end for a, b in breaks.get(user, []))}
                covering = [window for window, (a, b) in windows if a <= start and b >= end]
                need = max((int(window.get("min") or 0) for window in covering), default=0)
                want = max((int(window.get("want") or 0) for window in covering), default=0)
                if not present and not covering:
                    continue
                count = len(present)
                state = "free" if not covering else "short" if count < need else "over" if want and count > want else (
                    "partial" if count < want else "ok")
                if segments and segments[-1]["_end"] == start and (segments[-1]["count"], segments[-1]["min"], segments[-1]["want"]) == (count, need, want):
                    segments[-1]["_end"] = end
                    continue
                segments.append({"_start": start, "_end": end, "count": count, "min": need, "want": want, "state": state,
                                 "staffed": bool(covering)})
            if segments:
                per_day[day_date] = [{"start_at": row["_start"].isoformat(), "end_at": row["_end"].isoformat(), "count": row["count"],
                                      "min": row["min"], "want": row["want"], "state": row["state"], "staffed": row["staffed"]}
                                     for row in segments]
        out[area["id"]] = per_day
    return out


def _event_windows(days: list[dict]) -> dict[str, tuple[datetime | None, datetime | None]]:
    """Je Event-Tag das Zeitfenster, in dem Dienst „innerhalb“ ist: Einlass bzw. Beginn bis Ende. Schließt ein Tag nahtlos an den
    vorigen an (ein Event über mehrere Tage ohne eigene Tage: Fr 18:00 – So 16:00), gilt das ganze Stück - ein Nachtdienst am ersten
    Tag liegt dann nicht „außerhalb“. Aufbau- und Abbau-Tage zählen nicht."""
    blocks: list[list] = []
    for day in days:
        if day.get("kind") in EXTRA_DAY_KINDS:
            continue
        opens = min(filter(None, (as_utc(day.get("door_at")), as_utc(day.get("start_at")))), default=None)
        closes = as_utc(day.get("end_at"))
        if blocks and blocks[-1][1] is not None and opens is not None and opens <= blocks[-1][1]:
            blocks[-1][1] = closes if closes is None or closes > blocks[-1][1] else blocks[-1][1]
            blocks[-1][2].append(day["date"])
        else:
            blocks.append([opens, closes, [day["date"]]])
    return {date: (opens, closes) for opens, closes, dates in blocks for date in dates}


def _hint(code: str, level: str, text: str, **extra) -> dict:
    return {"code": code, "level": level, "text": text, **{key: value for key, value in extra.items() if value is not None}}


def evaluate(*, days: list[dict], rules: dict, areas: list[dict], shifts: list[dict], names: dict[str, str],
             tournaments: dict[str, list[dict]] | None = None, covered: dict | None = None) -> list[dict]:
    """Die Hinweisliste - nie eine Sperre. ``shifts`` ohne entfernte; ``covered`` ist ``coverage(...)`` (sonst hier gerechnet)."""
    tournaments = tournaments or {}
    area_names = {area["id"]: area.get("name") or "Bereich" for area in areas}
    day_by_date = {day["date"]: day for day in days}
    order = {day["date"]: index for index, day in enumerate(days)}
    hints: list[dict] = []
    by_user: dict[str, list[dict]] = {}
    for shift in shifts:
        if _span(shift):
            by_user.setdefault(shift.get("user_id"), []).append(shift)

    windows = _event_windows(days)
    for user_id, own in sorted(by_user.items(), key=lambda item: (names.get(item[0]) or "").casefold()):
        name = names.get(user_id) or "Jemand"
        duties = [s for s in own if s.get("kind", "duty") == "duty"]
        pauses = [_span(s) for s in own if s.get("kind") == "break"]
        # Außerhalb der Tageszeiten und eigene Turniere - je Dienst.
        for shift in sorted(duties, key=lambda s: s["start_at"]):
            span = _span(shift)
            day = day_by_date.get(shift.get("event_day"))
            where = area_names.get(shift.get("area_id"), "Bereich")
            # Verschoben (Review #2635): Der Tag des Dienstes ist jetzt ein anderer (z. B. der alte Event-Tag ist der Aufbau-Tag) -
            # sonst kämen Helfer am falschen Tag. Bis die Leitung den Dienst speichert oder „Geprüft“ sagt.
            was, now_kind = shift.get("day_kind"), (day or {}).get("kind") or "event"
            if day and was and was != now_kind:
                hints.append(_hint("day_changed", WARN, _sentence(
                    f"{name}: Dienst {_range(*span)} ({where}) liegt jetzt auf einem {DAY_KIND_WORDS.get(now_kind, 'anderen Tag')} statt auf "
                    f"einem {DAY_KIND_WORDS.get(was, 'anderen Tag')} – das Event wurde verschoben. Bitte prüfen und den Dienst speichern"),
                    user_id=user_id, shift_ids=[shift["id"]], event_day=shift.get("event_day")))
            if not day:
                # Mit Schicht (#2718): Er zieht bei neuen Schicht-Zeiten nicht mit, bis er auf einem Tag im Plan liegt.
                how = " Den Dienst öffnen und einen Tag im Plan wählen – die Schicht geht mit." if shift.get("shift_id") else ""
                hints.append(_hint("outside", INFO, f"{name}: Dienst {_range(*span)} ({where}) liegt an einem Tag, den das Event nicht mehr hat.{how}",
                                   user_id=user_id, shift_ids=[shift["id"]], event_day=shift.get("event_day")))
            elif day.get("kind") in EXTRA_DAY_KINDS:
                pass  # Aufbau und Abbau haben keine Event-Zeiten - dort ist nichts „außerhalb“.
            else:
                opens, closes = windows.get(day["date"], (None, None))
                if (opens and span[0] < opens) or (closes and span[1] > closes):
                    hints.append(_hint("outside", INFO, f"{name}: Dienst {_range(*span)} ({where}) liegt außerhalb der Event-Zeiten "
                                                        f"({format_clock(opens)}–{format_clock(closes) if closes else 'offen'}).",
                                       user_id=user_id, shift_ids=[shift["id"]], event_day=shift.get("event_day")))
            for entry in tournaments.get(user_id, []):
                if not overlaps(span, (entry["start"], entry["end"])):
                    continue
                if entry["kind"] == "match":
                    text = (f"{name} spielt um {format_clock(entry['start'])} im Turnier „{entry['title']}“ – "
                            f"Dienst {_range(*span)} ({where}).")
                    hints.append(_hint("tournament_match", WARN, text, user_id=user_id, shift_ids=[shift["id"]], event_day=shift.get("event_day")))
                else:
                    text = (f"{name} ist beim Turnier „{entry['title']}“ angemeldet ({_range(entry['start'], entry['end'])}) – "
                            f"Dienst {_range(*span)} ({where}).")
                    hints.append(_hint("tournament_registration", INFO, text, user_id=user_id, shift_ids=[shift["id"]],
                                       event_day=shift.get("event_day")))
        # Am Stück ohne Pause: alle Dienste der Person zusammen, Pausen unterbrechen.
        work = _subtract(_union([_span(s) for s in duties]), pauses)
        long_days: set[str] = set()
        for start, end in work:
            length = _length([(start, end)])
            if length > rules["max_block_minutes"]:
                ids = [s["id"] for s in duties if overlaps(_span(s), (start, end))]
                day_of = next((s.get("event_day") for s in duties if s["id"] in ids), None)
                long_days.add(day_of)
                hints.append(_hint("no_break", WARN, _sentence(f"{name}: {_hours(length)} am Stück ohne Pause ({_range(start, end)}) – "
                                                               f"vorgesehen sind höchstens {_hours(rules['max_block_minutes'])}"),
                                   user_id=user_id, shift_ids=ids, event_day=day_of))
        # Pause je Tag: mehr als die Vorgabe Dienst, aber zu wenig Pause.
        per_day: dict[str, list[dict]] = {}
        for shift in own:
            per_day.setdefault(shift.get("event_day"), []).append(shift)
        for day_date, rows in per_day.items():
            day_duties = _union([_span(s) for s in rows if s.get("kind", "duty") == "duty"])
            if not day_duties:
                continue
            day_breaks = [_span(s) for s in rows if s.get("kind") == "break"]
            worked = _length(_subtract(day_duties, day_breaks))
            # Pause ist alles zwischen dem ersten Beginn und dem letzten Ende, in dem die Person nicht arbeitet: Pausenblöcke und die
            # Lücke zwischen zwei Diensten (08–12 und 13–17 hat eine Stunde Pause).
            rested = _length([(day_duties[0][0], day_duties[-1][1])]) - worked
            if worked > rules["break_after_minutes"] and rested < rules["break_minutes"] and day_date not in long_days:
                label = format_date(day_duties[0][0], relative=False)
                hints.append(_hint("break_short", WARN, _sentence(f"{name}: am {label} {_hours(worked)} Dienst und {_hours(rested) if rested else 'keine'} "
                                                                  f"Pause – vorgesehen sind {_hours(rules['break_minutes'])} ab "
                                                                  f"{_hours(rules['break_after_minutes'])}"),
                                   user_id=user_id, event_day=day_date,
                                   shift_ids=[s["id"] for s in rows if s.get("kind", "duty") == "duty"]))
        # Ruhezeit zwischen zwei Tagen mit Dienst - über alle Tage des Plans, auch Aufbau und Abbau (Review #2635).
        dated = sorted((order[d], d) for d in per_day if d in order)
        for (_index, first_day), (_next_index, second_day) in zip(dated, dated[1:]):
            first = _union([_span(s) for s in per_day[first_day] if s.get("kind", "duty") == "duty"])
            second = _union([_span(s) for s in per_day[second_day] if s.get("kind", "duty") == "duty"])
            if not first or not second:
                continue
            gap = int((second[0][0] - first[-1][1]).total_seconds() // 60)
            if gap < rules["rest_minutes"]:
                hints.append(_hint("rest", WARN, _sentence(f"{name}: nur {_hours(max(gap, 0))} Ruhe zwischen {format_clock(first[-1][1])} und "
                                                           f"{_range(second[0][0], second[0][1])} – vorgesehen sind {_hours(rules['rest_minutes'])}"),
                                   user_id=user_id, event_day=second_day,
                                   shift_ids=[s["id"] for s in per_day[first_day] + per_day[second_day] if s.get("kind", "duty") == "duty"]))
    # Bereiche unter der Mindestbesetzung.
    covered = covered if covered is not None else coverage(areas, shifts, days)
    for area in areas:
        for day_date, segments in sorted((covered.get(area["id"]) or {}).items()):
            for segment in segments:
                if segment["state"] != "short":
                    continue
                start, end = as_utc(segment["start_at"]), as_utc(segment["end_at"])
                text = (f"{area_names[area['id']]}: {_range(start, end)} nicht besetzt – gebraucht {segment['min']}." if not segment["count"]
                        else f"{area_names[area['id']]}: {_range(start, end)} nur {segment['count']} von {segment['min']} besetzt.")
                hints.append(_hint("understaffed", WARN, text, area_id=area["id"], event_day=day_date))
    level_order = {WARN: 0, INFO: 1}
    return sorted(hints, key=lambda hint: (level_order.get(hint["level"], 2), order.get(hint.get("event_day"), 99), hint["text"].casefold()))


def vacated_hint(line: str, event_day: str | None) -> dict:
    """Ein veröffentlichter Dienst ist frei geworden, weil das Konto gelöscht wurde - die Lücke braucht jemanden."""
    return _hint("vacated", WARN, _sentence(f"Frei geworden (Konto gelöscht): {line} – bitte neu besetzen, mit „Änderungen "
                                            "veröffentlichen“ verschwindet der Block"), event_day=event_day)


def reinstated_hint(recipients: int, when: str) -> dict:
    """Die Absage ist zurückgenommen: die Eingeteilten haben „Event findet doch statt – dein Dienst gilt wieder“ bekommen."""
    who = "1 Eingeteilte Person hat" if recipients == 1 else f"{recipients} Eingeteilte haben"
    stamp = as_utc(when)
    at = f" ({format_date(stamp, relative=False)} · {format_clock(stamp)})" if stamp else ""
    return _hint("reinstated", INFO, f"Absage zurückgenommen{at}: {who} „Event findet doch statt – dein Dienst gilt wieder“ "
                                     "bekommen. Mit „Geprüft“ ist der Hinweis erledigt.", recipients=recipients)


def shift_hint_codes(hints: list[dict]) -> dict[str, list[str]]:
    """Je Dienst die Hinweise - fürs Raster (kleiner Punkt am Block)."""
    out: dict[str, list[str]] = {}
    for hint in hints:
        for shift_id in hint.get("shift_ids") or []:
            codes = out.setdefault(shift_id, [])
            if hint["code"] not in codes:
                codes.append(hint["code"])
    return out
