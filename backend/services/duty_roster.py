"""Dienstplan für Helfer (#2635, Stufe 1): Bereiche, Einteilung mit Uhrzeit und Pausen, Veröffentlichen, „Mein Dienst“.

Datenmodell (Bauplan, abgestimmt mit Fabian 30.11.2026):

- ``duty_rosters`` - ein Dokument je Event: ``status`` (``draft``, ``published``; ``closed`` folgt in Stufe 4), ``version`` (steigt
  mit jeder Änderung; wer mit einem älteren Stand speichert, bekommt 409), ``published_version``, ``rules`` (Vorgaben für die
  Hinweise, ``services/duty_checks.py``), ``areas[]`` (Name, Beschreibung, Aufgaben, Standort ``location_key``, Ort, Ansprechperson
  als Konto, freiwilliges Telefon, Farbe, ``staffing[]`` mit Mindest- und Wunschbesetzung je Zeitraum) und ``published_areas`` -
  das Abbild der Bereiche beim letzten Veröffentlichen. ``schedule_changed_at``: das Event wurde seither verschoben.
- ``duty_shifts`` - Dienst- und Pausenblöcke: Person, Bereich, ``kind``, ``event_day`` (der Tag des Events, auch bei Nachtdienst
  über 24:00), ``start_at``/``end_at`` in UTC, ``published`` (Abbild beim letzten Veröffentlichen, für den Änderungsvergleich),
  ``removed`` (nach dem Veröffentlichen entfernt - weg ist der Block erst mit „Änderungen veröffentlichen“), ``seen_at``.
  Stufe 2 hängt ``duty_requests`` an die Kennung eines Blocks, Stufe 4 ``done_state`` und ``done_minutes`` (``services/duty_done.py``).

Jede Änderung läuft unter der Sperre des Events (``mutation_lock``, ``duty_roster:<event>``) und mit dem gelesenen Stand: so
prüft die Überschneidung immer gegen den gespeicherten Plan, und zwei Leitungen überschreiben sich nie still. Veröffentlichen
schreibt mehrere Dokumente - ebenfalls unter dieser Sperre; jede Person bekommt je Fassung höchstens eine Nachricht
(``dedupe_key`` aus Plan, Fassung und Person).

Sichtbar ist der Plan nur den Eingeteilten (ganzer veröffentlichter Plan mit Namen, Telefon der Ansprechperson nur im eigenen
Bereich) und der Leitung (Bereiche ``tournaments`` oder ``club``). Öffentlich ist nichts davon. Im Protokoll stehen nur Kennungen.

Stufe 2: Änderungswünsche (``services/duty_requests.py``, in ``admin_view`` und ``my_view``), Pausen-Vorschläge
(``services/duty_breaks.py``, übernommen mit ``apply_break_suggestions``), Vorlagen (``services/duty_templates.py``), Erinnerungen
(``services/duty_reminders.py``), Kalender (``services/club_calendar.py``, ``duty_items``) und Druck (``print_view``).

Schichten (#2718): ``rules.shifts`` und je Bereich ``shift_overrides`` (Rechnung in ``services/duty_shift_defs.py``). Ein Block kann
``shift_id`` tragen - Beginn und Ende stehen trotzdem in UTC am Block. Ändert die Leitung die Zeiten einer Schicht, ziehen die
Blöcke mit (``_retime``): gesammelt bis „Änderungen veröffentlichen“, mit Hinweis „Schicht geändert“. ``save_shifts`` legt mehrere
Blöcke in einem Schritt an (Schicht-Raster, Mehrfachauswahl) - alles oder nichts. Das Abbild der Schichten beim Veröffentlichen
steht in ``published_shift_defs``. Schicht-Wünsche der Helfer: ``services/duty_shift_wishes.py``.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone

from pymongo.errors import DuplicateKeyError

from models import new_id, now_utc
from services import duty_checks, duty_done, duty_shift_defs, duty_time
from services.date_text import as_utc, format_clock, format_date
from services.log_safe import log_safe
from services.mutation_lock import MutationLockBusy, mutation_lock

logger = logging.getLogger("tls.duty_roster")

KIND = "duty_roster"
CATEGORY = "duty_roster"
TEMPLATE_PUBLISHED = "duty_roster_published"
TEMPLATE_CHANGED = "duty_roster_changed"
STATUSES = ("draft", "published", "closed")
SHIFT_KINDS = ("duty", "break")
AREA_MAX = 40
SHIFT_MAX = 3000
TASKS_MAX = 20
# Zeiträume der Besetzung je Bereich - mit „Besetzung je Schicht“ (#2718) einer je Tag und Schicht (bis 9 Tage × 12 Schichten
# wären mehr; das reicht für alles, was der Verein plant, mit Platz für freie Zeiträume).
STAFFING_MAX = 80
NAME_MAX = 80
DESCRIPTION_MAX = 1000
TASK_MAX = 160
PLACE_MAX = 120
PHONE_MAX = 40
PEOPLE_MAX = 4
# Turnier ohne Ende: so lange gilt die Anmeldung als „beim Turnier“; ein Spiel ohne eigene Dauer so lange.
TOURNAMENT_FALLBACK_HOURS = 4
MATCH_FALLBACK_MINUTES = 30
ACTIVE_REGISTRATIONS = ("pending", "approved", "checked_in", "waitlist")
# Nach dem Ende des letzten Dienstes steht der Plan noch so lange unter „Mein Dienst“.
LISTED_AFTER_HOURS = 12
# Ansprechperson (QA TAB-314): Ihre Zeile in „Mein Dienst“ bleibt, solange noch Dienste zu erfassen sind - höchstens so viele Tage.
CONTACT_OPEN_DAYS = 7
SHIFT_FIELDS = ("user_id", "area_id", "kind", "event_day", "start_at", "end_at")
AREA_NOTICE_FIELDS = {"name": "Name", "description": "Beschreibung", "tasks": "Aufgaben", "location_key": "Standort",
                      "place": "Ort", "contact_user_id": "Ansprechperson", "contact_phone": "Ansprechperson"}
_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")
_PHONE = re.compile(r"^[0-9+()/ .\-]{3,40}$")
LOCK_WAIT_SECONDS = 3.0

VERSION_CONFLICT = ("Inzwischen hat jemand anderes den Dienstplan geändert. Bitte neu laden – deine letzte Änderung ist nicht "
                    "gespeichert.")
BUSY = "Gerade speichert jemand anderes am Dienstplan. Bitte gleich noch einmal versuchen."
NOT_FOUND = "Nicht gefunden"


class DutyError(Exception):
    def __init__(self, status: int, detail: str):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def lock_resource(event_id: str) -> str:
    return f"duty_roster:{event_id}"


def _clean_text(value, limit: int) -> str:
    return " ".join(str(value or "").split())[:limit]


def _clean_block(value, limit: int) -> str:
    lines = [line.rstrip() for line in str(value or "").replace("\r", "").split("\n")]
    return "\n".join(lines).strip()[:limit]


def empty_roster(event: dict) -> dict:
    """Der Plan, solange noch nichts gespeichert ist - nicht in der Datenbank."""
    return {"id": None, "event_id": event["id"], "status": "draft", "version": 0, "published_version": None,
            "rules": dict(duty_checks.DEFAULT_RULES), "areas": [], "published_areas": None, "published_at": None,
            "schedule_changed_at": None}


async def load_roster(db, event: dict) -> dict:
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    return roster or empty_roster(event)


async def load_shifts(db, roster: dict) -> list[dict]:
    if not roster.get("id"):
        return []
    rows = await db.duty_shifts.find({"roster_id": roster["id"]}, {"_id": 0}).to_list(SHIFT_MAX + 50)
    return sorted(rows, key=lambda row: (row.get("start_at") or "", row.get("id")))


def _snapshot(shift: dict) -> dict:
    """Das Abbild eines Blocks für den Änderungsvergleich. Die Schicht (#2718) steht nur darin, wenn der Block eine hat - so bleibt
    das Abbild der Blöcke ohne Schicht genau wie vorher, und nichts gilt still als geändert."""
    out = {field: shift.get(field) for field in SHIFT_FIELDS}
    if shift.get("shift_id"):
        out["shift_id"] = shift["shift_id"]
    return out


def _area_snapshot(area: dict) -> dict:
    return {key: area.get(key) for key in ("id", "name", "description", "tasks", "location_key", "place", "contact_user_id",
                                           "contact_phone", "color", "staffing")}


def is_pending(shift: dict) -> bool:
    """Weicht der Block vom veröffentlichten Stand ab (neu, geändert oder entfernt)?"""
    if shift.get("removed"):
        return bool(shift.get("published"))
    return shift.get("published") != _snapshot(shift)


# ---------------------------------------------------------------- Namen und Konten

async def _people(db, user_ids) -> dict[str, dict]:
    ids = sorted({uid for uid in user_ids if uid})
    if not ids:
        return {}
    rows = await db.users.find({"id": {"$in": ids}}, {"_id": 0, "id": 1, "display_name": 1, "username": 1, "avatar_url": 1,
                                                       "is_active": 1, "is_banned": 1, "anonymized_at": 1}).to_list(len(ids))
    return {row["id"]: {"id": row["id"], "name": row.get("display_name") or row.get("username") or "Unbekannt",
                        "avatar_url": row.get("avatar_url")} for row in rows}


async def _active_account(db, user_id: str | None) -> dict | None:
    if not user_id:
        return None
    return await db.users.find_one({"id": user_id, "is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None},
                                   {"_id": 0, "id": 1, "display_name": 1, "username": 1})


# ---------------------------------------------------------------- Bereiche

def _location_keys(event: dict) -> set[str]:
    return {str(place.get("key")) for place in event.get("locations") or [] if isinstance(place, dict) and place.get("key")}


def _staffing(raw_list, days: list[dict], previous: list[dict] | None = None) -> list[dict]:
    if not isinstance(raw_list, list):
        raise DutyError(400, "Die Besetzung muss eine Liste sein.")
    if len(raw_list) > STAFFING_MAX:
        raise DutyError(400, f"Höchstens {STAFFING_MAX} Zeiträume je Bereich.")
    known = {row.get("id") for row in previous or []}
    rows = []
    for position, raw in enumerate(raw_list, start=1):
        raw = raw if isinstance(raw, dict) else {}
        label = f"Zeitraum {position}"
        day = duty_time.find_day(days, raw.get("event_day"))
        if not day:
            raise DutyError(400, f"{label}: Diesen Tag gibt es im Event nicht.")
        try:
            start, end = duty_time.resolve(day, raw.get("start"), raw.get("end"))
        except duty_time.TimeError as exc:
            raise DutyError(400, f"{label}: {exc}") from None
        need, want = int(raw.get("min") or 0), int(raw.get("want") or 0)
        if not 0 <= need <= 99 or not 0 <= want <= 99:
            raise DutyError(400, f"{label}: Besetzung zwischen 0 und 99.")
        if want and want < need:
            raise DutyError(400, f"{label}: Die Wunschbesetzung ist kleiner als die Mindestbesetzung.")
        if not need and not want:
            raise DutyError(400, f"{label}: Bitte eine Mindest- oder Wunschbesetzung angeben.")
        row_id = raw.get("id") if raw.get("id") in known else new_id()
        rows.append({"id": row_id, "event_day": day["date"], "start": duty_time.clock_text(duty_time.clock(raw.get("start"))),
                     "end": duty_time.clock_text(duty_time.clock(raw.get("end"))), "start_at": start.isoformat(),
                     "end_at": end.isoformat(), "min": need, "want": max(want, need)})
    return sorted(rows, key=lambda row: (row["start_at"], row["id"]))


async def _area_fields(db, event: dict, raw: dict, days: list[dict], previous: dict | None = None, *,
                       defs: list[dict] | None = None) -> dict:
    """Ein Bereich aus dem Formular - nur die genannten Felder; Fehler als Satz."""
    out: dict = {}
    if "shift_overrides" in raw:
        # Eigene Schicht-Zeiten oder „gilt hier nicht“ (#2718) - nur für Schichten, die es im Plan gibt.
        try:
            out["shift_overrides"] = duty_shift_defs.clean_overrides(raw.get("shift_overrides"), defs or [], days)
        except duty_shift_defs.DefError as exc:
            raise DutyError(400, str(exc)) from None
    if "name" in raw or previous is None:
        name = _clean_text(raw.get("name"), NAME_MAX)
        if not name:
            raise DutyError(400, "Bitte einen Namen für den Bereich eingeben.")
        out["name"] = name
    if "description" in raw:
        out["description"] = _clean_block(raw.get("description"), DESCRIPTION_MAX)
    if "tasks" in raw:
        tasks = [_clean_text(task, TASK_MAX) for task in raw.get("tasks") or []]
        tasks = [task for task in tasks if task]
        if len(tasks) > TASKS_MAX:
            raise DutyError(400, f"Höchstens {TASKS_MAX} Aufgaben je Bereich.")
        out["tasks"] = tasks
    if "location_key" in raw:
        key = _clean_text(raw.get("location_key"), 40) or None
        if key and key not in _location_keys(event):
            raise DutyError(400, "Diesen Standort gibt es im Event nicht.")
        out["location_key"] = key
    if "place" in raw:
        out["place"] = _clean_text(raw.get("place"), PLACE_MAX)
    if "contact_user_id" in raw:
        contact = raw.get("contact_user_id") or None
        if contact and not await _active_account(db, contact):
            raise DutyError(400, "Die Ansprechperson gibt es nicht (mehr).")
        out["contact_user_id"] = contact
    if "contact_phone" in raw:
        phone = _clean_text(raw.get("contact_phone"), PHONE_MAX)
        if phone and not _PHONE.match(phone):
            raise DutyError(400, "Die Telefonnummer darf nur Ziffern, Leerzeichen und + ( ) / - enthalten.")
        out["contact_phone"] = phone or None
    if "color" in raw:
        color = str(raw.get("color") or "").strip()
        if color and not _COLOR.match(color):
            raise DutyError(400, "Die Farbe ist kein Farbwert (#RRGGBB).")
        out["color"] = color.upper() or None
    if "staffing" in raw:
        out["staffing"] = _staffing(raw.get("staffing") or [], days, (previous or {}).get("staffing"))
    return out


# ---------------------------------------------------------------- Ansicht der Leitung

async def _tournament_windows(db, event: dict, user_ids: set[str]) -> dict[str, list[dict]]:
    """Wann die Eingeteilten selbst spielen: Anmeldung in einem Turnier des Events (Zeitraum des Turniers) und eigene Spiele mit
    Termin. Nur für die Hinweise - nie eine Sperre."""
    if not user_ids:
        return {}
    from services.match_audience import player_ids, teams_by_id

    tournaments = await db.tournaments.find(
        {"event_id": event["id"], "status": {"$nin": ["cancelled", "archived", "draft"]}},
        {"_id": 0, "id": 1, "title": 1, "start_date": 1, "end_date": 1, "match_duration_minutes": 1},
    ).to_list(200)
    if not tournaments:
        return {}
    by_id = {row["id"]: row for row in tournaments}
    registrations = await db.tournament_registrations.find(
        {"tournament_id": {"$in": sorted(by_id)}, "status": {"$in": list(ACTIVE_REGISTRATIONS)}},
        {"_id": 0, "id": 1, "tournament_id": 1, "user_id": 1, "team_id": 1, "squad_id": 1, "lineup": 1},
    ).to_list(5000)
    teams = await teams_by_id(db, registrations)
    players: dict[str, set[str]] = {}
    out: dict[str, list[dict]] = {}
    for registration in registrations:
        ids = player_ids(registration, teams.get(registration.get("team_id") or "")) & user_ids
        if not ids:
            continue
        players[registration["id"]] = ids
        tournament = by_id[registration["tournament_id"]]
        start = as_utc(tournament.get("start_date"))
        if not start:
            continue
        end = as_utc(tournament.get("end_date"))
        end = end if end and end > start else start + timedelta(hours=TOURNAMENT_FALLBACK_HOURS)
        for user_id in ids:
            out.setdefault(user_id, []).append({"kind": "registration", "title": tournament.get("title") or "Turnier",
                                                "start": start, "end": end})
    if players:
        matches = await db.matches_v2.find(
            {"tournament_id": {"$in": sorted(by_id)}, "slots.registration_id": {"$in": sorted(players)}, "scheduled_at": {"$ne": None}},
            {"_id": 0, "id": 1, "tournament_id": 1, "slots": 1, "scheduled_at": 1},
        ).to_list(5000)
        for match in matches:
            start = as_utc(match.get("scheduled_at"))
            if not start:
                continue
            tournament = by_id.get(match.get("tournament_id")) or {}
            length = int(tournament.get("match_duration_minutes") or MATCH_FALLBACK_MINUTES)
            for slot in match.get("slots") or []:
                for user_id in players.get(slot.get("registration_id"), set()):
                    out.setdefault(user_id, []).append({"kind": "match", "title": tournament.get("title") or "Turnier", "start": start,
                                                        "end": start + timedelta(minutes=max(length, 5))})
    return out


def _event_head(event: dict, days: list[dict]) -> dict:
    return {
        "id": event["id"], "name": event.get("name") or "Event", "slug": event.get("slug"), "status": event.get("status"),
        "visibility": event.get("visibility"), "start_date": event.get("start_date"), "end_date": event.get("end_date"),
        "days": days,
        "locations": [{"key": place.get("key"), "name": place.get("name") or place.get("city") or place.get("address") or "Standort"}
                      for place in event.get("locations") or [] if isinstance(place, dict) and place.get("key")],
    }


async def _parent(db, event: dict) -> dict | None:
    if not event.get("parent_event_id"):
        return None
    parent = await db.events.find_one({"id": event["parent_event_id"]}, {"_id": 0, "id": 1, "name": 1, "slug": 1})
    return {"id": parent["id"], "name": parent.get("name") or "Event"} if parent else None


def has_pending(roster: dict, shifts: list[dict]) -> bool:
    """Gibt es seit dem Veröffentlichen etwas Neues (Blöcke oder Bereiche)? Vor dem ersten Veröffentlichen immer nein."""
    if roster.get("published_version") is None:
        return False
    if any(is_pending(shift) for shift in shifts):
        return True
    # Umbenannte Schichten (#2718): Eine schon veröffentlichte Schicht heißt jetzt anders - neue oder gelöschte Schichten allein
    # sind keine Änderung für die Eingeteilten (die Blöcke melden sich selbst). Altbestand ohne Abbild: nichts.
    now_names = {row["id"]: row.get("name") for row in duty_shift_defs.defs_of(roster)}
    if any(now_names.get(row.get("id")) not in (None, row.get("name")) for row in roster.get("published_shift_defs") or []):
        return True
    return [_area_snapshot(area) for area in roster.get("areas") or []] != (roster.get("published_areas") or [])


def outgoing(shifts: list[dict], roster: dict) -> dict[str, dict]:
    """Was beim Veröffentlichen hinausgeht - je Person genau eine Nachricht: ``new`` (zum ersten Mal eingeteilt: ihre Dienste),
    ``changed`` (genau ihre Änderungen) oder ``removed`` (alles entfällt). Dieselbe Rechnung für die Vorschau und das Senden."""
    areas_now = {area["id"]: area for area in roster.get("areas") or []}
    current = sorted((shift for shift in shifts if not shift.get("removed")), key=lambda shift: shift.get("start_at") or "")
    first_publish = roster.get("published_version") is None
    had_before = {(shift.get("published") or {}).get("user_id") for shift in shifts if shift.get("published")}
    users = {shift.get("user_id") for shift in current} if first_publish else _affected_users(shifts, roster)
    shift_names = duty_shift_defs.names(roster)
    out: dict[str, dict] = {}
    for user_id in sorted(user for user in users if user):
        own_now = [shift for shift in current if shift.get("user_id") == user_id]
        if first_publish or user_id not in had_before:
            if own_now:
                out[user_id] = {"kind": "new", "lines": [_shift_line(shift, areas_now, shift_names) for shift in own_now]}
            continue
        lines = _changes_for(user_id, shifts, roster)
        if lines:
            out[user_id] = {"kind": "changed" if own_now else "removed", "lines": lines}
    return out


def plan_days(event: dict, roster: dict | None) -> list[dict]:
    """Die Tage, an denen eingeteilt wird: die Tage des Events und die Aufbau- und Abbau-Tage aus den Vorgaben des Plans."""
    rules = duty_checks.rules_of(roster)
    return duty_time.plan_days(event, rules["setup_days"], rules["teardown_days"])


async def admin_view(db, event: dict) -> dict:
    """Alles für die Seite der Leitung in einer Antwort: Plan, Blöcke, Besetzung, Hinweise und was beim Veröffentlichen hinausgeht."""
    roster = await load_roster(db, event)
    days = plan_days(event, roster)
    all_shifts = await load_shifts(db, roster)
    shifts = [shift for shift in all_shifts if not shift.get("removed")]
    # Erfasste Dienste gelöschter Konten (Stufe 4) bleiben ohne Kennung im Plan: sie zählen zur Besetzung und zu den Stunden, aber
    # nicht zu den Prüfungen je Person.
    personal = [shift for shift in shifts if shift.get("user_id")]
    rules = duty_checks.rules_of(roster)
    areas = roster.get("areas") or []
    defs = duty_shift_defs.defs_of(roster)
    shift_names = duty_shift_defs.names(roster)
    # Die Schicht-Wünsche der Helfer (#2718) hängt ``duty_requests.admin_view`` an (``duty_shift_wishes.decorate_admin_view``).
    user_ids = {shift.get("user_id") for shift in all_shifts} | {(shift.get("published") or {}).get("user_id") for shift in all_shifts}
    user_ids |= {area.get("contact_user_id") for area in areas}
    people = await _people(db, user_ids)
    names = {uid: person["name"] for uid, person in people.items()}
    covered = duty_checks.coverage(areas, shifts, days)
    tournaments = await _tournament_windows(db, event, {shift.get("user_id") for shift in shifts if shift.get("user_id")})
    hints = duty_checks.evaluate(days=days, rules=rules, areas=areas, shifts=personal, names=names, tournaments=tournaments,
                                 covered=covered)
    # Ein veröffentlichter Dienst, dessen Konto gelöscht wurde (Review #2635): die Lücke steht im Plan, die Leitung bekommt einen Hinweis.
    every_area = {area["id"]: area for area in _areas_by_id_list(roster)}
    hints = [*(duty_checks.vacated_hint(_shift_line(shift.get("published") or {}, every_area), shift.get("published", {}).get("event_day"))
               for shift in all_shifts if shift.get("vacated")), *_day_gone_hints(defs, days), *hints, *_moved_hints(shifts, shift_names)]
    # Absage zurückgenommen (Review #2635): Die Eingeteilten haben „Dienst gilt wieder“ bekommen - bis zum nächsten Veröffentlichen.
    reinstated = roster.get("reinstated") or {}
    if reinstated.get("at") and event.get("status") != "cancelled":
        hints.append(duty_checks.reinstated_hint(int(reinstated.get("recipients") or 0), reinstated["at"]))
    marks = duty_checks.shift_hint_codes(hints)
    first_publish = roster.get("published_version") is None
    pending = outgoing(all_shifts, roster)
    # Stufe 2: Pausen-Vorschläge, die die Mindestbesetzung halten. Die Änderungswünsche hängt ``duty_requests.admin_view`` an.
    from services import duty_breaks

    suggestions = duty_breaks.suggest(days=days, rules=rules, areas=areas, shifts=personal, names=names)
    current = now_utc()
    return {
        "event": {**_event_head(event, days), "parent_event": await _parent(db, event)},
        "roster": {
            "id": roster.get("id"), "status": roster.get("status") or "draft", "version": int(roster.get("version") or 0),
            "published_version": roster.get("published_version"), "published_at": roster.get("published_at"),
            "rules": rules, "schedule_changed_at": roster.get("schedule_changed_at"),
            # TV „Wer ist gerade wo“ (Stufe 4): nur mit diesem Schalter und dem Anzeige-Schlüssel des Events.
            "tv_enabled": bool(roster.get("tv_enabled")),
            "areas": [{**area, "shift_overrides": area.get("shift_overrides") or [],
                       "contact_name": names.get(area.get("contact_user_id")) if area.get("contact_user_id") else None}
                      for area in areas],
            "shift_defs": defs,
        },
        "shifts": [{**{key: shift.get(key) for key in ("id", "user_id", "area_id", "kind", "event_day", "start_at", "end_at", "seen_at")},
                    "start": duty_time.wall_clocks(shift.get("start_at"), shift.get("end_at"))[0],
                    "end": duty_time.wall_clocks(shift.get("start_at"), shift.get("end_at"))[1],
                    "minutes": duty_time.minutes(shift.get("start_at"), shift.get("end_at")),
                    "name": (names.get(shift.get("user_id")) or "Unbekannt") if shift.get("user_id") else duty_done.GONE_NAME,
                    "state": "new" if not shift.get("published") else "changed" if is_pending(shift) else "published",
                    # Schicht (#2718): Kennung und Name; ``shift_moved``: ist mit einer geänderten Schicht mitgezogen.
                    "shift_id": shift.get("shift_id"), "shift_name": shift_names.get(shift.get("shift_id")) if shift.get("shift_id") else None,
                    "shift_moved": bool(shift.get("shift_moved")) and is_pending(shift),
                    "hints": marks.get(shift["id"], []),
                    # Stufe 4: geleistet bzw. nicht erschienen, Minuten und ob es sich schon erfassen lässt.
                    **duty_done.shift_fields(shift, shifts, roster, current)}
                   for shift in shifts],
        "done": duty_done.summary(shifts, roster, names, current),
        # Schicht-Raster (#2718): je Tag, Schicht und Bereich eine Zelle; „halber Tag frei“ je Person und Tag.
        "shift_cells": duty_shift_defs.cells(days, defs, areas, shifts, covered),
        "day_free": _day_free_rows(days, defs, personal, names),
        "removed": [{"id": shift["id"], "name": names.get((shift.get("published") or {}).get("user_id")) or "Gelöschtes Konto",
                     "text": _shift_line((shift.get("published") or {}), {area["id"]: area for area in _areas_by_id_list(roster)})}
                    for shift in all_shifts if shift.get("removed")],
        "people": sorted(people.values(), key=lambda person: person["name"].casefold()),
        "coverage": covered,
        "hints": hints,
        "pending": {
            "first_publish": first_publish,
            "has_changes": has_pending(roster, all_shifts),
            "count": len(pending),
            "people": [{"user_id": uid, "name": names.get(uid) or "Unbekannt", **message}
                       for uid, message in sorted(pending.items(), key=lambda item: (names.get(item[0]) or "").casefold())],
        },
        "break_suggestions": suggestions,
    }


def _day_free_rows(days: list[dict], defs: list[dict], shifts: list[dict], names: dict[str, str]) -> list[dict]:
    """„Halber Tag frei“ (#2718) je Person und Tag - nur, wo es Schichten gibt."""
    if len(defs) < 2:
        return []
    per: dict[tuple[str, str], list[dict]] = {}
    for shift in shifts:
        if shift.get("kind", "duty") == "duty" and shift.get("user_id"):
            per.setdefault((shift["user_id"], shift.get("event_day")), []).append(shift)
    rows = []
    for (user_id, day_date), own in per.items():
        free = duty_shift_defs.day_free(days, defs, day_date, own)
        if free:
            rows.append({"user_id": user_id, "event_day": day_date, "name": names.get(user_id) or "Unbekannt", **free})
    return sorted(rows, key=lambda row: (row["event_day"] or "", row["name"].casefold(), row["user_id"]))


def _day_gone_hints(defs: list[dict], days: list[dict]) -> list[dict]:
    """Eine Schicht hängt an Tagen relativ zum Event (#2718, Review M2). Gibt es einen davon nicht mehr (weniger Event-, Aufbau- oder
    Abbau-Tage), sagt das ein Hinweis - gilt sie an gar keinem Tag mehr, mit der Bitte, die Tage neu zu wählen."""
    lost = duty_shift_defs.lost_days(defs, days)
    hints = []
    for defn in defs:
        missing = lost.get(defn["id"])
        if not missing:
            continue
        if len(missing) == len(defn.get("days") or []):
            text = f"Schicht „{defn['name']}“ gilt an keinem Tag mehr – Tage neu wählen."
        else:
            words = ", ".join(duty_shift_defs.key_label(key) for key in missing)
            text = f"Schicht „{defn['name']}“: {words} gibt es nicht mehr – die Schicht gilt nur noch an den übrigen Tagen."
        hints.append({"code": "shift_day_gone", "level": duty_checks.WARN, "text": text, "shift_def_id": defn["id"]})
    return hints


def _moved_hints(shifts: list[dict], shift_names: dict[str, str]) -> list[dict]:
    """Eine Schicht hat neue Zeiten bekommen (#2718): je Schicht ein Hinweis mit der Zahl der mitgezogenen Dienste - wie „Tag
    geändert“, bis „Änderungen veröffentlichen“ oder der Dienst neu gespeichert wird."""
    moved: dict[str, list[dict]] = {}
    for shift in shifts:
        # Nur, solange der Dienst vom veröffentlichten Stand abweicht (Review #2718, L1).
        if shift.get("shift_moved") and shift.get("kind", "duty") == "duty" and is_pending(shift):
            moved.setdefault(shift.get("shift_id") or "", []).append(shift)
    hints = []
    for shift_id, rows in sorted(moved.items(), key=lambda item: (shift_names.get(item[0]) or "").casefold()):
        count = len(rows)
        what = "1 Dienst zieht" if count == 1 else f"{count} Dienste ziehen"
        hints.append({"code": "shift_moved", "level": duty_checks.INFO, "shift_ids": sorted(row["id"] for row in rows),
                      "event_day": min(row.get("event_day") or "" for row in rows),
                      "text": f"Schicht „{shift_names.get(shift_id) or 'Schicht'}“ hat neue Zeiten: {what} mit. Mit „Änderungen "
                              "veröffentlichen“ erfahren es die Eingeteilten."})
    return hints


def _areas_by_id_list(roster: dict) -> list[dict]:
    """Aktuelle und zuletzt veröffentlichte Bereiche - ein entfernter Block nennt so noch seinen alten Bereich."""
    seen: dict[str, dict] = {}
    for area in (roster.get("published_areas") or []) + (roster.get("areas") or []):
        seen[area["id"]] = area
    return list(seen.values())


# ---------------------------------------------------------------- Ändern (Leitung)

async def _audit(db, action: str, me: dict, event: dict, data: dict) -> None:
    await db.audit_logs.insert_one({"id": new_id(), "action": action, "actor_id": me["id"], "target_id": event["id"],
                                    "data": data, "created_at": now_utc().isoformat()})


async def _bump(db, roster: dict, expected: int, me: dict, now: str, sets: dict | None = None) -> dict:
    """Die neue Fassung - nur, wenn noch der gelesene Stand gilt. Ohne gespeicherten Plan legt der erste Schritt ihn an."""
    if not roster.get("id"):
        if expected != 0:
            raise DutyError(409, VERSION_CONFLICT)
        doc = {**empty_roster({"id": roster["event_id"]}), "id": new_id(), "version": 1, "created_at": now, "created_by": me["id"],
               "updated_at": now, "updated_by": me["id"], **(sets or {})}
        try:
            await db.duty_rosters.insert_one(dict(doc))
        except DuplicateKeyError:
            raise DutyError(409, VERSION_CONFLICT) from None
        return doc
    result = await db.duty_rosters.update_one(
        {"id": roster["id"], "version": expected},
        {"$set": {"updated_at": now, "updated_by": me["id"], **(sets or {})}, "$inc": {"version": 1}},
    )
    if result.matched_count != 1:
        raise DutyError(409, VERSION_CONFLICT)
    return {**roster, **(sets or {}), "version": expected + 1}


class _Locked:
    """Die Sperre des Events für eine Änderung - besetzt heißt 409 mit einem Satz."""

    def __init__(self, db, event: dict):
        self._lease = mutation_lock(db, lock_resource(event["id"]), wait_seconds=LOCK_WAIT_SECONDS)

    async def __aenter__(self):
        try:
            await self._lease.__aenter__()
        except MutationLockBusy:
            raise DutyError(409, BUSY) from None
        return self

    async def __aexit__(self, exc_type, exc, tb):
        try:
            return await self._lease.__aexit__(exc_type, exc, tb)
        except MutationLockBusy:
            raise DutyError(409, BUSY) from None


def _check_version(roster: dict, expected) -> int:
    try:
        expected = int(expected)
    except (TypeError, ValueError):
        raise DutyError(400, "Der Stand des Dienstplans fehlt.") from None
    if expected != int(roster.get("version") or 0):
        raise DutyError(409, VERSION_CONFLICT)
    return expected


async def update_rules(db, event: dict, raw: dict, expected, me: dict) -> None:
    rules = {}
    for limits, unit in ((duty_checks.RULE_LIMITS, "Minuten"), (duty_checks.DAY_LIMITS, "Tage")):
        for key, (low, high) in limits.items():
            if key in raw and raw[key] is not None:
                value = int(raw[key])
                if not low <= value <= high:
                    # Die Meldung nennt das Feld (Review #2635) - wie es im Web heißt.
                    raise DutyError(400, f"„{duty_checks.RULE_LABELS[key]}“: erlaubt sind {low} bis {high} {unit}.")
                rules[key] = value
    if raw.get("grid_minutes") is not None:
        if int(raw["grid_minutes"]) not in duty_checks.GRID_CHOICES:
            raise DutyError(400, "Das Raster geht in 5, 10, 15, 30 oder 60 Minuten.")
        rules["grid_minutes"] = int(raw["grid_minutes"])
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        merged = {**duty_checks.rules_of(roster), **rules}
        await _guard_dropped_days(db, event, roster, merged)
        # Die Schichten (#2718) stehen auch unter ``rules`` - sie bleiben, wie sie sind.
        stored = {**merged, "shifts": duty_shift_defs.defs_of(roster)} if duty_shift_defs.defs_of(roster) else merged
        await _bump(db, roster, expected, me, now_utc().isoformat(), {"rules": stored})
    await _audit(db, "duty.rules.update", me, event, {"keys": sorted(rules)})


async def set_tv(db, event: dict, enabled: bool, expected, me: dict) -> None:
    """Schalter für den TV „Wer ist gerade wo“ (Stufe 4, ``services/duty_tv.py``). Erst mit einem veröffentlichten Plan - vorher
    gäbe es nichts zu zeigen. Ausschalten geht immer."""
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        if enabled and roster.get("published_version") is None:
            raise DutyError(409, "Die TV-Ansicht gibt es erst, wenn der Dienstplan veröffentlicht ist.")
        await _bump(db, roster, expected, me, now_utc().isoformat(), {"tv_enabled": bool(enabled)})
    await _audit(db, "duty.tv.update", me, event, {"enabled": bool(enabled)})


async def _guard_dropped_days(db, event: dict, roster: dict, merged: dict) -> None:
    """Weniger Aufbau- oder Abbau-Tage, obwohl dort noch Blöcke liegen: 409 mit der Zahl - sonst stünden sie auf einem Tag, den
    der Plan nicht mehr hat (Review #2635)."""
    if not roster.get("id"):
        return
    before = {day["date"] for day in plan_days(event, roster)}
    after = {day["date"] for day in duty_time.plan_days(event, merged["setup_days"], merged["teardown_days"])}
    dropped = sorted(before - after)
    if not dropped:
        return
    rows = await db.duty_shifts.find({"roster_id": roster["id"], "event_day": {"$in": dropped}, "removed": {"$ne": True}},
                                     {"_id": 0, "kind": 1}).to_list(SHIFT_MAX + 50)
    if not rows:
        return
    duties = sum(1 for row in rows if row.get("kind", "duty") == "duty")
    breaks = len(rows) - duties
    parts = [f"{duties} {'Dienst' if duties == 1 else 'Dienste'}"] if duties else []
    parts += [f"{breaks} {'Pause' if breaks == 1 else 'Pausen'}"] if breaks else []
    verb = "liegt" if len(rows) == 1 else "liegen"
    raise DutyError(409, f"Auf den wegfallenden Tagen {verb} noch {' und '.join(parts)}. Erst dort entfernen oder auf einen anderen "
                         "Tag legen.")


async def create_area(db, event: dict, raw: dict, expected, me: dict) -> str:
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        areas = list(roster.get("areas") or [])
        if len(areas) >= AREA_MAX:
            raise DutyError(400, f"Höchstens {AREA_MAX} Bereiche je Event.")
        fields = await _area_fields(db, event, {**raw, "staffing": raw.get("staffing") or []}, plan_days(event, roster),
                                    defs=duty_shift_defs.defs_of(roster))
        area = {"id": new_id(), "description": "", "tasks": [], "location_key": None, "place": "", "contact_user_id": None,
                "contact_phone": None, "color": None, "staffing": [], **fields}
        await _bump(db, roster, expected, me, now_utc().isoformat(), {"areas": [*areas, area]})
    await _audit(db, "duty.area.create", me, event, {"area_id": area["id"]})
    return area["id"]


async def update_area(db, event: dict, area_id: str, raw: dict, expected, me: dict) -> None:
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        areas = list(roster.get("areas") or [])
        index = next((i for i, area in enumerate(areas) if area.get("id") == area_id), None)
        if index is None:
            raise DutyError(404, "Diesen Bereich gibt es nicht (mehr).")
        fields = await _area_fields(db, event, raw, plan_days(event, roster), areas[index], defs=duty_shift_defs.defs_of(roster))
        old_area = areas[index]
        areas[index] = {**areas[index], **fields}
        changes: dict = {}
        dropped: list[dict] = []
        blocks: list[dict] = []
        staffing_moved = 0
        if "shift_overrides" in fields:
            # Eigene Schicht-Zeiten des Bereichs (#2718): die Blöcke dort ziehen mit wie bei der Schicht selbst - und die Zeiträume
            # der Besetzung, die genau der alten Zelle entsprachen (Review #2718, N1).
            defs = duty_shift_defs.defs_of(roster)
            moved_areas, staffing_moved = _retime_staffing(event, roster, defs, defs, [old_area], [areas[index]])
            areas[index] = moved_areas[0]
            blocks = await load_shifts(db, roster)
            changes, dropped = _retime(event, roster, duty_shift_defs.defs_of(roster), areas, blocks,
                                       mark=roster.get("published_version") is not None)
        now = now_utc().isoformat()
        await _bump(db, roster, expected, me, now, {"areas": areas})
        await _write_retime(db, changes, dropped, me, now)
    await _audit(db, "duty.area.update", me, event, {"area_id": area_id, "fields": sorted(fields), "moved": len(changes)})
    by_id = {area["id"]: area for area in areas}
    return {"moved": sum(1 for block in blocks if block["id"] in changes and block.get("kind", "duty") == "duty"),
            "dropped": [_shift_line(pause, by_id) for pause in sorted(dropped, key=lambda pause: pause["start_at"])],
            "staffing": staffing_moved}


async def move_area(db, event: dict, area_id: str, direction: int, expected, me: dict) -> None:
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        areas = list(roster.get("areas") or [])
        index = next((i for i, area in enumerate(areas) if area.get("id") == area_id), None)
        if index is None:
            raise DutyError(404, "Diesen Bereich gibt es nicht (mehr).")
        target = index + (1 if direction > 0 else -1)
        if 0 <= target < len(areas):
            areas[index], areas[target] = areas[target], areas[index]
            await _bump(db, roster, expected, me, now_utc().isoformat(), {"areas": areas})


async def delete_area(db, event: dict, area_id: str, expected, me: dict) -> None:
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        areas = list(roster.get("areas") or [])
        if not any(area.get("id") == area_id for area in areas):
            raise DutyError(404, "Diesen Bereich gibt es nicht (mehr).")
        if roster.get("id") and await db.duty_shifts.find_one({"roster_id": roster["id"], "area_id": area_id, "removed": {"$ne": True}}, {"_id": 1}):
            raise DutyError(409, "In diesem Bereich sind noch Dienste eingeteilt. Erst die Dienste entfernen oder umteilen.")
        if roster.get("id") and await db.duty_shifts.find_one({"roster_id": roster["id"], "area_id": area_id}, {"_id": 1}):
            raise DutyError(409, "Hier wurden Dienste entfernt, die noch nicht gemeldet sind. Erst „Änderungen veröffentlichen“, dann den "
                                 "Bereich löschen.")
        await _bump(db, roster, expected, me, now_utc().isoformat(), {"areas": [area for area in areas if area.get("id") != area_id]})
    await _audit(db, "duty.area.delete", me, event, {"area_id": area_id})


async def _shift_values(db, event: dict, roster: dict, raw: dict, current: dict | None) -> dict:
    """Ein Block aus dem Formular, fertig gerechnet: Person, Bereich, Art, Tag und Zeitpunkte in UTC."""
    merged = {**(current or {}), **{key: value for key, value in raw.items() if value is not None}}
    kind = merged.get("kind") or "duty"
    if kind not in SHIFT_KINDS:
        raise DutyError(400, "Unbekannte Art des Blocks.")
    if not any(area.get("id") == merged.get("area_id") for area in roster.get("areas") or []):
        raise DutyError(400, "Bitte einen Bereich wählen.")
    if current is None or merged.get("user_id") != current.get("user_id"):
        if not await _active_account(db, merged.get("user_id")):
            raise DutyError(400, "Diese Person gibt es nicht (mehr).")
    days = plan_days(event, roster)
    if not days:
        raise DutyError(409, "Das Event hat noch keinen Termin – erst Beginn und Ende des Events eintragen.")
    day = duty_time.find_day(days, merged.get("event_day"))
    if not day:
        raise DutyError(400, "Diesen Tag gibt es im Event nicht.")
    # Schicht (#2718): Mit ``shift_id`` kommen Beginn und Ende aus der Schicht in diesem Bereich an diesem Tag. Eine Uhrzeit von
    # Hand ohne Schicht macht den Block zur freien Zeit; ohne beides bleibt die Schicht des Blocks (auch in einem anderen Bereich).
    if "shift_id" in raw:
        shift_id = raw.get("shift_id") or None
    elif current is not None and (raw.get("start") is not None or raw.get("end") is not None):
        shift_id = None
    else:
        shift_id = (current or {}).get("shift_id") or None
    if kind == "break":
        shift_id = None
    if shift_id:
        defs = duty_shift_defs.defs_of(roster)
        area = next((area for area in roster.get("areas") or [] if area.get("id") == merged["area_id"]), None)
        span = duty_shift_defs.cell_span(days, defs, area, day["date"], shift_id)
        if not span:
            defn = duty_shift_defs.def_by_id(defs, shift_id)
            if not defn:
                raise DutyError(400, "Diese Schicht gibt es nicht (mehr).")
            raise DutyError(400, f"Die Schicht „{defn['name']}“ gilt in {area.get('name') if area else 'diesem Bereich'} an diesem Tag "
                                 "nicht – bitte eine andere Schicht oder eine freie Uhrzeit wählen.")
        start, end = span
    else:
        if current is not None:
            # Was die Änderung nicht nennt, bleibt: dieselbe Wanduhr (auch an einem anderen Tag).
            start_clock, end_clock = duty_time.wall_clocks(current.get("start_at"), current.get("end_at"))
            merged.setdefault("start", start_clock)
            merged.setdefault("end", end_clock)
        try:
            start, end = duty_time.resolve(day, merged.get("start"), merged.get("end"))
        except duty_time.TimeError as exc:
            raise DutyError(400, str(exc)) from None
    # ``day_kind``: die Art des Tages beim Einteilen (Event-, Aufbau- oder Abbau-Tag). Wird das Event verschoben und der Tag ist
    # danach ein anderer, meldet die Prüfung das, bis die Leitung den Block wieder speichert oder „Geprüft“ sagt (Review #2635).
    return {"user_id": merged["user_id"], "area_id": merged["area_id"], "kind": kind, "event_day": day["date"],
            "start_at": start.isoformat(), "end_at": end.isoformat(), "day_kind": day.get("kind") or duty_time.EVENT,
            "shift_id": shift_id}


def _overlap_text(other: dict, names: dict[str, str]) -> str:
    start, end = as_utc(other.get("start_at")), as_utc(other.get("end_at"))
    what = "eine Pause" if other.get("kind") == "break" else "einen Dienst"
    who = names.get(other.get("user_id")) or "Die Person"
    return (f"{who} hat zu dieser Zeit schon {what} ({format_date(start, relative=False)} · {format_clock(start)}–{format_clock(end)}). "
            "Überschneidungen bei einer Person gehen nicht.")


async def save_shift(db, event: dict, raw: dict, expected, me: dict, shift_id: str | None = None) -> str:
    """Anlegen (``shift_id`` leer) oder ändern. Gesperrt ist nur die Überschneidung bei derselben Person."""
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        shifts = await load_shifts(db, roster)
        current = None
        if shift_id:
            current = next((shift for shift in shifts if shift["id"] == shift_id and not shift.get("removed")), None)
            if not current:
                raise DutyError(404, "Diesen Block gibt es nicht (mehr).")
            _guard_done([current])
        elif len(shifts) >= SHIFT_MAX:
            raise DutyError(400, f"Höchstens {SHIFT_MAX} Blöcke je Dienstplan.")
        values = await _shift_values(db, event, roster, raw, current)
        candidate = {**(current or {}), **values, "id": shift_id or "neu"}
        other = duty_checks.conflict(candidate, shifts)
        if other:
            raise DutyError(409, _overlap_text(other, {uid: p["name"] for uid, p in (await _people(db, [other.get("user_id")])).items()}))
        now = now_utc().isoformat()
        stored = await _bump(db, roster, expected, me, now)
        if current:
            # Neu gespeichert ist auch „Schicht geändert“ (#2718) erledigt - die Leitung hat den Dienst angesehen.
            await db.duty_shifts.update_one({"id": shift_id}, {"$set": {**values, "shift_moved": None, "updated_at": now, "updated_by": me["id"]}})
        else:
            shift_id = new_id()
            await db.duty_shifts.insert_one(_new_block(shift_id, event, stored, values, me, now))
    await _audit(db, "duty.shift.update" if current else "duty.shift.create", me, event,
                 {"shift_id": shift_id, "user_id": values["user_id"], "area_id": values["area_id"], "kind": values["kind"]})
    return shift_id


def _new_block(block_id: str, event: dict, roster: dict, values: dict, me: dict, now: str) -> dict:
    return {"id": block_id, "event_id": event["id"], "roster_id": roster["id"], **values, "published": None, "published_at": None,
            "removed": False, "seen_at": None, "created_at": now, "created_by": me["id"], "updated_at": now, "updated_by": me["id"]}


BULK_MAX = 50


async def save_shifts(db, event: dict, rows: list[dict], expected, me: dict) -> list[str]:
    """Mehrere Blöcke in einem Schritt (#2718, Schicht-Raster mit Mehrfachauswahl): jeder wie beim einzelnen Einteilen geprüft -
    mit Schicht (``shift_id``) oder freier Uhrzeit. Überschneidet sich einer mit einem anderen Block derselben Person (auch innerhalb
    dieser Auswahl), wird nichts angelegt (409); alles andere sind Hinweise. Alles in einer Fassung."""
    wanted = [row for row in rows or [] if isinstance(row, dict)]
    if not wanted:
        raise DutyError(400, "Bitte mindestens eine Person wählen.")
    if len(wanted) > BULK_MAX:
        raise DutyError(400, f"Höchstens {BULK_MAX} auf einmal.")
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        shifts = await load_shifts(db, roster)
        live = [shift for shift in shifts if not shift.get("removed")]
        # Gezählt wie beim einzelnen Einteilen (Review #2718): alle Blöcke des Plans, auch entfernte, die noch nicht gemeldet sind.
        if len(shifts) + len(wanted) > SHIFT_MAX:
            raise DutyError(400, f"Höchstens {SHIFT_MAX} Blöcke je Dienstplan.")
        built: list[dict] = []
        for index, raw in enumerate(wanted):
            values = await _shift_values(db, event, roster, {key: value for key, value in raw.items() if key != "id"}, None)
            candidate = {**values, "id": f"neu-{index}"}
            other = duty_checks.conflict(candidate, live + built)
            if other:
                names = {uid: person["name"] for uid, person in (await _people(db, [other.get("user_id")])).items()}
                raise DutyError(409, _overlap_text(other, names) + " Es wurde niemand eingeteilt.")
            built.append(candidate)
        now = now_utc().isoformat()
        stored = await _bump(db, roster, expected, me, now)
        docs = [_new_block(new_id(), event, stored, {key: value for key, value in row.items() if key != "id"}, me, now) for row in built]
        try:
            await db.duty_shifts.insert_many([dict(doc) for doc in docs])
        except Exception:
            # Nichts halb angelegt: was schon drin ist, geht wieder.
            await db.duty_shifts.delete_many({"id": {"$in": [doc["id"] for doc in docs]}})
            raise
    await _audit(db, "duty.shift.bulk_create", me, event, {"shift_ids": [doc["id"] for doc in docs], "count": len(docs)})
    return [doc["id"] for doc in docs]


# ---------------------------------------------------------------- Schichten (#2718)

def _retime(event: dict, roster: dict, defs: list[dict], areas: list[dict], shifts: list[dict], *, mark: bool) -> tuple[dict, list[dict]]:
    """Was die neuen Schichten bzw. Bereiche mit den Blöcken machen: Blöcke mit Schicht ziehen auf die neuen Zeiten, Pausen darin
    um denselben Versatz mit (passt eine nicht mehr, fällt sie weg). Gilt eine Schicht für einen Block nicht mehr (gelöscht, Tag
    abgewählt, „gilt hier nicht“), kommt 409 mit der Zahl - nichts ändert sich still. Überschneidet sich danach etwas bei einer
    Person, ebenso. Antwort: Änderungen je Block und die weggefallenen Pausen."""
    days = plan_days(event, roster)
    live = [shift for shift in shifts if not shift.get("removed")]
    by_area = {area["id"]: area for area in areas}
    names = {row["id"]: row["name"] for row in duty_shift_defs.defs_of(roster)} | {row["id"]: row["name"] for row in defs}
    lost: dict[tuple[str, str], int] = {}
    changes: dict[str, dict] = {}
    dropped: list[dict] = []
    for block in live:
        if not block.get("shift_id") or block.get("kind", "duty") != "duty":
            continue
        # Schon als geleistet bzw. nicht erschienen erfasst (Stufe 4): Der Dienst ist Geschichte und bleibt, wie er war - neue
        # Schicht-Zeiten gelten nur für die übrigen (QA #2843: sonst sperrte Tag 1 die Zeiten der späteren Tage).
        if block.get("done_state"):
            continue
        # Auf einem Tag, den der Plan nicht mehr hat (Event verschoben), bleibt der Dienst, wo er ist - der Hinweis „liegt an einem
        # Tag, den das Event nicht mehr hat“ sagt, wie er mit seiner Schicht auf einen Tag im Plan kommt (Review #2718).
        if not duty_time.find_day(days, block.get("event_day")):
            continue
        span = duty_shift_defs.cell_span(days, defs, by_area.get(block.get("area_id")), block.get("event_day"), block["shift_id"])
        if span is None:
            key = (names.get(block["shift_id"]) or "Schicht", (by_area.get(block.get("area_id")) or {}).get("name") or "Bereich")
            lost[key] = lost.get(key, 0) + 1
            continue
        start, end = span
        old_start, old_end = as_utc(block.get("start_at")), as_utc(block.get("end_at"))
        if (start, end) == (old_start, old_end):
            continue
        change = {"start_at": start.isoformat(), "end_at": end.isoformat()}
        if mark and block.get("published"):
            # Wieder genau wie veröffentlicht (Review #2718, L1): dann ist auch „Schicht geändert“ erledigt.
            published = block["published"]
            back = (as_utc(published.get("start_at")), as_utc(published.get("end_at"))) == (start, end)
            change["shift_moved"] = None if back else {"from_start_at": block.get("start_at"), "from_end_at": block.get("end_at")}
        changes[block["id"]] = change
        offset = start - old_start
        for pause in _pauses_in(live, block):
            moved_start, moved_end = as_utc(pause["start_at"]) + offset, as_utc(pause["end_at"]) + offset
            if start <= moved_start and moved_end <= end:
                changes[pause["id"]] = {"start_at": moved_start.isoformat(), "end_at": moved_end.isoformat()}
            else:
                dropped.append(pause)
    if lost:
        parts = [f"„{shift}“ in {area}: {count} {'Dienst' if count == 1 else 'Dienste'}" for (shift, area), count in sorted(lost.items())]
        raise DutyError(409, "Dort sind noch Dienste mit dieser Schicht eingeteilt – " + "; ".join(parts)
                        + ". Erst die Dienste entfernen oder auf eine freie Uhrzeit stellen.")
    gone = {pause["id"] for pause in dropped}
    candidates = [{**block, **changes[block["id"]]} for block in live if block["id"] in changes]
    rest = [block for block in live if block["id"] not in changes and block["id"] not in gone]
    for candidate in candidates:
        clash = duty_checks.conflict(candidate, rest + [other for other in candidates if other["id"] != candidate["id"]])
        if clash:
            raise DutyError(409, "Mit den neuen Zeiten hätte eine Person zwei Dienste gleichzeitig ("
                                 f"{_shift_line(candidate, by_area, names)} und {_shift_line(clash, by_area, names)}). Bitte zuerst einen "
                                 "der beiden ändern.")
    return changes, dropped


def _pauses_in(shifts: list[dict], duty: dict) -> list[dict]:
    span = duty_checks._span(duty)
    if not span:
        return []
    return [row for row in shifts if row.get("kind") == "break" and not row.get("removed") and row.get("user_id") == duty.get("user_id")
            and row.get("area_id") == duty.get("area_id") and duty_checks._span(row)
            and span[0] <= duty_checks._span(row)[0] and duty_checks._span(row)[1] <= span[1]]


def _retime_staffing(event: dict, roster: dict, old_defs: list[dict], new_defs: list[dict], old_areas: list[dict],
                     new_areas: list[dict]) -> tuple[list[dict], int]:
    """„Besetzung je Schicht“ zieht mit (Review #2718, N1): Ein Zeitraum der Besetzung, der genau der alten Zelle entsprach (Tag,
    Beginn, Ende), bekommt die neuen Zeiten der Zelle - bei neuen Schicht-Zeiten und bei eigenen Zeiten des Bereichs. Gilt die
    Schicht dort nicht mehr, bleibt er als freier Zeitraum stehen. Antwort: die Bereiche und wie viele Zeiträume mitgezogen sind."""
    days = plan_days(event, roster)
    before = {area["id"]: area for area in old_areas}
    out: list[dict] = []
    count = 0
    for area in new_areas:
        old_area = before.get(area["id"])
        moves: dict[tuple[str, str, str], tuple[str, str]] = {}
        for day in days if old_area and area.get("staffing") else []:
            for old_def in old_defs:
                new_def = duty_shift_defs.def_by_id(new_defs, old_def["id"])
                if not new_def or not duty_shift_defs.applies(old_def, day["date"], days) or not duty_shift_defs.applies(new_def, day["date"], days):
                    continue
                old_clocks = duty_shift_defs.cell_clocks(old_def, old_area)
                new_clocks = duty_shift_defs.cell_clocks(new_def, area)
                if old_clocks and new_clocks and old_clocks != new_clocks:
                    moves[(day["date"], *old_clocks)] = new_clocks
        if not moves:
            out.append(area)
            continue
        staffing = []
        for row in area["staffing"]:
            target = moves.get((row.get("event_day"), row.get("start"), row.get("end")))
            day = duty_time.find_day(days, row.get("event_day"))
            if not target or not day:
                staffing.append(row)
                continue
            try:
                start, end = duty_time.resolve(day, *target)
            except duty_time.TimeError:
                staffing.append(row)
                continue
            staffing.append({**row, "start": target[0], "end": target[1], "start_at": start.isoformat(), "end_at": end.isoformat()})
            count += 1
        out.append({**area, "staffing": sorted(staffing, key=lambda row: (row.get("start_at") or "", row.get("id") or ""))})
    return out, count


async def _write_retime(db, changes: dict, dropped: list[dict], me: dict, now: str) -> None:
    for block_id, values in changes.items():
        await db.duty_shifts.update_one({"id": block_id}, {"$set": {**values, "updated_at": now, "updated_by": me["id"]}})
    # Weggefallene Pausen wie „Entfernen“: veröffentlicht bleibt sie bis zum nächsten Veröffentlichen als „entfällt“ stehen.
    for pause in dropped:
        if pause.get("published"):
            await db.duty_shifts.update_one({"id": pause["id"]}, {"$set": {"removed": True, "updated_at": now, "updated_by": me["id"]}})
        else:
            await db.duty_shifts.delete_one({"id": pause["id"]})


async def save_shift_defs(db, event: dict, raw_list, expected, me: dict) -> dict:
    """Die Schichten des Events speichern (#2718) - die ganze Liste. Geänderte Zeiten ziehen die Blöcke mit; gelöschte Schichten
    nehmen ihre eigenen Zeiten in den Bereichen mit. Antwort: wie viele Blöcke mitgezogen sind und welche Pausen wegfielen."""
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        days = plan_days(event, roster)
        if not days:
            raise DutyError(409, "Das Event hat noch keinen Termin – erst Beginn und Ende des Events eintragen.")
        try:
            defs = duty_shift_defs.clean_defs(raw_list, days, duty_shift_defs.defs_of(roster))
        except duty_shift_defs.DefError as exc:
            raise DutyError(400, str(exc)) from None
        kept = {row["id"] for row in defs}
        areas = [{**area, "shift_overrides": [row for row in area.get("shift_overrides") or [] if row.get("shift_id") in kept]}
                 if area.get("shift_overrides") else area for area in roster.get("areas") or []]
        areas, staffing_moved = _retime_staffing(event, roster, duty_shift_defs.defs_of(roster), defs, roster.get("areas") or [], areas)
        shifts = await load_shifts(db, roster)
        changes, dropped = _retime(event, roster, defs, areas, shifts, mark=roster.get("published_version") is not None)
        now = now_utc().isoformat()
        rules = {**(roster.get("rules") or {}), **duty_checks.rules_of(roster), "shifts": defs}
        await _bump(db, roster, expected, me, now, {"rules": rules, "areas": areas})
        await _write_retime(db, changes, dropped, me, now)
    await _audit(db, "duty.shift_defs.update", me, event, {"count": len(defs), "moved": len(changes), "staffing": staffing_moved})
    areas_by_id = {area["id"]: area for area in areas}
    return {"moved": sum(1 for block in shifts if block["id"] in changes and block.get("kind", "duty") == "duty"),
            "dropped": [_shift_line(pause, areas_by_id) for pause in sorted(dropped, key=lambda pause: pause["start_at"])],
            "staffing": staffing_moved}


def _guard_done(blocks: list[dict]) -> None:
    """Ein als geleistet bzw. nicht erschienen erfasster Dienst (Stufe 4) bleibt, wie er ist - sonst stimmten die Stunden nicht."""
    reason = next((duty_done.locked_reason(block) for block in blocks if duty_done.locked_reason(block)), None)
    if reason:
        raise DutyError(409, reason)


def contact_area_ids(roster: dict | None, user: dict | None) -> set[str]:
    """Die Bereiche, in denen die Person Ansprechperson ist (Stufe 4, Teil 3) - nur bei einem veröffentlichten Plan, und nur, wenn sie
    es im veröffentlichten **und** im aktuellen Stand ist (QA TAB-314): Eintragen gilt erst mit dem Veröffentlichen, Austragen sofort."""
    if not roster or not user or not user.get("id") or roster.get("published_version") is None:
        return set()

    def mine(areas) -> set[str]:
        return {area["id"] for area in areas or [] if area.get("contact_user_id") == user["id"]}

    return mine(roster.get("published_areas")) & mine(roster.get("areas"))


def _settled(shifts: list[dict]) -> list[dict]:
    """Die Blöcke, wie die Helfer sie kennen: veröffentlicht und ohne offene Änderung. Nur diese sieht und erfasst die Ansprechperson -
    neue, umgeteilte oder verschobene Blöcke erst nach dem Veröffentlichen (QA TAB-314)."""
    return [shift for shift in shifts if shift.get("published") and not shift.get("removed") and not is_pending(shift)]


async def _has_own_published_duty(db, roster: dict, user: dict) -> bool:
    return bool(await db.duty_shifts.find_one({"roster_id": roster["id"], "published.user_id": user["id"]}, {"_id": 1}))


async def contact_view(db, event: dict, user: dict | None, now: datetime | None = None) -> dict:
    """„Geleistet“ für die Ansprechperson (Stufe 4, Teil 3): nur ihre Bereiche, dieselbe Form wie die Seite der Leitung (Teilmenge),
    damit das Web denselben Baustein nutzt. Ohne Bereich 404 wie ohne Plan. Kein Telefon, keine Hinweise, keine Wünsche."""
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    areas = contact_area_ids(roster, user)
    if not areas:
        raise DutyError(404, NOT_FOUND)
    current = now or now_utc()
    shifts = _settled(await load_shifts(db, roster))
    # Die eigenen Dienste stehen in „Mein Dienst“ - erfassen kann sie nur die Leitung, hier fehlen sie ganz.
    mine = [shift for shift in shifts if shift.get("area_id") in areas and shift.get("kind", "duty") == "duty"
            and shift.get("user_id") != user["id"]]
    people = await _people(db, {shift.get("user_id") for shift in mine})
    names = {uid: person["name"] for uid, person in people.items()}
    rows = []
    for shift in mine:
        rows.append({key: shift.get(key) for key in ("id", "area_id", "kind", "event_day", "start_at", "end_at")}
                    | {"name": (names.get(shift.get("user_id")) or "Unbekannt") if shift.get("user_id") else duty_done.GONE_NAME,
                       "minutes": duty_time.minutes(shift.get("start_at"), shift.get("end_at")),
                       **duty_done.shift_fields(shift, shifts, roster, current)})
    days = plan_days(event, roster)
    return {
        "event": {"id": event["id"], "name": event.get("name") or "Event", "slug": event.get("slug"), "days": days},
        "roster": {"published_version": roster.get("published_version"),
                   "areas": [{"id": area["id"], "name": area.get("name") or "Bereich", "color": area.get("color")}
                             for area in roster.get("areas") or [] if area["id"] in areas]},
        "shifts": sorted(rows, key=lambda row: (row.get("start_at") or "", row["name"].casefold())),
        "done": duty_done.summary(mine, roster, names, current),
        # Ohne eigenen Dienst gibt es kein „Mein Dienst“ zu verlinken (QA TAB-314).
        "own_duty": await _has_own_published_duty(db, roster, user),
    }


async def mark_done(db, event: dict, rows: list[dict], me: dict, *, as_contact: bool = False) -> int:
    """„Geleistet“ bzw. „nicht erschienen“ erfassen oder zurücksetzen (Stufe 4, ``services/duty_done.py``) - alles oder nichts.
    Keine neue Fassung des Plans und keine Nachricht: Es ist kein Umplanen, nur das Festhalten danach.

    ``as_contact`` (Stufe 4, Teil 3): Die Ansprechperson darf nur Dienste in ihren eigenen Bereichen erfassen - nie die eigenen
    (die erfasst die Leitung). Alles andere sieht sie nicht: ein fremder Dienst heißt 404 wie ein unbekannter."""
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        if not roster.get("id"):
            raise DutyError(409, "Erfassen geht erst, wenn der Plan veröffentlicht ist.")
        shifts = await load_shifts(db, roster)
        if as_contact:
            areas = contact_area_ids(roster, me)
            if not areas or roster.get("published_version") is None:
                raise DutyError(404, NOT_FOUND)
            by_id = {shift["id"]: shift for shift in _settled(shifts)}
            for row in rows or []:
                shift = by_id.get(row.get("shift_id"))
                if not shift or shift.get("area_id") not in areas:
                    raise DutyError(404, "Diesen Dienst gibt es in deinem Bereich nicht (mehr). Bitte neu laden.")
                if shift.get("user_id") == me["id"]:
                    raise DutyError(403, "Deine eigenen Dienste erfasst die Leitung.")
        try:
            planned = duty_done.resolve(rows, shifts, roster)
        except duty_done.DoneError as exc:
            raise DutyError(exc.status, exc.detail) from None
        now = now_utc().isoformat()
        # Gesammelt je gleichem Stand und gleichen Minuten - „alle offenen“ kann so viele Dienste treffen, wie der Plan hat (QA #2843).
        groups: dict[tuple, list[str]] = {}
        for shift_id, values in planned:
            groups.setdefault((values.get("done_state"), values.get("done_minutes")), []).append(shift_id)
        for (state, minutes), ids in groups.items():
            values = {"done_state": state, "done_minutes": minutes,
                      **({"done_at": now, "done_by": me["id"]} if state else {"done_at": None, "done_by": None})}
            await db.duty_shifts.update_many({"id": {"$in": ids}, "roster_id": roster["id"]}, {"$set": values})
    await _audit(db, "duty.shift.done", me, event, {"shift_ids": [shift_id for shift_id, _ in planned], "as_contact": as_contact,
                                                     "states": sorted({values.get("done_state") or "open" for _, values in planned})})
    return len(planned)


async def delete_shift(db, event: dict, shift_id: str, expected, me: dict) -> None:
    """Entfernen. War der Block schon veröffentlicht, bleibt er als „entfällt“ stehen, bis die Änderungen veröffentlicht sind."""
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        shift = await db.duty_shifts.find_one({"id": shift_id, "roster_id": roster.get("id") or "-", "removed": {"$ne": True}}, {"_id": 0})
        if not shift:
            raise DutyError(404, "Diesen Block gibt es nicht (mehr).")
        # Ein erfasster Dienst eines gelöschten Kontos (QA #2843) geht ganz - es gibt niemanden, dem er entfällt.
        gone = duty_done.is_gone(shift)
        if not gone:
            _guard_done([shift])
        now = now_utc().isoformat()
        await _bump(db, roster, expected, me, now)
        if gone:
            await db.duty_shifts.delete_one({"id": shift_id})
        elif shift.get("published"):
            await db.duty_shifts.update_one({"id": shift_id}, {"$set": {"removed": True, "updated_at": now, "updated_by": me["id"]}})
        else:
            await db.duty_shifts.delete_one({"id": shift_id})
    await _audit(db, "duty.shift.delete", me, event, {"shift_id": shift_id, "user_id": shift.get("user_id")})


async def apply_break_suggestions(db, event: dict, ids: list[str], expected, me: dict) -> int:
    """Pausen-Vorschläge übernehmen (Stufe 2): unter der Sperre neu gerechnet, übernommen wird nur, was dann noch genau so
    vorgeschlagen ist - sonst 409. Alles in einer Fassung."""
    from services import duty_breaks

    wanted = [str(item) for item in ids or [] if item]
    if not wanted:
        raise DutyError(400, "Bitte mindestens einen Vorschlag wählen.")
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        shifts = await load_shifts(db, roster)
        live = [shift for shift in shifts if not shift.get("removed")]
        names = {uid: person["name"] for uid, person in (await _people(db, {s.get("user_id") for s in live})).items()}
        suggestions = {row["id"]: row for row in duty_breaks.suggest(days=plan_days(event, roster), rules=duty_checks.rules_of(roster),
                                                                     areas=roster.get("areas") or [], shifts=live, names=names)}
        missing = [item for item in wanted if item not in suggestions]
        if missing:
            raise DutyError(409, "Die Vorschläge haben sich inzwischen geändert – bitte neu laden und noch einmal wählen.")
        if len(live) + len(wanted) > SHIFT_MAX:
            raise DutyError(400, f"Höchstens {SHIFT_MAX} Blöcke je Dienstplan.")
        day_kinds = {day["date"]: day.get("kind") or duty_time.EVENT for day in plan_days(event, roster)}
        rows = []
        for item in dict.fromkeys(wanted):
            row = suggestions[item]
            candidate = {"id": item, "user_id": row["user_id"], "area_id": row["area_id"], "kind": "break", "event_day": row["event_day"],
                         "start_at": row["start_at"], "end_at": row["end_at"]}
            if duty_checks.conflict(candidate, live + rows):
                raise DutyError(409, "Die Vorschläge haben sich inzwischen geändert – bitte neu laden und noch einmal wählen.")
            rows.append(candidate)
        now = now_utc().isoformat()
        stored = await _bump(db, roster, expected, me, now)
        for row in rows:
            await db.duty_shifts.insert_one({**row, "id": new_id(), "event_id": event["id"], "roster_id": stored["id"],
                                             "day_kind": day_kinds.get(row["event_day"], duty_time.EVENT), "published": None, "published_at": None,
                                             "removed": False, "seen_at": None, "created_at": now, "created_by": me["id"], "updated_at": now,
                                             "updated_by": me["id"]})
    await _audit(db, "duty.breaks.apply", me, event, {"count": len(rows)})
    return len(rows)


async def print_view(db, event: dict, *, phone: bool = False) -> dict:
    """Druck je Bereich bzw. Tag (Stufe 2) für die Leitung: der aktuelle Stand mit Namen (ohne entfernte Blöcke), das Telefon der
    Ansprechperson nur mit ``phone``. ``pending``/``draft``: der Ausdruck weicht vom veröffentlichten Stand ab."""
    roster = await load_roster(db, event)
    days = plan_days(event, roster)
    all_shifts = await load_shifts(db, roster)
    shifts = [shift for shift in all_shifts if not shift.get("removed")]
    areas = roster.get("areas") or []
    people = await _people(db, {s.get("user_id") for s in shifts} | {a.get("contact_user_id") for a in areas})
    names = {uid: person["name"] for uid, person in people.items()}
    head = _event_head(event, days)
    places = {place["key"]: place["name"] for place in head["locations"]}
    return {
        "event": {key: head[key] for key in ("id", "name", "slug", "status", "days", "start_date", "end_date")},
        "draft": roster.get("published_version") is None,
        "pending": has_pending(roster, all_shifts),
        "published_at": roster.get("published_at"),
        "phone": bool(phone),
        "areas": [{"id": area["id"], "name": area.get("name") or "Bereich", "color": area.get("color"), "place": area.get("place") or "",
                   "location": places.get(area.get("location_key")) or None,
                   "contact_name": names.get(area.get("contact_user_id")) if area.get("contact_user_id") else None,
                   "contact_phone": (area.get("contact_phone") or None) if phone else None} for area in areas],
        "blocks": [{"id": shift["id"], "area_id": shift.get("area_id"), "user_id": shift.get("user_id"), "kind": shift.get("kind") or "duty",
                    "name": (names.get(shift.get("user_id")) or "Unbekannt") if shift.get("user_id") else duty_done.GONE_NAME,
                    "event_day": shift.get("event_day"),
                    "start_at": shift.get("start_at"), "end_at": shift.get("end_at"), "shift_id": shift.get("shift_id")} for shift in shifts],
        # Druck mit Schicht-Spalten (#2718): die Schichten und je Tag, Schicht und Bereich die Zeit der Zelle.
        "shift_defs": [{key: row.get(key) for key in ("id", "name", "start", "end")} for row in duty_shift_defs.defs_of(roster)],
        "shift_cells": [{key: cell[key] for key in ("event_day", "shift_id", "area_id", "start", "end", "start_at", "end_at", "overridden")}
                        for cell in duty_shift_defs.cells(days, duty_shift_defs.defs_of(roster), areas, shifts)],
    }


async def mark_schedule_checked(db, event: dict, expected, me: dict) -> None:
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        if not roster.get("id"):
            return
        # „Geprüft“ erledigt auch den Hinweis „Absage zurückgenommen“ (Review #2635) - ohne Änderung am Plan gäbe es sonst
        # nichts zu veröffentlichen, und er bliebe stehen.
        await _bump(db, roster, expected, me, now_utc().isoformat(), {"schedule_changed_at": None, "reinstated": None})
        # „Geprüft“ bestätigt auch die Dienste, deren Tag sich durchs Verschieben geändert hat (Review #2635).
        kinds = {day["date"]: day.get("kind") or duty_time.EVENT for day in plan_days(event, roster)}
        for day_date, kind in kinds.items():
            await db.duty_shifts.update_many({"roster_id": roster["id"], "event_day": day_date, "day_kind": {"$exists": True, "$ne": kind}},
                                             {"$set": {"day_kind": kind}})
    await _audit(db, "duty.schedule_checked", me, event, {"roster_id": roster.get("id")})


# ---------------------------------------------------------------- Veröffentlichen

def _shift_line(values: dict, areas: dict[str, dict], shift_names: dict[str, str] | None = None) -> str:
    """„Sa 14. März · 10:00–14:00 · Einlass“ bzw. „… · Pause“ - ohne Telefon, ohne fremde Namen. Mit Schicht (#2718):
    „Sa 14. März · Früh 08:00–13:00 · Einlass“."""
    start, end = as_utc(values.get("start_at")), as_utc(values.get("end_at"))
    if not start or not end:
        return ""
    where = "Pause" if values.get("kind") == "break" else (areas.get(values.get("area_id")) or {}).get("name") or "Bereich"
    shift = (shift_names or {}).get(values.get("shift_id")) if values.get("shift_id") else None
    # In der doppelten Stunde im Oktober mit „(Sommerzeit)“/„(Winterzeit)“ (Review #2718, L3).
    clocks = duty_time.clock_range(start, end)
    when = f"{shift} {clocks}" if shift else clocks
    return f"{format_date(start, relative=False)} · {when} · {where}"


def _affected_users(shifts: list[dict], roster: dict) -> set[str]:
    users = set()
    for shift in shifts:
        if is_pending(shift):
            users.add(shift.get("user_id"))
            if shift.get("published"):
                users.add(shift["published"].get("user_id"))
    # Bereiche, die sich seit dem Veröffentlichen geändert haben: alle, die dort eingeteilt sind.
    changed = _changed_areas(roster)
    for shift in shifts:
        if not shift.get("removed") and shift.get("area_id") in changed:
            users.add(shift.get("user_id"))
    return {user for user in users if user}


def _changed_areas(roster: dict) -> dict[str, list[str]]:
    """Bereiche, deren Inhalt für Eingeteilte sich seit dem Veröffentlichen geändert hat - mit den geänderten Angaben."""
    before = {area["id"]: area for area in roster.get("published_areas") or []}
    out: dict[str, list[str]] = {}
    if roster.get("published_areas") is None:
        return out
    for area in roster.get("areas") or []:
        old = before.get(area["id"])
        if not old:
            continue
        labels = []
        for field, label in AREA_NOTICE_FIELDS.items():
            if (old.get(field) or None) != (area.get(field) or None) and label not in labels:
                labels.append(label)
        if labels:
            out[area["id"]] = labels
    return out


def _changes_for(user_id: str, shifts: list[dict], roster: dict) -> list[str]:
    """Genau die Änderungen dieser Person: neu, entfällt, geändert (mit altem Stand), geänderte Bereiche - in zeitlicher Folge."""
    areas = {area["id"]: area for area in _areas_by_id_list(roster)}
    published_areas = {area["id"]: area for area in roster.get("published_areas") or []}
    current_areas = {area["id"]: area for area in roster.get("areas") or []}
    # Schichten (#2718): der neue Stand mit den aktuellen Namen, der alte mit denen beim letzten Veröffentlichen.
    names_now = duty_shift_defs.names(roster)
    names_before = duty_shift_defs.names(roster, published=True)
    rows: list[tuple[str, str]] = []
    for shift in shifts:
        before = shift.get("published")
        mine_now = not shift.get("removed") and shift.get("user_id") == user_id
        mine_before = bool(before) and before.get("user_id") == user_id
        if mine_now and not mine_before:
            rows.append((shift["start_at"], f"Neu: {_shift_line(shift, current_areas, names_now)}"))
        elif mine_before and not mine_now:
            rows.append((before["start_at"], f"Entfällt: {_shift_line(before, published_areas or areas, names_before)}"))
        elif mine_now and before != _snapshot(shift):
            rows.append((shift["start_at"], f"Geändert: {_shift_line(shift, current_areas, names_now)} "
                                            f"(vorher {_shift_line(before, published_areas or areas, names_before)})"))
    changed = _changed_areas(roster)
    mine_areas = sorted({shift.get("area_id") for shift in shifts if not shift.get("removed") and shift.get("user_id") == user_id
                         and shift.get("kind", "duty") == "duty"} & set(changed))
    for area_id in mine_areas:
        rows.append(("~", f"Bereich {current_areas[area_id].get('name') or 'Bereich'}: {', '.join(changed[area_id])} geändert"))
    return [text for _key, text in sorted(rows, key=lambda row: row[0])]


async def _recipients(db, user_ids) -> list[dict]:
    ids = sorted({uid for uid in user_ids if uid})
    if not ids:
        return []
    rows = await db.users.find(
        {"id": {"$in": ids}, "is_active": {"$ne": False}, "is_banned": {"$ne": True}, "anonymized_at": None},
        {"_id": 0, "id": 1, "email": 1, "display_name": 1, "username": 1, "notification_preferences": 1, "newsletter_consent": 1},
    ).to_list(len(ids))
    return sorted(rows, key=lambda row: row["id"])


async def publish(db, event: dict, expected, me: dict) -> dict:
    """Entwurf → veröffentlicht, danach „Änderungen veröffentlichen“: unter der Sperre des Events wird der Stand zum Abbild; danach
    bekommt jede betroffene Person genau eine Nachricht mit genau ihren Änderungen (beim ersten Mal: ihre Dienste)."""
    async with _Locked(db, event):
        roster = await load_roster(db, event)
        expected = _check_version(roster, expected)
        shifts = await load_shifts(db, roster)
        first = roster.get("published_version") is None
        current = [shift for shift in shifts if not shift.get("removed")]
        if first and not current:
            raise DutyError(400, "Noch niemand ist eingeteilt – es gibt nichts zu veröffentlichen.")
        if not first and not has_pending(roster, shifts):
            raise DutyError(409, "Es gibt keine Änderungen zu veröffentlichen.")
        messages = outgoing(shifts, roster)
        now = now_utc().isoformat()
        stored = await _bump(db, roster, expected, me, now, {
            "status": "published", "published_version": expected + 1, "published_at": now, "published_by": me["id"],
            "published_areas": [_area_snapshot(area) for area in roster.get("areas") or []],
            # Die Namen der Schichten (#2718), wie die Eingeteilten sie in „Mein Dienst“ sehen.
            "published_shift_defs": duty_shift_defs.snapshot(duty_shift_defs.defs_of(roster)) or None,
            "reinstated": None,  # Der Hinweis „Absage zurückgenommen“ ist mit dem nächsten Veröffentlichen erledigt.
        })
        for shift in shifts:
            if shift.get("removed"):
                await db.duty_shifts.delete_one({"id": shift["id"]})
            elif shift.get("published") != _snapshot(shift):
                await db.duty_shifts.update_one({"id": shift["id"]}, {"$set": {"published": _snapshot(shift), "published_at": now,
                                                                               "shift_moved": None}})
        # Der Hinweis „Schicht geändert“ (#2718) ist mit dem Veröffentlichen erledigt.
        await db.duty_shifts.update_many({"roster_id": roster["id"], "shift_moved": {"$ne": None}}, {"$set": {"shift_moved": None}})
    # Weggefallene oder an eine andere Person gegangene Blöcke (Stufe 2): ``duty_requests.publish`` schließt ihre offenen
    # Änderungswünsche - die Person erfährt „entfällt“ ohnehin.
    gone = [shift["id"] for shift in shifts if shift.get("removed")
            or (shift.get("published") and shift["published"].get("user_id") != shift.get("user_id"))]
    version = stored["version"]
    starts: dict[str, str] = {}
    for shift in sorted(current, key=lambda row: row.get("start_at") or ""):
        starts.setdefault(shift["user_id"], shift["start_at"])
    # „Dein Dienst entfällt“ (Review #2635): wer nichts mehr hat, bekommt den Beginn des entfallenen Dienstes - sonst bliebe die
    # zeitkritische Nachricht in der Ruhezeit hängen.
    for shift in sorted(shifts, key=lambda row: (row.get("published") or {}).get("start_at") or ""):
        before = shift.get("published") or {}
        if before.get("user_id") and before.get("start_at"):
            starts.setdefault(before["user_id"], before["start_at"])
    sent = await _notify(db, event, stored, version, messages, starts=starts)
    await _audit(db, "duty.publish", me, event, {"roster_id": stored["id"], "version": version, "first": first,
                                                 "recipients": len(messages), **sent})
    return {"version": version, "first": first, "recipients": len(messages), **sent, "roster_id": stored["id"], "gone_shift_ids": gone}


TITLES = {"new": "Dein Dienstplan", "changed": "Dein Dienst hat sich geändert", "removed": "Dein Dienst entfällt"}


def duty_path(event: dict) -> str:
    """„Mein Dienst“ im Web - für Links innerhalb der Website (Liste „Mein Dienst“ in der Verwaltung)."""
    return f"/events/{event.get('slug') or event['id']}/dienst"


def notice_path(event: dict) -> str:
    """Der Link in Glocke, Push und Mail: ``/dienst/<event>``. Die Website leitet ihn auf „Mein Dienst“ weiter; die App (seit Stufe 3)
    öffnet für ``/dienst/<event>`` und ``/events/<event>/dienst`` ihren Screen „Mein Dienst“. ``/events/`` ist ein App Link, darum steht
    er nicht in der Mail – dort öffnet ``/dienst/…`` die Website."""
    return f"/dienst/{event.get('slug') or event['id']}"


async def _notify(db, event: dict, roster: dict, version: int, messages: dict[str, dict], *, starts: dict[str, str]) -> dict:
    """Je Person eine Benachrichtigung und eine Mail - Schlüssel aus Plan, Fassung und Person, auch bei zwei Läufen nur einmal."""
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    name = event.get("name") or "Event"
    path = notice_path(event)
    url = await build_public_url(path)
    notified = mails = 0
    users = {user["id"]: user for user in await _recipients(db, messages)}
    for user_id, message in sorted(messages.items()):
        user = users.get(user_id)
        if not user:
            continue
        lines = message["lines"]
        first = message["kind"] == "new"
        title = f"{name}: {TITLES[message['kind']]}"
        body = ("Du bist eingeteilt: " if first else "") + "; ".join(lines)
        key = f"duty:{roster['id']}:{version}:{user_id}"
        meta = {"category": CATEGORY, "event_id": event["id"], "dedupe_key": key, "unique_dedupe": True, "importance": "important"}
        if starts.get(user_id):
            meta.update({"timely": True, "starts_at": starts[user_id]})
        try:
            doc = await create_user_notification(user_id, title, body[:900], path, kind="duty_roster", meta=meta)
            notified += 1 if doc else 0
        except Exception:
            logger.warning("Dienstplan %s: Benachrichtigung %s nicht angelegt", log_safe(event["id"]), log_safe(user_id), exc_info=True)
        try:
            values = {"display_name": user.get("display_name") or user.get("username") or "", "event_name": name, "url": url}
            if first:
                result = await send_user_template(user, TEMPLATE_PUBLISHED, CATEGORY, never_collect=True, dedupe_key=key,
                                                  shifts="\n".join(lines), **values)
            else:
                result = await send_user_template(user, TEMPLATE_CHANGED, CATEGORY, never_collect=True, dedupe_key=key,
                                                  changes="\n".join(lines), **values)
            mails += 1 if result.get("ok") and not result.get("skipped") else 0
        except Exception:
            logger.warning("Dienstplan %s: Mail an %s nicht eingereiht", log_safe(event["id"]), log_safe(user_id), exc_info=True)
    return {"notified": notified, "mails": mails}


CANCEL_TITLE = "Dienst entfällt – Event abgesagt"
REINSTATED_TITLE = "Event findet doch statt – dein Dienst gilt wieder"


async def _notify_everyone(db, event: dict, *, key: str, title: str, intro: str, mail_intro: str, prefix: str) -> dict | None:
    """Eine Nachricht samt Mail an alle veröffentlicht Eingeteilten mit ihren veröffentlichten Blöcken - für Absage und
    zurückgenommene Absage. ``key`` (mit ``{roster}`` und ``{user}``) macht sie je Durchgang und Person einmalig. ``None``, wenn
    es keinen veröffentlichten Plan gibt."""
    from services.notification_preferences import send_user_template
    from services.user_notifications import build_public_url, create_user_notification

    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    if not roster or roster.get("published_version") is None:
        return None
    rows = await db.duty_shifts.find({"roster_id": roster["id"], "published.user_id": {"$ne": None}}, {"_id": 0, "published": 1}).to_list(SHIFT_MAX + 50)
    areas = {area["id"]: area for area in roster.get("published_areas") or []}
    blocks: dict[str, list[dict]] = {}
    for row in sorted((row["published"] for row in rows if row.get("published")), key=lambda block: block.get("start_at") or ""):
        if row.get("user_id"):
            blocks.setdefault(row["user_id"], []).append(row)
    name = event.get("name") or "Event"
    path = notice_path(event)
    url = await build_public_url(path)
    users = {user["id"]: user for user in await _recipients(db, blocks)}
    notified = mails = 0
    for user_id, own in sorted(blocks.items()):
        user = users.get(user_id)
        if not user:
            continue
        lines = [f"{prefix}{_shift_line(block, areas, duty_shift_defs.names(roster, published=True))}" for block in own]
        dedupe = key.format(roster=roster["id"], user=user_id)
        meta = {"category": CATEGORY, "event_id": event["id"], "dedupe_key": dedupe, "unique_dedupe": True, "importance": "important",
                "timely": True, "starts_at": own[0].get("start_at")}
        try:
            doc = await create_user_notification(user_id, f"{name}: {title}", (f"{intro} " + "; ".join(lines))[:900], path,
                                                 kind="duty_roster", meta=meta)
            notified += 1 if doc else 0
        except Exception:
            logger.warning("Dienstplan %s: Nachricht an %s nicht angelegt", log_safe(event["id"]), log_safe(user_id), exc_info=True)
        try:
            result = await send_user_template(user, TEMPLATE_CHANGED, CATEGORY, never_collect=True, dedupe_key=dedupe,
                                              display_name=user.get("display_name") or user.get("username") or "", event_name=name, url=url,
                                              changes="\n".join([mail_intro, *lines]))
            mails += 1 if result.get("ok") and not result.get("skipped") else 0
        except Exception:
            logger.warning("Dienstplan %s: Mail an %s nicht eingereiht", log_safe(event["id"]), log_safe(user_id), exc_info=True)
    return {"recipients": len(blocks), "notified": notified, "mails": mails}


async def notify_event_cancelled(db, event: dict, round_no: int) -> dict:
    """Das Event ist abgesagt: alle veröffentlicht Eingeteilten erfahren, dass ihre Dienste entfallen - je Absage-Durchgang
    (``cancel_round``) und Person genau einmal. Ein Plan im Entwurf hat niemanden zu benachrichtigen."""
    # Wieder abgesagt: der Hinweis „Absage zurückgenommen“ an der Verwaltungsseite gilt nicht mehr.
    await db.duty_rosters.update_one({"event_id": event["id"]}, {"$set": {"reinstated": None}})
    # Offene Änderungswünsche (Stufe 2) sind mit der Absage erledigt - still, „Dienst entfällt“ sagt es schon. Nimmt die Leitung die
    # Absage zurück, öffnen sie sich nicht von selbst wieder (Review #2635).
    await db.duty_requests.update_many({"event_id": event["id"], "open": True},
                                       {"$set": {"status": "obsolete", "updated_at": now_utc().isoformat()}, "$unset": {"open": ""}})
    # Der Grund der Absage (falls angegeben) steht in Glocke, Push und Mail (Review #2635).
    reason = str(event.get("cancel_reason") or "").strip().rstrip(".")
    because = f" Grund: {reason}." if reason else ""
    sent = await _notify_everyone(db, event, key=f"duty-cancel:{{roster}}:{int(round_no or 1)}:{{user}}", title=CANCEL_TITLE,
                                  intro=f"Das Event ist abgesagt.{because}",
                                  mail_intro=f"Das Event ist abgesagt – deine Dienste entfallen.{because}", prefix="Entfällt: ")
    if sent and sent["recipients"]:
        # Die offene Absage-Runde: Sie wird beantwortet („gilt wieder“), sobald das Event wieder geplant ist - auch über den
        # Umweg Entwurf (Review #2635).
        await db.duty_rosters.update_one({"event_id": event["id"]}, {"$set": {"cancel_open_round": int(round_no or 1)}})
    return sent or {"recipients": 0, "notified": 0, "mails": 0}


async def notify_event_reinstated(db, event: dict) -> dict:
    """Die Absage ist zurückgenommen (Review #2635, entschieden): Ist eine Absage-Runde offen (die Eingeteilten haben „entfällt“
    bekommen), erfahren alle veröffentlicht Eingeteilten „Event findet doch statt – dein Dienst gilt wieder“ mit ihren Zeiten -
    je Runde genau einmal: Wer die offene Runde zuerst schließt, schickt. Die Leitung sieht dazu einen Hinweis am Plan, bis
    „Geprüft“, zum nächsten Veröffentlichen oder einer neuen Absage. Ob der Status ein geplanter ist, prüft ``event_changes``."""
    nothing = {"recipients": 0, "notified": 0, "mails": 0}
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0, "id": 1, "cancel_open_round": 1})
    round_no = (roster or {}).get("cancel_open_round")
    if not round_no:
        return nothing
    claimed = await db.duty_rosters.update_one({"id": roster["id"], "cancel_open_round": round_no}, {"$set": {"cancel_open_round": None}})
    if claimed.modified_count != 1:
        return nothing
    sent = await _notify_everyone(db, event, key=f"duty-reinstated:{{roster}}:{int(round_no)}:{{user}}", title=REINSTATED_TITLE,
                                  intro="Das Event findet doch statt – deine Dienste gelten wieder:",
                                  mail_intro="Das Event findet doch statt – deine Dienste gelten wieder:", prefix="")
    if not sent or not sent["recipients"]:
        return nothing
    await db.duty_rosters.update_one({"id": roster["id"]}, {"$set": {"reinstated": {
        "at": now_utc().isoformat(), "round": int(round_no), "recipients": sent["recipients"]}}})
    return sent


