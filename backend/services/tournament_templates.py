"""Turnier aus Vorlage (#1658): fertige Vorlagen, eigene gespeicherte Vorlagen und das Kopieren eines Turniers.

Eine Vorlage ist der Teil eines Turniers, der sich von Mal zu Mal nicht ändert: Format, Teilnahme, Regeln, Preise,
Planung (Austragung, Ergebnis, Termine, Fristen), Discord- und Anzeige-Einstellungen und die Phasen mit ihren
Einstellungen. Was sich ändert, fragt das Anlegen ab: Titel, Beginn, Ort, Anmeldeschluss, wahlweise das Event - und
bei einer fertigen Vorlage das Spiel, weil sie keines kennt.

Nie übernommen werden Teilnehmer, Anmeldungen, Spiele, Ergebnisse, Zugangs-Links und das Startgeld (``billing`` hängt an
Rechnungen und am Bereich Finanzen). Check-in und Ende stehen als Abstand zum Beginn in der Vorlage und wandern mit dem
neuen Datum mit. Die Kopie entsteht immer als Entwurf.

Ohne Datenbank: die Route (``routes/tournament_template_routes.py``) liest und schreibt.
"""
from __future__ import annotations

import copy
from datetime import datetime, timedelta

from pydantic import ValidationError

from models import TournamentCreate, TournamentStageCreate
from services.date_text import as_utc, from_input

NAME_MAX = 80
SAVED_LIMIT = 100

# Was das Anlegen abfragt oder neu setzt - steht nie in einer Vorlage.
ASKED_FIELDS = frozenset({
    "title", "slug", "event_id", "location", "status",
    "registration_open_from", "registration_open_until", "check_in_from", "check_in_until", "start_date", "end_date",
})
# Startgeld und Kasse bleiben beim Turnier (Rechnungen, Bereich Finanzen) - eine Kopie fängt ohne an.
NEVER_COPIED = frozenset({"billing"})
TEMPLATE_FIELDS = tuple(
    name for name in TournamentCreate.model_fields if name not in ASKED_FIELDS and name not in NEVER_COPIED
)
# Laufzeit einer Phase (Auslosung, Setzliste, Zeitstempel) - gehört zum alten Turnier.
STAGE_RUNTIME_KEYS = frozenset({
    "seeds", "seed_order", "participants", "participant_ids", "registration_ids", "assignments", "draw", "draw_result",
    "draw_sets",
})
TIMING_KEYS = ("check_in_opens_minutes", "check_in_closes_minutes", "duration_minutes", "registration_closes_minutes")

ONSITE = {"event_mode": "local", "result_entry_mode": "staff_only", "schedule_mode": "fixed_by_staff"}
ONLINE = {"event_mode": "online", "result_entry_mode": "player_confirmed", "schedule_mode": "player_proposal"}

