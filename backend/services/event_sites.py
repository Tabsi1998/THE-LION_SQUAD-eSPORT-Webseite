"""Standorte mit Plänen A/B/C (#2636): Ein Event hat einen oder mehrere Standorte (``locations[]``, #203), jeder ist
**fix** oder hat **Pläne** (Ausweichorte), über die abgestimmt wird. Die Leitung sagt Pläne oder ganze Standorte ab,
legt einen Plan fest - und die Zeit des Events rückt nach.

Hier steht nur das Modell: prüfen, Zustand beim Speichern behalten, was gerade gilt, welche Zeit daraus folgt und wie
Seite und Verwaltung es sehen. Kein Versand, keine Sperre - das tun ``event_site_actions`` (Absagen, Festlegen) und
``event_polls`` (Abstimmen). So bleibt das Modul ein Blatt: Anmeldung, Abstimmung und Einfrieren lesen es, ohne einen
Import-Kreis zu schließen.

**Daten** im Standort (kein neues Dokument, keine Migration - ein Event ohne diese Felder ist eines mit festen,
stattfindenden Standorten):

- ``plans``: 2 bis 5 Pläne in fester Reihenfolge (A, B, C …), je ``key``, ``name``, ``address``, ``postal_code``,
  ``city``, ``country``, ``note`` und optional eigene Zeiten (``start_date``, ``end_date``, ``door_time``). Dazu der
  Zustand ``status`` (``open`` | ``cancelled``), ``cancel_reason`` und ``cancelled_at``. Leer = fixer Standort.
- ``plan_used_keys``: alle je vergebenen Schlüssel des Standorts - nie wiederverwendet (wie #2613).
- ``chosen_plan`` / ``chosen_by`` (``lead`` | ``poll``) / ``chosen_at``: der festgelegte Plan.
- ``status`` (``active`` | ``cancelled``), ``cancel_reason``, ``cancelled_at``: der Standort selbst.

Am Event: ``site_round`` zählt jede Änderung am Zustand (bedingtes Schreiben, Schlüssel für genau eine Nachricht je
Änderung) und ``planned_times`` hält die ursprünglich geplanten Zeiten, solange die Zeit abgeleitet ist.

**Was gilt**: Je Standort der festgelegte Plan, sonst der erste offene (wie Plan A bei #2613) - dann noch „offen“.
**Die Zeit** (``derived_updates``, die eine Stelle): Ist ein Standort abgesagt oder hat der geltende Plan eigene Zeiten,
leiten sich Beginn (frühester), Ende (spätestes) und Einlass (des ersten Standorts) aus den stattfindenden Standorten
ab und stehen in ``start_date``/``end_date``/``door_time`` - dort lesen Seite, Kalender, ICS, Countdown, Erinnerungen,
TV, Mails und die App. Ein Standort ohne eigene Zeit hat die geplante Zeit des Events. Ist nichts mehr abgeleitet,
kehren die geplanten Zeiten zurück. Mehrtägige Events (#884) bestimmen ihre Zeit weiter über die Tage.
**Der Ort**: Der erste stattfindende Standort mit seinem geltenden Plan steht in den bisherigen Ortsfeldern.

Alte Events mit Event-weiten ``place_plans`` (#2613) laufen unverändert über ``event_place_plans`` weiter.
"""
from __future__ import annotations

import re
from copy import deepcopy
from datetime import datetime

from models import now_utc
from services.date_text import as_vienna, format_moment
from services.event_days import is_multi_day
from services.event_locations import ADDRESS_FIELDS, address_line, event_locations, map_query

MAX_PLANS = 5
MIN_PLANS = 2
TIME_FIELDS = ("start_date", "end_date", "door_time")
PLAN_TEXT = {"name": 120, "address": 120, "postal_code": 20, "city": 120, "country": 120, "note": 300}
REASON_MAX = 300
MESSAGE_MAX = 1000
KEY = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
ACTIVE, CANCELLED = "active", "cancelled"
OPEN = "open"
BY_LEAD, BY_POLL = "lead", "poll"
# Wer einen Standort abgesagt hat: die Leitung selbst oder der Wegfall aller Pläne (nur dann holt „Absage zurücknehmen“ beim
# Plan ihn zurück).
BY_PLANS = "plans"
# Den Zustand setzt nie die Maske - nur Absagen, Festlegen und die Abstimmung. Beim Speichern bleibt er aus der Datenbank.
SITE_STATE = ("status", "cancel_reason", "cancelled_at", "cancelled_by", "chosen_plan", "chosen_by", "chosen_at")
PLAN_STATE = ("status", "cancel_reason", "cancelled_at")


