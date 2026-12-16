"""Fast Lap und Event als Vorlage kopieren (#1658, aus #1385): was übernommen wird und wie die Zeiten mitwandern.

Wie bei den Turnier-Vorlagen (``services/tournament_templates.py``): die Kopie entsteht immer als Entwurf und fragt nur,
was sich ändert - Titel, Beginn, beim Fast Lap das Event. Alle anderen Zeiten wandern um denselben Abstand mit (Ende,
Einlass, Anmeldefenster, die Tage eines mehrtägigen Events). Nie übernommen: Teilnehmer, Anmeldungen, Rundenzeiten,
Ergebnisse, Zugangs-Links, Newsletter-Stand und das Startgeld (``billing`` hängt an Rechnungen und am Bereich Finanzen).

Ohne Datenbank: die Route (``routes/item_copy_routes.py``) liest und schreibt.
"""
from __future__ import annotations

import copy
from datetime import date, datetime, timedelta

from pydantic import ValidationError

from models import EventCreate, F1ChallengeCreate, F1TrackCreate
from services.date_text import as_utc, from_input

FASTLAP_ASKED = frozenset({
    "title", "slug", "event_id", "status", "registration_open_from", "registration_open_until", "start_date", "end_date",
})
EVENT_ASKED = frozenset({
    "name", "slug", "status", "start_date", "end_date", "door_time", "registration_opens_at", "registration_closes_at",
    "days", "parent_event_id",
})
NEVER_COPIED = frozenset({"billing"})
FASTLAP_FIELDS = tuple(n for n in F1ChallengeCreate.model_fields if n not in FASTLAP_ASKED | NEVER_COPIED)
EVENT_FIELDS = tuple(n for n in EventCreate.model_fields if n not in EVENT_ASKED | NEVER_COPIED)
FASTLAP_SHIFTED = ("registration_open_from", "registration_open_until", "start_date", "end_date")
EVENT_SHIFTED = ("start_date", "end_date", "door_time", "registration_opens_at", "registration_closes_at")


def _valid_subset(model, raw: dict, fields, required: dict) -> dict:
    """Nur Felder des Anlege-Vertrags, und nur gültige: ein Altwert, den das Modell ablehnt, fällt weg (Vorgabe)."""
    picked = {name: copy.deepcopy(raw[name]) for name in fields if name in raw and raw[name] is not None}
    for _ in range(len(picked) + 1):
        try:
            model.model_validate({**picked, **required})
            return picked
        except ValidationError as exc:
            bad = {str(error["loc"][0]) for error in exc.errors() if error.get("loc")} & picked.keys()
            if not bad:
                return picked
            for name in bad:
                picked.pop(name, None)
    return picked


def shift_of(old_start, new_start) -> timedelta | None:
    """Um wie viel die Kopie verschoben ist - ``None``, wenn eines der beiden Daten fehlt."""
    old, new = as_utc(old_start), from_input(new_start) if new_start else None
    if not old or not new:
        return None
    return new - old


def _shifted(value, delta: timedelta | None):
    moment = as_utc(value)
    if not moment or delta is None:
        return None
    return (moment + delta).isoformat()


def next_year_same_weekday(value) -> datetime | None:
    """Vorschlag fürs Datum: derselbe Wochentag in der Woche ein Jahr später (52 Wochen), gleiche Uhrzeit."""
    moment = as_utc(value)
    return moment + timedelta(weeks=52) if moment else None


def fastlap_payload(challenge: dict, *, title: str, start_date, event_id: str | None) -> dict:
    title = " ".join(str(title or "").split())
    if not title:
        raise ValueError("Bitte einen Titel angeben.")
    payload = _valid_subset(F1ChallengeCreate, challenge, FASTLAP_FIELDS, {"title": title})
    delta = shift_of(challenge.get("start_date"), start_date)
    if start_date and not from_input(start_date):
        raise ValueError("Diesen Beginn gibt es nicht.")
    if start_date:
        payload["start_date"] = from_input(start_date).isoformat()
        for name in FASTLAP_SHIFTED[:2] + ("end_date",):
            moved = _shifted(challenge.get(name), delta)
            if moved:
                payload[name] = moved
    payload.update({"title": title, "status": "draft"})
    if event_id:
        payload["event_id"] = event_id
    return payload


def track_payloads(tracks: list[dict]) -> list[dict]:
    """Strecken mit Bild, Zielzeit und Plausibilität - ohne Rundenzeiten (die hängen an der alten Strecke)."""
    rows = []
    for track in sorted(tracks or [], key=lambda row: int(row.get("order_index") or 0)):
        try:
            checked = F1TrackCreate.model_validate({k: track.get(k) for k in F1TrackCreate.model_fields if track.get(k) is not None})
        except ValidationError:
            continue
        rows.append(checked.model_dump())
    return rows


def _shift_day(day: str, days: int) -> str:
    return (date.fromisoformat(day) + timedelta(days=days)).isoformat()


def event_payload(event: dict, *, name: str, start_date) -> tuple[dict, timedelta | None]:
    """Das neue Event und der Abstand, um den es verschoben ist (für Turniere und Fast Laps im Programm)."""
    name = " ".join(str(name or "").split())
    if not name:
        raise ValueError("Bitte einen Namen angeben.")
    if start_date and not from_input(start_date):
        raise ValueError("Diesen Beginn gibt es nicht.")
    payload = _valid_subset(EventCreate, event, EVENT_FIELDS, {"name": name})
    delta = shift_of(event.get("start_date"), start_date)
    days = event.get("days") or []
    if days and delta is not None:
        # Mehrere Tage (#884): ganze Tage verschieben, die Uhrzeiten bleiben - Beginn und Ende folgen aus den Tagen.
        whole = round(delta.total_seconds() / 86400)
        payload["days"] = [{**day, "date": _shift_day(day["date"], whole)} for day in days if day.get("date")]
        delta = timedelta(days=whole)
    elif start_date:
        payload["start_date"] = from_input(start_date).isoformat()
        for field in EVENT_SHIFTED[1:]:
            moved = _shifted(event.get(field), delta)
            if moved:
                payload[field] = moved
    if days and delta is not None:
        for field in ("registration_opens_at", "registration_closes_at"):
            moved = _shifted(event.get(field), delta)
            if moved:
                payload[field] = moved
    payload.update({"name": name, "status": "draft"})
    return payload, delta


def moved_start(value, delta: timedelta | None) -> str | None:
    """Beginn eines Turniers oder Fast Laps im kopierten Event: um denselben Abstand verschoben."""
    return _shifted(value, delta)