# ---------------------------------------------------------------- „Mein Dienst“ (Eingeteilte)

async def my_view(db, event: dict, user: dict | None, now: datetime | None = None) -> dict:
    """Die eigenen Blöcke und der ganze veröffentlichte Plan - nur für Eingeteilte; alle anderen bekommen 404 wie ohne Plan."""
    if not user:
        raise DutyError(404, NOT_FOUND)
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0})
    if not roster or roster.get("published_version") is None:
        raise DutyError(404, NOT_FOUND)
    rows = await db.duty_shifts.find({"roster_id": roster["id"], "published": {"$ne": None}}, {"_id": 0}).to_list(SHIFT_MAX + 50)
    # Ohne Kennung (Konto gelöscht, Review #2635) steht ein Block nicht mehr im Plan der Helfer.
    published = [{**row["published"], "id": row["id"], "seen_at": row.get("seen_at"), "published_at": row.get("published_at"),
                  # Stufe 4: Geleistet bzw. nicht erschienen - nur am eigenen Block ausgegeben (``mine``), nie im ganzen Plan. Und nur,
                  # solange der Block auch jetzt noch dieser Person gehört: umgeteilt, aber nicht veröffentlicht, ist es der Stand
                  # eines anderen (QA #2850).
                  **({"done_state": row.get("done_state"), "done_minutes": row.get("done_minutes")}
                     if row.get("user_id") == row["published"].get("user_id") and not row.get("removed") else {})}
                 for row in rows if row.get("published") and row["published"].get("user_id")]
    mine = [row for row in published if row.get("user_id") == user["id"]]
    if not mine:
        raise DutyError(404, NOT_FOUND)
    areas = {area["id"]: area for area in roster.get("published_areas") or []}
    # Telefon der Ansprechperson (Bauplan): nur, wer im Bereich Dienst hat - eine Pause dort zählt nicht (Review #2635).
    my_areas = {row.get("area_id") for row in mine if row.get("kind", "duty") == "duty"}
    people = await _people(db, {row.get("user_id") for row in published} | {area.get("contact_user_id") for area in areas.values()})
    names = {uid: person["name"] for uid, person in people.items()}
    days = plan_days(event, roster)
    location_names = {place["key"]: place["name"] for place in _event_head(event, days)["locations"]}

    def area_view(area: dict) -> dict:
        own = area["id"] in my_areas
        return {"id": area["id"], "name": area.get("name") or "Bereich", "color": area.get("color"),
                "description": area.get("description") or "", "tasks": area.get("tasks") or [],
                "place": area.get("place") or "", "location": location_names.get(area.get("location_key")) or None,
                "contact_name": names.get(area.get("contact_user_id")) if area.get("contact_user_id") else None,
                # Telefon (Bauplan): nur, wer in diesem Bereich eingeteilt ist - sonst nie.
                "contact_phone": (area.get("contact_phone") or None) if own else None, "mine": own}

    # Schichten (#2718): Namen und Zeiten wie beim letzten Veröffentlichen.
    published_defs = roster.get("published_shift_defs") or duty_shift_defs.defs_of(roster)
    shift_names = duty_shift_defs.names(roster, published=True)

    def block(row: dict) -> dict:
        start, end = duty_time.wall_clocks(row.get("start_at"), row.get("end_at"))
        return {"id": row["id"], "kind": row.get("kind") or "duty", "area_id": row.get("area_id"), "event_day": row.get("event_day"),
                "start_at": row.get("start_at"), "end_at": row.get("end_at"), "start": start, "end": end,
                "minutes": duty_time.minutes(row.get("start_at"), row.get("end_at")),
                "shift_id": row.get("shift_id"), "shift_name": shift_names.get(row.get("shift_id")) if row.get("shift_id") else None}

    plan = []
    for day in days + [{"date": d} for d in sorted({row.get("event_day") for row in published} - {day["date"] for day in days})]:
        entries = []
        for area_id, area in areas.items():
            rows_here = sorted((row for row in published if row.get("area_id") == area_id and row.get("event_day") == day["date"]),
                               key=lambda row: (row.get("start_at") or "", names.get(row.get("user_id")) or ""))
            if rows_here:
                entries.append({"area_id": area_id, "blocks": [{**block(row), "name": names.get(row.get("user_id")) or "Unbekannt",
                                                                "me": row.get("user_id") == user["id"]} for row in rows_here]})
        if entries:
            plan.append({"date": day["date"], "areas": entries})
    seen_now = (now or now_utc()).isoformat()
    unseen = [row["id"] for row in mine if not row.get("seen_at") or (row.get("published_at") and row["seen_at"] < row["published_at"])]
    if unseen:
        await db.duty_shifts.update_many({"id": {"$in": unseen}}, {"$set": {"seen_at": seen_now}})
    from services.visibility import lead_can_see

    visible = event.get("status") != "draft" and await lead_can_see(user, event.get("visibility") or "public")
    # Stufe 2: Wünsche gehen nur zu Bereichen, die es im Plan noch gibt. Eigene Wünsche und Tausch-Anfragen hängt
    # ``duty_requests.my_view`` an.
    current_area_ids = {area["id"] for area in roster.get("areas") or []}
    # „Halber Tag frei“ (#2718): je eigenem Tag mit Schichten, an dem eine Schicht frei bleibt - „ab 13:00 frei“.
    own_days: dict[str, list[dict]] = {}
    for row in mine:
        if row.get("kind", "duty") == "duty":
            own_days.setdefault(row.get("event_day"), []).append(row)
    free_days = {}
    if len(published_defs) >= 2:
        for day_date, rows_today in own_days.items():
            free = duty_shift_defs.day_free(days, published_defs, day_date, rows_today)
            if free:
                free_days[day_date] = free
    # Eine offene Abfrage der Schicht-Wünsche (#2718) hängt ``duty_requests.my_view`` an (``shift_wishes``).
    return {
        "event": {"id": event["id"], "name": event.get("name") or "Event", "slug": event.get("slug"), "status": event.get("status"),
                  "cancelled": event.get("status") == "cancelled", "url": f"/events/{event.get('slug') or event['id']}" if visible else None,
                  "days": days},
        "published_at": roster.get("published_at"),
        "first_seen": bool(unseen),
        "mine": [{**block(row), **({"done_state": row["done_state"], "done_minutes": row.get("done_minutes") or 0}
                                   if row.get("done_state") in duty_done.STATES and row.get("kind", "duty") == "duty" else {})}
                 for row in sorted(mine, key=lambda row: row.get("start_at") or "")],
        "areas": [{**area_view(area), "wishable": area["id"] in current_area_ids} for area in areas.values()],
        "plan": plan,
        "day_free": free_days,
        # Stufe 4, Teil 3: Ansprechperson eines Bereichs - „Geleistet“ unter ``…/dienst/geleistet``.
        "contact_done_url": contact_path(event) if contact_area_ids(roster, user) else None,
    }