class SiteError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


# ---------------------------------------------------------------- Kleinteile

def letter(index: int) -> str:
    return chr(ord("A") + index)


def plan_label(index: int) -> str:
    return f"Plan {letter(index)}"


def key_for(number: int) -> str:
    return f"plan-{chr(ord('a') + number)}" if number < 26 else f"plan-{number + 1}"


def _text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _time(value) -> str | None:
    if not value:
        return None
    return value.isoformat() if hasattr(value, "isoformat") else (str(value).strip() or None)


def _moment(value) -> datetime | None:
    return as_vienna(value) if value else None


def site_label(place: dict, index: int | None = None) -> str:
    """„Rodeln“ - ohne Namen „Standort 2“."""
    name = str(place.get("name") or "").strip()
    if name:
        return name
    number = (index if index is not None else int(place.get("order") or 0)) + 1
    return f"Standort {number}"


def stored_places(event: dict | None) -> list[dict]:
    places = (event or {}).get("locations")
    if not isinstance(places, list):
        return []
    return sorted((place for place in places if isinstance(place, dict)), key=lambda place: place.get("order", 0))


def plans_of(place: dict) -> list[dict]:
    plans = place.get("plans")
    return [plan for plan in plans if isinstance(plan, dict) and plan.get("key")] if isinstance(plans, list) else []


def is_active(place: dict) -> bool:
    return place.get("status") != CANCELLED


def plan_open(plan: dict) -> bool:
    return plan.get("status") != CANCELLED


def open_plans(place: dict) -> list[dict]:
    return [plan for plan in plans_of(place) if plan_open(plan)]


def find_place(event: dict, key: str) -> dict | None:
    return next((place for place in stored_places(event) if place.get("key") == key), None)


def uses_sites(event: dict | None) -> bool:
    """Hat das Event Standorte mit Plänen oder einen abgesagten Standort? Nur dann rechnet dieses Modul mit."""
    return any(plans_of(place) or not is_active(place) for place in stored_places(event))


def current_plan(place: dict) -> tuple[dict | None, bool]:
    """Der Plan, der gerade gilt, und ob er festgelegt ist. Festgelegt (Leitung oder Abstimmung) - sonst der erste
    offene, noch nicht entschieden. Ohne Pläne: keiner."""
    plans = plans_of(place)
    if not plans:
        return None, True
    chosen = place.get("chosen_plan")
    for plan in plans:
        if plan["key"] == chosen and plan_open(plan):
            return plan, True
    still = [plan for plan in plans if plan_open(plan)]
    return (still[0] if still else None), False


def effective_place(place: dict) -> dict:
    """Wo der Standort gerade ist: mit Plänen der geltende Plan (Name, Adresse, Hinweis), sonst der Standort selbst."""
    plan, _ = current_plan(place)
    source = plan or place
    out = {"name": str(source.get("name") or "").strip()}
    for field in ADDRESS_FIELDS:
        out[field] = str(source.get(field) or "").strip()
    return out


def planned_times(event: dict) -> dict:
    """Die geplante Zeit des Events - solange abgeleitet ist, die gemerkte, sonst die gespeicherte."""
    base = event.get("planned_times")
    if isinstance(base, dict):
        return {field: base.get(field) for field in TIME_FIELDS}
    return {field: event.get(field) for field in TIME_FIELDS}


def site_times(place: dict, base: dict) -> dict:
    """Beginn, Ende und Einlass eines Standorts: eigene Zeit des geltenden Plans, sonst die des Standorts, sonst die
    geplante des Events. Den Einlass des Events bekommt nur ein Standort, der auch zur geplanten Zeit beginnt."""
    plan, _ = current_plan(place)
    plan = plan or {}
    own_start = plan.get("start_date") or place.get("start_date")
    if plan.get("start_date"):
        # Ein Plan mit eigener Zeit hat nur seinen eigenen Einlass - der des Standorts gehört zu dessen Beginn.
        door = plan.get("door_time")
    else:
        door = place.get("door_time") or (None if own_start else base.get("door_time"))
    return {
        "start_date": own_start or base.get("start_date"),
        "end_date": plan.get("end_date") or place.get("end_date") or base.get("end_date"),
        "door_time": door,
        "own_time": bool(plan.get("start_date") or plan.get("end_date") or place.get("start_date") or place.get("end_date")),
    }


def _plan_has_time(place: dict) -> bool:
    plan, _ = current_plan(place)
    return bool(plan and any(plan.get(field) for field in TIME_FIELDS))


