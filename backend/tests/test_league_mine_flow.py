"""„Meine Ligen“ in der App (#1643) über die echte Route ``/api/mobile/leagues``.

- Spieler im Kader: beide Co-Teams mit Abzeichen, Platz und nächstem Spiel, aber ohne Aufgaben (sie handeln nicht für die Seite).
- Leitung des Hauptteams ohne Platz im Kader: dieselben Staffeln mit ``can_act`` und den Aufgaben ihrer Seite - Map-Veto am Zug und
  Terminvorschlag beantworten, jeweils nur in der Staffel, zu der das Spiel gehört; das Veto der Gegenseite ist keine Aufgabe.
- „Mein nächstes Spiel“: das früheste angesetzte Spiel über alle Ligen.
- Gast: 401; ohne Liga: leere Liste.

Nur erfundene Namen.
"""
import pathlib
import sys
from datetime import datetime, timedelta, timezone

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from test_league_current_flow import PERSON, two_levels  # noqa: E402
from test_league_overall_flow import ok  # noqa: E402

ROUTE = "/api/mobile/leagues"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def soon(days: int) -> str:
    return (datetime.now(timezone.utc) + timedelta(days=days)).replace(microsecond=0).isoformat()


async def open_match(flow, tournament: dict, registration_id: str) -> dict:
    """Ein noch offenes Spiel der Staffel mit ``registration_id`` auf einer Seite."""
    for match in await flow.db.matches_v2.find({"tournament_id": tournament["id"], "status": {"$nin": ["completed", "forfeit"]},
                                                "is_preview": {"$ne": True}}, {"_id": 0}).to_list(None):
        sides = [slot.get("registration_id") for slot in match.get("slots") or []]
        if registration_id in sides and len([side for side in sides if side]) == 2:
            return match
    raise AssertionError("kein offenes Spiel gefunden")


def other_side(match: dict, registration_id: str) -> str:
    return next(slot["registration_id"] for slot in match["slots"] if slot.get("registration_id") not in (None, registration_id))


async def as_person(flow, user_id: str) -> dict:
    flow.act_as(await flow.db.users.find_one({"id": user_id}, {"_id": 0}))
    return ok(await flow.get(ROUTE))


@pytest.mark.asyncio
async def test_player_sees_both_co_teams_without_tasks(flow):
    world = await two_levels(flow)
    data = await as_person(flow, PERSON)
    rows = data["leagues"]
    assert [row["badge"]["level"] for row in rows] == [1, 2], "beste Liga N oben, wie im Profil"
    assert rows[0]["registration_id"] == world["extra"] and rows[0]["rank"] == 1
    assert all(row["can_act"] is False and row["tasks"] == [] for row in rows), "ohne Captain handelt die Teamleitung"


@pytest.mark.asyncio
async def test_team_lead_gets_veto_and_schedule_tasks_in_the_right_staffel(flow):
    world = await two_levels(flow)
    # Die Mitgliedschaft der Leitung, wie sie die Startseite liest (``team_members``).
    await flow.db.team_members.insert_one({"user_id": "captain-1", "team_id": "team-1", "role": "captain"})
    lower_reg = f"{world['lower']['id']}-reg-1"
    veto_match = await open_match(flow, world["lower"], lower_reg)
    at = soon(2)
    await flow.db.matches_v2.update_one({"id": veto_match["id"]}, {"$set": {
        "scheduled_at": at,
        "flow": {"veto": {"status": "running", "for_at": at, "rev": 0, "step": 0, "team_a": lower_reg,
                          "team_b": other_side(veto_match, lower_reg), "deadline_at": soon(3),
                          "template": {"steps": [{"kind": "ban", "team": "A"}, {"kind": "ban", "team": "B"}]}}}}})
    proposal_match = await open_match(flow, world["upper"], world["extra"])
    await flow.db.matches_v2.update_one({"id": proposal_match["id"]}, {"$set": {"schedule_status": "proposed"}})
    await flow.db.match_schedule_proposals.insert_one({
        "id": "proposal-1", "match_id": proposal_match["id"], "status": "pending", "scheduled_at": soon(5),
        "actor_registration_id": other_side(proposal_match, world["extra"])})

    data = await as_person(flow, "captain-1")
    rows = {row["registration_id"]: row for row in data["leagues"]}
    assert set(rows) == {lower_reg, world["extra"]}, "die Teamleitung sieht ihre Co-Teams, auch ohne Platz im Kader"
    assert all(row["can_act"] for row in rows.values())
    assert [(task["kind"], task["match_id"]) for task in rows[lower_reg]["tasks"]] == [("veto", veto_match["id"])]
    veto_task = rows[lower_reg]["tasks"][0]
    assert veto_task["opponent"] == rows[lower_reg]["next_match"]["opponent"] and veto_task["opponent"].startswith("Probe ")
    assert veto_task["at"], "die Frist des Vetos steht an der Aufgabe"
    assert [(task["kind"], task["match_id"]) for task in rows[world["extra"]]["tasks"]] == [("schedule", proposal_match["id"])]
    assert data["next_match"]["match_id"] == veto_match["id"] and data["next_match"]["badge"]["level"] == 2

    # Gegenprobe: Ist die Gegenseite im Veto am Zug, hat die eigene Seite nichts zu tun.
    await flow.db.matches_v2.update_one({"id": veto_match["id"]}, {"$set": {"flow.veto.step": 1}})
    rows = {row["registration_id"]: row for row in (await as_person(flow, "captain-1"))["leagues"]}
    assert rows[lower_reg]["tasks"] == []


@pytest.mark.asyncio
async def test_guest_is_refused_and_outsider_sees_nothing(flow):
    await two_levels(flow)
    flow.act_as(None)
    assert (await flow.get(ROUTE)).status_code == 401
    outsider = await flow.add_user(role="user")
    flow.act_as(outsider)
    assert ok(await flow.get(ROUTE)) == {"leagues": [], "next_match": None}
