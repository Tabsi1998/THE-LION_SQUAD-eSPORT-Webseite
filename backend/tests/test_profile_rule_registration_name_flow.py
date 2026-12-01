"""Der Name einer Einzelanmeldung (#2700, Entscheidung 01.12.): Vorgabe ist der Benutzername, nie der Anzeigename.

Turnier (Website, App, Event „Mitspielen“ und Discord laufen über ``self_register``), Event-Anmeldung und Solo-Liga tragen
ohne eigenen Namen den Benutzernamen. Bestehende Anmeldungen bleiben, wie sie sind. In der öffentlichen Liste der
Anmeldungen steht der Anzeigename des Kontos nur bei gelistetem Profil, für die Person selbst und für die Leitung.

Alle Namen sind erfunden.
"""
import pathlib
import sys
from datetime import timedelta

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def person(flow, name: str, *, public: bool = False, **fields) -> dict:
    user = await flow.add_user(role="player", name=f"Probe {name}")
    fields = {"privacy_public_profile": public, "username": f"anmeldegamer-{name}", "display_name": f"Anmeldeklarname {name}", **fields}
    await flow.db.users.update_one({"id": user["id"]}, {"$set": fields})
    user.update(fields)
    return user


async def cup(flow, admin) -> dict:
    flow.act_as(admin)
    if not await flow.db.games.find_one({"id": "g-anmelde"}):
        await flow.db.games.insert_one({"id": "g-anmelde", "name": "Probe Spiel", "slug": "probe-spiel"})
    response = await flow.post("/api/tournaments", json={
        "title": "Probe Anmeldecup", "game_id": "g-anmelde", "status": "registration_open", "visibility": "public", "is_public": True,
        "format": "single_elim", "team_mode": "solo", "team_size": 1, "max_participants": 8,
        "start_date": (now_utc() + timedelta(days=20)).isoformat()})
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.asyncio
async def test_turnier_einzelanmeldung_traegt_den_benutzernamen(flow):
    admin = await flow.add_staff("Probe Leitung")
    tournament = await cup(flow, admin)
    player = await person(flow, "spielt")
    flow.act_as(player)
    res = await flow.post(f"/api/tournaments/{tournament['id']}/register", json={"accept_rules": True, "accept_privacy": True})
    assert res.status_code == 200, res.text
    stored = await flow.db.tournament_registrations.find_one({"tournament_id": tournament["id"], "user_id": player["id"]}, {"_id": 0})
    assert (stored["display_name"], stored["ingame_name"]) == (player["username"], player["username"]), "Vorgabe ist der Benutzername"

    # Die Leitung trägt jemanden ohne Namen ein: ebenfalls der Benutzername.
    other = await person(flow, "eingetragen")
    flow.act_as(admin)
    added = await flow.post(f"/api/tournaments/{tournament['id']}/registrations", json={"user_id": other["id"], "status": "approved"})
    assert added.status_code == 200, added.text
    stored = await flow.db.tournament_registrations.find_one({"tournament_id": tournament["id"], "user_id": other["id"]}, {"_id": 0})
    assert stored["display_name"] == other["username"]


@pytest.mark.asyncio
async def test_der_anzeigename_als_startname_wird_zum_benutzernamen(flow):
    """Die App schickt bis zu ihrem nächsten Paket den Anzeigenamen als Startnamen mit (Entscheidung Runde 4): Ist er
    gleich dem Anzeigenamen und nicht gleich dem Benutzernamen, speichert der Server den Benutzernamen. Ein bewusst anderer
    Name bleibt."""
    admin = await flow.add_staff("Probe Leitung")
    tournament = await cup(flow, admin)
    cases = {
        "app": ("Anmeldeklarname app", "anmeldegamer-app"),
        "leerzeichen": ("  anmeldeklarname LEERZEICHEN ", "anmeldegamer-leerzeichen"),
        "eigen": ("Probe Startname", "Probe Startname"),
        "benutzer": ("anmeldegamer-benutzer", "anmeldegamer-benutzer"),
    }
    expected, stored = {}, {}
    for key, (sent, wanted) in cases.items():
        player = await person(flow, key)
        flow.act_as(player)
        res = await flow.post(f"/api/tournaments/{tournament['id']}/register",
                              json={"accept_rules": True, "accept_privacy": True, "ingame_name": sent})
        assert res.status_code == 200, res.text
        row = await flow.db.tournament_registrations.find_one({"tournament_id": tournament["id"], "user_id": player["id"]}, {"_id": 0})
        expected[key], stored[key] = wanted, row["ingame_name"]
    assert stored == expected


@pytest.mark.asyncio
async def test_bestehende_anmeldungen_bleiben_und_fremde_lesen_keinen_anzeigenamen(flow):
    """Bestehende Anmeldungen bleiben unverändert. Fremde bekommen in der Liste nur den Namen der Anmeldung - das Konto
    (``user`` mit Anzeigename) nur die Person selbst und die Leitung."""
    admin = await flow.add_staff("Probe Leitung")
    tournament = await cup(flow, admin)
    hidden = await person(flow, "privat")
    old_name = f"Alter Startname {hidden['username']}"
    await flow.db.tournament_registrations.insert_one({
        "id": new_id(), "tournament_id": tournament["id"], "user_id": hidden["id"], "status": "approved", "registration_type": "solo",
        "display_name": old_name, "ingame_name": "Alt", "created_at": now_utc().isoformat()})
    url = f"/api/tournaments/{tournament['id']}/registrations"
    for label, viewer in (("anonym", None), ("fremd", await person(flow, "zaungast", public=True))):
        flow.act_as(viewer)
        res = await flow.get(url)
        assert res.status_code == 200, res.text
        assert [row["display_name"] for row in res.json()] == [old_name], f"{label}: bestehende Anmeldung unverändert"
        assert hidden["display_name"] not in res.text and hidden["id"] not in res.text, label
    for label, viewer in (("selbst", hidden), ("leitung", admin)):
        flow.act_as(viewer)
        rows = (await flow.get(url)).json()
        assert rows[0]["display_name"] == old_name and rows[0]["user"]["display_name"] == hidden["display_name"], label


@pytest.mark.asyncio
async def test_event_anmeldung_traegt_den_benutzernamen(flow):
    admin = await flow.add_staff("Probe Leitung")
    flow.act_as(admin)
    created = await flow.post("/api/events", json={"name": "Probe Anmelde-LAN", "status": "registration_open", "visibility": "public",
                                                   "has_registration": True, "start_date": (now_utc() + timedelta(days=20)).isoformat()})
    assert created.status_code == 200, created.text
    player = await person(flow, "kommt")
    flow.act_as(player)
    res = await flow.post(f"/api/events/{created.json()['id']}/registrations", json={"companion_count": 0})
    assert res.status_code == 200, res.text
    stored = await flow.db.event_registrations.find_one({"event_id": created.json()["id"], "user_id": player["id"]}, {"_id": 0})
    assert stored["display_name"] == player["username"]


@pytest.mark.asyncio
async def test_solo_liga_antrag_traegt_den_benutzernamen(flow):
    from league_solo_world import solo_application_world, submitted_person

    w = await solo_application_world(flow)
    player = w["players"][0]
    await flow.db.users.update_one({"id": player["id"]}, {"$set": {"username": "ligagamer-a", "display_name": "Ligaklarname A"}})
    player.update(username="ligagamer-a", display_name="Ligaklarname A")
    answer = await submitted_person(flow, w, player)
    stored = await flow.db.league_applications.find_one({"id": answer["id"]}, {"_id": 0})
    assert stored["display_name"] == "ligagamer-a"