# ---------------------------------------------------------------- Prüfen und Speichern

def normalize_plans(raw_list, *, label: str, current: set[str], used: set[str]) -> list[dict]:
    """Die Pläne eines Standorts aus der Maske: leer heißt fix. Schlüssel nie wiederverwenden (wie #2613)."""
    if raw_list in (None, []):
        return []
    if not isinstance(raw_list, list):
        raise SiteError(400, f"{label}: Die Pläne müssen eine Liste sein.")
    if len(raw_list) > MAX_PLANS:
        raise SiteError(400, f"{label}: höchstens {MAX_PLANS} Pläne (A bis {letter(MAX_PLANS - 1)}).")
    if len(raw_list) < MIN_PLANS:
        raise SiteError(400, f"{label}: Pläne brauchen mindestens zwei (Plan A und B) – sonst ist der Standort fix.")
    plans = []
    for index, raw in enumerate(raw_list):
        raw = raw if isinstance(raw, dict) else {}
        key = str(raw.get("key") or "").strip()
        if key and not KEY.match(key):
            raise SiteError(400, f"{label}, {plan_label(index)}: Schlüssel nur aus Kleinbuchstaben, Ziffern und Bindestrich.")
        if key and key not in current and key in used:
            raise SiteError(400, f"{label}, {plan_label(index)}: Der Schlüssel {key} war schon vergeben – ein neuer Plan bekommt einen neuen.")
        plan = {"key": key, **{field: _text(raw.get(field), limit) for field, limit in PLAN_TEXT.items()}}
        for field in TIME_FIELDS:
            plan[field] = _time(raw.get(field))
        if not (plan["name"] or address_line(plan)):
            raise SiteError(400, f"{label}, {plan_label(index)}: Name oder Adresse fehlt.")
        start, end = _moment(plan["start_date"]), _moment(plan["end_date"])
        if start and end and end <= start:
            raise SiteError(400, f"{label}, {plan_label(index)}: Das Ende liegt vor dem Beginn.")
        plans.append(plan)
    keys = [plan["key"] for plan in plans if plan["key"]]
    if len(set(keys)) != len(keys):
        raise SiteError(400, f"{label}: Zwei Pläne haben denselben Schlüssel – bitte die Seite neu laden.")
    taken = used | set(keys)
    number = 0
    for plan in plans:
        if plan["key"]:
            continue
        while key_for(number) in taken:
            number += 1
        plan["key"] = key_for(number)
        taken.add(plan["key"])
    return plans


def merge_on_save(places: list[dict], raw_places, existing: dict | None) -> list[dict]:
    """Beim Speichern der Standortliste: Pläne prüfen und den Zustand (abgesagt, festgelegt) aus der Datenbank behalten -
    die Maske setzt ihn nie. Ein festgelegter Plan lässt sich nicht entfernen; erst einen anderen festlegen."""
    raw_places = raw_places if isinstance(raw_places, list) else []
    before = {place.get("key"): place for place in stored_places(existing)}
    out = []
    for index, place in enumerate(places):
        raw = raw_places[index] if index < len(raw_places) and isinstance(raw_places[index], dict) else {}
        old = before.get(place["key"]) or {}
        label = site_label(place, index)
        old_plans = {plan["key"]: plan for plan in plans_of(old)}
        used = set(old.get("plan_used_keys") or []) | set(old_plans)
        plans = normalize_plans(raw.get("plans"), label=label, current=set(old_plans), used=used)
        for plan in plans:
            prior = old_plans.get(plan["key"]) or {}
            for field in PLAN_STATE:
                plan[field] = prior.get(field)
            plan["status"] = prior.get("status") or OPEN
        merged = dict(place)
        for field in SITE_STATE:
            if old.get(field) is not None:
                merged[field] = old.get(field)
        merged["status"] = old.get("status") or ACTIVE
        if plans:
            merged["plans"] = plans
            merged["plan_used_keys"] = sorted(used | {plan["key"] for plan in plans})
            chosen = merged.get("chosen_plan")
            if chosen and chosen not in {plan["key"] for plan in plans}:
                gone = next((plan_label(i) for i, plan in enumerate(plans_of(old)) if plan["key"] == chosen), "Der festgelegte Plan")
                raise SiteError(409, f"{label}: {gone} ist festgelegt – zuerst einen anderen Plan festlegen, dann entfernen.")
        else:
            merged["plans"] = []
            if used:
                merged["plan_used_keys"] = sorted(used)
            for field in ("chosen_plan", "chosen_by", "chosen_at"):
                merged.pop(field, None)
        # Ein Standort mit Plänen braucht keinen eigenen Ort - die Pläne sind es. Ohne Namen heißt er „Standort 1“.
        out.append(merged)
    # Ohne eigene Zeit hätte ein Standort beim Nachrücken die geplante Zeit des Events (P6, Review #2636): Bei mehreren
    # Standorten mit Plänen braucht darum jeder Standort einen eigenen Beginn.
    if len(out) > 1 and any(plans_of(place) for place in out):
        missing = [site_label(place, index) for index, place in enumerate(out) if not place.get("start_date")]
        if missing:
            raise SiteError(400, f"{missing[0]}: Bei mehreren Standorten mit Plänen braucht jeder Standort einen eigenen Beginn – "
                                 "sonst kann die Zeit des Events nicht nachrücken.")
    return out


