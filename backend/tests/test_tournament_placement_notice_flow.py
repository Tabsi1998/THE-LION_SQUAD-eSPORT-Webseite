"""Turnier-Meldungen mit Platz (#2569): Platzbereich beim Ausscheiden im K.-o.-Baum („Ausgeschieden – Platz 5–8 von 16“)
und nach der Gruppenphase „Tabellenplatz 2: weiter in die K.-o.-Runde“ bzw. „Ausgeschieden als Dritter“.

Geprüft im echten Ablauf: Freilose, Spiel um Platz 3, Double Elimination, Gleichstand in der Gruppe, Korrektur. Der
Platzbereich muss den Platz enthalten, den die Endtabelle später vergibt."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from test_group_knockout_flow import (  # noqa: E402
    _correct, _group_match, _group_tournament, _play_group, _played_groups, _stage_matches)
from test_tournament_progress_flow import _play_out  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def _progress(flow, **query):
    rows = await flow.db.notifications.find({"kind": "tournament_progress", **query}, {"_id": 0}).to_list(1000)
    rows.sort(key=lambda row: (row["created_at"], row["id"]))
    return rows


async def _bracket_played_out(flow, count, **fields):
    staff = await flow.add_staff()
    flow.act_as(staff)
    tournament, users, registrations = await flow.with_participants(count, title="Winter Cup", **fields)
    response = await flow.post(f"/api/tournaments/{tournament['id']}/bracket/from-format?preview=false")
    assert response.status_code == 200, response.text
    await flow.start(tournament)
    player = {reg["id"]: users[index] for index, reg in enumerate(registrations)}
    await _play_out(flow, tournament, player, staff)
    return tournament, registrations


async def _eliminated_by_round(flow, tournament) -> dict[str, set[str]]:
    matches = {row["id"]: row for row in await flow.matches(tournament)}
    found: dict[str, set[str]] = {}
    for row in await _progress(flow, **{"meta.reason": "eliminated"}):
        match = matches[row["meta"]["source_match_id"]]
        found.setdefault(match.get("round_name") or f"Runde {match.get('round')}", set()).add(row["title"])
    return found


async def _ranges_hold_the_final_place(flow, tournament, registrations):
    """Jede Meldung „Platz a–b“ enthält den Platz, den die Endtabelle des Baums vergibt."""
    from services.competition_standings import stage_standings

    standings = {row["registration_id"]: row["rank"] for row in stage_standings(await flow.matches(tournament), registrations)}
    rows = await _progress(flow, **{"meta.reason": "eliminated"})
    assert rows
    for row in rows:
        meta = row["meta"]
        assert meta["place_from"] <= standings[meta["registration_id"]] <= meta["place_to"], row["title"]


@pytest.mark.asyncio
async def test_single_elimination_with_byes_and_bronze_names_the_place_range(flow):
    """12 im Baum für 16: Freilose platzieren niemanden. Halbfinal-Verlierer gehen ins Spiel um Platz 3, nicht ins
    „Loser Bracket“."""
    tournament, registrations = await _bracket_played_out(flow, 12, bronze_match=True)
    by_round = await _eliminated_by_round(flow, tournament)
    assert by_round == {"Runde 1": {"Ausgeschieden – Platz 9–12 von 12"}, "Runde 2": {"Ausgeschieden – Platz 5–8 von 12"}}
    lower = await _progress(flow, **{"meta.reason": "lower"})
    assert len(lower) == 2
    assert {row["title"] for row in lower} == {"Spiel um Platz 3"}
    assert all("um Platz 3" in row["body"] and "Loser Bracket" not in row["body"] for row in lower)
    await _ranges_hold_the_final_place(flow, tournament, registrations)


@pytest.mark.asyncio
async def test_single_elimination_of_sixteen(flow):
    tournament, registrations = await _bracket_played_out(flow, 16)
    by_round = await _eliminated_by_round(flow, tournament)
    assert by_round == {"Runde 1": {"Ausgeschieden – Platz 9–16 von 16"}, "Runde 2": {"Ausgeschieden – Platz 5–8 von 16"},
                        "Runde 3": {"Ausgeschieden – Platz 3–4 von 16"}}
    await _ranges_hold_the_final_place(flow, tournament, registrations)


@pytest.mark.asyncio
async def test_double_elimination_counts_only_the_lower_bracket(flow):
    """Bei 8 scheidet nur im Loser Bracket aus: Runde 1 → 7–8, Runde 2 → 5–6, Runde 3 → 4, Loser-Finale → 3."""
    tournament, registrations = await _bracket_played_out(flow, 8, format="double_elim")
    by_round = await _eliminated_by_round(flow, tournament)
    assert by_round == {"Loser Runde 1": {"Ausgeschieden – Platz 7–8 von 8"},
                        "Loser Runde 2": {"Ausgeschieden – Platz 5–6 von 8"},
                        "Loser Runde 3": {"Ausgeschieden – Platz 4 von 8"},
                        "Loser Runde 4": {"Ausgeschieden – Platz 3 von 8"}}
    eliminated = await _progress(flow, **{"meta.reason": "eliminated"})
    assert all(row["meta"]["field_size"] == 8 for row in eliminated)
    await _ranges_hold_the_final_place(flow, tournament, registrations)


@pytest.mark.asyncio
async def test_double_elimination_with_byes(flow):
    tournament, registrations = await _bracket_played_out(flow, 6, format="double_elim")
    titles = {row["title"] for row in await _progress(flow, **{"meta.reason": "eliminated"})}
    assert titles == {"Ausgeschieden – Platz 5–6 von 6", "Ausgeschieden – Platz 4 von 6", "Ausgeschieden – Platz 3 von 6"}
    await _ranges_hold_the_final_place(flow, tournament, registrations)


# ---------------------------------------------------------------- Gruppe → K.-o.

async def _group_notices(flow, **query):
    return await _progress(flow, **{"meta.source_group_id": {"$exists": True}, **query})


@pytest.mark.asyncio
async def test_group_end_tells_place_and_whether_it_goes_on(flow):
    """8 in 2 Gruppen, die ersten zwei weiter: 1 und 2 lesen „weiter“, 3 und 4 „ausgeschieden als Dritter/Vierter“.
    Im K.-o. danach zählt das Feld des ganzen Turniers: Halbfinale verloren = Platz 3–4 von 8."""
    staff, tournament, _seed_of, groups, ranked = await _played_groups(flow, 8, 2, 2)
    rows = await _group_notices(flow)
    assert len(rows) == 8, "jede Anmeldung genau eine Meldung"
    by_registration = {row["meta"]["registration_id"]: row for row in rows}
    for key in ("A", "B"):
        first, second, third, fourth = (by_registration[rid] for rid in ranked[key])
        assert first["title"] == "Tabellenplatz 1: weiter in die K.-o.-Runde"
        assert second["title"] == "Tabellenplatz 2: weiter in die K.-o.-Runde"
        assert second["body"] == f"{tournament['title']} · Gruppe {key}: Du bist in der K.-o.-Runde."
        assert second["url"].startswith("/matches/"), "führt zum ersten K.-o.-Spiel"
        assert third["title"] == "Ausgeschieden als Dritter" and "Tabellenplatz 3" in third["body"]
        assert fourth["title"] == "Ausgeschieden als Vierter" and fourth["url"].startswith("/tournaments/")
        assert third["topic"] == "tournament_updates"

    # Noch ein Ergebnis-Durchlauf (etwa durch die Leitung): nichts doppelt.
    from services.group_knockout import fill_from_groups
    await fill_from_groups(flow.db, await flow.db.tournaments.find_one({"id": tournament["id"]}, {"_id": 0}), actor_id=None)
    assert len(await _group_notices(flow)) == 8

    knockout = await _stage_matches(flow, tournament, "single_elimination")
    for match in sorted((row for row in knockout if row["round"] == 1), key=lambda row: row["order"]):
        a, b = [slot["registration_id"] for slot in match["slots"]]
        await _correct(flow, match, a, b)
    out = await _progress(flow, **{"meta.reason": "eliminated", "meta.source_match_id": {"$exists": True}})
    assert {row["title"] for row in out} == {"Ausgeschieden – Platz 3–4 von 8"}


@pytest.mark.asyncio
async def test_an_open_tie_waits_and_the_decision_tells_the_places(flow):
    """Drei im Kreis um zwei Plätze im Baum: keine Meldung an sie, bis die Leitung entscheidet. Die andere Gruppe hört
    sofort."""
    _staff, tournament, _regs, seed_of = await _group_tournament(flow, 6, 2)
    built = await flow.post(f"/api/tournaments/{tournament['id']}/groups/knockout", json={"per_group": 2})
    assert built.status_code == 200, built.text
    groups = {row["group_key"]: row for row in
              await flow.db.tournament_groups.find({"tournament_id": tournament["id"]}, {"_id": 0}).to_list(10)}
    circle = sorted(groups["A"]["participant_ids"], key=seed_of.get)
    beats = {(circle[0], circle[1]), (circle[1], circle[2]), (circle[2], circle[0])}
    await _play_group(flow, tournament, "group_A", seed_of, winner_of=lambda a, b: a if (a, b) in beats else b)
    await _play_group(flow, tournament, "group_B", seed_of)
    rows = await _group_notices(flow)
    assert {row["meta"]["source_group_id"] for row in rows} == {groups["B"]["id"]}
    assert len(rows) == 3

    order = [circle[2], circle[0], circle[1]]
    url = f"/api/tournaments/{tournament['id']}/groups/{groups['A']['id']}/tie-decision"
    decided = await flow.post(url, json={"order": order, "reason": "Losentscheid vor Ort"})
    assert decided.status_code == 200, decided.text
    titles = {row["meta"]["registration_id"]: row["title"]
              for row in await _group_notices(flow, **{"meta.source_group_id": groups["A"]["id"]})}
    assert titles == {order[0]: "Tabellenplatz 1: weiter in die K.-o.-Runde",
                      order[1]: "Tabellenplatz 2: weiter in die K.-o.-Runde",
                      order[2]: "Ausgeschieden als Dritter"}


def _valid(rows):
    return [row for row in rows if not row["meta"].get("superseded")]


@pytest.mark.asyncio
async def test_a_correction_in_the_group_leaves_the_right_last_message(flow):
    """Das letzte Spiel der Gruppe wird korrigiert, Dritter und Vierter tauschen: Beide bekommen die neue Meldung, die alte
    gilt als überholt (und gelesen). Wer seinen Platz behält, hört nichts Neues."""
    _staff, tournament, _seed_of, _groups, ranked = await _played_groups(flow, 8, 2, 2)
    third, fourth = ranked["A"][2], ranked["A"][3]
    last = await _group_match(flow, tournament, "group_A", third, fourth)
    corrected = await _correct(flow, last, fourth, third)
    assert corrected.status_code == 200, corrected.text
    for registration_id, expected in ((third, "Ausgeschieden als Vierter"), (fourth, "Ausgeschieden als Dritter")):
        rows = await _group_notices(flow, **{"meta.registration_id": registration_id})
        assert [row["title"] for row in _valid(rows)] == [expected]
        assert len(rows) == 2
        assert all(row["read"] is True for row in rows if row["meta"].get("superseded"))
    assert len(await _group_notices(flow, **{"meta.registration_id": ranked["A"][0]})) == 1


@pytest.mark.asyncio
async def test_an_undone_group_result_withdraws_the_group_messages(flow):
    """Eine zurückgenommene Wertung macht die Gruppe wieder offen: Ihre Meldungen gelten als überholt, die der anderen
    Gruppe bleiben."""
    _staff, tournament, _seed_of, groups, ranked = await _played_groups(flow, 8, 2, 2)
    last = await _group_match(flow, tournament, "group_A", ranked["A"][2], ranked["A"][3])
    undone = await flow.post(f"/api/matches/{last['id']}/result/undo", json={})
    assert undone.status_code == 200, undone.text
    group_a = await _group_notices(flow, **{"meta.source_group_id": groups["A"]["id"]})
    assert len(group_a) == 4 and _valid(group_a) == []
    assert len(_valid(await _group_notices(flow, **{"meta.source_group_id": groups["B"]["id"]}))) == 4


@pytest.mark.asyncio
async def test_league_staffel_gets_no_group_message(flow):
    from services.tournament_progress import notify_group_result

    overview = [{"group_key": "A", "complete": True, "needed": 1,
                 "order": [{"registration_id": "r1", "tied": False, "place": 1}]}]
    groups = [{"id": "g1", "group_key": "A"}]
    assert await notify_group_result(flow.db, {"id": "t1", "league_context": {"season_id": "s"}}, overview, groups, []) == 0
    assert await notify_group_result(flow.db, {"id": "t1", "matchday_weeks_total": 6}, overview, groups, []) == 0
    assert await flow.db.notifications.count_documents({}) == 0
