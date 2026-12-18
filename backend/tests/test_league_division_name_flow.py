"""Freier Name je Liga N (#2405, F.3 S2): ohne Feld wie heute „Liga N“, mit Feld überall derselbe Name. Nur erfundene Namen."""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import league_badge, league_moments, league_veto_fit  # noqa: E402
from services.league_division_name import division_label, division_name  # noqa: E402

ADMIN = "/api/admin/leagues"


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


def test_name_without_field_stays_liga_n():
    assert division_name({"level": 2}) == "Liga 2"
    assert division_label({"level": 2, "nickname": " Elite "}) == "Liga 2 · Elite"
    assert division_label({"level": 2, "display_name": "  ", "nickname": None}) == "Liga 2", "nur Leerzeichen heißt: kein Name"
    assert division_name(None) == "Liga"


def test_free_name_replaces_liga_n_and_keeps_the_nickname():
    assert division_name({"level": 1, "display_name": "Premier  Division"}) == "Premier Division"
    assert division_label({"level": 1, "display_name": "Premier Division", "nickname": "Elite"}) == "Premier Division · Elite"


def test_badge_and_moment_label_carry_the_free_name():
    assert league_badge.badge({"level": 1, "nickname": None}) == {"level": 1, "nickname": None, "champion": False}, "ohne Name wie bisher"
    assert league_badge.badge({"level": 1, "display_name": "Premier Division"}, champion=True) == {
        "level": 1, "nickname": None, "champion": True, "name": "Premier Division"}
    assert league_moments.level_label({"level": 1, "display_name": "Premier Division"}) == "Premier Division"
    assert league_moments.level_label({"level": 3, "nickname": "Aufbau"}) == "Liga 3 · Aufbau"


@pytest.mark.asyncio
async def test_display_name_reaches_season_page_and_staffel_title_and_can_be_cleared(flow):
    admin = await flow.add_staff()
    flow.act_as(admin)
    game = (await flow.post("/api/games", json={"name": "Probe Shooter", "slug": "probe-shooter"})).json()
    league = (await flow.post(ADMIN, json={"name": "Probe-Liga", "game_id": game["id"]})).json()
    season = (await flow.post(f"{ADMIN}/{league['id']}/seasons", json={
        "start_date": "2026-11-10T00:00:00", "rules_text": "Regeltext"})).json()
    created = await flow.post(f"{ADMIN}/seasons/{season['id']}/divisions",
                              json={"display_name": "Premier Division", "nickname": "Elite"})
    assert created.status_code == 200, created.text
    division = created.json()
    assert (division["level"], division["display_name"]) == (1, "Premier Division"), "die Stufe bleibt die Zahl"
    plain = (await flow.post(f"{ADMIN}/seasons/{season['id']}/divisions", json={})).json()
    assert plain.get("display_name") is None

    staffel = (await flow.post(f"{ADMIN}/divisions/{division['id']}/staffeln", json={})).json()
    tournament = await flow.db.tournaments.find_one({"id": staffel["tournament_id"]}, {"_id": 0, "title": 1})
    assert tournament["title"] == "Probe-Liga Season 1 · Premier Division · Staffel A"

    await flow.patch(f"{ADMIN}/seasons/{season['id']}", json={"visibility": "public", "readiness_override_reason": "Testaufbau ohne Prüfung"})
    flow.act_as(None)
    page = (await flow.get("/api/leagues/probe-shooter/season-1")).json()
    labels = {row["level"]: (row["label"], row.get("display_name")) for row in page["divisions"]}
    assert labels == {1: ("Premier Division · Elite", "Premier Division"), 2: ("Liga 2", None)}

    flow.act_as(admin)
    too_long = await flow.patch(f"{ADMIN}/divisions/{division['id']}", json={"display_name": "x" * 41})
    assert too_long.status_code == 422
    cleared = await flow.patch(f"{ADMIN}/divisions/{division['id']}", json={"display_name": "  "})
    assert cleared.status_code == 200, cleared.text
    flow.act_as(None)
    page = (await flow.get("/api/leagues/probe-shooter/season-1")).json()
    assert page["divisions"][0]["label"] == "Liga 1 · Elite", "geleert heißt wieder „Liga N“"


@pytest.mark.asyncio
async def test_veto_gap_names_the_free_name(flow):
    """„Dort läuft kein Veto“ nennt die Liga N mit ihrem freien Namen, nicht „Liga 1“."""
    division = {"id": "liga-1", "season_id": "season-x", "level": 1, "status": "active", "display_name": "Premier Division",
                "overrides": {"best_of": 5}}
    gaps = await league_veto_fit.division_veto_gaps(flow.db, {"id": "season-x", "best_of": 3}, [division])
    assert gaps == ["Premier Division spielt Best of 5, die Veto-Vorlage belegt 3 Positionen – dort läuft kein Veto, die Maps werden "
                    "beim Ergebnis eingetragen."]