def removed_plan_keys(existing: dict | None, places: list[dict]) -> dict[str, set[str]]:
    """Je Standort die Pläne, die das Speichern entfernt (und Standorte, die ganz wegfallen: alle ihre Pläne + ``*``)."""
    after = {place.get("key"): {plan["key"] for plan in plans_of(place)} for place in places}
    gone: dict[str, set[str]] = {}
    for place in stored_places(existing):
        keys = {plan["key"] for plan in plans_of(place)}
        if place.get("key") not in after:
            gone[place.get("key")] = keys | {"*"}
        elif keys - after[place.get("key")]:
            gone[place.get("key")] = keys - after[place.get("key")]
    return gone


# ---------------------------------------------------------------- Die eine Stelle für Zeit und Ort

def _earliest(rows: list[dict], field: str):
    dated = [(moment, row) for row in rows if (moment := _moment(row.get(field)))]
    return min(dated, key=lambda item: item[0])[1] if dated else None


def _latest(rows: list[dict], field: str):
    dated = [(moment, row) for row in rows if (moment := _moment(row.get(field)))]
    return max(dated, key=lambda item: item[0])[1] if dated else None


def derived_updates(event: dict) -> dict:
    """Was am Event aus den Standorten folgt: Ortsfelder (erster stattfindender Standort mit geltendem Plan) und - wenn
    ein Standort abgesagt ist oder der geltende Plan eigene Zeiten hat - Beginn, Ende und Einlass. Die geplante Zeit
    bleibt in ``planned_times``; gilt nichts Abgeleitetes mehr, kommt sie zurück (``planned_times`` leer)."""
    places = stored_places(event)
    if not places:
        return {}
    active = [place for place in places if is_active(place)]
    updates: dict = {}
    first = active[0] if active else places[0]
    where = effective_place(first)
    updates["location"] = where["name"]
    for field in ADDRESS_FIELDS:
        updates[field] = where[field]
    if is_multi_day(event):
        return updates
    base = planned_times(event)
    derive = any(not is_active(place) for place in places) or any(_plan_has_time(place) for place in active)
    if not derive or not active:
        if isinstance(event.get("planned_times"), dict):
            updates.update(base)
            updates["planned_times"] = None
        return updates
    rows = [site_times(place, base) for place in active]
    first_row = _earliest(rows, "start_date") or rows[0]
    last_row = _latest(rows, "end_date")
    updates["start_date"] = first_row.get("start_date")
    updates["end_date"] = (last_row or {}).get("end_date")
    updates["door_time"] = first_row.get("door_time")
    updates["planned_times"] = base
    return updates


def with_new_base(existing: dict, merged: dict, raw: dict) -> dict:
    """Ändert die Maske Beginn, Ende oder Einlass, während die Zeit abgeleitet ist, ist das die neue geplante Zeit."""
    base = existing.get("planned_times")
    if not isinstance(base, dict):
        return merged
    # Die Maske zeigt die geplante Zeit (P2, Review #2636): Verglichen wird nur mit ihr. Wer bewusst die Zeit als geplante
    # setzt, die gerade abgeleitet gilt, bekommt sie als geplante.
    changed = {field for field in TIME_FIELDS if field in raw and _moment(merged.get(field)) != _moment(base.get(field))}
    if not changed:
        return merged
    fresh = dict(base)
    for field in changed:
        fresh[field] = merged.get(field)
    return {**merged, "planned_times": fresh}


# ---------------------------------------------------------------- Zustand ändern (rein, ohne Datenbank)

