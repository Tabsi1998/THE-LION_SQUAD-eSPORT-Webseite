"""Dienstplan für Helfer (#2635, Stufe 4, Teil 1): „Geleistet“ bzw. „nicht erschienen“ und die Stunden je Dienst.

Nach dem Beginn eines Dienstes hält die Leitung fest, was wirklich war - am Block in ``duty_shifts``:

- ``done_state``: ``done`` (geleistet) oder ``no_show`` (nicht erschienen); ``None`` heißt offen.
- ``done_minutes``: die geleisteten Minuten. Vorgabe ist die Dauer des Dienstes ohne die eigenen Pausen darin; die Leitung kann
  sie anpassen (später gekommen, länger geblieben). Bei „nicht erschienen“ immer 0.
- ``done_at`` / ``done_by``: wann und wer (Kennung).

Erfassen geht nur für Dienste (keine Pausen) eines Plans, der schon veröffentlicht war, und erst ab Beginn des Dienstes. Es ist
keine Änderung am Plan: Die Fassung (``version``) bleibt, niemand wird benachrichtigt, die Sperre des Events gilt trotzdem. Ein
erfasster Dienst lässt sich nicht mehr verschieben, umteilen oder entfernen (``locked_reason``) - erst zurücksetzen. Neue Schicht-
oder Bereichszeiten ziehen ihn nicht mit. Nach einer Kontolöschung bleibt er ohne Kennung stehen und zählt unter „Gelöschtes Konto“.

Die Übergabe ins Vereinsmodul (Teilnahme ``shift`` mit Stunden, Teil 2) liest genau diese Felder:
``services/dolibarr_participations.py`` (``_duty_entries``). „Mein Dienst“ zeigt den Stand am eigenen Block.
"""
from __future__ import annotations

from datetime import datetime

from models import now_utc
from services import duty_checks, duty_time
from services.date_text import as_utc

STATES = ("done", "no_show")
# So viele, wie ein Plan Blöcke haben darf (``duty_roster.SHIFT_MAX``) - „Alle offenen als geleistet“ geht in einem Schritt.
MARK_MAX = 3000
GONE_NAME = "Gelöschtes Konto"
GONE_LOCKED = ("Dieser Dienst gehört zu einem gelöschten Konto und ist nur noch lesbar. Er lässt sich nur noch entfernen – dann "
               "fallen seine Stunden weg.")
MINUTES_MAX = 24 * 60
LOCKED = "Dieser Dienst ist schon als geleistet bzw. nicht erschienen erfasst. Erst unter „Geleistet“ zurücksetzen, dann ändern."