async def my_roster_rows(db, user: dict, now: datetime | None = None) -> list[dict]:
    """Für „Mein Dienst“ (``/users/me/duty``): je Event mit veröffentlichtem Dienst eine Zeile - bis kurz nach dem letzten Dienst."""
    if not user or not user.get("id"):
        return []
    current = now or now_utc()
    cutoff = (current - timedelta(hours=LISTED_AFTER_HOURS)).astimezone(timezone.utc).isoformat()
    rows = await db.duty_shifts.find({"published.user_id": user["id"], "published.end_at": {"$gte": cutoff}},
                                     {"_id": 0, "event_id": 1, "published": 1, "seen_at": 1, "published_at": 1}).to_list(500)
    by_event: dict[str, list[dict]] = {}
    for row in rows:
        by_event.setdefault(row["event_id"], []).append(row)
    if not by_event:
        return []
    events = {event["id"]: event for event in await db.events.find(
        {"id": {"$in": sorted(by_event)}}, {"_id": 0, "id": 1, "name": 1, "slug": 1, "status": 1, "parent_event_id": 1}).to_list(len(by_event))}
    parents = {event["id"]: event for event in await db.events.find(
        {"id": {"$in": sorted({e.get("parent_event_id") for e in events.values() if e.get("parent_event_id")})}},
        {"_id": 0, "id": 1, "name": 1}).to_list(50)}
    out = []
    for event_id, shifts in by_event.items():
        event = events.get(event_id)
        if not event:
            continue
        ordered = sorted(shifts, key=lambda row: row["published"].get("start_at") or "")
        upcoming = [row for row in ordered if (row["published"].get("end_at") or "") >= current.isoformat()]
        first = (upcoming or ordered)[0]["published"]
        out.append({
            "kind": "roster", "id": event_id, "title": event.get("name") or "Event", "slug": event.get("slug"),
            "url": duty_path({**event, "id": event_id}), "starts_at": first.get("start_at"), "ends_at": first.get("end_at"),
            "blocks": len([row for row in ordered if row["published"].get("kind", "duty") == "duty"]),
            "unseen": any(not row.get("seen_at") or (row.get("published_at") and row["seen_at"] < row["published_at"]) for row in shifts),
            "cancelled": event.get("status") == "cancelled",
            "parent": (parents.get(event.get("parent_event_id")) or {}).get("name"),
        })
    return sorted(out, key=lambda row: (row["starts_at"] or "9999", row["title"]))