def _plan_index(place: dict, plan_key: str) -> int:
    keys = [plan["key"] for plan in plans_of(place)]
    if plan_key not in keys:
        raise SiteError(404, f"Diesen Plan gibt es bei „{site_label(place)}“ nicht.")
    return keys.index(plan_key)


def next_best(place: dict, final: dict | None) -> str | None:
    """Der beste offene Plan nach dem eingefrorenen Ergebnis - „gewertet wird nur unter offenen Plänen“. Nur mit klarer
    Mehrheit (mindestens eine Stimme, kein Gleichstand), sonst ``None``: dann ist der Standort offen."""
    counts = (final or {}).get("counts") or {}
    rows = [(int(counts.get(plan["key"]) or 0), plan["key"]) for plan in open_plans(place)]
    best = max((count for count, _key in rows), default=0)
    leaders = [key for count, key in rows if count == best]
    return leaders[0] if best > 0 and len(leaders) == 1 else None


def apply_action(event: dict, action: str, location_key: str, plan_key: str | None = None, reason: str | None = None,
                 now: str | None = None, poll: dict | None = None) -> tuple[list[dict], dict]:
    """Eine Absage oder Festlegung auf die Standortliste anwenden - gibt die neue Liste und was passiert ist zurück
    (``dropped``: der Standort entfällt dadurch, ``reopened``: er findet wieder statt). Prüft die Regeln, schreibt nichts.

    ``poll``: die Abstimmung über die Pläne des Standorts. Ist sie eingefroren, gilt ihr Ergebnis weiter - fällt der
    gewählte Plan weg, der nächstbeste offene; findet der Standort wieder statt, ihr Sieger (``decided_by_poll``)."""
    now = now or now_utc().isoformat()
    places = deepcopy(stored_places(event))
    place = next((item for item in places if item.get("key") == location_key), None)
    if not place:
        raise SiteError(404, "Diesen Standort gibt es bei diesem Event nicht.")
    label = site_label(place)
    reason = _text(reason, REASON_MAX) or None
    others_active = [item for item in places if item is not place and is_active(item)]
    info = {"site": label, "dropped": False, "reopened": False, "plan_label": None, "plan_name": None,
            "decided_by_poll": None, "undecided": False}
    final = (poll or {}).get("final_result")
    plan: dict = {}
    index = -1
    if action in ("cancel_plan", "reopen_plan", "choose_plan"):
        if not plans_of(place):
            raise SiteError(409, f"„{label}“ ist ein fixer Standort ohne Pläne.")
        index = _plan_index(place, plan_key or "")
        plan = place["plans"][index]
        info.update(plan_label=plan_label(index), plan_name=plan.get("name") or address_line(plan))
        if not is_active(place) and action != "reopen_plan":
            raise SiteError(409, f"„{label}“ ist abgesagt – zuerst „findet doch statt“ wählen.")
    if action == "cancel_plan":
        if not plan_open(plan):
            raise SiteError(409, f"{plan_label(index)} ist schon abgesagt.")
        if not reason:
            raise SiteError(400, "Bitte einen Grund angeben – er steht in der Nachricht und auf der Event-Seite.")
        if len(open_plans(place)) == 1 and not others_active:
            raise SiteError(409, "Das ist der letzte Plan des letzten Standorts – dann bitte das ganze Event absagen.")
        plan.update(status=CANCELLED, cancel_reason=reason, cancelled_at=now)
        was_poll_choice = place.get("chosen_plan") == plan["key"] and place.get("chosen_by") == BY_POLL
        if place.get("chosen_plan") == plan["key"]:
            for field in ("chosen_plan", "chosen_by", "chosen_at"):
                place.pop(field, None)
            info["undecided"] = True
        if not open_plans(place):
            place.update(status=CANCELLED, cancel_reason=f"Alle Pläne abgesagt: {reason}", cancelled_at=now, cancelled_by=BY_PLANS)
            info["dropped"] = True
            info["undecided"] = False
        elif was_poll_choice and final:
            # Der abgestimmte Plan fällt weg: Es gilt der nächstbeste offene nach dem Ergebnis (Review #2636).
            fallback = next_best(place, final)
            if fallback:
                place.update(chosen_plan=fallback, chosen_by=BY_POLL, chosen_at=now)
                info["decided_by_poll"] = fallback
                info["undecided"] = False
    elif action == "reopen_plan":
        if plan_open(plan):
            raise SiteError(409, f"{plan_label(index)} ist nicht abgesagt.")
        plan.update(status=OPEN, cancel_reason=None, cancelled_at=None)
        if not is_active(place) and place.get("cancelled_by") == BY_PLANS:
            place.update(status=ACTIVE, cancel_reason=None, cancelled_at=None, cancelled_by=None)
            info["reopened"] = True
    elif action == "choose_plan":
        if not plan_open(plan):
            raise SiteError(409, f"{plan_label(index)} ist abgesagt – zuerst die Absage zurücknehmen.")
        if place.get("chosen_plan") == plan["key"]:
            raise SiteError(409, f"{plan_label(index)} ist schon festgelegt.")
        place.update(chosen_plan=plan["key"], chosen_by=BY_LEAD, chosen_at=now)
    elif action == "cancel_site":
        if not is_active(place):
            raise SiteError(409, f"„{label}“ ist schon abgesagt.")
        if not reason:
            raise SiteError(400, "Bitte einen Grund angeben – er steht in der Nachricht und auf der Event-Seite.")
        if not others_active:
            raise SiteError(409, "Das ist der letzte Standort – dann bitte das ganze Event absagen.")
        place.update(status=CANCELLED, cancel_reason=reason, cancelled_at=now, cancelled_by=BY_LEAD)
        info["dropped"] = True
    elif action == "reopen_site":
        if is_active(place):
            raise SiteError(409, f"„{label}“ findet schon statt.")
        if plans_of(place) and not open_plans(place):
            raise SiteError(409, f"Bei „{label}“ sind alle Pläne abgesagt – zuerst einen Plan wieder möglich machen.")
        place.update(status=ACTIVE, cancel_reason=None, cancelled_at=None, cancelled_by=None)
        info["reopened"] = True
    else:
        raise SiteError(400, "Unbekannte Aktion.")
    if info["reopened"] and plans_of(place) and not place.get("chosen_plan"):
        # Findet der Standort wieder statt (P3, Review #2636): Die Abstimmung ist beim Wegfall beendet worden - ihr Sieger gilt,
        # wenn er offen ist. Sonst bleibt der Standort offen, und die Leitung legt fest.
        winner = (final or {}).get("winner") if (final or {}).get("outcome") == "winner" else None
        plan = next((item for item in open_plans(place) if item["key"] == winner), None) if winner else None
        if plan:
            place.update(chosen_plan=plan["key"], chosen_by=BY_POLL, chosen_at=now)
            info["decided_by_poll"] = plan["key"]
        elif final:
            info["undecided"] = True
    return places, info


