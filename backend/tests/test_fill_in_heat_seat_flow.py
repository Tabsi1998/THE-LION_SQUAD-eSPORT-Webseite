"""Nachrücker in einen freien Platz eines Laufs (#2872, Generaltest Weberei Lions Cup).

Läufe zu viert mit Winner und Loser Bracket, nicht alle Plätze vergeben: ein Lauf der ersten Runde fährt nur zu dritt.
Wer nach dem Start eingecheckt wird, setzt sich auf den freien Platz eines Laufs, der noch nicht begonnen hat - wie
neben einem Freilos im Duell-Baum. Hat der Lauf begonnen oder ist er aufgerufen, bleibt der Platz zu.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services import scheduler  # noqa: E402

# Zwei Läufe zu viert in Schlangenlinie gesetzt, die zwei Besten ins Finale, Platz 3 und 4 ins Loser Bracket.
SCHEME = """[WB]
A=[1,4,5,8]
B=[2,3,6,7]
F=[W:A:1,W:A:2,W:B:1,W:B:2]

[LB]
LA=[L:A:1,L:A:2,L:B:1,L:B:2]
"""


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def seven_of_eight(flow) -> dict:
    """Sieben Eingecheckte auf acht Plätzen: ein Lauf fährt zu dritt, der andere zu viert. Gestartet."""
    tournament, _users, _registrations = await flow.with_participants(
        7, format="ffa_custom_bracket", event_mode="local", status="registration_open")
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"max_participants": 8}})
    await flow.db.tournament_stages.insert_one({
        "id": new_id(), "tournament_id": tournament["id"], "number": 1, "name": "Läufe",
        "stage_type": "ffa_custom_bracket", "match_type": "ffa", "status": "pending",
        "settings": {"schema": SCHEME, "match_size": 4, "qualifiers_per_match": 2, "min_players": 2},
        "created_at": now_utc().isoformat(), "updated_at": now_utc().isoformat(),
    })
    flow.act_as(await flow.add_staff())
    response = await flow.post(f"/api/tournaments/{tournament['id']}/status", json={"status": "check_in"})
    assert response.status_code == 200, response.text
    await flow.db.tournament_registrations.update_many({"tournament_id": tournament["id"]}, {"$set": {"status": "checked_in"}})
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {
        "check_in_until": (now_utc() - timedelta(minutes=1)).isoformat()}})
    await scheduler._safe_status_transitions()
    await flow.start(tournament)
    return tournament


async def by_key(flow, tournament: dict) -> dict[str, dict]:
    return {match["match_key"]: match for match in await flow.matches(tournament)}


def seated(match: dict) -> list[str]:
    return [slot["registration_id"] for slot in match.get("slots") or [] if slot.get("registration_id")]


def short_heat(matches: dict[str, dict]) -> str:
    """Der Lauf der ersten Runde, der nur zu dritt fährt."""
    [key] = [key for key in ("A", "B") if len(seated(matches[key])) == 3]
    return key


async def add_late(flow, tournament: dict, name: str = "Verspätet"):
    user = await flow.add_user(name=name)
    return await flow.post(f"/api/tournaments/{tournament['id']}/registrations",
                           json={"user_id": user["id"], "status": "checked_in"})


@pytest.mark.asyncio
async def test_a_late_arrival_takes_the_free_seat_of_a_heat_that_has_not_begun(flow):
    tournament = await seven_of_eight(flow)
    before = await by_key(flow, tournament)
    short = short_heat(before)
    assert before[short]["status"] == "ready"

    response = await add_late(flow, tournament)
    assert response.status_code == 200, response.text
    body = response.json()
    placement = body["placement"]
    assert placement["ok"] is True, placement
    assert placement["kind"] == "heat_seat" and placement["match_id"] == before[short]["id"]

    after = await by_key(flow, tournament)
    new_id_ = body["registration"]["id"]
    assert new_id_ in seated(after[short]) and len(seated(after[short])) == 4
    assert after[short]["status"] == "ready"
    # Nur ein Platz: sonst steht die Person in keinem anderen Lauf.
    assert sum(new_id_ in seated(match) for match in after.values()) == 1
    # Der volle Lauf schickt wieder zwei ins Finale und zwei ins Loser Bracket.
    losers = [row for row in after[short].get("advancement") or [] if row.get("flow") == "L"]
    assert len(losers) == 2


@pytest.mark.asyncio
async def test_a_called_heat_keeps_its_free_seat(flow):
    tournament = await seven_of_eight(flow)
    before = await by_key(flow, tournament)
    short = short_heat(before)
    heat = before[short]
    await flow.db.matches_v2.update_one({"id": heat["id"]}, {"$set": {"called_at": now_utc().isoformat()}})

    response = await add_late(flow, tournament)
    assert response.status_code == 200, response.text
    placement = response.json()["placement"]
    assert placement["ok"] is False and placement["reason"] == "no_free_place"
    assert len(seated((await by_key(flow, tournament))[short])) == 3
