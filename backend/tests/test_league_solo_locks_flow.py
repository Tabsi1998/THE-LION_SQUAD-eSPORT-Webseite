"""Sperren der Solo-Staffel nach der unabhängigen Prüfung (#1629, P1, Korrekturrunde): Was es für Spieler erst mit P2 bis P4 gibt, darf
auch über die Turnierwege nicht durchrutschen - Selbst-Abmeldung, fester Spielplan im Entwurf, Selbst-Check-in. Dazu Kontosuche ohne
gesperrte Konten, Selbst-Zuteilung nur als Notausnahme, Startrechte, Protokoll und Texte. Gegenproben aus
``scratchpad/r1629/test_r1629_gegenproben.py`` übernommen. Team-Staffeln bleiben, wie sie sind. Nur erfundene Namen.
"""
import asyncio
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from services import league_desk, staffel_guard  # noqa: E402
from league_solo_world import ADMIN, assign_person, make_game, make_league, make_staffel, solo_world  # noqa: E402
from squad_world import make_squad, make_team  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def team_world(flow, world: dict) -> dict:
    """Eine Team-Liga daneben mit einem zugeteilten Co-Team - für die Gegenproben."""
    league = await make_league(flow, world["game"], None, "Team Liga")
    _season, _division, tournament = await make_staffel(flow, league)
    leader = await flow.add_user(name="Teamleitung")
    members = [await flow.add_user(name=f"Rudel {index}") for index in range(3)]
    lions = await make_team(flow, "Loewen", leader=leader, members=members)
    squad = await make_squad(flow, lions, "Rudel A", [leader, *members])
    flow.act_as(world["admin"])
    reg = (await flow.post(f"/api/tournaments/{tournament['id']}/squad-registrations",
                           json={"team_id": lions["id"], "squad_id": squad["id"]})).json()["registration"]
    return {"tournament": tournament, "leader": leader, "registration": reg}


# ---------------------------------------------------------------- Muss 1: Selbst-Abmeldung

@pytest.mark.asyncio
async def test_a_person_cannot_take_herself_out_of_a_solo_staffel(flow):
    world = await solo_world(flow)
    player = await flow.add_user(name="Duellant Eins")
    reg = (await assign_person(flow, world["tournament"], player)).json()["registration"]

    flow.act_as(player)
    gone = await flow.delete(f"/api/tournaments/{world['tournament']['id']}/registrations/{reg['id']}")

    assert gone.status_code == 403
    assert gone.json()["detail"] == staffel_guard.PERSON_UNREGISTER_REFUSED
    assert await flow.db.tournament_registrations.count_documents({"id": reg["id"]}) == 1


@pytest.mark.asyncio
async def test_gegenprobe_the_team_lead_still_cannot_unregister_an_assigned_squad(flow):
    world = await solo_world(flow)
    team = await team_world(flow, world)

    flow.act_as(team["leader"])
    gone = await flow.delete(f"/api/tournaments/{team['tournament']['id']}/registrations/{team['registration']['id']}")

    assert gone.status_code == 403
    assert gone.json()["detail"] == staffel_guard.SQUAD_UNREGISTER_REFUSED


# ---------------------------------------------------------------- Muss 2: fester Spielplan im Entwurf

@pytest.mark.asyncio
async def test_a_solo_staffel_builds_its_fixed_schedule_like_a_team_staffel(flow):
    """Seit #2815 gibt es den Spielbetrieb für Spieler: Der feste Spielplan entsteht wie beim Co-Team, die Vorschau bleibt."""
    world = await solo_world(flow)
    tid = world["tournament"]["id"]
    for index in range(4):
        await assign_person(flow, world["tournament"], await flow.add_user(name=f"Duellant {index}"))
    stage = await flow.db.tournament_stages.find_one({"tournament_id": tid}, {"_id": 0, "id": 1})

    preview = await flow.post(f"/api/tournaments/{tid}/stages/{stage['id']}/generate", params={"preview": "true", "force": "true"})
    built = await flow.post(f"/api/tournaments/{tid}/stages/{stage['id']}/generate", params={"force": "true"})

    assert preview.status_code == 200, preview.text
    assert built.status_code == 200, built.text
    fixed = await flow.db.matches_v2.find({"tournament_id": tid, "is_preview": {"$ne": True}}, {"_id": 0, "slots": 1}).to_list(50)
    assert len(fixed) == 6 and all(slot.get("registration_id") for match in fixed for slot in match["slots"])