def poll_decision(event: dict, location_key: str, winner: str, now: str | None = None) -> list[dict] | None:
    """Die Abstimmung hat entschieden: ``winner`` wird der festgelegte Plan - nur, wenn die Leitung nicht schon einen
    festgelegt hat, der Standort stattfindet und der Plan offen ist. Sonst ``None`` (nichts zu tun)."""
    places = deepcopy(stored_places(event))
    place = next((item for item in places if item.get("key") == location_key), None)
    if not place or not is_active(place) or place.get("chosen_plan"):
        return None
    plan = next((item for item in plans_of(place) if item["key"] == winner), None)
    if not plan or not plan_open(plan):
        return None
    place.update(chosen_plan=winner, chosen_by=BY_POLL, chosen_at=now or now_utc().isoformat())
    return places


async def write_places(db, event: dict, places: list[dict], *, extra: dict | None = None, push: dict | None = None) -> dict | None:
    """Die neue Standortliste samt allem, was daraus folgt, bedingt schreiben: nur, wenn seit dem Lesen niemand den
    Zustand geändert hat (``site_round``). Gibt das Event so zurück, wie dieser Schritt es geschrieben hat (Runde =
    gelesene + 1) - nicht neu gelesen, sonst stünde dort schon ein späterer Schritt. ``None``, wenn jemand schneller war.
    ``push``: Einträge, die an Listen des Events angehängt werden (die Nachricht nach einer Abstimmung)."""
    merged = {**event, "locations": places}
    updates = {"locations": places, **derived_updates(merged), "updated_at": now_utc().isoformat(), **(extra or {})}
    change = {"$set": updates, "$inc": {"site_round": 1}}
    if push:
        change["$push"] = push
    result = await db.events.update_one({"id": event["id"], "site_round": event.get("site_round")}, change)
    if result.modified_count != 1:
        return None
    written = {**event, **updates, "site_round": int(event.get("site_round") or 0) + 1}
    # Dienstplan (#2635): rückt die Zeit des Events (Standort abgesagt, Plan mit eigener Zeit, Abstimmung entschieden), steht
    # „Dienstplan prüfen“ am Plan - wie beim Verschieben über die Maske.
    from services import duty_roster

    await duty_roster.note_schedule_change(db, event, written)
    return written


