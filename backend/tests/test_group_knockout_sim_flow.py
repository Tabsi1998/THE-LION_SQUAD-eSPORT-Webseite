"""Gruppenphase → K.-o.-Phase → Finale (#1778, Teil 4): Simulation mit Ausfällen über die echten Routen.

Wie ``test_bracket_generator_sim_unit.py`` für den Baum allein - hier der ganze Weg: Gruppen auslosen, K.-o.-Phase aus
Gruppen anlegen (Kreuzsetzung oder Auslosung), Gruppen mit zufälligen Ergebnissen durchspielen, Gleichstände durch die
Leitung entscheiden, unterwegs scheiden Teilnehmer aus (Austritt, Disqualifikation) - zufällig aus allen offenen
Spielen, der letzte Ausfall sicher mitten im Baum. Jeder Fall hat einen festen Zufallsstart aus seiner Kennung, ein
roter Lauf lässt sich also nachstellen.

Geprüft wird nach dem Anlegen und am Ende: der Graph ist gültig (``validate_competition_graph``, wie in der
Baum-Simulation). Je Schritt: niemand steht doppelt in einer Runde des Baums, kein Ausgeschiedener wartet auf ein Spiel.
Am Ende: jedes Spiel im Baum ist entschieden, das Finale hat genau einen Sieger, und das Best of je Runde stimmt.
"""
import pathlib
import random
import sys
import zlib

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import group_knockout  # noqa: E402
from services.competition_graph_validation import validate_competition_graph  # noqa: E402
from services.competition_snapshot import build_structure_snapshot  # noqa: E402

GROUP_TYPE = "round_robin_groups"
KNOCKOUT_TYPE = "single_elimination"
TERMINAL = {"completed", "forfeit", "cancelled", "bye"}
REMOVED = {"withdrawn", "disqualified"}


def _rounds(group_count: int, per_group: int) -> int:
    """Runden des Baums: die Einziehenden auf die nächste Zweierpotenz aufgerundet."""
    return max(1, (group_count * per_group - 1).bit_length())


def _best_of(rounds: int) -> dict:
    """Gruppe Bo1, K.-o. Bo3, Finale Bo5 - wie in der Abnahme."""
    return {"group_best_of": 1, "knockout_best_of": 3, "best_of_rounds": [{"round": rounds, "best_of": 5}],
            "bronze_best_of": None}


STEP_LIMIT = 400


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.fixture
def rng(request, monkeypatch) -> random.Random:
    """Fester Zufallsstart je Fall - für die Ergebnisse, die Ausfälle und das Los nach der Gruppenphase."""
    seeded = random.Random(zlib.crc32(request.node.nodeid.encode("utf-8")))
    monkeypatch.setattr(group_knockout, "DRAW_RNG", seeded)
    return seeded


async def _stage_matches(flow, tournament, stage_type):
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"], "stage_type": stage_type})
    return await flow.db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(500)


async def _removed(flow, tournament) -> set[str]:
    rows = await flow.db.tournament_registrations.find(
        {"tournament_id": tournament["id"], "status": {"$in": list(REMOVED)}}, {"_id": 0, "id": 1}).to_list(100)
    return {row["id"] for row in rows}


async def _assert_graph_valid(flow, tournament) -> None:
    """Gruppen und Baum zusammen - der Verweis „Platz n aus Gruppe X“ eingeschlossen."""
    stages = await flow.db.tournament_stages.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)
    matches = await flow.db.matches_v2.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(500)
    assert {stage["stage_type"] for stage in stages} >= {GROUP_TYPE, KNOCKOUT_TYPE}
    snapshot = build_structure_snapshot(tournament["id"], stage_matches=matches, stages=stages)
    report = validate_competition_graph(snapshot)
    assert report["valid"], [issue for issue in report["issues"] if issue["severity"] == "error"]
    # Der Validator sieht Gruppenquellen als Einstieg - deshalb hier selbst: jeder Verweis „Platz n aus Gruppe X“
    # zeigt auf eine echte Gruppe und einen Platz, den sie hat, und kein Platz zieht zweimal ein.
    sizes = {group["group_key"]: len(group.get("participant_ids") or []) for group in
             await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(20)}
    seats = [(str(slot["source"]["group_key"]), int(slot["source"]["rank"]))
             for match in matches if match.get("stage_type") == KNOCKOUT_TYPE for slot in match.get("slots") or []
             if (slot.get("source") or {}).get("type") == "group"]
    assert seats, "der Baum hat Plätze aus den Gruppen"
    assert len(seats) == len(set(seats)), "ein Gruppenplatz zieht doppelt ein"
    assert all(key in sizes and 1 <= rank <= sizes[key] for key, rank in seats), f"Verweis ins Leere: {seats}"


