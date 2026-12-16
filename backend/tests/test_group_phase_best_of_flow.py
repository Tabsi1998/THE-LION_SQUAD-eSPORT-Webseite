"""Best of je Phase und Runde (#1778, Teil 2): Gruppe Bo1, K.-o. Bo3, Finale Bo5 - frei einstellbar.

Der Wert steht am Spiel. Ändert die Leitung die Einstellung, bekommen nur Spiele den neuen Wert, die noch nicht begonnen
haben und die niemand einzeln geändert hat; gewertete Spiele bleiben bei ihren Regeln.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services.phase_best_of import clean_settings, stage_value  # noqa: E402


# ---------------------------------------------------------------- rein

def test_stage_value_round_then_phase_then_none():
    settings = {"best_of": 3, "best_of_rounds": [{"round": 3, "best_of": 5}], "bronze_best_of": None}
    assert stage_value(settings, {"round": 1}, 3) == 3
    assert stage_value(settings, {"round": 3}, 3) == 5
    assert stage_value(settings, {"section": "BRONZE", "round": 1}, 3) == 5, "Platz 3 wie das Finale, ohne eigene Zahl"
    assert stage_value({**settings, "bronze_best_of": 1}, {"section": "BRONZE"}, 3) == 1
    assert stage_value({}, {"round": 2}, 3) is None, "ohne Einstellung gilt das Turnier"


def test_clean_settings_refuses_rounds_outside_the_tree():
    _out, problem = clean_settings({"best_of_rounds": [{"round": 4, "best_of": 5}]}, 3)
    assert problem and "Runde 4" in problem
    _out, problem = clean_settings({"best_of_rounds": [{"round": 2, "best_of": 3}, {"round": 2, "best_of": 5}]}, 3)
    assert problem and "doppelt" in problem
    out, problem = clean_settings({"best_of": 3, "best_of_rounds": [{"round": 2, "best_of": None}]}, 3)
    assert problem is None and out["best_of_rounds"] == [], "leere Zeile heißt: wie die Phase"


# ---------------------------------------------------------------- Abläufe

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
    return tournament, {row["id"]: row["seed"] for row in registrations}


async def _stage_matches(flow, tournament, stage_type):
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"], "stage_type": stage_type})
    return await flow.db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(500)


async def _report(flow, match, winner, loser, score):
    return await flow.post(f"/api/matches/{match['id']}/result", json={"results": [
        {"registration_id": winner, "rank": 1, "score": score[0]},
        {"registration_id": loser, "rank": 2, "score": score[1]},
    ]})


async def _play_groups(flow, tournament, seed_of, sections=None):
    for match in await _stage_matches(flow, tournament, "round_robin_groups"):
        if sections and match.get("section") not in sections:
            continue
        a, b = [slot["registration_id"] for slot in match["slots"]]
        winner = a if seed_of[a] < seed_of[b] else b
        response = await _report(flow, match, winner, b if winner == a else a, (1, 0))
        assert response.status_code == 200, response.text


BEST_OF = {"group_best_of": 1, "knockout_best_of": 3, "best_of_rounds": [{"round": 3, "best_of": 5}],
           "bronze_best_of": 3}


@pytest.mark.asyncio
async def test_groups_bo1_knockout_bo3_final_bo5_through_to_one_winner(flow):
    """Die Abnahme aus dem Issue: 16 Teilnehmer, 4 Gruppen zu 4, Top 2 → Viertelfinale, Finale Bo5."""
    tournament, seed_of = await _group_tournament(flow, 16, 4)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout",
                            json={"per_group": 2, "bronze_match": True, "best_of": BEST_OF})
    assert built.status_code == 200, built.text

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    by_round = {}
    for match in knockout:
        key = "bronze" if match.get("section") == "BRONZE" else match["round"]
        by_round.setdefault(key, set()).add(match.get("best_of"))
    assert by_round == {1: {3}, 2: {3}, 3: {5}, "bronze": {3}}
    assert {match.get("best_of") for match in await _stage_matches(flow, tournament, "round_robin_groups")} == {1}

    overview = await flow.get(f"/api/tournaments/{tournament['id']}/groups/best-of")
    assert overview.status_code == 200, overview.text
    assert overview.json()["knockout"]["rounds"] == [
        {"round": 1, "best_of": 3}, {"round": 2, "best_of": 3}, {"round": 3, "best_of": 5}]
    assert overview.json()["knockout"]["bronze"] == 3
    assert overview.json()["group_best_of"] == 1

    await _play_groups(flow, tournament, seed_of)
    for _round in range(2):
        for match in await _stage_matches(flow, tournament, "single_elimination"):
            if match["status"] != "ready" or match.get("section") == "BRONZE":
                continue
            a, b = [slot["registration_id"] for slot in match["slots"]]
            response = await _report(flow, match, a, b, (2, 1))
            assert response.status_code == 200, response.text

    matches = await _stage_matches(flow, tournament, "single_elimination")
    final = next(match for match in matches if match["round"] == 3 and match.get("section") != "BRONZE")
    assert final["status"] == "ready"
    a, b = [slot["registration_id"] for slot in final["slots"]]
    too_short = await _report(flow, final, a, b, (2, 1))
    assert too_short.status_code == 422, "im Finale (Bo5) reichen zwei Siege nicht"
    assert "Best of 5" in too_short.text
    done = await _report(flow, final, a, b, (3, 2))
    assert done.status_code == 200, done.text

    final = await flow.db.matches_v2.find_one({"id": final["id"]}, {"_id": 0})
    assert final["status"] == "completed" and final["results"][0]["registration_id"] == a
    log = await flow.db.audit_logs.find_one({"action": "tournament.groups.knockout"})
    assert log["data"]["best_of"]["best_of_rounds"] == [{"round": 3, "best_of": 5}]


@pytest.mark.asyncio
async def test_change_while_running_keeps_played_and_single_overrides(flow):
    """Bo3 → Bo5 mitten im Turnier: gespielte und einzeln geänderte Spiele behalten ihr Best of."""
    tournament, seed_of = await _group_tournament(flow, 16, 4)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout",
                            json={"per_group": 2, "best_of": {"knockout_best_of": 3}})
    assert built.status_code == 200, built.text
    await _play_groups(flow, tournament, seed_of)
    first = sorted((m for m in await _stage_matches(flow, tournament, "single_elimination") if m["round"] == 1),
                   key=lambda m: m["order"])
    a, b = [slot["registration_id"] for slot in first[0]["slots"]]
    assert (await _report(flow, first[0], a, b, (2, 0))).status_code == 200
    # Einzeln geändert, wie über den Matchplan.
    await flow.db.matches_v2.update_one({"id": first[1]["id"]}, {"$set": {"best_of": 7}})

    url = f"/api/tournaments/{tournament['id']}/groups/best-of"
    changed = await flow.put(url, json={"knockout_best_of": 5, "best_of_rounds": [{"round": 3, "best_of": 7}]})
    assert changed.status_code == 200, changed.text
    assert changed.json()["kept"] == 2, "das gewertete und das einzeln geänderte Spiel behalten ihren Wert"

    by_id = {m["id"]: m for m in await _stage_matches(flow, tournament, "single_elimination")}
    assert by_id[first[0]["id"]]["best_of"] == 3, "gewertet bleibt Bo3"
    assert by_id[first[1]["id"]]["best_of"] == 7, "einzeln geändert bleibt"
    assert {by_id[m["id"]]["best_of"] for m in first[2:]} == {5}
    final = next(m for m in by_id.values() if m["round"] == 3)
    assert final["best_of"] == 7

    # Zurück auf „wie am Turnier“: die offenen Spiele haben keinen eigenen Wert mehr.
    cleared = await flow.put(url, json={})
    assert cleared.status_code == 200, cleared.text
    by_id = {m["id"]: m for m in await _stage_matches(flow, tournament, "single_elimination")}
    assert by_id[first[0]["id"]]["best_of"] == 3
    assert by_id[first[1]["id"]]["best_of"] == 7
    assert all(not by_id[m["id"]].get("best_of") for m in first[2:])
    assert await flow.db.audit_logs.count_documents({"action": "tournament.groups.best_of"}) == 2


@pytest.mark.asyncio
async def test_group_best_of_change_keeps_played_group_matches(flow):
    """Gruppe auf Bo3 umgestellt, nachdem Gruppe A gespielt hat: deren Spiele bleiben Bo1 - auch ohne eigenen Wert."""
    tournament, seed_of = await _group_tournament(flow, 8, 2)
    await _play_groups(flow, tournament, seed_of, sections={"group_A"})
    response = await flow.put(f"/api/tournaments/{tournament['id']}/groups/best-of", json={"group_best_of": 3})
    assert response.status_code == 200, response.text
    for match in await _stage_matches(flow, tournament, "round_robin_groups"):
        assert match["best_of"] == (1 if match["section"] == "group_A" else 3), match["section"]
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"],
                                                     "stage_type": "round_robin_groups"})
    assert stage["settings"]["best_of"] == 3

    # Ein neues Ergebnis in Gruppe B wird nach Bo3 geprüft.
    match = next(m for m in await _stage_matches(flow, tournament, "round_robin_groups") if m["section"] == "group_B")
    a, b = [slot["registration_id"] for slot in match["slots"]]
    assert (await _report(flow, match, a, b, (3, 0))).status_code == 422
    assert (await _report(flow, match, a, b, (2, 0))).status_code == 200


@pytest.mark.asyncio
async def test_refused_inputs(flow):
    tournament, _seed_of = await _group_tournament(flow, 8, 2)
    url = f"/api/tournaments/{tournament['id']}/groups/best-of"
    early = await flow.put(url, json={"knockout_best_of": 3})
    assert early.status_code == 409, "ohne K.-o.-Phase gibt es kein Best of dafür"
    wrong_round = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout",
                                  json={"per_group": 2, "best_of": {"best_of_rounds": [{"round": 4, "best_of": 5}]}})
    assert wrong_round.status_code == 400 and "Runde 4" in wrong_round.text
    assert not await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"], "settings.source": "groups"})
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    assert (await flow.put(url, json={"best_of_rounds": [{"round": 3, "best_of": 3}]})).status_code == 400
    assert (await flow.put(url, json={"knockout_best_of": 0})).status_code == 422