# Zeit und Ort des Events - ändert sich daran etwas, erfahren es die Angemeldeten.
WATCHED = ("start_date", "end_date", "door_time", "location", *ADDRESS_FIELDS)


def time_or_place_changed(before: dict, after: dict) -> bool:
    for field in WATCHED:
        if field in TIME_FIELDS:
            if _moment(before.get(field)) != _moment(after.get(field)):
                return True
        elif str(before.get(field) or "") != str(after.get(field) or ""):
            return True
    return False


def decision_message(event: dict, location_key: str, plan_key: str) -> str:
    """Der Text nach einer entschiedenen Abstimmung: „Abgestimmt: Rodeln findet als Plan C statt – Rodelbahn Kühtai,
    Kühtai, ab Do 31. Dezember · 15:00.“"""
    place = find_place(event, location_key) or {}
    plans = plans_of(place)
    index = next((i for i, plan in enumerate(plans) if plan["key"] == plan_key), 0)
    plan = plans[index] if plans else {}
    where = ", ".join(part for part in (plan.get("name"), address_line(plan)) if part)
    when = format_moment(site_times(place, planned_times(event))["start_date"])
    text = f"Abgestimmt: {site_label(place)} findet als {plan_label(index)} statt"
    text += f" – {where}" if where else ""
    text += f", ab {when}." if when else "."
    if plan.get("note"):
        text += f" Hinweis: {plan['note']}"
    return text


async def decide_from_poll(db, event_id: str, poll: dict) -> bool:
    """Nach dem Einfrieren einer Abstimmung über die Pläne eines Standorts (#2636): Ohne Eingriff der Leitung entscheidet
    sie - der Sieger wird festgelegt (``chosen_by: poll``), Ort und Zeit rücken nach. Ändert das Zeit oder Ort des Events,
    bekommen die Teilnehmer des Standorts eine Nachricht mit Standardtext (Review #2636): Sie steht mit der Entscheidung
    in ``site_notices`` und geht über ``event_site_actions.deliver_notices`` hinaus (dieses Modul verschickt nichts).
    Gleichstand oder keine Stimmen: offen, die Leitung legt fest."""
    final = poll.get("final_result") or {}
    key = poll.get("location_key")
    if not key or final.get("outcome") != "winner" or not final.get("winner"):
        return False
    for _attempt in range(3):
        event = await db.events.find_one({"id": event_id}, {"_id": 0})
        places = poll_decision(event or {}, key, final["winner"])
        if not event or places is None:
            return False
        after = {**event, "locations": places, **derived_updates({**event, "locations": places})}
        push = None
        if time_or_place_changed(event, after) and event.get("status") not in ("draft", "archived", "cancelled", "completed"):
            push = {"site_notices": {"round": int(event.get("site_round") or 0) + 1, "location_key": key, "plan_key": final["winner"],
                                     "sending_at": None,
                                     "title": f"{site_label(find_place(after, key) or {})}: abgestimmt",
                                     "message": decision_message(after, key, final["winner"]),
                                     "starts_at": after.get("start_date"), "created_at": now_utc().isoformat()}}
        if await write_places(db, event, places, push=push):
            return True
    return False


# ---------------------------------------------------------------- Ansicht

def _plan_view(plan: dict, index: int, current_key: str | None, chosen_key: str | None) -> dict:
    return {
        "key": plan["key"], "letter": letter(index), "label": plan_label(index), "index": index,
        **{field: plan.get(field) or "" for field in PLAN_TEXT},
        **{field: plan.get(field) for field in TIME_FIELDS},
        "own_time": any(plan.get(field) for field in TIME_FIELDS),
        "address_line": address_line(plan), "map_query": map_query(plan),
        "status": plan.get("status") or OPEN, "cancelled": not plan_open(plan), "cancel_reason": plan.get("cancel_reason") or "",
        "current": plan["key"] == current_key, "chosen": plan["key"] == chosen_key,
    }