@pytest.mark.asyncio
async def test_structure_apply_in_a_solo_staffel_checks_like_in_a_team_staffel(flow):
    world = await solo_world(flow)
    team = await team_world(flow, world)
    body = {"expected_plan_hash": "a" * 64, "expected_base_structure_hash": "b" * 64}

    solo = await flow.post(f"/api/tournaments/{world['tournament']['id']}/bracket/apply", json=body)
    other = await flow.post(f"/api/tournaments/{team['tournament']['id']}/bracket/apply", json=body)

    assert solo.status_code == other.status_code, (solo.text, other.text)
    assert "Spielbetrieb" not in solo.text


# ---------------------------------------------------------------- Check-in an der Anmeldung: wie in der Team-Staffel (#2815)

@pytest.mark.asyncio
async def test_check_in_at_the_registration_answers_like_in_a_team_staffel(flow):
    """Die Check-in-Wege des Turniers (selbst, durch die Leitung, über den Status) sperren eine Solo-Staffel nicht mehr eigens - sie
    antworten wie bei einer Team-Staffel. Eingecheckt wird im Spiel (``/api/matches/{id}/checkin``)."""
    world = await solo_world(flow)
    team = await team_world(flow, world)
    player = await flow.add_user(name="Duellant Eins")
    reg = (await assign_person(flow, world["tournament"], player)).json()["registration"]
    solo_tid, team_tid = world["tournament"]["id"], team["tournament"]["id"]

    flow.act_as(player)
    own = await flow.post(f"/api/tournaments/{solo_tid}/checkin")
    flow.act_as(team["leader"])
    own_team = await flow.post(f"/api/tournaments/{team_tid}/checkin")
    assert own.status_code == own_team.status_code and "Spielbetrieb" not in own.text, (own.text, own_team.text)

    flow.act_as(world["admin"])
    staff = await flow.post(f"/api/tournaments/{solo_tid}/registrations/{reg['id']}/checkin", json={"status": "checked_in"})
    staff_team = await flow.post(f"/api/tournaments/{team_tid}/registrations/{team['registration']['id']}/checkin",
                                 json={"status": "checked_in"})
    assert staff.status_code == staff_team.status_code and "Spielbetrieb" not in staff.text, (staff.text, staff_team.text)


@pytest.mark.asyncio
async def test_the_status_of_a_person_changes_like_that_of_a_co_team(flow):
    world = await solo_world(flow)
    player = await flow.add_user(name="Duellant Eins")
    reg = (await assign_person(flow, world["tournament"], player)).json()["registration"]
    url = f"/api/tournaments/{world['tournament']['id']}/registrations/{reg['id']}"

    waiting = await flow.patch(url, json={"status": "waitlist"})
    back = await flow.patch(url, json={"status": "approved"})
    checked = await flow.patch(url, json={"status": "checked_in"})

    assert waiting.status_code == 200, waiting.text
    assert back.status_code == 200, back.text
    assert "Spielbetrieb" not in checked.text, checked.text


# ---------------------------------------------------------------- Kann

@pytest.mark.asyncio
async def test_the_account_search_hides_banned_and_deactivated_accounts(flow):
    world = await solo_world(flow)
    await flow.add_user(name="Duellant Frei")
    banned = await flow.add_user(name="Duellant Gesperrt")
    gone = await flow.add_user(name="Duellant Inaktiv")
    await flow.db.users.update_one({"id": banned["id"]}, {"$set": {"is_banned": True}})
    await flow.db.users.update_one({"id": gone["id"]}, {"$set": {"is_active": False}})

    found = (await flow.get(f"/api/tournaments/{world['tournament']['id']}/squad-candidates", params={"q": "Duellant"})).json()
    direct = await assign_person(flow, world["tournament"], banned)

    assert [row["display_name"] for row in found["people"]] == ["Duellant Frei"]
    assert direct.status_code == 400 and "gesperrt" in direct.json()["detail"]


@pytest.mark.asyncio
async def test_the_lead_assigns_herself_only_as_an_emergency_with_a_reason(flow):
    world = await solo_world(flow)
    tid = world["tournament"]["id"]

    plain = await assign_person(flow, world["tournament"], world["admin"])
    short = await flow.post(f"/api/tournaments/{tid}/squad-registrations", json={"user_id": world["admin"]["id"], "conflict_reason": "ja"})
    reasoned = await flow.post(f"/api/tournaments/{tid}/squad-registrations",
                               json={"user_id": world["admin"]["id"], "conflict_reason": "Probe-Spiel, sonst fehlt eine Person"})

    assert plain.status_code == 403 and plain.json()["detail"] == squad_self_detail()
    assert short.status_code == 403
    assert reasoned.status_code == 200, reasoned.text
    logged = await flow.db.audit_logs.find_one({"action": "league.conflict.override"}, {"_id": 0})
    assert logged["data"]["action"] == "league.player.assign" and logged["data"]["reason"].startswith("Probe-Spiel")


