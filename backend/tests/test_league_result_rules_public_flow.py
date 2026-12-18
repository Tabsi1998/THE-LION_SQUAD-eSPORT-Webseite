"""Öffentliche Antworten zu den Zusatzfeldern je Map (docs/LIGA.md, C.3, #1617): „wiederholt“, „zugesprochen“, Seite und die nicht
gespielten Maps stehen auch öffentlich da, der Nachweis (``proof_id``) und der Grund einer Wiederholung (``replay_reason``, #2268)
bleiben bei Beteiligten und Leitung. Erfundene Namen."""

import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from league_match_world import world  # noqa: E402
from services.league_page import public_match  # noqa: E402
from services.match_public_view import public_games  # noqa: E402

EXTRAS = {"status": "replayed", "replay_reason": "Verbindung brach ab", "host_registration_id": "a", "proof_id": "foto-1"}
GAMES = [
    {"position": 1, "mode": "stellung", "map_id": "hafen", "winner_registration_id": "a", "scores": {"a": 250, "b": 1},
     "lineups": {"a": ["u1"]}, **EXTRAS},
    {"position": 2, "mode": "suchen", "map_id": "turm", "winner_registration_id": "a", "scores": {}, "decision": "awarded"},
    {"position": 3, "mode": "stellung", "map_id": "nebel", "winner_registration_id": "a", "scores": {"a": 250, "b": 2}},
]
MATCH = {"id": "m1", "status": "completed", "best_of": 5, "games": GAMES,
         "slots": [{"slot": 1, "registration_id": "a"}, {"slot": 2, "registration_id": "b"}],
         "results": [{"registration_id": "a", "rank": 1, "score": 3}, {"registration_id": "b", "rank": 2, "score": 0}]}


def test_public_match_view_keeps_the_extras_but_not_the_proof_nor_the_replay_reason():
    games = public_games(GAMES)

    assert {key: games[0][key] for key in ("status", "host_registration_id")} == {"status": "replayed", "host_registration_id": "a"}
    assert "replay_reason" not in games[0]
    assert games[1]["decision"] == "awarded"
    assert all("proof_id" not in game and "lineups" not in game for game in games)
    assert "status" not in games[2] and "decision" not in games[2]


def test_league_page_shows_the_extras_and_the_maps_not_played():
    view = public_match(MATCH, {})

    assert view["games"][0]["status"] == "replayed" and "replay_reason" not in view["games"][0]
    assert view["games"][1]["decision"] == "awarded"
    assert all("proof_id" not in game for game in view["games"])
    # Ohne Zusatzfelder bleibt eine Map, wie sie vor C.3 öffentlich aussah.
    assert set(view["games"][2]) == {"position", "mode", "map_id", "map_name", "map_image_url", "winner_registration_id", "scores"}
    assert view["not_played"] == [4, 5]
    assert public_match({**MATCH, "status": "scheduled"}, {})["not_played"] == []


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_a_stranger_reads_the_extras_without_the_proof(flow):
    w = await world(flow)
    a, h = w["reg_a"]["id"], w["reg_h"]["id"]
    games = [{**GAMES[0], "map_id": "map-hafen", "winner_registration_id": a, "host_registration_id": a, "scores": {a: 250, h: 1}},
             {**GAMES[1], "map_id": "map-turm", "winner_registration_id": a}]
    await flow.db.matches_v2.update_one({"id": w["match"]["id"]}, {"$set": {
        "status": "completed", "games": games,
        "results": [{"registration_id": a, "rank": 1, "score": 2}, {"registration_id": h, "rank": 2, "score": 0}]}})
    flow.act_as(w["users"]["Fremd"])

    page = await flow.get(f"/api/matches/{w['match']['id']}/page")

    assert page.status_code == 200, page.text
    body = page.json()
    shown = body["match"]["games"]
    assert shown[0]["status"] == "replayed" and shown[1]["decision"] == "awarded"
    assert "proof_id" not in str(body)
    # Den Grund der Wiederholung liest ein Fremder nirgends (#2268) - weder an der Map noch im Block der Liga.
    assert "Verbindung brach ab" not in str(body)

    # Der Captain einer beteiligten Seite liest ihn im Block der Liga.
    flow.act_as(w["users"]["Kapitaen"])
    own = (await flow.get(f"/api/matches/{w['match']['id']}/page")).json()
    assert "replay_reason" not in own["match"]["games"][0]
    assert own["league"]["games"][0]["replay_reason"] == "Verbindung brach ab"


# ---------------------------------------------------------------- Zwischenstand laufender Partien (#3086)

LIVE = {"id": "m2", "status": "in_progress", "best_of": 3,
        "slots": [{"slot": 1, "registration_id": "a"}, {"slot": 2, "registration_id": "b"}],
        "games": [{"position": 1, "winner_registration_id": "a", "scores": {}, "lineups": {"a": ["u1"]}}],
        "planned_games": [{"position": 1, "map_name": "Hafen", "mode_label": "Stellung"},
                          {"position": 2, "map_name": "Turm", "mode_label": "Suchen", "by_registration_id": "b"}],
        "reports": [{"registration_id": "b", "games": [{"position": 2, "winner_registration_id": "b"}]}]}


def test_running_match_shows_only_confirmed_maps():
    view = public_match(LIVE, {})

    assert view["live_score"] == {"home": 1, "away": 0}
    assert view["live_best_of"] == 3
    assert view["live_map"] == {"map_name": "Turm", "mode_label": "Suchen"}
    # Wie für fertige Spiele: keine Maps, keine Aufstellungen, keine Meldungen; das Ergebnis bleibt leer.
    assert view["games"] == [] and view["home"]["score"] is None and "reports" not in view
    assert "lineups" not in str(view) and "by_registration_id" not in str(view)


def test_live_score_skips_maps_in_clarification_and_other_states():
    clarified = {**LIVE, "games": [*LIVE["games"], {"position": 2, "winner_registration_id": "b"}],
                 "incidents": [{"id": "i1", "state": "in_review", "position": 2}]}
    assert public_match(clarified, {})["live_score"] == {"home": 1, "away": 0}
    for status in ("scheduled", "completed", "disputed"):
        view = public_match({**LIVE, "status": status}, {})
        assert view["live_score"] is None and view["live_map"] is None and view["live_best_of"] is None
    assert public_match({**LIVE, "status": "running"}, {})["live_score"] == {"home": 1, "away": 0}
    assert public_match({**LIVE, "games": [], "planned_games": []}, {})["live_map"] is None
