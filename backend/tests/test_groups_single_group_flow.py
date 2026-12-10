"""Gruppen auslosen mit nur einer Gruppe (#2845).

Vorher bekam eine einzelne Gruppe im Format „Gruppenphase“ den Abschnitt ``round_robin`` statt ``group_A``. Dadurch
entstand keine Gruppe, und das Speichern endete in einem Serverfehler. Das traf nicht nur ``group_count: 1``: Bei
kleinen Feldern (bis sieben Plätze) ist eine Gruppe die Vorgabe, und bei wenigen Anmeldungen wird die Zahl gekappt.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services.custom_bracket import _auto_groups_schema, parse_custom_bracket_schema  # noqa: E402


def test_single_group_of_a_group_stage_is_group_a():
    specs = parse_custom_bracket_schema(_auto_groups_schema(4, 1, single_as_group=True))
    assert {spec.section for spec in specs} == {"group_A"}
    assert len(specs) == 6


def test_single_round_robin_keeps_its_section():
    """Das Format „Jeder gegen jeden“ bleibt ohne „Gruppe A“ über dem Spielplan."""
    specs = parse_custom_bracket_schema(_auto_groups_schema(4, 1))
    assert {spec.section for spec in specs} == {"round_robin"}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _groups_tournament(flow, count: int):
    staff = await flow.add_staff()
    flow.act_as(staff)
    tournament, _users, registrations = await flow.with_participants(count, format="groups")
    return tournament, registrations


@pytest.mark.asyncio
@pytest.mark.parametrize("body", [{"group_count": 1}, None])
async def test_one_group_is_drawn_as_group_a(flow, body):
    tournament, registrations = await _groups_tournament(flow, 4)
    url = f"/api/tournaments/{tournament['id']}/groups/generate"
    drawn = await flow.post(url, json=body) if body is not None else await flow.post(url)
    assert drawn.status_code == 200, drawn.text
    assert drawn.json()["group_count"] == 1
    assert drawn.json()["match_count"] == 6

    groups = await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)
    assert [group["name"] for group in groups] == ["Gruppe A"]
    assert sorted(groups[0]["participant_ids"]) == sorted(row["id"] for row in registrations)


@pytest.mark.asyncio
async def test_too_few_participants_for_the_requested_groups_still_draws(flow):
    """Drei Anmeldungen, zwei Gruppen gewünscht: gekappt auf eine Gruppe – ohne Serverfehler."""
    tournament, _registrations = await _groups_tournament(flow, 3)
    drawn = await flow.post(f"/api/tournaments/{tournament['id']}/groups/generate", json={"group_count": 2})
    assert drawn.status_code == 200, drawn.text
    assert drawn.json()["group_count"] == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("group_count", ["zwei", 0, -1, None])
async def test_invalid_group_count_is_a_clear_400(flow, group_count):
    tournament, _registrations = await _groups_tournament(flow, 4)
    drawn = await flow.post(f"/api/tournaments/{tournament['id']}/groups/generate",
                            json={"group_count": group_count})
    assert drawn.status_code == 400, drawn.text
    assert "Gruppen" in drawn.json()["detail"]


@pytest.mark.asyncio
async def test_knockout_after_a_single_group_is_possible(flow):
    """Eine Gruppe, die besten zwei ziehen ein: die K.-o.-Phase findet „Gruppe A“."""
    tournament, _registrations = await _groups_tournament(flow, 4)
    drawn = await flow.post(f"/api/tournaments/{tournament['id']}/groups/generate", json={"group_count": 1})
    assert drawn.status_code == 200, drawn.text
    knockout = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert knockout.status_code == 200, knockout.text
