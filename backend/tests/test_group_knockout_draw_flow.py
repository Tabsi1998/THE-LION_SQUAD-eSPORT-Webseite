"""Gruppenphase → K.-o.-Phase (#1778, Teil 3): Auslosung als zweites Setzmuster und Simulation über beide Phasen.

Setzmuster ``draw``: Der Baum steht sofort, seine Plätze in Runde 1 warten aber auf das Los („Gruppensieger
(Auslosung)“). Sind alle Gruppen fertig und alle Gleichstände geklärt, lost der Server (``secrets.SystemRandom`` wie
#1590): Gruppensieger bleiben auf den Plätzen der Sieger (und bekommen die Freilose), Zweite auf denen der Zweiten,
zwei aus derselben Gruppe treffen sich in Runde 1 nur, wenn es nicht anders geht.
"""
import pathlib
import random
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import group_knockout  # noqa: E402
from services.group_knockout import cross_first_round, draw_first_round  # noqa: E402


def _keys(count: int) -> list[str]:
    return [chr(ord("A") + index) for index in range(count)]


def _same_group_pairs(positions) -> int:
    return sum(1 for index in range(0, len(positions), 2)
               if positions[index] and positions[index + 1] and positions[index][0] == positions[index + 1][0])


# ---------------------------------------------------------------- Los (rein)

@pytest.mark.parametrize("groups,per_group", [(2, 2), (4, 2), (8, 2), (3, 2), (5, 2), (6, 2), (4, 1), (3, 1),
                                              (2, 3), (4, 3), (3, 3)])
def test_draw_keeps_tiers_and_byes_and_places_everyone_once(groups, per_group):
    cross = cross_first_round(_keys(groups), per_group)
    for seed in range(25):
        drawn = draw_first_round(cross, random.Random(seed))
        assert len(drawn) == len(cross)
        assert sorted(e for e in drawn if e) == sorted(e for e in cross if e), "jeder Platz genau einmal"
        for index, (before, after) in enumerate(zip(cross, drawn)):
            assert (before is None) == (after is None), "Freilose bleiben, wo sie sind"
            if before:
                assert before[1] == after[1], f"Platz {index}: Sieger bleiben Sieger, Zweite bleiben Zweite"
        assert _same_group_pairs(drawn) <= _same_group_pairs(cross), "Runde 1 nie schlechter als die Kreuzsetzung"


def test_draw_really_varies():
    cross = cross_first_round(_keys(4), 2)
    seen = {tuple(draw_first_round(cross, random.Random(seed))) for seed in range(40)}
    assert len(seen) > 5, "das Los ist kein fester Baum"


def test_draw_with_a_single_group_stays_valid():
    cross = cross_first_round(["A"], 4)
    drawn = draw_first_round(cross, random.Random(1))
    assert sorted(e for e in drawn if e) == sorted(e for e in cross if e)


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


async def _report(flow, match, winner, loser):
    response = await flow.post(f"/api/matches/{match['id']}/result", json={"results": [
        {"registration_id": winner, "rank": 1, "score": 2}, {"registration_id": loser, "rank": 2, "score": 0}]})
    assert response.status_code == 200, response.text


async def _play_group(flow, tournament, section, seed_of, winner_of=None):
    for match in await _stage_matches(flow, tournament, "round_robin_groups"):
        if match.get("section") != section or match.get("status") in ("completed", "forfeit", "cancelled"):
            continue
        a, b = [slot["registration_id"] for slot in match["slots"]]
        winner = winner_of(a, b) if winner_of else (a if seed_of[a] < seed_of[b] else b)
        await _report(flow, match, winner, b if winner == a else a)


def _first_round(knockout):
    return sorted((m for m in knockout if m["round"] == 1), key=lambda m: m["order"])


async def _groups(flow, tournament):
    rows = await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(20)
    return {row["group_key"]: row for row in rows}