def site_views(event: dict, *, polls: dict[str, str] | None = None) -> list[dict]:
    """Die Standorte als Ablauf für Seite, App und Verwaltung - jedes Feld der bisherigen Standortliste (#203) bleibt,
    dazu Zustand, Pläne und die Zeit, die gerade gilt. ``polls``: Standort → Kennung der Abstimmung über seine Pläne."""
    stored = stored_places(event)
    if not stored:
        # Ein Event ohne Liste: der eine Standort aus den bisherigen Feldern, wie bisher.
        return [{**place, "address_line": address_line(place), "map_query": map_query(place), "status": ACTIVE,
                 "cancelled": False, "cancel_reason": "", "label": site_label(place, 0), "has_plans": False, "plans": [],
                 "current_plan": None, "decided": True, "chosen_by": None, "poll_id": None}
                for place in event_locations(event)]
    base = planned_times(event)
    out = []
    for index, place in enumerate(stored):
        plan, decided = current_plan(place)
        where = effective_place(place)
        times = site_times(place, base)
        chosen = place.get("chosen_plan") if decided and plan else None
        view = {
            "key": place.get("key"), "name": place.get("name") or "", "label": site_label(place, index),
            "note": place.get("note") or "", "max_participants": place.get("max_participants"), "order": index,
            # Die Adresse, die gerade gilt (mit Plänen die des Plans) - so zeigen ältere App-Versionen den richtigen Ort.
            **{field: where[field] for field in ADDRESS_FIELDS},
            "start_date": times["start_date"], "end_date": times["end_date"], "door_time": times["door_time"],
            "own_time": times["own_time"],
            "address_line": address_line(where), "map_query": map_query(where), "place_name": where["name"],
            "status": place.get("status") or ACTIVE, "cancelled": not is_active(place),
            "cancel_reason": place.get("cancel_reason") or "", "cancelled_at": place.get("cancelled_at"),
            "has_plans": bool(plans_of(place)),
            "plans": [_plan_view(item, i, (plan or {}).get("key"), chosen) for i, item in enumerate(plans_of(place))],
            "current_plan": (plan or {}).get("key"), "decided": bool(decided and plan) if plans_of(place) else True,
            "chosen_by": place.get("chosen_by") if chosen else None,
            "poll_id": (polls or {}).get(place.get("key")),
        }
        out.append(view)
    return out


# ---------------------------------------------------------------- Anmeldung: Standorte abwählen

def skipped_of(registration: dict | None) -> set[str]:
    return {str(key) for key in (registration or {}).get("skipped_locations") or [] if key}


def attends(registration: dict | None, location_key: str) -> bool:
    return location_key not in skipped_of(registration)


def clean_skipped(event: dict, raw) -> list[str]:
    """„Komme nur zu …“: die abgewählten Standorte prüfen. Nur bei mindestens zwei stattfindenden Standorten; einer
    bleibt immer. Abgesagte Standorte abzuwählen ist ohne Wirkung und wird still weggelassen."""
    if raw in (None, []):
        return []
    if not isinstance(raw, list):
        raise SiteError(400, "Die abgewählten Standorte müssen eine Liste sein.")
    places = stored_places(event)
    known = {place.get("key"): place for place in places}
    wanted = []
    for item in raw:
        key = str(item or "").strip()
        if key not in known:
            raise SiteError(400, "Diesen Standort gibt es bei diesem Event nicht – bitte die Seite neu laden.")
        if is_active(known[key]) and key not in wanted:
            wanted.append(key)
    active = [place for place in places if is_active(place)]
    if not wanted:
        return []
    if len(active) < 2:
        raise SiteError(400, "Dieses Event hat nur einen Standort – abwählen geht nicht.")
    if len(wanted) >= len(active):
        raise SiteError(400, "Mindestens einen Standort brauchst du – sonst bitte die Anmeldung stornieren.")
    return [place["key"] for place in places if place.get("key") in wanted]


async def attendance(db, event: dict) -> dict[str, dict]:
    """Für die Planung (#2636): je Standort, wie viele Personen kommen (Anmeldungen samt Begleitpersonen) und wie viele
    auf der Warteliste stehen. Wer einen Standort abgewählt hat, zählt dort nicht - seine Begleitung auch nicht."""
    places = stored_places(event)
    counts = {place.get("key"): {"registrations": 0, "people": 0, "waitlist": 0} for place in places}
    if not counts:
        return {}
    rows = await db.event_registrations.find(
        {"event_id": event["id"], "status": {"$in": ["registered", "checked_in", "waitlist"]}},
        {"_id": 0, "status": 1, "companion_count": 1, "skipped_locations": 1},
    ).to_list(5000)
    for row in rows:
        try:
            people = 1 + max(0, int(row.get("companion_count") or 0))
        except (TypeError, ValueError):
            people = 1
        skipped = skipped_of(row)
        for key, entry in counts.items():
            if key in skipped:
                continue
            if row.get("status") == "waitlist":
                entry["waitlist"] += people
            else:
                entry["registrations"] += 1
                entry["people"] += people
    return counts
