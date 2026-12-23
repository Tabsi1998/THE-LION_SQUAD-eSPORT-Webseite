"""„Meine Ligen“ (#1643): Aufgaben hängen an der Anmeldung, nicht am Turnier.

Handelt jemand für zwei Co-Teams derselben Staffel, steht jede Aufgabe nur auf der Karte der Seite, die im Spiel steht.
Nur erfundene Kennungen.
"""
import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from services import league_mine, profile_visibility  # noqa: E402


@pytest.mark.asyncio
async def test_tasks_follow_the_registration_within_one_staffel(monkeypatch):
    registrations = [{"id": "reg-a", "tournament_id": "t-1"}, {"id": "reg-b", "tournament_id": "t-1"}]

    async def active(_db, _user):
        return registrations

    async def acting(_db, _registrations, _user_id):
        return {"reg-a", "reg-b"}

    async def rows(_db, _user_id, _user, scope=None, registration_ids=None):
        return [{"registration_id": "reg-a"}, {"registration_id": "reg-b"}]

    async def nothing(*_args, **_kwargs):
        return None

    async def overviews(_db, _user, limit=12):
        return [{"id": "m-1", "tournament_id": "t-1", "report_task": "report", "own_registration_ids": ["reg-a"]}], registrations

    async def match_tasks(_db, _user, _registrations):
        return [{"task": "schedule", "match_id": "m-2", "tournament_id": "t-1", "registration_ids": ["reg-b"]}]

    async def vetoes(_db, _acting):
        return [{"task": "veto", "match_id": "m-3", "registration_ids": ["reg-b"]}]

    async def scope(_viewer, _owner):
        return "self"

    monkeypatch.setattr(league_mine, "_active_registrations_for_user", active)
    monkeypatch.setattr(league_mine, "acting_ids_for", acting)
    monkeypatch.setattr(league_mine.league_current, "for_player", rows)
    monkeypatch.setattr(league_mine.league_guests, "mark", nothing)
    monkeypatch.setattr(league_mine, "own_match_overviews", overviews)
    monkeypatch.setattr(league_mine, "own_match_tasks", match_tasks)
    monkeypatch.setattr(league_mine, "_veto_tasks", vetoes)
    monkeypatch.setattr(profile_visibility, "scope_for", scope)

    data = await league_mine.for_me(None, {"id": "user-1"})
    tasks = {row["registration_id"]: [(task["kind"], task["match_id"]) for task in row["tasks"]] for row in data["leagues"]}
    assert tasks == {"reg-a": [("report", "m-1")], "reg-b": [("veto", "m-3"), ("schedule", "m-2")]}