class DoneError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def break_minutes(shift: dict, shifts: list[dict]) -> int:
    """Die Minuten eigener Pausen innerhalb des Dienstes - auch in einem anderen Bereich, nur der überlappende Teil."""
    span = duty_checks._span(shift)
    if not span:
        return 0
    total = 0
    for row in shifts:
        if row.get("kind") != "break" or row.get("removed") or row.get("user_id") != shift.get("user_id"):
            continue
        other = duty_checks._span(row)
        if not other:
            continue
        start, end = max(span[0], other[0]), min(span[1], other[1])
        if end > start:
            total += int((end - start).total_seconds() // 60)
    return total


def planned_minutes(shift: dict, shifts: list[dict]) -> int:
    """Die Vorgabe für „geleistet“: Dauer des Dienstes ohne die eigenen Pausen darin."""
    return max(0, duty_time.minutes(shift.get("start_at"), shift.get("end_at")) - break_minutes(shift, shifts))


def can_mark(shift: dict, roster: dict, now: datetime) -> bool:
    """Erfassbar: ein Dienst (keine Pause) mit Person, nicht entfernt, Plan schon veröffentlicht und der Dienst hat begonnen."""
    if shift.get("kind", "duty") != "duty" or shift.get("removed") or not shift.get("user_id"):
        return False
    if roster.get("published_version") is None:
        return False
    start = as_utc(shift.get("start_at"))
    return bool(start and start <= now)


def is_gone(shift: dict | None) -> bool:
    """Erfasster Dienst eines gelöschten Kontos (QA #2843): nur noch lesbar - er lässt sich weder ändern noch zurücksetzen, nur
    entfernen (dann fallen seine Stunden weg)."""
    return bool(shift and shift.get("done_state") and not shift.get("user_id"))


def locked_reason(shift: dict | None) -> str | None:
    """Ein erfasster Dienst bleibt, wie er ist - verschieben oder umteilen erst nach dem Zurücksetzen. Der Dienst eines gelöschten
    Kontos lässt sich gar nicht mehr ändern; entfernen geht (``duty_roster.delete_shift``)."""
    if is_gone(shift):
        return GONE_LOCKED
    return LOCKED if shift and shift.get("done_state") else None


def shift_fields(shift: dict, shifts: list[dict], roster: dict, now: datetime) -> dict:
    """Was die Seite der Leitung je Block braucht."""
    if shift.get("kind", "duty") != "duty":
        return {}
    return {"done_state": shift.get("done_state"), "done_minutes": shift.get("done_minutes"),
            "planned_minutes": planned_minutes(shift, shifts), "can_mark": can_mark(shift, roster, now), "gone": is_gone(shift)}


def summary(shifts: list[dict], roster: dict, names: dict[str, str], now: datetime) -> dict:
    """Je Person: geleistete Dienste und Minuten, „nicht erschienen“; dazu offen (begonnen, noch nicht erfasst) und gesamt."""
    people: dict[str, dict] = {}
    open_count = 0
    for shift in shifts:
        if shift.get("kind", "duty") != "duty" or shift.get("removed"):
            continue
        state = shift.get("done_state")
        if not state:
            if can_mark(shift, roster, now):
                open_count += 1
            continue
        # Ohne Kennung (Konto gelöscht) zählen die Stunden gesammelt unter „Gelöschtes Konto“.
        user_id = shift.get("user_id")
        row = people.setdefault(user_id, {"user_id": user_id, "name": (names.get(user_id) or "Unbekannt") if user_id else GONE_NAME,
                                          "done": 0, "no_show": 0, "minutes": 0})
        if state == "done":
            row["done"] += 1
            row["minutes"] += int(shift.get("done_minutes") or 0)
        else:
            row["no_show"] += 1
    rows = sorted(people.values(), key=lambda row: (row["user_id"] is None, row["name"].casefold(), row["user_id"] or ""))
    return {"open": open_count, "minutes": sum(row["minutes"] for row in rows), "done": sum(row["done"] for row in rows),
            "no_show": sum(row["no_show"] for row in rows), "people": rows}


def resolve(rows: list[dict], shifts: list[dict], roster: dict, now: datetime | None = None) -> list[tuple[str, dict]]:
    """Die Eingabe geprüft: je Block die neuen Felder (``$set``). Ein ungültiger Block heißt: nichts wird gespeichert."""
    if not rows:
        raise DoneError(400, "Bitte mindestens einen Dienst wählen.")
    if len(rows) > MARK_MAX:
        raise DoneError(400, f"Höchstens {MARK_MAX} Dienste auf einmal.")
    current = now or now_utc()
    by_id = {shift["id"]: shift for shift in shifts}
    seen: set[str] = set()
    out: list[tuple[str, dict]] = []
    for row in rows:
        shift_id = row.get("shift_id")
        if shift_id in seen:
            raise DoneError(400, "Ein Dienst ist doppelt in der Auswahl.")
        seen.add(shift_id)
        shift = by_id.get(shift_id)
        if not shift or shift.get("removed"):
            raise DoneError(404, "Diesen Dienst gibt es nicht (mehr). Bitte neu laden.")
        if roster.get("published_version") is None:
            raise DoneError(409, "Erfassen geht erst, wenn der Plan veröffentlicht ist.")
        if is_gone(shift):
            raise DoneError(409, GONE_LOCKED)
        if not can_mark(shift, roster, current):
            raise DoneError(409, "Erfassen geht nur bei Diensten, die schon begonnen haben – nicht bei Pausen.")
        state = row.get("state")
        if state is None:
            out.append((shift_id, {"done_state": None, "done_minutes": None, "done_at": None, "done_by": None}))
            continue
        if state not in STATES:
            raise DoneError(400, "Unbekannter Stand – geleistet oder nicht erschienen.")
        if state == "no_show":
            minutes = 0
        elif row.get("minutes") is None:
            minutes = planned_minutes(shift, shifts)
        else:
            minutes = int(row["minutes"])
            if not 1 <= minutes <= MINUTES_MAX:
                raise DoneError(400, f"Die Minuten gehen von 1 bis {MINUTES_MAX}.")
        out.append((shift_id, {"done_state": state, "done_minutes": minutes}))
    return out
