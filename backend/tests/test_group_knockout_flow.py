"""Gruppenphase → K.-o.-Phase (#1778, Teil 1): Kreuzsetzung, automatischer Einzug, Gleichstand und Freilos.

Der Baum nennt in Runde 1 Gruppenplätze (``G:A:1``) statt Setzplätze. Fertige Gruppen ziehen nach jedem Ergebnis ein;
einen Gleichstand, den die Tabelle nicht löst, entscheidet die Turnierleitung; fehlt einer Gruppe ein Platz, ist er ein
Freilos.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services.custom_bracket import BracketSchemaError, parse_custom_bracket_schema  # noqa: E402
from services.group_knockout import cross_first_round, knockout_schema  # noqa: E402


def _keys(count: int) -> list[str]:
    return [chr(ord("A") + index) for index in range(count)]


def _label(entry) -> str:
    return f"{entry[0]}{entry[1]}" if entry else "-"


# ---------------------------------------------------------------- Kreuzsetzung (rein)

def test_cross_seeding_four_groups_top_two():
    """A1–B2, D1–C2, B1–A2, C1–D2: Erste gegen Zweite der Partnergruppe, A1 und B1 in verschiedenen Hälften."""
    first_round = [_label(entry) for entry in cross_first_round(_keys(4), 2)]
    assert first_round == ["A1", "B2", "D1", "C2", "B1", "A2", "C1", "D2"]


@pytest.mark.parametrize("groups,per_group", [(2, 2), (4, 2), (8, 2), (16, 2), (3, 2), (5, 2), (6, 2), (4, 1),
                                              (3, 1), (2, 3), (4, 3)])
def test_cross_seeding_places_everyone_once_and_keeps_groups_apart(groups, per_group):
    positions = cross_first_round(_keys(groups), per_group)
    entrants = [entry for entry in positions if entry]
    assert sorted(entrants) == sorted((key, rank) for key in _keys(groups) for rank in range(1, per_group + 1))
    assert len(positions) & (len(positions) - 1) == 0, "der Baum hat eine Zweierpotenz an Plätzen"
    for index in range(0, len(positions), 2):
        left, right = positions[index], positions[index + 1]
        assert left or right, "nie zwei Freilose gegeneinander"
        if left and right:
            assert left[0] != right[0], f"Runde 1 ohne Spiel innerhalb einer Gruppe: {_label(left)}–{_label(right)}"
    if per_group == 2 and groups % 2 == 0:
        half = len(positions) // 2
        for key in _keys(groups):
            first = positions.index((key, 1))
            second = positions.index((key, 2))
            assert (first < half) != (second < half), f"Erster und Zweiter von {key} erst im Finale"


def test_byes_go_to_the_best_seeds():
    """3 Gruppen × 2 = 6 im Baum der Größe 8: die beiden Freilose bekommen Gruppen-Erste."""
    positions = cross_first_round(_keys(3), 2)
    for index in range(0, len(positions), 2):
        pair = positions[index:index + 2]
        if None in pair:
            other = pair[0] or pair[1]
            assert other[1] == 1


def test_schema_with_group_sources_parses():
    specs = parse_custom_bracket_schema(knockout_schema(_keys(4), 2, bronze_match=True))
    first = [source["raw"] for spec in specs if spec.order <= 4 for source in spec.sources]
    assert first == ["G:A:1", "G:B:2", "G:D:1", "G:C:2", "G:B:1", "G:A:2", "G:C:1", "G:D:2"]
    assert specs[0].sources[0] == {"type": "group", "group_key": "A", "rank": 1, "raw": "G:A:1"}
    assert any(spec.section == "BRONZE" for spec in specs)


@pytest.mark.parametrize("token", ["G:A:0", "G::1", "G:A-B:1", "G:A"])
def test_broken_group_source_is_refused(token):
    with pytest.raises(BracketSchemaError):
        parse_custom_bracket_schema(f"A=[{token},1]")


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
    seed_of = {row["id"]: row["seed"] for row in registrations}
    return staff, tournament, registrations, seed_of


async def _stage_matches(flow, tournament, stage_type):
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tournament["id"], "stage_type": stage_type})
    return await flow.db.matches_v2.find({"stage_id": stage["id"]}, {"_id": 0}).to_list(500)


async def _report(flow, match, winner, loser, score=(2, 0)):
    response = await flow.post(f"/api/matches/{match['id']}/result", json={"results": [
        {"registration_id": winner, "rank": 1, "score": score[0]},
        {"registration_id": loser, "rank": 2, "score": score[1]},
    ]})
    assert response.status_code == 200, response.text


async def _play_group(flow, tournament, section, seed_of, winner_of=None):
    """Spielt alle Spiele einer Gruppe; ohne ``winner_of`` gewinnt der besser Gesetzte."""
    for match in await _stage_matches(flow, tournament, "round_robin_groups"):
        if match.get("section") != section or match.get("status") in ("completed", "forfeit"):
            continue
        a, b = [slot["registration_id"] for slot in match["slots"]]
        winner = winner_of(a, b) if winner_of else (a if seed_of[a] < seed_of[b] else b)
        await _report(flow, match, winner, b if winner == a else a)


def _first_round(knockout):
    first = sorted((m for m in knockout if m["round"] == 1), key=lambda m: m["order"])
    return [[slot["source"].get("raw") for slot in match["slots"]] for match in first], first


def _group_slots(knockout):
    """``G:A:1`` → der Platz im Baum."""
    return {slot["source"]["raw"]: slot for match in knockout for slot in match["slots"]
            if slot["source"].get("raw", "").startswith("G:")}


def _group_ranked(groups, seed_of):
    """Gruppenschlüssel → Anmeldungen nach Setzplatz (= Tabellenplatz, wenn der besser Gesetzte immer gewinnt)."""
    return {group["group_key"]: sorted(group["participant_ids"], key=seed_of.get) for group in groups}


@pytest.mark.asyncio
async def test_sixteen_in_four_groups_advance_crosswise_into_quarterfinals(flow):
    """Die Abnahme aus dem Issue: 16 Teilnehmer, 4 Gruppen zu 4, Top 2 ins Viertelfinale, über Kreuz."""
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 16, 4)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    assert built.json()["filled_match_ids"] == [], "vor dem ersten Ergebnis zieht niemand ein"

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    sources, first = _first_round(knockout)
    assert sources == [["G:A:1", "G:B:2"], ["G:D:1", "G:C:2"], ["G:B:1", "G:A:2"], ["G:C:1", "G:D:2"]]
    assert all(match["status"] == "pending" for match in first)

    groups = await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)
    ranked = _group_ranked(groups, seed_of)

    # Gruppe A fertig: nur ihre Plätze sind besetzt, der Rest wartet.
    await _play_group(flow, tournament, "group_A", seed_of)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    _sources, first = _first_round(knockout)
    by_raw = {slot["source"]["raw"]: slot for match in first for slot in match["slots"]}
    assert by_raw["G:A:1"]["registration_id"] == ranked["A"][0]
    assert by_raw["G:A:2"]["registration_id"] == ranked["A"][1]
    assert by_raw["G:A:1"]["status"] == "filled"
    assert by_raw["G:B:2"]["registration_id"] is None and by_raw["G:B:2"]["status"] == "pending"

    for section in ("group_B", "group_C", "group_D"):
        await _play_group(flow, tournament, section, seed_of)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    _sources, first = _first_round(knockout)
    pairs = [[slot["registration_id"] for slot in match["slots"]] for match in first]
    assert pairs == [
        [ranked["A"][0], ranked["B"][1]], [ranked["D"][0], ranked["C"][1]],
        [ranked["B"][0], ranked["A"][1]], [ranked["C"][0], ranked["D"][1]],
    ]
    assert all(match["status"] == "ready" for match in first)

    # Der Baum spielt sich bis zum Ende: genau ein Sieger.
    for _round in range(3):
        for match in await _stage_matches(flow, tournament, "single_elimination"):
            if match["status"] != "ready":
                continue
            a, b = [slot["registration_id"] for slot in match["slots"]]
            await _report(flow, match, a, b)
    final = max(await _stage_matches(flow, tournament, "single_elimination"), key=lambda m: m["round"])
    assert final["status"] == "completed"
    assert final["results"][0]["registration_id"] == ranked["A"][0]
    audit = await flow.db.audit_logs.find({"action": "tournament.groups.advance"}).to_list(50)
    assert audit, "der Einzug steht im Protokoll"


@pytest.mark.asyncio
async def test_unresolved_tie_waits_for_the_lead_and_is_logged(flow):
    """Drei im Kreis (jeder gewinnt einmal 2:0): die Tabelle trennt sie nicht - die Plätze bleiben offen, bis die
    Leitung entscheidet. Die andere Gruppe zieht trotzdem ein."""
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 6, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    circle = sorted(groups["A"]["participant_ids"], key=seed_of.get)
    beats = {(circle[0], circle[1]), (circle[1], circle[2]), (circle[2], circle[0])}
    await _play_group(flow, tournament, "group_A", seed_of,
                      winner_of=lambda a, b: a if (a, b) in beats else b)
    await _play_group(flow, tournament, "group_B", seed_of)

    overview = await flow.get(f"/api/tournaments/{tournament['id']}/groups/advancement")
    assert overview.status_code == 200, overview.text
    by_key = {row["group_key"]: row for row in overview.json()["groups"]}
    assert by_key["A"]["complete"] is True
    assert by_key["A"]["places"] == {}
    assert by_key["A"]["ties"] == [{"places": [1, 2, 3], "registration_ids": by_key["A"]["ties"][0]["registration_ids"]}]
    assert sorted(by_key["A"]["ties"][0]["registration_ids"]) == sorted(circle)
    assert len(by_key["B"]["places"]) == 2

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slots = _group_slots(knockout)
    assert slots["G:A:1"]["registration_id"] is None and slots["G:A:2"]["registration_id"] is None
    assert slots["G:B:1"]["registration_id"] and slots["G:B:2"]["registration_id"]

    url = f"/api/tournaments/{tournament['id']}/groups/{groups['A']['id']}/tie-decision"
    short = await flow.post(url, json={"order": circle, "reason": "x"})
    assert short.status_code == 409, "ohne Begründung keine Entscheidung"
    wrong = await flow.post(url, json={"order": circle[:2], "reason": "Losentscheid vor Ort"})
    assert wrong.status_code == 409, "die Reihenfolge nennt genau die Punktgleichen"

    order = [circle[2], circle[0], circle[1]]
    decided = await flow.post(url, json={"order": order, "reason": "Losentscheid vor Ort"})
    assert decided.status_code == 200, decided.text
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slots = _group_slots(knockout)
    assert slots["G:A:1"]["registration_id"] == order[0]
    assert slots["G:A:2"]["registration_id"] == order[1]
    log = await flow.db.audit_logs.find_one({"action": "tournament.groups.tie_decision"})
    assert log and log["data"]["reason"] == "Losentscheid vor Ort" and log["data"]["order"] == order


@pytest.mark.asyncio
async def test_tie_below_the_cut_does_not_block(flow):
    """Teilen sich nur die Plätze hinter den Weiterkommern einen Rang, zieht die Gruppe ohne Entscheidung ein."""
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 8, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 1})
    assert built.status_code == 200, built.text
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    ranked = sorted(groups["A"]["participant_ids"], key=seed_of.get)
    # Der Beste gewinnt alles; die drei anderen schlagen sich im Kreis - alle mit 3 Punkten.
    beats = {(ranked[1], ranked[2]), (ranked[2], ranked[3]), (ranked[3], ranked[1])}

    def winner(a, b):
        if ranked[0] in (a, b):
            return ranked[0]
        return a if (a, b) in beats else b
    await _play_group(flow, tournament, "group_A", seed_of, winner_of=winner)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slot = next(slot for match in knockout for slot in match["slots"] if slot["source"].get("raw") == "G:A:1")
    assert slot["registration_id"] == ranked[0]


@pytest.mark.asyncio
async def test_missing_group_place_becomes_a_bye_and_the_opponent_advances(flow):
    """5 Teilnehmer in 2 Gruppen (3 + 2), je Gruppe 3 in den Baum: Gruppe B hat keinen Dritten - sein Platz ist ein
    Freilos, sein Gegner kommt kampflos weiter."""
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 5, 2)
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    small = min(groups, key=lambda key: len(groups[key]["participant_ids"]))
    assert len(groups[small]["participant_ids"]) == 2
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 3})
    assert built.status_code == 200, built.text
    too_many = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout?force=true", json={"per_group": 4})
    assert too_many.status_code == 400, "mehr Weiterkommer als die größte Gruppe Teilnehmer hat geht nicht"

    for section in ("group_A", "group_B"):
        await _play_group(flow, tournament, section, seed_of)

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    missing = f"G:{small}:3"
    holder = next(match for match in knockout
                  if any(slot["source"].get("raw") == missing for slot in match["slots"]))
    missing_slot = next(slot for slot in holder["slots"] if slot["source"].get("raw") == missing)
    assert missing_slot["status"] == "bye"
    assert holder["status"] == "completed", "der Gegner kommt kampflos weiter"
    winner = holder["results"][0]["registration_id"]
    follow = next(match for match in knockout
                  if any(slot.get("source_result", {}).get("from_match_id") == holder["id"] for slot in match["slots"]))
    assert winner in [slot["registration_id"] for slot in follow["slots"]]
    # Jeder echte Teilnehmer steht genau einmal in Runde 1.
    entrants = [slot["registration_id"] for match in knockout if match["round"] == 1 for slot in match["slots"]
                if slot["registration_id"]]
    assert sorted(entrants) == sorted(seed_of)


@pytest.mark.asyncio
async def test_withdrawn_group_winner_makes_room_for_the_next(flow):
    """Wer nach der Gruppe ausgetreten ist, belegt keinen Platz - der Zweite wird Gruppensieger."""
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 8, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    ranked = sorted(groups["A"]["participant_ids"], key=seed_of.get)
    await flow.db.tournament_registrations.update_one({"id": ranked[0]}, {"$set": {"status": "withdrawn"}})
    await _play_group(flow, tournament, "group_A", seed_of)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slots = _group_slots(knockout)
    assert slots["G:A:1"]["registration_id"] == ranked[1]
    assert slots["G:A:2"]["registration_id"] == ranked[2]


@pytest.mark.asyncio
async def test_knockout_needs_drawn_groups_and_the_groups_format(flow):
    staff = await flow.add_staff()
    flow.act_as(staff)
    tournament, _users, _regs = await flow.with_participants(8, format="groups")
    response = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert response.status_code == 409
    elimination, _users, _regs = await flow.with_participants(4)
    response = await flow.post(f"/api/tournaments/{elimination['id']}/groups/knockout", json={})
    assert response.status_code == 400


@pytest.mark.asyncio
async def test_rebuilding_the_knockout_with_results_needs_confirmation(flow):
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 8, 2)
    url = f"/api/tournaments/{tournament['id']}/groups/knockout"
    assert (await flow.post(url, json={"per_group": 2})).status_code == 200
    for section in ("group_A", "group_B"):
        await _play_group(flow, tournament, section, seed_of)
    match = next(m for m in await _stage_matches(flow, tournament, "single_elimination") if m["status"] == "ready")
    a, b = [slot["registration_id"] for slot in match["slots"]]
    await _report(flow, match, a, b)
    again = await flow.post(url, json={"per_group": 2})
    assert again.status_code == 409
    forced = await flow.post(f"{url}?force=true", json={"per_group": 2})
    assert forced.status_code == 200, forced.text
    first = [m for m in await _stage_matches(flow, tournament, "single_elimination") if m["round"] == 1]
    assert all(m["status"] == "ready" for m in first), "der neue Baum ist sofort wieder besetzt"
    stages = await flow.db.tournament_stages.find({"tournament_id": tournament["id"]}).to_list(10)
    assert len(stages) == 2, "die K.-o.-Phase wird ersetzt, nicht verdoppelt"


# ---------------------------------------------------------------- Rückgängig, Korrektur, Disqualifikation (QA)

def _round_one_entrants(knockout):
    return [slot["registration_id"] for match in knockout if match["round"] == 1 for slot in match["slots"]
            if slot["registration_id"]]


def _everyone_once(knockout):
    """Niemand steht doppelt in einer Runde des Baums."""
    for round_number in {match["round"] for match in knockout}:
        seated = [slot["registration_id"] for match in knockout if match["round"] == round_number
                  for slot in match["slots"] if slot["registration_id"]]
        assert len(seated) == len(set(seated)), f"Runde {round_number}: jemand steht doppelt im Baum"


async def _group_match(flow, tournament, section, first, second):
    for match in await _stage_matches(flow, tournament, "round_robin_groups"):
        filled = {slot["registration_id"] for slot in match["slots"]}
        if match.get("section") == section and filled == {first, second}:
            return match
    raise AssertionError("Gruppenspiel nicht gefunden")


async def _correct(flow, match, winner, loser):
    return await flow.post(f"/api/matches/{match['id']}/result?force=true", json={
        "results": [{"registration_id": winner, "rank": 1, "score": 2},
                    {"registration_id": loser, "rank": 2, "score": 0}],
        "reason": "Seiten vertauscht eingetragen"})


async def _played_groups(flow, count, group_count, per_group):
    staff, tournament, _regs, seed_of = await _group_tournament(flow, count, group_count)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": per_group})
    assert built.status_code == 200, built.text
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    for key in sorted(groups):
        await _play_group(flow, tournament, f"group_{key}", seed_of)
    ranked = _group_ranked(groups.values(), seed_of)
    return staff, tournament, seed_of, groups, ranked


@pytest.mark.asyncio
async def test_undo_in_a_finished_group_empties_its_places_again(flow):
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 8, 2, 2)
    last = await _group_match(flow, tournament, "group_A", ranked["A"][2], ranked["A"][3])
    undone = await flow.post(f"/api/matches/{last['id']}/result/undo", json={})
    assert undone.status_code == 200, undone.text

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slots = _group_slots(knockout)
    assert slots["G:A:1"]["registration_id"] is None and slots["G:A:1"]["status"] == "pending"
    assert slots["G:A:2"]["registration_id"] is None
    assert slots["G:B:1"]["registration_id"] == ranked["B"][0], "Gruppe B bleibt im Baum"
    assert all(match["status"] == "pending" for match in knockout if match["round"] == 1)


@pytest.mark.asyncio
async def test_undo_is_refused_once_the_knockout_of_that_group_has_begun(flow):
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 8, 2, 2)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    first = next(m for m in knockout if m["round"] == 1 and ranked["A"][0] in [s["registration_id"] for s in m["slots"]])
    opponent = next(s["registration_id"] for s in first["slots"] if s["registration_id"] != ranked["A"][0])
    await _report(flow, first, ranked["A"][0], opponent)
    last = await _group_match(flow, tournament, "group_A", ranked["A"][2], ranked["A"][3])
    refused = await flow.post(f"/api/matches/{last['id']}/result/undo", json={})
    assert refused.status_code == 409
    assert "begonnen" in refused.json()["detail"]


@pytest.mark.asyncio
async def test_disqualified_group_winner_lets_the_next_move_up(flow):
    """Der Sieger von A wird nach der Gruppe disqualifiziert: A2 wird Gruppensieger, A3 rückt auf Platz 2 - niemand
    kommt kampflos weiter."""
    staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 8, 2, 2)
    url = f"/api/tournaments/{tournament['id']}/registrations/{ranked['A'][0]}/removal"
    proposed = await flow.post(url, json={"kind": "disqualified", "reason": "Regelverstoß"})
    assert proposed.status_code == 200, proposed.text
    applied = await flow.post(url, json={"kind": "disqualified", "reason": "Regelverstoß",
                                         "plan_id": proposed.json()["plan"]["id"]})
    assert applied.status_code == 200, applied.text

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slots = _group_slots(knockout)
    assert slots["G:A:1"]["registration_id"] == ranked["A"][1]
    assert slots["G:A:2"]["registration_id"] == ranked["A"][2]
    assert all(match["status"] == "ready" for match in knockout if match["round"] == 1), "kein Freilos"
    assert ranked["A"][0] not in _round_one_entrants(knockout)
    _everyone_once(knockout)


@pytest.mark.asyncio
async def test_correction_with_byes_swaps_places_without_doubles(flow):
    """3 Gruppen zu 3, Top 2: die Gruppen-Ersten haben ein Freilos. Eine Korrektur tauscht A1 und A2 - das Freilos-Spiel
    wird neu entschieden, niemand steht doppelt im Baum."""
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 9, 3, 2)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    bye_match = next(m for m in knockout if m["round"] == 1
                     and any(s["source"].get("raw") == "G:A:1" for s in m["slots"]))
    assert bye_match["status"] == "completed", "der Gruppensieger hat ein Freilos"

    match = await _group_match(flow, tournament, "group_A", ranked["A"][0], ranked["A"][1])
    corrected = await _correct(flow, match, ranked["A"][1], ranked["A"][0])
    assert corrected.status_code == 200, corrected.text

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    slots = _group_slots(knockout)
    assert slots["G:A:1"]["registration_id"] == ranked["A"][1]
    assert slots["G:A:2"]["registration_id"] == ranked["A"][0]
    bye_match = next(m for m in knockout if m["id"] == bye_match["id"])
    assert bye_match["status"] == "completed"
    assert bye_match["results"][0]["registration_id"] == ranked["A"][1], "das Freilos geht an den neuen Sieger"
    follow = next(m for m in knockout if any((s.get("source_result") or {}).get("from_match_id") == bye_match["id"]
                                             for s in m["slots"]))
    assert ranked["A"][1] in [s["registration_id"] for s in follow["slots"]]
    _everyone_once(knockout)
    assert "notice" not in corrected.json(), "nichts hatte begonnen - kein Widerspruch"


@pytest.mark.asyncio
async def test_correction_after_a_played_knockout_match_keeps_the_tree_and_tells_the_lead(flow):
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 8, 2, 2)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    first = next(m for m in knockout if m["round"] == 1 and ranked["A"][0] in [s["registration_id"] for s in m["slots"]])
    opponent = next(s["registration_id"] for s in first["slots"] if s["registration_id"] != ranked["A"][0])
    await _report(flow, first, ranked["A"][0], opponent)

    match = await _group_match(flow, tournament, "group_A", ranked["A"][0], ranked["A"][1])
    corrected = await _correct(flow, match, ranked["A"][1], ranked["A"][0])
    assert corrected.status_code == 200, corrected.text
    assert "Gruppe A" in (corrected.json().get("notice") or ""), "die Leitung erfährt vom Widerspruch"

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    _everyone_once(knockout)
    assert sorted(_round_one_entrants(knockout)) == sorted(ranked["A"][:2] + ranked["B"][:2]), "niemand fehlt"
    log = await flow.db.audit_logs.find_one({"action": "tournament.groups.advance_conflict"})
    assert log and log["data"]["groups"] == ["A"]


@pytest.mark.asyncio
async def test_new_groups_reopen_bye_matches(flow):
    staff, tournament, _seed_of, _groups, _ranked = await _played_groups(flow, 9, 3, 2)
    regenerated = await flow.post(f"/api/tournaments/{tournament['id']}/groups/generate?force=true",
                                  json={"group_count": 3})
    assert regenerated.status_code == 200, regenerated.text
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    assert not any(slot["registration_id"] for match in knockout for slot in match["slots"]), \
        "mit neuen Gruppen steht niemand mehr im Baum"
    assert all(match["status"] == "pending" for match in knockout)


@pytest.mark.asyncio
async def test_tie_decision_is_visible_to_the_lead_only(flow):
    staff, tournament, _regs, seed_of = await _group_tournament(flow, 6, 2)
    assert (await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})).status_code == 200
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    circle = sorted(groups["A"]["participant_ids"], key=seed_of.get)
    beats = {(circle[0], circle[1]), (circle[1], circle[2]), (circle[2], circle[0])}
    await _play_group(flow, tournament, "group_A", seed_of, winner_of=lambda a, b: a if (a, b) in beats else b)
    decided = await flow.post(f"/api/tournaments/{tournament['id']}/groups/{groups['A']['id']}/tie-decision",
                              json={"order": circle, "reason": "Losentscheid vor Ort"})
    assert decided.status_code == 200, decided.text

    flow.act_as(None)
    public = await flow.get(f"/api/tournaments/{tournament['id']}/groups")
    assert public.status_code == 200, public.text
    assert all("placement_decision" not in group for group in public.json())
    table = await flow.get(f"/api/tournaments/{tournament['id']}/standings")
    assert table.status_code == 200, table.text
    assert "placement_decision" not in table.text and "Losentscheid" not in table.text, \
        "auch die Rangliste gibt Begründung und Person nicht heraus"
    assert "advancement_conflict" not in table.text
    flow.act_as(staff)
    internal = await flow.get(f"/api/tournaments/{tournament['id']}/groups")
    assert any(group.get("placement_decision") for group in internal.json())


@pytest.mark.asyncio
async def test_undo_is_refused_when_a_bye_holder_already_played_on(flow):
    """3 Gruppen zu 3, Top 2: Ein Gruppensieger hat ein Freilos und hat sein nächstes Spiel schon gespielt. Ein
    Ergebnis seiner Gruppe zurückzunehmen geht dann nicht mehr - wie bei begonnenen K.-o.-Spielen."""
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 9, 3, 2)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    bye_match = next(m for m in knockout if m["round"] == 1 and m["status"] == "completed")
    holder = bye_match["results"][0]["registration_id"]
    key = next(k for k, members in ranked.items() if holder in members)
    # Das andere Spiel der ersten Runde, das ins selbe Folgespiel führt, und dann das Folgespiel selbst.
    follow_id = bye_match["advancement"][0]["to_match_id"]
    feeder = next(m for m in knockout if m["round"] == 1 and m["status"] == "ready"
                  and any(entry.get("to_match_id") == follow_id for entry in m.get("advancement") or []))
    a, b = [slot["registration_id"] for slot in feeder["slots"]]
    await _report(flow, feeder, a, b)
    follow = next(m for m in await _stage_matches(flow, tournament, "single_elimination") if m["id"] == follow_id)
    assert follow["status"] == "ready", follow["status"]
    other = next(slot["registration_id"] for slot in follow["slots"] if slot["registration_id"] != holder)
    await _report(flow, follow, holder, other)

    last = await _group_match(flow, tournament, f"group_{key}", ranked[key][1], ranked[key][2])
    refused = await flow.post(f"/api/matches/{last['id']}/result/undo", json={})
    assert refused.status_code == 409, refused.text
    assert "begonnen" in refused.json()["detail"]
    still = next(m for m in await _stage_matches(flow, tournament, "single_elimination") if m["id"] == follow_id)
    assert still["status"] == "completed", "das gespielte Folgespiel bleibt"


@pytest.mark.asyncio
async def test_undo_with_an_untouched_bye_reopens_it(flow):
    """Gegenstück: Hat das Folgespiel des Freilos-Inhabers noch nicht begonnen, geht Rückgängig - das Freilos-Spiel ist
    wieder offen und der Platz im Folgespiel wartet."""
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 9, 3, 2)
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    bye_match = next(m for m in knockout if m["round"] == 1 and m["status"] == "completed")
    holder = bye_match["results"][0]["registration_id"]
    key = next(k for k, members in ranked.items() if holder in members)
    last = await _group_match(flow, tournament, f"group_{key}", ranked[key][1], ranked[key][2])
    undone = await flow.post(f"/api/matches/{last['id']}/result/undo", json={})
    assert undone.status_code == 200, undone.text
    knockout = await _stage_matches(flow, tournament, "single_elimination")
    reopened = next(m for m in knockout if m["id"] == bye_match["id"])
    assert reopened["status"] == "pending" and not reopened["results"]
    follow = next(m for m in knockout if m["id"] == bye_match["advancement"][0]["to_match_id"])
    assert holder not in [slot["registration_id"] for slot in follow["slots"]]
    _everyone_once(knockout)