def _filled(match) -> list[str]:
    return [slot["registration_id"] for slot in match.get("slots") or [] if slot.get("registration_id")]


def _check_tree(knockout, removed: set[str]) -> None:
    for round_number in {match["round"] for match in knockout}:
        if any(match.get("section") == "BRONZE" for match in knockout if match["round"] == round_number):
            continue
        seated = [rid for match in knockout if match["round"] == round_number for rid in _filled(match)]
        assert len(seated) == len(set(seated)), f"Runde {round_number}: jemand steht doppelt im Baum"
    for match in knockout:
        if match["status"] in TERMINAL:
            continue
        waiting = set(_filled(match)) & removed
        assert not waiting, f"{match.get('match_key')}: ein Ausgeschiedener wartet auf ein Spiel"


async def _remove(flow, tournament, registration_id: str, kind: str) -> str | None:
    """Wendet einen Ausfall an; gibt bei Ablehnung den Grund zurück (Statuscode und Antwort), sonst None."""
    url = f"/api/tournaments/{tournament['id']}/registrations/{registration_id}/removal"
    proposed = await flow.post(url, json={"kind": kind, "reason": "Simulation: fällt aus"})
    if proposed.status_code != 200:
        return f"{kind} {registration_id}: {proposed.status_code} {proposed.text[:200]}"
    applied = await flow.post(url, json={"kind": kind, "reason": "Simulation: fällt aus",
                                         "plan_id": proposed.json()["plan"]["id"]})
    assert applied.status_code == 200, applied.text
    return None


async def _decide_ties(flow, tournament, rng) -> bool:
    overview = await flow.get(f"/api/tournaments/{tournament['id']}/groups/advancement")
    assert overview.status_code == 200, overview.text
    decided = False
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(20)}
    for row in overview.json()["groups"]:
        for tie in row.get("ties") or []:
            order = list(tie["registration_ids"])
            rng.shuffle(order)
            url = f"/api/tournaments/{tournament['id']}/groups/{groups[row['group_key']]['id']}/tie-decision"
            response = await flow.post(url, json={"order": order, "reason": "Losentscheid vor Ort"})
            assert response.status_code == 200, response.text
            decided = True
    return decided


async def _report(flow, match, rng) -> None:
    players = _filled(match)
    rng.shuffle(players)
    winner, loser = players[:2]
    best_of = int(match.get("best_of") or 1)
    wins = best_of // 2 + 1
    response = await flow.post(f"/api/matches/{match['id']}/result", json={"results": [
        {"registration_id": winner, "rank": 1, "score": wins},
        {"registration_id": loser, "rank": 2, "score": rng.randrange(wins)},
    ]})
    assert response.status_code == 200, response.text