@pytest.mark.asyncio
async def test_the_dialog_marks_the_own_account_before_the_click(flow):
    world = await solo_world(flow)

    found = (await flow.get(f"/api/tournaments/{world['tournament']['id']}/squad-candidates", params={"q": "Turnierleitung"})).json()

    own = [row for row in found["people"] if row["id"] == world["admin"]["id"]]
    assert own and own[0]["problems"] == ["Dich selbst teilt nur der Superadmin mit Grund zu – über den Weg für Notausnahmen."]


def squad_self_detail() -> str:
    from services import squad_registration

    return squad_registration.SELF_ASSIGN_SUPERADMIN


@pytest.mark.asyncio
async def test_start_rights_can_be_set_in_a_solo_season(flow):
    # Seit P4 (S9) gibt es Startrechte auch für Spieler - dieselbe Einstellung wie bei Co-Teams.
    world = await solo_world(flow)

    saved = await flow.put(f"{ADMIN}/seasons/{world['season']['id']}/start-rights", json={"active": True})

    assert saved.status_code == 200, saved.text
    assert saved.json()["active"] is True and saved.json()["settings"]["mode"] == "accept"


@pytest.mark.asyncio
async def test_the_log_names_players_and_the_texts_speak_of_persons(flow):
    world = await solo_world(flow)
    player = await flow.add_user(name="Duellant Eins")
    reg = (await assign_person(flow, world["tournament"], player)).json()["registration"]
    await flow.delete(f"/api/tournaments/{world['tournament']['id']}/squad-registrations/{reg['id']}")

    log = (await flow.get(f"{ADMIN}/seasons/{world['season']['id']}/desk/log")).json()
    # Eintragen an „Spieler zuteilen“ vorbei (Turnierweg der Leitung): der Satz spricht von Spielern.
    joined = await flow.post(f"/api/tournaments/{world['tournament']['id']}/registrations", json={"user_id": player["id"]})

    assert sorted(row["label"] for row in log["items"] if row["action"].startswith("league.player.")) == ["Spieler · entfernt", "Spieler · übernommen"]
    assert joined.status_code == 400 and joined.json()["detail"] == staffel_guard.PERSON_REGISTRATION_REFUSED
    assert league_desk.log_label("tournament.participant.withdrawn", {}, solo=True) == "Spieler · ausgetreten"
    assert league_desk.log_label("tournament.participant.withdrawn", {}) == "Co-Team · ausgetreten"


@pytest.mark.asyncio
async def test_switching_off_and_creating_a_solo_league_at_once_never_both_pass(flow):
    flow.act_as(await flow.add_staff())
    game = await make_game(flow)

    off, league = await asyncio.gather(
        flow.patch(f"/api/games/{game['id']}", json={"supports_solo": False}),
        flow.post(ADMIN, json={"name": "Duell Liga", "game_id": game["id"], "participant_kind": "solo"}),
    )

    stored = await flow.db.games.find_one({"id": game["id"]})
    solo = await flow.db.leagues.count_documents({"game_id": game["id"], "participant_kind": "solo"})
    assert not (off.status_code == 200 and league.status_code == 200), (off.text, league.text)
    assert not (stored.get("supports_solo") is False and solo), "Spiel ohne Einzelspieler mit Solo-Liga"


@pytest.mark.asyncio
async def test_switching_off_and_moving_a_solo_league_onto_the_game_never_both_pass(flow):
    """Spielwechsel einer Solo-Liga (``update_league``) unter derselben Sperre wie das Ausschalten am Ziel-Spiel."""
    flow.act_as(await flow.add_staff())
    game = await make_game(flow)
    target = await make_game(flow, name="Ziel Duell", slug="ziel-duell")
    league = await make_league(flow, game, "solo", "Duell Liga")

    off, moved = await asyncio.gather(
        flow.patch(f"/api/games/{target['id']}", json={"supports_solo": False}),
        flow.patch(f"{ADMIN}/{league['id']}", json={"game_id": target["id"]}),
    )

    stored = await flow.db.games.find_one({"id": target["id"]})
    solo = await flow.db.leagues.count_documents({"game_id": target["id"], "participant_kind": "solo"})
    assert not (off.status_code == 200 and moved.status_code == 200), (off.text, moved.text)
    assert not (stored.get("supports_solo") is False and solo), "Spiel ohne Einzelspieler mit Solo-Liga"