def contact_path(event: dict) -> str:
    """„Geleistet“ der Ansprechperson im Web (Stufe 4, Teil 3)."""
    return f"/events/{event.get('slug') or event['id']}/dienst/geleistet"


async def my_contact_rows(db, user: dict | None, now: datetime | None = None) -> list[dict]:
    """Für „Mein Dienst“ im Web (QA TAB-314): je Event, in dem die Person Ansprechperson eines Bereichs ist, eine Zeile zu „Geleistet“ -
    auch ohne eigenen Dienst. Bis kurz nach dem letzten veröffentlichten Dienst in ihren Bereichen wie die Zeilen der Eingeteilten -
    und, solange dort noch etwas zu erfassen ist, bis zu ``CONTACT_OPEN_DAYS`` Tage danach: Erfasst wird ja erst hinterher."""
    if not user or not user.get("id"):
        return []
    current = now or now_utc()
    cutoff = (current - timedelta(hours=LISTED_AFTER_HOURS)).astimezone(timezone.utc).isoformat()
    open_cutoff = (current - timedelta(days=CONTACT_OPEN_DAYS)).astimezone(timezone.utc).isoformat()
    rosters = await db.duty_rosters.find({"published_version": {"$ne": None}, "published_areas.contact_user_id": user["id"],
                                          "areas.contact_user_id": user["id"]}, {"_id": 0}).to_list(200)
    found: list[tuple[dict, list[dict], set[str], int]] = []
    for roster in rosters:
        areas = contact_area_ids(roster, user)
        if not areas:
            continue
        shifts = [shift for shift in _settled(await load_shifts(db, roster))
                  if shift.get("area_id") in areas and shift.get("kind", "duty") == "duty" and shift.get("user_id") != user["id"]]
        if not shifts:
            continue
        last = max(shift.get("end_at") or "" for shift in shifts)
        open_count = sum(1 for shift in shifts if not shift.get("done_state") and duty_done.can_mark(shift, roster, current))
        if last >= cutoff or (open_count and last >= open_cutoff):
            found.append((roster, shifts, areas, open_count))
    if not found:
        return []
    events = {event["id"]: event for event in await db.events.find(
        {"id": {"$in": sorted({roster["event_id"] for roster, *_ in found})}},
        {"_id": 0, "id": 1, "name": 1, "slug": 1, "status": 1}).to_list(len(found))}
    out = []
    for roster, shifts, areas, open_count in found:
        event = events.get(roster["event_id"])
        if not event:
            continue
        out.append({
            "kind": "contact", "id": event["id"], "title": event.get("name") or "Event", "slug": event.get("slug"), "url": contact_path(event),
            "areas": [area.get("name") or "Bereich" for area in roster.get("areas") or [] if area["id"] in areas],
            "starts_at": min(shift.get("start_at") or "" for shift in shifts) or None,
            "open": open_count,
            "cancelled": event.get("status") == "cancelled",
        })
    return sorted(out, key=lambda row: (row["starts_at"] or "9999", row["title"]))