# Fertige Vorlagen. ``needs_game``: das Spiel wählt, wer anlegt; ``game_hint`` schlägt im Web ein passendes vor.
BUILTIN_TEMPLATES = (
    {
        "key": "ko-vor-ort",
        "name": "K.-o. vor Ort",
        "summary": "Ein Abend im Vereinslokal: Einzelausscheidung mit Spiel um Platz 3, die Turnierleitung ruft auf und trägt ein.",
        "game_hint": "",
        "settings": {
            "format": "single_elim", "team_mode": "solo", "team_size": 1, "best_of": 1, "bronze_match": True,
            "max_participants": 16, "min_participants": 4, "seeding_mode": "random", **ONSITE,
        },
        "timing": {"check_in_opens_minutes": 60, "check_in_closes_minutes": 10, "duration_minutes": 240,
                   "registration_closes_minutes": 24 * 60},
        "stages": [
            {"name": "Turnierbaum", "number": 1, "stage_type": "single_elimination", "match_type": "duel", "settings": {}},
        ],
    },
    {
        "key": "mario-kart-serie",
        "name": "Mario-Kart-Serie",
        "summary": "Vorläufe zu viert, die besten zwei kommen weiter bis ins Finale; je Lauf vier Rennen, gewertet vor Ort.",
        "game_hint": "mario kart",
        "settings": {
            "format": "ffa_custom_bracket", "team_mode": "solo", "team_size": 1, "best_of": 4,
            "max_participants": 16, "min_participants": 4, "seeding_mode": "random", **ONSITE,
        },
        "timing": {"check_in_opens_minutes": 45, "check_in_closes_minutes": 10, "duration_minutes": 180,
                   "registration_closes_minutes": 24 * 60},
        "stages": [
            {"name": "Vorläufe bis Finale", "number": 1, "stage_type": "ffa_custom_bracket", "match_type": "ffa",
             "settings": {"match_size": 4, "qualifiers_per_match": 2}},
        ],
    },
    {
        "key": "liga-spieltag",
        "name": "Liga-Spieltag",
        "summary": "Jeder gegen jeden über Wochen, ein Spieltag je Woche: die Teilnehmer machen den Termin aus und melden selbst.",
        "game_hint": "",
        "settings": {
            "format": "league", "team_mode": "solo", "team_size": 1, "best_of": 1,
            "max_participants": 8, "min_participants": 4, "seeding_mode": "random",
            "matchday_days": 7, "default_match_weekday": 3, "default_match_time": "19:30", **ONLINE,
        },
        "timing": {"duration_minutes": 8 * 7 * 24 * 60, "registration_closes_minutes": 3 * 24 * 60},
        "stages": [
            {"name": "Liga", "number": 1, "stage_type": "league", "match_type": "duel", "settings": {}},
        ],
    },
)
BUILTIN_BY_KEY = {template["key"]: template for template in BUILTIN_TEMPLATES}


def clean_name(value) -> str:
    return " ".join(str(value or "").split())[:NAME_MAX]


def name_key(value) -> str:
    return clean_name(value).casefold()