async def _simulate(flow, rng, count: int, group_count: int, per_group: int, seeding: str, dropouts: int):
    staff = await flow.add_staff()
    flow.act_as(staff)
    tournament, _users, _registrations = await flow.with_participants(count, format="groups")
    drawn = await flow.post(f"/api/tournaments/{tournament['id']}/groups/generate", json={"group_count": group_count})
    assert drawn.status_code == 200, drawn.text
    await flow.start(tournament)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout",
                            json={"per_group": per_group, "bronze_match": False, "seeding": seeding,
                                  "best_of": _best_of(_rounds(group_count, per_group))})
    assert built.status_code == 200, built.text
    await _assert_graph_valid(flow, tournament)

    left = dropouts
    knockout_dropouts = 0
    rejected: list[str] = []
    for _step in range(STEP_LIMIT):
        groups = await _stage_matches(flow, tournament, GROUP_TYPE)
        knockout = await _stage_matches(flow, tournament, KNOCKOUT_TYPE)
        removed = await _removed(flow, tournament)
        _check_tree(knockout, removed)
        ready = [match for match in groups + knockout if match["status"] == "ready" and len(_filled(match)) >= 2]
        # Ein Spieler aus einem offenen Spiel fällt aus - die frühen zufällig (15 % je Schritt, Gruppe oder Baum),
        # der letzte sicher im Baum.
        in_tree = left == 1 and dropouts > 1
        pool = [match for match in ready if match["stage_type"] == KNOCKOUT_TYPE] if in_tree else ready
        if left and pool and (in_tree or rng.random() < 0.15):
            victim = rng.choice(_filled(rng.choice(pool)))
            refusal = await _remove(flow, tournament, victim, rng.choice(sorted(REMOVED)))
            if refusal is None:
                left -= 1
                knockout_dropouts += in_tree
            else:
                rejected.append(refusal)
            continue
        if ready:
            await _report(flow, rng.choice(ready), rng)
            continue
        if await _decide_ties(flow, tournament, rng):
            continue
        break
    else:
        raise AssertionError(f"die Simulation endet nicht; abgelehnte Ausfälle: {rejected[-5:]}")
    assert not left, f"{left} Ausfälle nicht angewandt; abgelehnt: {rejected[-5:]}"
    assert knockout_dropouts == (1 if dropouts > 1 else 0), "ein Ausfall mitten im Baum"
    return tournament


def _final(knockout):
    last = max(match["round"] for match in knockout if match.get("section") != "BRONZE")
    finals = [match for match in knockout if match["round"] == last and match.get("section") != "BRONZE"]
    assert len(finals) == 1, "genau ein Finale"
    return finals[0]


CASES = [
    # Die Abnahme aus dem Issue: 16 Teilnehmer, 4 Gruppen zu 4, Top 2 → Viertelfinale, Finale Bo5.
    (16, 4, 2, "cross", 0),
    (16, 4, 2, "cross", 3),
    (16, 4, 2, "draw", 3),
    # Ungerade Gruppenzahl und Freilose im Baum.
    (12, 3, 2, "cross", 2),
    (10, 3, 2, "draw", 2),
    # Nur die Gruppensieger, und drei je Gruppe.
    (16, 4, 1, "cross", 2),
    (12, 2, 3, "cross", 2),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("count,group_count,per_group,seeding,dropouts", CASES,
                         ids=[f"{c[0]}er-{c[1]}gruppen-top{c[2]}-{c[3]}-{c[4]}aus" for c in CASES])
async def test_groups_through_knockout_to_one_winner_with_dropouts(flow, rng, count, group_count, per_group,
                                                                   seeding, dropouts):
    tournament = await _simulate(flow, rng, count, group_count, per_group, seeding, dropouts)
    await _assert_graph_valid(flow, tournament)

    groups = await _stage_matches(flow, tournament, GROUP_TYPE)
    assert all(match["status"] in TERMINAL for match in groups), "jedes Gruppenspiel ist entschieden"
    knockout = await _stage_matches(flow, tournament, KNOCKOUT_TYPE)
    removed = await _removed(flow, tournament)
    assert len(removed) == dropouts, "jeder geplante Ausfall ist passiert"
    _check_tree(knockout, removed)
    open_matches = [match.get("match_key") for match in knockout if match["status"] not in TERMINAL]
    assert not open_matches, f"offen im Baum: {open_matches}"
    assert not any(slot.get("source", {}).get("draw") for match in knockout for slot in match["slots"]), \
        "nach der Gruppenphase wartet kein Platz mehr auf das Los"

    final = _final(knockout)
    winners = [row["registration_id"] for row in final.get("results") or [] if row.get("rank") == 1]
    assert len(winners) == 1, "genau ein Sieger"
    rounds = _rounds(group_count, per_group)
    assert max(match["round"] for match in knockout) == rounds
    assert final.get("best_of") == 5, "Finale Bo5"
    assert all(match.get("best_of") == 3 for match in knockout if match["round"] < rounds), "K.-o.-Phase Bo3"
    assert all(match.get("best_of") in (None, 1) for match in groups), "Gruppenphase Bo1"