async def has_published_duty(db, user: dict | None, now: datetime | None = None) -> bool:
    """Merker für Web und App (``with_areas``): ein veröffentlichter Dienst, der noch bevorsteht oder eben erst war."""
    if not user or not user.get("id"):
        return False
    cutoff = ((now or now_utc()) - timedelta(hours=LISTED_AFTER_HOURS)).astimezone(timezone.utc).isoformat()
    # Zu Schicht-Wünschen Gefragte (#2718) prüft ``duty_shift_wishes.has_duty_or_invite`` dazu.
    return bool(await db.duty_shifts.find_one({"published.user_id": user["id"], "published.end_at": {"$gte": cutoff}}, {"_id": 1}))


# ---------------------------------------------------------------- Überblick (Leitung)

OVERVIEW_PAGE = 30
OVERVIEW_MAX = 300


def _overview_key(row: dict, current: datetime) -> tuple:
    """Kommende und laufende Events zuerst, nach Beginn; dann ohne Termin; zuletzt die vergangenen, das jüngste zuerst."""
    start = as_utc(row.get("start_date"))
    end = as_utc(row.get("end_date")) or start
    if start is None:
        return (1, 0.0, row["name"].casefold())
    if end and end < current:
        return (2, -end.timestamp(), row["name"].casefold())
    return (0, start.timestamp(), row["name"].casefold())