@pytest.mark.asyncio
async def test_draw_waits_for_all_groups_then_draws_once_and_logs_it(flow, monkeypatch):
    """16 Teilnehmer, 4 Gruppen, Top 2, Setzmuster Auslosung: vor dem Los zieht niemand ein - auch keine fertige
    Gruppe. Nach der letzten Gruppe wird einmal gelost, Sieger gegen Zweite, keine Gruppe gegen sich selbst."""
    monkeypatch.setattr(group_knockout, "DRAW_RNG", random.Random(7))
    tournament, seed_of = await _group_tournament(flow, 16, 4)
    url = f"/api/tournaments/{tournament['id']}/groups/knockout"
    built = await flow.post(url, json={"per_group": 2, "seeding": "draw"})
    assert built.status_code == 200, built.text

    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"], "settings.source": "groups"})
    assert stage["settings"]["seeding"] == "draw"
    first = _first_round(await _stage_matches(flow, tournament, "single_elimination"))
    slots = [slot for match in first for slot in match["slots"]]
    assert all((slot["source"].get("draw") or {}).get("group") == "groups" for slot in slots), \
        "jeder Gruppenplatz wartet auf das Los"

    overview = await flow.get(f"/api/tournaments/{tournament['id']}/groups/advancement")
    assert overview.json()["seeding"] == "draw" and overview.json()["drawn"] is False

    for section in ("group_A", "group_B", "group_C"):
        await _play_group(flow, tournament, section, seed_of)
    first = _first_round(await _stage_matches(flow, tournament, "single_elimination"))
    assert all(slot["registration_id"] is None for match in first for slot in match["slots"]), \
        "vor dem Los zieht auch eine fertige Gruppe nicht ein"
    assert not await flow.db.audit_logs.find_one({"action": "tournament.groups.knockout_draw"})

    await _play_group(flow, tournament, "group_D", seed_of)
    first = _first_round(await _stage_matches(flow, tournament, "single_elimination"))
    groups = await _groups(flow, tournament)
    group_of = {rid: key for key, row in groups.items() for rid in row["participant_ids"]}
    winners = {min(row["participant_ids"], key=seed_of.get) for row in groups.values()}
    for match in first:
        assert match["status"] == "ready"
        a, b = [slot["registration_id"] for slot in match["slots"]]
        assert a and b
        assert group_of[a] != group_of[b], "Runde 1 ohne Spiel innerhalb einer Gruppe"
        assert (a in winners) != (b in winners), "Gruppensieger gegen Zweite"
        assert all("draw" not in slot["source"] for slot in match["slots"]), "nach dem Los steht die Herkunft fest"
    entrants = sorted(slot["registration_id"] for match in first for slot in match["slots"])
    assert len(entrants) == len(set(entrants)) == 8

    logs = await flow.db.audit_logs.find({"action": "tournament.groups.knockout_draw"}).to_list(10)
    assert len(logs) == 1 and len(logs[0]["data"]["pairs"]) == 4
    overview = await flow.get(f"/api/tournaments/{tournament['id']}/groups/advancement")
    assert overview.json()["drawn"] is True

    # Ein weiterer Auslöser lost nicht neu.
    before = [[slot["source"]["raw"] for slot in m["slots"]] for m in first]
    stored = await flow.db.tournaments.find_one({"id": tournament["id"]}, {"_id": 0})
    await group_knockout.fill_from_groups(flow.db, stored, actor_id=None)
    after = [[slot["source"]["raw"] for slot in m["slots"]]
             for m in _first_round(await _stage_matches(flow, tournament, "single_elimination"))]
    assert before == after
    logs = await flow.db.audit_logs.find({"action": "tournament.groups.knockout_draw"}).to_list(10)
    assert len(logs) == 1


@pytest.mark.asyncio
async def test_draw_waits_for_an_open_tie(flow, monkeypatch):
    """Ein Gleichstand, der in den Baum führt, hält das Los auf, bis die Leitung entschieden hat."""
    monkeypatch.setattr(group_knockout, "DRAW_RNG", random.Random(3))
    tournament, seed_of = await _group_tournament(flow, 6, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout",
                            json={"per_group": 2, "seeding": "draw"})
    assert built.status_code == 200, built.text
    groups = await _groups(flow, tournament)
    circle = sorted(groups["A"]["participant_ids"], key=seed_of.get)
    beats = {(circle[0], circle[1]), (circle[1], circle[2]), (circle[2], circle[0])}
    await _play_group(flow, tournament, "group_A", seed_of, winner_of=lambda a, b: a if (a, b) in beats else b)
    await _play_group(flow, tournament, "group_B", seed_of)
    first = _first_round(await _stage_matches(flow, tournament, "single_elimination"))
    assert all(slot["registration_id"] is None for match in first for slot in match["slots"])

    decided = await flow.post(f"/api/tournaments/{tournament['id']}/groups/{groups['A']['id']}/tie-decision",
                              json={"order": circle, "reason": "Losentscheid vor Ort"})
    assert decided.status_code == 200, decided.text
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    seated = [slot["registration_id"] for match in _first_round(knockout) for slot in match["slots"]
              if slot["registration_id"]]
    group_b = sorted(groups["B"]["participant_ids"], key=seed_of.get)
    assert sorted(seated) == sorted([circle[0], circle[1], *group_b[:2]])


