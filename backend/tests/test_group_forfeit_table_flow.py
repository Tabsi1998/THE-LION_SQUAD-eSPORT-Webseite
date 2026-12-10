"""Kampflos in der Gruppentabelle (#2844): Wer gewertet wird, gewinnt, wer nicht erschienen ist, verliert - wie in der
Liga-Tabelle. Vorher zählte ein kampflos gewertetes Spiel in einer Gruppe (Turnier ohne Liga-Regeln) als Unentschieden,
und eine Gruppe nur aus kampflosen Wertungen stand punktgleich - mit #1778 zog dann niemand in die K.-o.-Phase ein.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services.competition_standings import group_standings  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _group_tournament(flow, count: int, group_count: int):
    staff = await flow.add_staff()
    flow.act_as(staff)
    tournament, _users, registrations = await flow.with_participants(count, format="groups")
    drawn = await flow.post(f"/api/tournaments/{tournament['id']}/groups/generate", json={"group_count": group_count})
    assert drawn.status_code == 200, drawn.text
    await flow.start(tournament)
    seed_of = {row["id"]: row["seed"] for row in registrations}
    return tournament, seed_of


async def _group_matches(flow, tournament, section):
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"],
                                                      "stage_type": "round_robin_groups"})
    rows = await flow.db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(500)
    return [match for match in rows if match.get("section") == section]


async def _walkover(flow, match, absent):
    response = await flow.post(f"/api/matches/{match['id']}/forfeit",
                               json={"forfeit_registration_id": absent, "note": "Nicht erschienen"})
    assert response.status_code == 200, response.text


async def _public_group_rows(flow, tournament, group_key):
    response = await flow.get(f"/api/tournaments/{tournament['id']}/standings")
    assert response.status_code == 200, response.text
    body = response.json()
    groups = body.get("standings") if isinstance(body, dict) else body
    group = next(row for row in groups if (row.get("group") or {}).get("group_key") == group_key)
    return {row["registration_id"]: row for row in group["standings"]}


async def _raw_group_rows(flow, tournament, group_key):
    """Die Tabelle, mit der der Einzug rechnet (``group_knockout``): direkt aus ``matches_v2``."""
    matches = await flow.db.matches_v2.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(500)
    registrations = await flow.db.tournament_registrations.find({"tournament_id": tournament["id"]},
                                                                {"_id": 0}).to_list(100)
    group = await flow.db.tournament_groups.find_one({"tournament_id": tournament["id"], "group_key": group_key},
                                                     {"_id": 0})
    table = group_standings(matches, registrations, [group], tournament=tournament)[0]["standings"]
    return {row["registration_id"]: row for row in table}


@pytest.mark.asyncio
async def test_one_walkover_gives_the_winner_three_points_and_the_absent_none(flow):
    tournament, _seed_of = await _group_tournament(flow, 8, 2)
    match = (await _group_matches(flow, tournament, "group_A"))[0]
    present, absent = [slot["registration_id"] for slot in match["slots"]]
    await _walkover(flow, match, absent)

    for rows in (await _public_group_rows(flow, tournament, "A"), await _raw_group_rows(flow, tournament, "A")):
        assert (rows[present]["won"], rows[present]["drawn"], rows[present]["points"]) == (1, 0, 3)
        assert (rows[absent]["lost"], rows[absent]["drawn"], rows[absent]["points"]) == (1, 0, 0)
        assert rows[present]["rank"] < rows[absent]["rank"]


@pytest.mark.asyncio
async def test_group_of_only_walkovers_has_a_clear_order_and_advances(flow):
    """Alle Spiele kampflos, der besser Gesetzte tritt immer an: eindeutige Reihenfolge 3-2-1-0 Siege, Einzug ohne
    Entscheidung der Leitung."""
    tournament, seed_of = await _group_tournament(flow, 8, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    for match in await _group_matches(flow, tournament, "group_A"):
        a, b = [slot["registration_id"] for slot in match["slots"]]
        await _walkover(flow, match, b if seed_of[a] < seed_of[b] else a)

    rows = await _raw_group_rows(flow, tournament, "A")
    by_seed = sorted(rows, key=seed_of.get)
    assert [rows[reg]["rank"] for reg in by_seed] == [1, 2, 3, 4]
    assert [rows[reg]["points"] for reg in by_seed] == [9, 6, 3, 0]
    assert sorted(row["rank"] for row in (await _public_group_rows(flow, tournament, "A")).values()) == [1, 2, 3, 4]

    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"],
                                                      "stage_type": "single_elimination"})
    knockout = await flow.db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(50)
    filled = {slot["source"]["raw"]: slot["registration_id"] for match in knockout for slot in match["slots"]
              if slot["source"].get("raw", "").startswith("G:A:")}
    assert filled == {"G:A:1": by_seed[0], "G:A:2": by_seed[1]}
    group = await flow.db.tournament_groups.find_one({"tournament_id": tournament["id"], "group_key": "A"})
    assert not (group or {}).get("advancement_conflict")