async def overview(db, now: datetime | None = None, limit: int = OVERVIEW_PAGE) -> dict:
    """Die Events der nächsten Zeit und der letzten 30 Tage mit dem Stand ihres Dienstplans - der Eingang für die Leitung. Kommende
    zuerst (nach Datum), vergangene zuletzt; ``limit`` Zeilen, ``more`` sagt, ob „Mehr laden“ noch etwas bringt (Review #2635)."""
    current = now or now_utc()
    limit = min(max(int(limit or OVERVIEW_PAGE), 1), OVERVIEW_MAX)
    since = (current - timedelta(days=30)).isoformat()
    events = await db.events.find(
        {"status": {"$nin": ["archived"]}, "$or": [{"end_date": {"$gte": since}}, {"start_date": {"$gte": since}},
                                                   {"start_date": None}, {"start_date": {"$exists": False}}]},
        {"_id": 0, "id": 1, "name": 1, "slug": 1, "status": 1, "start_date": 1, "end_date": 1, "parent_event_id": 1, "visibility": 1},
    ).to_list(OVERVIEW_MAX * 2)
    events.sort(key=lambda event: _overview_key({**event, "name": event.get("name") or "Event"}, current))
    more = len(events) > limit
    names = {event["id"]: event.get("name") for event in events}
    events = events[:limit]
    ids = [event["id"] for event in events]
    rosters = {row["event_id"]: row for row in await db.duty_rosters.find({"event_id": {"$in": ids}}, {"_id": 0}).to_list(len(ids) + 5)}
    roster_ids = [row["id"] for row in rosters.values()]
    shifts = await db.duty_shifts.find({"roster_id": {"$in": roster_ids}}, {"_id": 0}).to_list(SHIFT_MAX * 4) if roster_ids else []
    by_roster: dict[str, list[dict]] = {}
    for shift in shifts:
        by_roster.setdefault(shift["roster_id"], []).append(shift)
    rows = []
    for event in events:
        roster = rosters.get(event["id"])
        own = by_roster.get((roster or {}).get("id"), [])
        live = [shift for shift in own if not shift.get("removed")]
        rows.append({
            "id": event["id"], "name": event.get("name") or "Event", "slug": event.get("slug"), "status": event.get("status"),
            "start_date": event.get("start_date"), "end_date": event.get("end_date"),
            "parent": names.get(event.get("parent_event_id")) if event.get("parent_event_id") else None,
            "parent_event_id": event.get("parent_event_id"),
            "roster": None if not roster else {
                "status": roster.get("status") or "draft", "areas": len(roster.get("areas") or []),
                "people": len({shift.get("user_id") for shift in live if shift.get("kind", "duty") == "duty"}),
                "blocks": len([shift for shift in live if shift.get("kind", "duty") == "duty"]),
                "pending": has_pending(roster, own),
                "published_at": roster.get("published_at"), "schedule_changed": bool(roster.get("schedule_changed_at")),
                # Stufe 2: ``duty_requests.overview`` zählt daran die offenen Änderungswünsche.
                "id": roster["id"], "requests_open": 0,
            },
            "past": _overview_key(event | {"name": event.get("name") or "Event"}, current)[0] == 2,
        })
    return {"events": rows, "more": more, "limit": limit}


