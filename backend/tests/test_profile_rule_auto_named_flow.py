"""Automatisch benannte Altkonten (#2700, Entscheidung Runde 4): ``services/usernames.py``.

Ältere Google-Konten tragen einen Benutzernamen aus dem Klarnamen der Anlage und haben ``username_chosen`` nicht. Solange
das so ist, findet sie niemand über den exakten Namen (Direktnachricht, Team-Einladung, Erwähnung), und anmelden geht erst
nach der Wahl: Turnier, Event und Liga antworten 409 mit „Bitte wähle zuerst deinen Benutzernamen.“. Nach der Wahl (oder
dem Bestätigen) geht beides wie bei jedem Konto.

Alle Namen sind erfunden. Listen werden nie nach ihrer Reihenfolge verglichen.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402
from models import now_utc  # noqa: E402

CHOOSE_FIRST = "Bitte wähle zuerst deinen Benutzernamen."


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def stored(flow, user_id: str) -> dict:
    return await flow.db.users.find_one({"id": user_id}, {"_id": 0})


async def legacy_google(flow, name: str) -> dict:
    """Ein älteres Google-Konto: Name aus der Anlage, ohne Merker, privates Profil."""
    user = await flow.add_user(role="player", name=f"Probe {name}")
    await flow.db.users.update_one({"id": user["id"]}, {"$set": {
        "auth_provider": "google", "username": f"Alt_{name}", "display_name": f"Altklarname {name}", "privacy_public_profile": False}})
    return await stored(flow, user["id"])


async def choose(flow, user: dict) -> None:
    flow.act_as(user)
    res = await flow.post("/api/users/me/username", json={"username": user["username"]})
    assert res.status_code == 200, res.text


def ids(response) -> set[str]:
    assert response.status_code == 200, response.text
    return {row["id"] for row in response.json()}


@pytest.mark.asyncio
async def test_ueber_den_exakten_namen_erst_nach_der_wahl_auffindbar(flow):
    old = await legacy_google(flow, "suche")
    seeker = await flow.add_user(role="player", name="Probe Sucher")
    tournament = await flow.create_tournament(status="live")
    for person in (old, seeker):
        await flow.register(tournament, person)
    flow.act_as(seeker)
    team = await flow.post("/api/teams", json={"name": "Probe Altrudel", "tag": "PAR"})
    assert team.status_code == 200, team.text
    urls = {
        "nachricht": f"/api/messages/users?q={old['username'].upper()}",
        "einladung": f"/api/teams/{team.json()['id']}/invite-candidates?q={old['username']}",
        "erwaehnung": f"/api/users/mention-search?scope=tournament&scope_id={tournament['id']}&q={old['username']}",
    }
    before = {label: old["id"] in ids(await flow.get(url)) for label, url in urls.items()}
    assert before == {label: False for label in urls}, "solange der Name nicht gewählt ist"

    await choose(flow, old)
    flow.act_as(seeker)
    after = {label: old["id"] in ids(await flow.get(url)) for label, url in urls.items()}
    assert after == {label: True for label in urls}, "nach der Wahl wie jedes private Profil"


async def cup(flow) -> dict:
    flow.act_as(await flow.add_staff("Probe Leitung"))
    await flow.db.games.insert_one({"id": "g-altkonto", "name": "Probe Spiel", "slug": "probe-spiel-alt"})
    response = await flow.post("/api/tournaments", json={
        "title": "Probe Altcup", "game_id": "g-altkonto", "status": "registration_open", "visibility": "public", "is_public": True,
        "format": "single_elim", "team_mode": "solo", "team_size": 1, "max_participants": 8,
        "start_date": (now_utc() + timedelta(days=20)).isoformat()})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_turnier_anmeldung_erst_nach_der_wahl(flow):
    tournament = await cup(flow)
    old = await legacy_google(flow, "turnier")
    flow.act_as(old)
    url = f"/api/tournaments/{tournament['id']}/register"
    body = {"accept_rules": True, "accept_privacy": True}
    refused = await flow.post(url, json=body)
    assert (refused.status_code, refused.json()["detail"]) == (409, CHOOSE_FIRST)
    assert not await flow.db.tournament_registrations.find_one({"tournament_id": tournament["id"], "user_id": old["id"]})

    await choose(flow, old)
    accepted = await flow.post(url, json=body)
    assert accepted.status_code == 200, accepted.text


@pytest.mark.asyncio
async def test_captain_meldet_sein_team_auch_vor_der_wahl_an(flow):
    """Die 409 gilt nur für Einzelanmeldungen (Runde 5): Bei einer Team-Anmeldung steht das Team, nicht der Name des
    Captains in der Liste."""
    from flow_harness import new_id

    flow.act_as(await flow.add_staff("Probe Leitung"))
    await flow.db.games.insert_one({"id": "g-teamalt", "name": "Probe Spiel", "slug": "probe-spiel-teamalt"})
    created = await flow.post("/api/tournaments", json={
        "title": "Probe Teamcup", "game_id": "g-teamalt", "status": "registration_open", "visibility": "public", "is_public": True,
        "format": "single_elim", "team_mode": "team", "team_size": 2, "max_participants": 8,
        "start_date": (now_utc() + timedelta(days=20)).isoformat()})
    assert created.status_code == 200, created.text
    captain, mate = await legacy_google(flow, "captain"), await flow.add_user(role="player", name="Probe Mitspieler")
    team_id = new_id()
    await flow.db.teams.insert_one({"id": team_id, "name": "Probe Altrudel", "tag": "PAT", "leader_id": captain["id"], "co_leader_ids": [],
                                    "member_ids": [captain["id"], mate["id"]], "is_public": True, "join_code": "PATx9q"})
    for uid in (captain["id"], mate["id"]):
        await flow.db.team_members.insert_one({"team_id": team_id, "user_id": uid, "role": "member"})
    flow.act_as(captain)
    res = await flow.post(f"/api/tournaments/{created.json()['id']}/register",
                          json={"team_id": team_id, "accept_rules": True, "accept_privacy": True, "player_ids": {}})
    assert res.status_code == 200, res.text


@pytest.mark.asyncio
async def test_event_anmeldung_erst_nach_der_wahl(flow):
    flow.act_as(await flow.add_staff("Probe Leitung"))
    created = await flow.post("/api/events", json={"name": "Probe Alt-LAN", "status": "registration_open", "visibility": "public",
                                                   "has_registration": True, "start_date": (now_utc() + timedelta(days=20)).isoformat()})
    assert created.status_code == 200, created.text
    old = await legacy_google(flow, "event")
    flow.act_as(old)
    url = f"/api/events/{created.json()['id']}/registrations"
    refused = await flow.post(url, json={"companion_count": 0})
    assert (refused.status_code, refused.json()["detail"]) == (409, CHOOSE_FIRST)

    await choose(flow, old)
    accepted = await flow.post(url, json={"companion_count": 0})
    assert accepted.status_code == 200, accepted.text


@pytest.mark.asyncio
async def test_liga_anmeldung_erst_nach_der_wahl(flow):
    from league_solo_world import solo_application_world, submit_person

    world = await solo_application_world(flow)
    player = world["players"][0]
    await flow.db.users.update_one({"id": player["id"]}, {"$set": {"auth_provider": "google", "username": "Alt_liga"}})
    player = await stored(flow, player["id"])
    refused = await submit_person(flow, world, player)
    assert (refused.status_code, refused.json()["detail"]) == (409, CHOOSE_FIRST)

    await choose(flow, player)
    accepted = await submit_person(flow, world, player)
    assert accepted.status_code == 200, accepted.text