@pytest.mark.asyncio
async def test_cross_seeding_stays_the_default(flow):
    tournament, _seed_of = await _group_tournament(flow, 8, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"], "settings.source": "groups"})
    assert stage["settings"]["seeding"] == "cross"
    first = _first_round(await _stage_matches(flow, tournament, "single_elimination"))
    assert all("draw" not in slot["source"] for match in first for slot in match["slots"])
    overview = await flow.get(f"/api/tournaments/{tournament['id']}/groups/advancement")
    assert overview.json()["seeding"] == "cross"
    wrong = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout?force=true",
                            json={"per_group": 2, "seeding": "zufall"})
    assert wrong.status_code == 422


# ---------------------------------------------------------------- Simulation über beide Phasen

async def _play_knockout(flow, tournament, rng):
    """Spielt den Baum bis zum Ende, zufällige Sieger. Rückgabe: das Finale."""
    for _guard in range(20):
        ready = [m for m in await _stage_matches(flow, tournament, "single_elimination") if m["status"] == "ready"]
        if not ready:
            break
        for match in ready:
            a, b = [slot["registration_id"] for slot in match["slots"]]
            winner = rng.choice([a, b])
            await _report(flow, match, winner, b if winner == a else a)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    tree = [m for m in knockout if str(m.get("section") or "").lower() != "bronze"]
    return knockout, max(tree, key=lambda m: m["round"])


@pytest.mark.asyncio
@pytest.mark.parametrize("seeding", ["cross", "draw"])
@pytest.mark.parametrize("count,group_count,per_group,seed", [
    (16, 4, 2, 1), (11, 3, 2, 2), (13, 4, 3, 3), (7, 2, 2, 4), (10, 3, 1, 5)])
async def test_simulation_with_dropouts_ends_with_exactly_one_winner(flow, monkeypatch, seeding, count, group_count,
                                                                     per_group, seed):
    """Wie ``test_bracket_generator_sim_unit.py``, aber über beide Phasen: zufällige Ergebnisse, Austritte vor und
    während der Gruppenphase. Danach ist jeder Platz im Baum genau einmal besetzt, niemand Ausgetretener steht darin
    und am Ende gibt es genau einen Sieger."""
    rng = random.Random(seed)
    monkeypatch.setattr(group_knockout, "DRAW_RNG", random.Random(seed))
    tournament, seed_of = await _group_tournament(flow, count, group_count)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout",
                            json={"per_group": per_group, "seeding": seeding, "bronze_match": seed % 2 == 0})
    assert built.status_code == 200, built.text
    groups = await _groups(flow, tournament)
    gone = set()
    for key in sorted(groups):
        members = groups[key]["participant_ids"]
        if rng.random() < 0.6:
            dropout = rng.choice(members)
            gone.add(dropout)
            await flow.db.tournament_registrations.update_one({"id": dropout}, {"$set": {"status": "withdrawn"}})
        # Gleichstände vermeiden, die die Leitung entscheiden müsste: ein fester, zufälliger Rang je Gruppe.
        strength = {rid: rng.random() for rid in members}
        await _play_group(flow, tournament, f"group_{key}", seed_of,
                          winner_of=lambda a, b, s=strength: a if s[a] > s[b] else b)

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    first = _first_round(knockout)
    seated = [slot["registration_id"] for match in first for slot in match["slots"] if slot["registration_id"]]
    assert len(seated) == len(set(seated)), "niemand doppelt im Baum"
    assert not set(seated) & gone, "Ausgetretene ziehen nicht ein"
    for match in first:
        assert all(slot["status"] in ("filled", "bye") for slot in match["slots"]), "kein Platz bleibt offen"
        assert "draw" not in str([slot["source"] for slot in match["slots"]]), "gelost ist"

    knockout, final = await _play_knockout(flow, tournament, rng)
    assert final["status"] == "completed"
    winners = [row["registration_id"] for row in final["results"] if row.get("rank") == 1]
    assert len(winners) == 1 and winners[0] in seated
    assert all(m["status"] in ("completed", "forfeit", "cancelled") for m in knockout), "kein Spiel bleibt hängen"