# ---------------------------------------------------------------- Rund ums Event

def schedule_moved(before: dict, after: dict) -> bool:
    """Haben sich Beginn, Ende oder die Tage des Events geändert? Zeitpunkte nach dem Moment verglichen - eine andere Schreibweise
    derselben Uhrzeit ist keine Verschiebung."""
    if any(as_utc(before.get(field)) != as_utc(after.get(field)) for field in ("start_date", "end_date")):
        return True
    return (before.get("days") or None) != (after.get("days") or None)


async def note_schedule_change(db, before: dict, after: dict) -> bool:
    """Das Event wurde verschoben - über die Maske, über Standorte, Pläne mit eigener Zeit oder eine entschiedene Abstimmung: Hinweis
    „Dienstplan prüfen“ an der Verwaltungsseite. Kein Block verschiebt sich von selbst. Gerufen an den Stellen, die ``start_date``
    und ``end_date`` schreiben (PATCH des Events, ``event_sites.write_places``)."""
    if not schedule_moved(before, after):
        return False
    result = await db.duty_rosters.update_one({"event_id": after["id"]}, {"$set": {"schedule_changed_at": now_utc().isoformat()}})
    return bool(result.matched_count)


async def delete_block_reason(db, event: dict) -> str | None:
    """Ein veröffentlichter Plan hält das Löschen auf - die Eingeteilten verließen sich darauf. Erst absagen (dann erfahren sie,
    dass ihr Dienst entfällt), dann archivieren. Ein Entwurf geht mit dem Event."""
    roster = await db.duty_rosters.find_one({"event_id": event["id"]}, {"_id": 0, "id": 1, "published_version": 1})
    if not roster or roster.get("published_version") is None:
        return None
    # Erfasste Stunden (Stufe 4) gingen mit - auch wenn alle Eingeteilten inzwischen gelöschte Konten sind (QA #2843).
    if await db.duty_shifts.find_one({"roster_id": roster["id"], "done_state": {"$ne": None}, "removed": {"$ne": True}}, {"_id": 1}):
        return ("Für dieses Event sind geleistete Dienste erfasst. Bitte archivieren statt löschen – sonst gingen die Stunden "
                "verloren.")
    if not await db.duty_shifts.find_one({"roster_id": roster["id"], "published.user_id": {"$ne": None}}, {"_id": 1}):
        return None
    return ("Für dieses Event gibt es einen veröffentlichten Dienstplan. Bitte das Event zuerst absagen – dann erfahren alle "
            "Eingeteilten, dass ihr Dienst entfällt – und danach archivieren statt löschen.")


