"""Folge-Season für Spieler (#1629, P4, S9; docs/LIGA.md „S.4“) - über die echten Routen.

Eine abgeschlossene Solo-Season mit Liga 1 und Liga 2 (je drei Personen): Die neue Season übernimmt die **Personen** statt Co-Teams -
Auf- und Abstieg aus dem Endstand, Nachricht an die Person, Abmelden und Startrechte durch die Person selbst, Nachrücken, „Übernahme
neu berechnen“, die Nachricht zum bestätigten Auf- und Abstieg und die eigene Sicht unter Teams. Dazu (S10) die Season-Historie im
Profil. Gegenprobe: dieselbe Welt als Team-Liga verhält sich wie vorher. Nur erfundene Namen.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from league_solo_world import solo_closed_world  # noqa: E402
from league_start_world import ADMIN, ok  # noqa: E402
from models import now_utc  # noqa: E402

NEW_START = (now_utc() + timedelta(days=60)).date().isoformat() + "T00:00:00"
ACCEPT = {"active": True, "mode": "accept", "accept_days": 10}


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def successor(flow, world: dict, **body):
    flow.act_as(world["lead"])
    return await flow.post(f"{ADMIN}/seasons/{world['season']['id']}/successor", json={"start_date": NEW_START, "confirm": True, **body})


async def new_season(flow, world: dict) -> dict:
    answer = ok(await successor(flow, world))
    return await flow.db.league_seasons.find_one({"id": answer["season"]["id"]}, {"_id": 0})


async def carried(flow, season_id: str) -> dict[str, dict]:
    rows = await flow.db.league_applications.find({"season_id": season_id}, {"_id": 0}).sort("created_at", 1).to_list(None)
    return {row["user_id"]: row for row in rows if row.get("user_id")}


def person(world: dict, level: int, index: int) -> dict:
    return world["people"][level][index]


async def notes(flow, reason: str, user_id: str) -> list[dict]:
    return await flow.db.notifications.find({"meta.reason": reason, "user_id": user_id}, {"_id": 0}).to_list(None)


# ---------------------------------------------------------------- Vorschau und Anlegen

@pytest.mark.asyncio
async def test_the_preview_carries_players_by_their_zone(flow):
    world = await solo_closed_world(flow)

    flow.act_as(world["lead"])
    preview = ok(await flow.get(f"{ADMIN}/seasons/{world['season']['id']}/successor"))

    assert preview["problems"] == [] and preview["can_create"] is True
    by_level = {row["level"]: {team["user_id"]: team for team in row["teams"]} for row in preview["divisions"]}
    top, bottom = by_level[1], by_level[2]
    # Liga 1: die ersten beiden bleiben, der Aufsteiger aus Liga 2 kommt; der Letzte steigt ab.
    assert set(top) == {person(world, 1, 0)["id"], person(world, 1, 1)["id"], person(world, 2, 0)["id"]}
    assert set(bottom) == {person(world, 1, 2)["id"], person(world, 2, 1)["id"], person(world, 2, 2)["id"]}
    climber = top[person(world, 2, 0)["id"]]
    assert climber["movement"] == "up" and climber["squad_id"] is None and climber["display_name"] == "L2P0"
    assert bottom[person(world, 1, 2)["id"]]["movement"] == "down"
    assert preview["dropped"] == []
    # Begriffe je Teilnehmerart (S12): Platzprüfung und Hinweis sprechen von Spielern.
    capacity = preview["divisions"][0]["capacity"]["text"]
    assert capacity.startswith("3 Spieler,") and "Co-Team" not in capacity and "Teams" not in capacity
    assert "die Spieler bleiben" in preview["relegation_note"]


@pytest.mark.asyncio
async def test_creating_the_successor_writes_one_application_per_person_and_tells_the_person(flow):
    world = await solo_closed_world(flow)

    season = await new_season(flow, world)
    rows = await carried(flow, season["id"])

    assert len(rows) == 6
    climber = rows[person(world, 2, 0)["id"]]
    assert climber["status"] == "accepted" and climber["squad_id"] is None and climber["team_id"] is None
    assert climber["active_key"] == f"{season['id']}:user:{person(world, 2, 0)['id']}"
    assert climber["carry_over"]["movement"] == "up" and climber["carry_over"]["division_level"] == 1
    told = await notes(flow, "league_successor", person(world, 2, 0)["id"])
    assert len(told) == 1, told
    # Die Person hört von sich selbst - per Du, ohne Co-Team und Captain.
    assert told[0]["title"] == "Neue Season: du bist dabei"
    assert "Du bist in Liga 1" in told[0]["body"] and "Aufstieg aus Liga 2" in told[0]["body"]
    assert "Co-Team" not in told[0]["body"] and "Ihr seid" not in told[0]["body"]


@pytest.mark.asyncio
async def test_a_deleted_account_falls_out_with_a_reason(flow):
    world = await solo_closed_world(flow)
    gone = person(world, 2, 1)
    await flow.db.users.delete_one({"id": gone["id"]})

    flow.act_as(world["lead"])
    preview = ok(await flow.get(f"{ADMIN}/seasons/{world['season']['id']}/successor"))

    assert [(row["display_name"], row["reason"]) for row in preview["dropped"]] == [("L2P1", "Das Konto gibt es nicht mehr")]
    assert gone["id"] not in {team["user_id"] for row in preview["divisions"] for team in row["teams"]}


# ---------------------------------------------------------------- Abmelden und Startrechte durch die Person

@pytest.mark.asyncio
async def test_the_person_sees_the_carried_application_and_withdraws_it_herself(flow):
    world = await solo_closed_world(flow)
    season = await new_season(flow, world)
    mine = person(world, 1, 1)
    application = (await carried(flow, season["id"]))[mine["id"]]

    flow.act_as(person(world, 1, 0))
    foreign = await flow.post(f"/api/me/league-applications/{application['id']}/withdraw", json={})
    flow.act_as(mine)
    items = ok(await flow.get("/api/me/league-applications"))["items"]
    done = await flow.post(f"/api/me/league-applications/{application['id']}/withdraw", json={})

    assert foreign.status_code == 403
    own = next(row for row in items if row["id"] == application["id"])
    assert own["kind"] == "solo" and own["squad_id"] is None and own["can_withdraw"] is True
    assert own["carry_over"]["division_label"] == "Liga 1" and own["url"] is None
    assert done.status_code == 200, done.text
    assert (await flow.db.league_applications.find_one({"id": application["id"]}))["status"] == "withdrawn"


@pytest.mark.asyncio
async def test_start_rights_for_players_are_offered_accepted_by_the_person_and_announced(flow):
    world = await solo_closed_world(flow, start_rights=ACCEPT)
    from services import league_start_rights

    await league_start_rights.after_final_change(flow.db, world["season"]["id"])
    climber = person(world, 2, 0)
    announced = await notes(flow, "league_start_right", climber["id"])
    season = await new_season(flow, world)
    application = (await carried(flow, season["id"]))[climber["id"]]
    flow.act_as(world["lead"])
    desk = ok(await flow.get(f"{ADMIN}/seasons/{season['id']}/desk"))

    flow.act_as(person(world, 2, 1))
    foreign = await flow.post(f"/api/me/league-applications/{application['id']}/start-right", json={"action": "accept"})
    flow.act_as(climber)
    accepted = await flow.post(f"/api/me/league-applications/{application['id']}/start-right", json={"action": "accept"})

    assert len(announced) == 1 and announced[0]["title"] == "Aufstieg bestätigt" and "Du steigst auf" in announced[0]["body"]
    assert application["carry_over"]["start_right"]["status"] == "offered"
    # Leitstand (S12): Die Aufgabe spricht vom Spieler, nicht vom Team.
    tasks = [item for group in desk["groups"] for item in group["items"] if item.get("title") == "L2P0"]
    assert [item["text"] for item in tasks] == ["Das Startrecht wartet auf die Zusage des Spielers. Zuteilen geht danach."]
    offer = await notes(flow, "league_successor", climber["id"])
    assert offer[0]["title"] == "Neue Season: dein Startrecht" and "Bitte bis" in offer[0]["body"] and "Ihr" not in offer[0]["body"]
    assert foreign.status_code == 403 and "Spieler" in foreign.json()["detail"]
    assert accepted.status_code == 200, accepted.text
    stored = await flow.db.league_applications.find_one({"id": application["id"]}, {"_id": 0})
    assert stored["carry_over"]["start_right"]["status"] == "accepted"
    flow.act_as(world["lead"])
    overview = ok(await flow.get(f"{ADMIN}/seasons/{season['id']}/start-rights"))
    row = next(item for item in overview["rows"] if item["application_id"] == application["id"])
    assert row["state"] == "accepted" and row["user_id"] == climber["id"]


@pytest.mark.asyncio
async def test_a_freed_place_goes_to_the_next_player_by_the_rule(flow):
    world = await solo_closed_world(flow, start_rights={**ACCEPT, "successor": "next"})
    season = await new_season(flow, world)
    rows = await carried(flow, season["id"])
    climber = person(world, 2, 0)

    flow.act_as(climber)
    ok(await flow.post(f"/api/me/league-applications/{rows[climber['id']]['id']}/withdraw", json={}))

    # Der Aufsteiger meldet sich ab: Den Platz in Liga 1 bekommt der beste Nicht-Aufsteiger aus Liga 2 (Platz 2).
    follower = person(world, 2, 1)
    moved = await flow.db.league_applications.find_one({"id": rows[follower["id"]]["id"]}, {"_id": 0})
    assert moved["carry_over"]["division_level"] == 1 and moved["carry_over"]["fills"]["for_name"] == "L2P0"
    told = await notes(flow, "league_start_right_fill", follower["id"])
    assert len(told) == 1 and "Du rückst nach" in told[0]["body"] and "Co-Team" not in told[0]["body"]


@pytest.mark.asyncio
async def test_the_own_outlook_names_the_confirmed_right_of_the_person(flow):
    world = await solo_closed_world(flow, start_rights=ACCEPT)
    await flow.db.league_seasons.update_one({"id": world["season"]["id"]}, {"$set": {"visibility": "public"}})

    flow.act_as(person(world, 2, 0))
    outlook = ok(await flow.get("/api/me/league-applications"))["start_rights"]

    assert len(outlook) == 1
    assert outlook[0]["state"] == "confirmed" and outlook[0]["movement"] == "up" and outlook[0]["division_label"] == "Liga 1"
    assert outlook[0]["squad_id"] is None and outlook[0]["kind"] == "solo"


# ---------------------------------------------------------------- Übernahme neu berechnen

@pytest.mark.asyncio
async def test_recompute_moves_a_person_after_a_corrected_final(flow):
    world = await solo_closed_world(flow)
    season = await new_season(flow, world)
    climber, second = person(world, 2, 0), person(world, 2, 1)
    # Der Endstand der Liga 2 wird korrigiert: Platz 1 und 2 tauschen.
    final = await flow.db.league_final_tables.find_one({"tournament_id": world["tids"][1], "active": True}, {"_id": 0})
    rows = final["rows"]
    rows[0]["rank"], rows[1]["rank"] = 2, 1
    rows[0]["zone"], rows[1]["zone"] = None, "promotion"
    await flow.db.league_final_tables.update_one({"id": final["id"]}, {"$set": {"rows": [rows[1], rows[0], rows[2]]}})

    flow.act_as(world["lead"])
    view = ok(await flow.get(f"{ADMIN}/seasons/{season['id']}/successor/recompute"))
    done = ok(await flow.post(f"{ADMIN}/seasons/{season['id']}/successor/recompute", json={"confirm": True, "stamp": view["stamp"]}))

    kinds = {row["display_name"]: row["kind"] for row in view["changes"]}
    assert kinds == {"L2P0": "moved", "L2P1": "moved"}
    assert done["moved"] == 2
    after = await carried(flow, season["id"])
    assert after[climber["id"]]["carry_over"]["division_level"] == 2 and after[second["id"]]["carry_over"]["division_level"] == 1
    told = await notes(flow, "league_successor", second["id"])
    assert [row["title"] for row in told] == ["Neue Season: du bist dabei", "Neue Season: neue Liga"]


# ---------------------------------------------------------------- Season-Historie im Profil (S10)

@pytest.mark.asyncio
async def test_the_profile_shows_the_solo_season_of_the_person(flow):
    from services import league_history

    world = await solo_closed_world(flow)
    await flow.db.league_seasons.update_one({"id": world["season"]["id"]}, {"$set": {"visibility": "public"}})

    rows = await league_history.for_player(flow.db, person(world, 2, 0)["id"], world["lead"])

    assert len(rows) == 1
    assert rows[0]["rank"] == 1 and rows[0]["zone"] == "promotion" and rows[0]["display_name"] == "L2P0" and rows[0]["squad_id"] is None


# ---------------------------------------------------------------- Gegenprobe: Team-Liga wie vorher

@pytest.mark.asyncio
async def test_a_team_league_still_carries_co_teams_and_speaks_to_the_captain(flow):
    world = await solo_closed_world(flow, team_league=True)
    flow.act_as(world["lead"])
    preview = ok(await flow.get(f"{ADMIN}/seasons/{world['season']['id']}/successor"))
    assert preview["divisions"][0]["capacity"]["text"].startswith("3 Co-Teams,") and "mit 3 Teams." in preview["divisions"][0]["capacity"]["text"]
    assert "die Teams bleiben" in preview["relegation_note"]

    season = await new_season(flow, world)
    rows = await flow.db.league_applications.find({"season_id": season["id"]}, {"_id": 0}).to_list(None)

    climber = person(world, 2, 0)
    squad_id = world["squads"][climber["id"]]
    mine = next(row for row in rows if row["squad_id"] == squad_id)
    assert len(rows) == 6 and all(row.get("squad_id") for row in rows) and "user_id" not in mine
    assert mine["active_key"] == f"{season['id']}:{squad_id}"
    told = await notes(flow, "league_successor", climber["id"])
    assert told[0]["title"] == "Neue Season: ihr seid dabei" and "Ihr seid automatisch dabei" in told[0]["body"]