def _minutes_between(earlier, later) -> int | None:
    start, end = as_utc(earlier), as_utc(later)
    if not start or not end or end < start:
        return None
    return int((end - start).total_seconds() // 60)


def _clean_settings(raw: dict) -> dict:
    """Nur Felder des Anlege-Vertrags, und nur gültige: Ein Altwert, den ``TournamentCreate`` ablehnt, fällt weg und
    nimmt die Vorgabe - statt dass das ganze Anlegen scheitert."""
    settings = {name: copy.deepcopy(raw[name]) for name in TEMPLATE_FIELDS if name in raw and raw[name] is not None}
    for _ in range(len(settings) + 1):
        try:
            TournamentCreate.model_validate({**settings, "title": "Vorlage", "game_id": settings.get("game_id") or "-"})
            return settings
        except ValidationError as exc:
            bad = {str(error["loc"][0]) for error in exc.errors() if error.get("loc")}
            if not bad & settings.keys():
                return settings
            for name in bad:
                settings.pop(name, None)
    return settings


def _clean_stage(stage: dict, number: int) -> dict | None:
    settings = {key: copy.deepcopy(value) for key, value in (stage.get("settings") or {}).items()
                if key not in STAGE_RUNTIME_KEYS and not key.endswith("_at")}
    try:
        checked = TournamentStageCreate.model_validate({
            "name": clean_name(stage.get("name")) or f"Phase {number}", "number": number,
            "match_type": stage.get("match_type") or "duel", "stage_type": stage.get("stage_type") or "single_elimination",
            "settings": settings,
        })
    except ValidationError:
        return None
    return {key: value for key, value in checked.model_dump().items() if key != "status"}


def clean_stages(stages) -> list[dict]:
    ordered = sorted((s for s in stages or [] if isinstance(s, dict)), key=lambda s: int(s.get("number") or 0))
    cleaned = [_clean_stage(stage, index) for index, stage in enumerate(ordered, start=1)]
    return [stage for stage in cleaned if stage]


def snapshot(tournament: dict, stages: list[dict]) -> dict:
    """Die Vorlage aus einem bestehenden Turnier: Einstellungen, Phasen und die Zeiten als Abstand zum Beginn."""
    start = tournament.get("start_date")
    timing = {
        "check_in_opens_minutes": _minutes_between(tournament.get("check_in_from"), start),
        "check_in_closes_minutes": _minutes_between(tournament.get("check_in_until"), start),
        "duration_minutes": _minutes_between(start, tournament.get("end_date")),
        "registration_closes_minutes": _minutes_between(tournament.get("registration_open_until"), start),
    }
    return {
        "settings": _clean_settings(tournament),
        "timing": {key: value for key, value in timing.items() if value is not None},
        "stages": clean_stages(stages),
    }


def builtin_view(template: dict) -> dict:
    return {
        "kind": "builtin", "key": template["key"], "name": template["name"], "summary": template["summary"],
        "game_hint": template["game_hint"], "needs_game": True, "settings": copy.deepcopy(template["settings"]),
        "timing": dict(template["timing"]), "stages": copy.deepcopy(template["stages"]),
    }


def saved_view(row: dict, game_name: str | None = None) -> dict:
    settings = row.get("settings") or {}
    return {
        "kind": "saved", "id": row.get("id"), "name": row.get("name"), "summary": "",
        "source_tournament_id": row.get("source_tournament_id"), "source_title": row.get("source_title"),
        "needs_game": not settings.get("game_id"), "game_name": game_name,
        "settings": copy.deepcopy(settings), "timing": dict(row.get("timing") or {}),
        "stages": copy.deepcopy(row.get("stages") or []),
        "created_at": row.get("created_at"), "updated_at": row.get("updated_at"),
    }


def _before(start: datetime, minutes) -> str | None:
    if minutes is None:
        return None
    return (start - timedelta(minutes=int(minutes))).isoformat()


def build_create_payload(template: dict, answers: dict) -> dict:
    """Die Felder für ``TournamentCreate`` aus Vorlage und Antworten. Der Anmeldeschluss aus der Antwort geht vor dem
    Abstand der Vorlage; ohne Beginn bleiben alle Zeiten leer. ``ValueError`` mit Text für die Oberfläche."""
    title = " ".join(str(answers.get("title") or "").split())
    if not title:
        raise ValueError("Bitte einen Titel angeben.")
    settings = copy.deepcopy(template.get("settings") or {})
    game_id = answers.get("game_id") or settings.get("game_id")
    if not game_id:
        raise ValueError("Bitte ein Spiel wählen.")
    start = from_input(answers.get("start_date")) if answers.get("start_date") else None
    if answers.get("start_date") and not start:
        raise ValueError("Diesen Beginn gibt es nicht.")
    timing = template.get("timing") or {}
    payload = {**settings, "title": title, "game_id": game_id, "status": "draft"}
    location = " ".join(str(answers.get("location") or "").split())
    if location:
        payload["location"] = location
    if answers.get("event_id"):
        payload["event_id"] = answers["event_id"]
    if start:
        payload["start_date"] = start.isoformat()
        payload["check_in_from"] = _before(start, timing.get("check_in_opens_minutes"))
        payload["check_in_until"] = _before(start, timing.get("check_in_closes_minutes"))
        duration = timing.get("duration_minutes")
        payload["end_date"] = (start + timedelta(minutes=int(duration))).isoformat() if duration else None
        payload["registration_open_until"] = _before(start, timing.get("registration_closes_minutes"))
    if answers.get("registration_open_until"):
        deadline = from_input(answers["registration_open_until"])
        if not deadline:
            raise ValueError("Diesen Anmeldeschluss gibt es nicht.")
        if start and deadline > start:
            raise ValueError("Der Anmeldeschluss liegt nach dem Beginn.")
        payload["registration_open_until"] = deadline.isoformat()
    return {key: value for key, value in payload.items() if value is not None}


def same_stages(wanted: list[dict], created: list[dict]) -> bool:
    """Hat das Anlegen schon die Phasen der Vorlage gebaut (die Vorschau des Turnierbaums)? Dann bleibt sie stehen."""
    if len(wanted) != len(created):
        return False
    for want, have in zip(wanted, sorted(created, key=lambda s: int(s.get("number") or 0))):
        if (want.get("stage_type"), want.get("match_type")) != (have.get("stage_type"), have.get("match_type")):
            return False
        have_settings = have.get("settings") or {}
        if any(have_settings.get(key) != value for key, value in (want.get("settings") or {}).items()):
            return False
    return True