async def archive_block_reason(db, event: dict, now: datetime | None = None) -> str | None:
    """Archivieren wie Löschen (Review #2635): Ein Event, das noch bevorsteht oder läuft, mit veröffentlichtem Plan ließe die
    Eingeteilten ohne Nachricht zurück. Abgesagt (sie wissen Bescheid) oder vorbei darf es ins Archiv."""
    if event.get("status") == "cancelled":
        return None
    end = as_utc(event.get("end_date")) or as_utc(event.get("start_date"))
    if end is not None and end < (now or now_utc()):
        return None
    if not await delete_block_reason(db, event):
        return None
    return ("Für dieses Event gibt es einen veröffentlichten Dienstplan, und es ist noch nicht vorbei. Bitte das Event zuerst "
            "absagen – dann erfahren alle Eingeteilten, dass ihr Dienst entfällt – und danach archivieren.")


async def forget_event(db, event_id: str) -> None:
    """Das Event wird gelöscht: Plan, Blöcke, Änderungs- und Schicht-Wünsche gehen mit."""
    await db.duty_shifts.delete_many({"event_id": event_id})
    await db.duty_rosters.delete_many({"event_id": event_id})
    await db.duty_requests.delete_many({"event_id": event_id})
    await db.duty_shift_wishes.delete_many({"event_id": event_id})


# ---------------------------------------------------------------- Datenschutz

async def scrub_person(db, user_id: str) -> None:
    """Kontolöschung (Review #2635): Die Kennung der Person verschwindet aus jedem Block und jedem Abbild, ohne dass der veröffentlichte
    Plan still eine Lücke bekommt.

    - Nie veröffentlichte Blöcke der Person gehen.
    - War der Block mit ihr veröffentlicht, bleibt er ohne Kennung als „frei geworden“ (``vacated``) stehen - die Leitung sieht die
      Lücke und einen Hinweis; mit „Änderungen veröffentlichen“ verschwindet er.
    - War er mit jemand anderem veröffentlicht und erst danach auf sie umgeteilt, gilt er als entfernt: die andere Person erfährt
      beim Veröffentlichen „Entfällt“.
    - Steht sie nur noch im Abbild (danach umgeteilt), fällt die Kennung dort heraus.
    - Als Ansprechperson fällt die Kennung samt Telefon aus jedem Bereich, auch aus dem veröffentlichten Abbild."""
    now = now_utc().isoformat()
    own = await db.duty_shifts.find({"user_id": user_id}, {"_id": 0}).to_list(SHIFT_MAX * 10)
    done_spans = [duty_checks._span(row) for row in own if row.get("done_state") and not row.get("removed") and duty_checks._span(row)]
    for shift in own:
        before = shift.get("published")
        span = duty_checks._span(shift)
        if shift.get("kind") == "break" and span and any(first <= span[0] and span[1] <= last for first, last in done_spans):
            # Eine Pause im erfassten Dienst ist mit ihm erledigt - niemand muss davon erfahren (QA #2843).
            await db.duty_shifts.delete_one({"id": shift["id"]})
            continue
        if shift.get("done_state") and not shift.get("removed"):
            # Schon erfasst (Stufe 4, QA #2843): Der Dienst bleibt ohne Kennung als Geschichte im Plan - samt Stand und Minuten. Das
            # Abbild bekommt denselben Stand, damit „Änderungen veröffentlichen“ nichts meldet und nichts löscht.
            anonymous = {**shift, "user_id": None}
            await db.duty_shifts.update_one({"id": shift["id"]}, {"$set": {"user_id": None, "published": _snapshot(anonymous),
                                                                           "vacated": False, "seen_at": None, "updated_at": now}})
            continue
        if not before:
            await db.duty_shifts.delete_one({"id": shift["id"]})
        elif before.get("user_id") == user_id:
            # „Frei geworden“ nur für einen veröffentlichten Dienst, der noch gilt - eine Pause oder ein schon entfernter Block ist
            # keine Lücke, die jemand füllen muss (Review #2635).
            vacated = not shift.get("removed") and before.get("kind", "duty") == "duty"
            await db.duty_shifts.update_one({"id": shift["id"]}, {"$set": {"user_id": None, "removed": True, "vacated": vacated, "seen_at": None,
                                                                           "published.user_id": None, "updated_at": now}})
        else:
            await db.duty_shifts.update_one({"id": shift["id"]}, {"$set": {"user_id": None, "removed": True, "updated_at": now}})
    await db.duty_shifts.update_many({"published.user_id": user_id}, {"$set": {"published.user_id": None}})
    # Als Leitung, die „geleistet“ erfasst hat (Stufe 4): nur die Kennung fällt heraus, der Stand bleibt.
    await db.duty_shifts.update_many({"done_by": user_id}, {"$set": {"done_by": None}})
    async for roster in db.duty_rosters.find({"$or": [{"areas.contact_user_id": user_id}, {"published_areas.contact_user_id": user_id}]},
                                             {"_id": 0, "id": 1, "areas": 1, "published_areas": 1}):
        def clean(areas):
            if areas is None:
                return None
            return [{**area, "contact_user_id": None, "contact_phone": None} if area.get("contact_user_id") == user_id else area
                    for area in areas]

        await db.duty_rosters.update_one({"id": roster["id"]}, {"$set": {"areas": clean(roster.get("areas") or []),
                                                                         "published_areas": clean(roster.get("published_areas"))}})


async def export_contacts(db, user_id: str) -> list[dict]:
    """Auskunft: wo die Person Ansprechperson ist - Event, Bereich und das eigene Telefon, keine anderen Personen."""
    out: list[dict] = []
    query = {"$or": [{"areas.contact_user_id": user_id}, {"published_areas.contact_user_id": user_id}]}
    for roster in await db.duty_rosters.find(query, {"_id": 0, "event_id": 1, "areas": 1, "published_areas": 1}).to_list(500):
        # Aktueller Stand und veröffentlichtes Abbild - je Bereich und Telefon einmal (Review #2635).
        for area in (roster.get("areas") or []) + (roster.get("published_areas") or []):
            row = {"event_id": roster["event_id"], "area": area.get("name"), "contact_phone": area.get("contact_phone")}
            if area.get("contact_user_id") == user_id and row not in out:
                out.append(row)
    return out


def export_shift(row: dict) -> dict:
    """Auskunft: der eigene Block - ohne Kennungen anderer Personen."""
    return {key: row.get(key) for key in ("id", "event_id", "area_id", "kind", "event_day", "start_at", "end_at", "shift_id", "removed",
                                          "published_at", "seen_at", "created_at", "updated_at", "done_state", "done_minutes",
                                          "done_at")}
