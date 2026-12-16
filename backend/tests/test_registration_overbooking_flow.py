"""Überbuchen nur mit Rückfrage (#2904, Generaltest 2).

Die Turnierleitung konnte über „Teilnehmer hinzufügen“ ohne Hinweis über die Höchstzahl hinaus eintragen - öffentlich stand
dann „33 von 32 angemeldet“. Jetzt lehnt der Server einen aktiven Platz über der Höchstzahl mit ``tournament_full`` ab;
bewusst (``allow_overbooking``) geht es weiter, die Warteliste und ein Ersatz für „Nicht erschienen“ brauchen keinen Platz.
Dasselbe gilt im Check-in-Dienst (#2938).
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


async def full_tournament(flow) -> dict:
    tournament, _users, registrations = await flow.with_participants(2, status="registration_open")
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"max_participants": 2}})
    flow.act_as(await flow.add_staff())
    return tournament, registrations


async def add(flow, tournament: dict, name: str, **extra):
    user = await flow.add_user(name=name)
    return await flow.post(f"/api/tournaments/{tournament['id']}/registrations", json={"user_id": user["id"], **extra})


async def active_count(flow, tournament: dict) -> int:
    return await flow.db.tournament_registrations.count_documents(
        {"tournament_id": tournament["id"], "status": {"$in": ["pending", "approved", "checked_in"]}})


@pytest.mark.asyncio
async def test_voll_lehnt_ohne_rueckfrage_ab(flow):
    tournament, _ = await full_tournament(flow)
    response = await add(flow, tournament, "Dritter")
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "tournament_full"
    assert (detail["taken"], detail["limit"]) == (2, 2)
    assert "2 von 2" in detail["message"]
    assert await active_count(flow, tournament) == 2


@pytest.mark.asyncio
async def test_bewusst_ueberbuchen_geht(flow):
    tournament, _ = await full_tournament(flow)
    response = await add(flow, tournament, "Dritter", allow_overbooking=True)
    assert response.status_code == 200, response.text
    assert await active_count(flow, tournament) == 3


@pytest.mark.asyncio
async def test_warteliste_braucht_keinen_platz(flow):
    tournament, _ = await full_tournament(flow)
    response = await add(flow, tournament, "Wartend", status="waitlist")
    assert response.status_code == 200, response.text
    assert response.json()["registration"]["status"] == "waitlist"


@pytest.mark.asyncio
async def test_mit_freiem_platz_keine_rueckfrage(flow):
    tournament, _ = await full_tournament(flow)
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"max_participants": 3}})
    response = await add(flow, tournament, "Dritter")
    assert response.status_code == 200, response.text


# Zweiter Weg (#2904, Abnahme): der Statuswechsel Warteliste → Bestätigt überbuchte ohne Rückfrage.
async def waiting(flow, tournament: dict) -> dict:
    response = await add(flow, tournament, "Wartend", status="waitlist")
    assert response.status_code == 200, response.text
    return response.json()["registration"]


async def set_status(flow, tournament: dict, reg: dict, status: str, **extra):
    return await flow.patch(f"/api/tournaments/{tournament['id']}/registrations/{reg['id']}", json={"status": status, **extra})


@pytest.mark.asyncio
async def test_status_warteliste_zu_bestaetigt_voll_fragt_nach(flow):
    tournament, _ = await full_tournament(flow)
    reg = await waiting(flow, tournament)
    response = await set_status(flow, tournament, reg, "approved")
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "tournament_full"
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0, "status": 1})
    assert stored["status"] == "waitlist"
    assert await active_count(flow, tournament) == 2


@pytest.mark.asyncio
async def test_status_warteliste_zu_bestaetigt_bewusst(flow):
    tournament, _ = await full_tournament(flow)
    reg = await waiting(flow, tournament)
    response = await set_status(flow, tournament, reg, "approved", allow_overbooking=True)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert "allow_overbooking" not in stored
    assert await active_count(flow, tournament) == 3


@pytest.mark.asyncio
async def test_status_innerhalb_der_aktiven_braucht_keinen_platz(flow):
    tournament, registrations = await full_tournament(flow)
    response = await set_status(flow, tournament, registrations[0], "checked_in")
    assert response.status_code == 200, response.text


@pytest.mark.asyncio
async def test_status_mit_freiem_platz_keine_rueckfrage(flow):
    tournament, _ = await full_tournament(flow)
    reg = await waiting(flow, tournament)
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"max_participants": 3}})
    response = await set_status(flow, tournament, reg, "approved")
    assert response.status_code == 200, response.text


# Dritter Weg (#2938): der Check-in-Dienst setzte Warteliste → Bestätigt ohne Rückfrage über die Höchstzahl.
async def checkin(flow, tournament: dict, reg: dict, status: str, **extra):
    return await flow.post(f"/api/tournaments/{tournament['id']}/registrations/{reg['id']}/checkin",
                           json={"status": status, **extra})


@pytest.mark.asyncio
@pytest.mark.parametrize("start", ["waitlist", "rejected"])
async def test_check_in_dienst_voll_fragt_nach(flow, start):
    tournament, _ = await full_tournament(flow)
    reg = await waiting(flow, tournament)
    if start != "waitlist":
        await flow.db.tournament_registrations.update_one({"id": reg["id"]}, {"$set": {"status": start}})
    response = await checkin(flow, tournament, reg, "approved")
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "tournament_full"
    assert (detail["taken"], detail["limit"]) == (2, 2)
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0, "status": 1})
    assert stored["status"] == start
    assert await active_count(flow, tournament) == 2


@pytest.mark.asyncio
async def test_check_in_dienst_bewusst_ueberbuchen(flow):
    tournament, _ = await full_tournament(flow)
    reg = await waiting(flow, tournament)
    response = await checkin(flow, tournament, reg, "approved", allow_overbooking=True)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "approved"
    stored = await flow.db.tournament_registrations.find_one({"id": reg["id"]}, {"_id": 0})
    assert "allow_overbooking" not in stored
    assert await active_count(flow, tournament) == 3


@pytest.mark.asyncio
async def test_check_in_dienst_nur_echtes_ja_ueberbucht(flow):
    """Nur ``true`` zählt als „Trotzdem eintragen“ - ein Text wie "false" überbucht nicht."""
    tournament, _ = await full_tournament(flow)
    reg = await waiting(flow, tournament)
    response = await checkin(flow, tournament, reg, "approved", allow_overbooking="false")
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "tournament_full"


@pytest.mark.asyncio
async def test_check_in_dienst_mit_freiem_platz_und_unter_aktiven_ohne_rueckfrage(flow):
    tournament, registrations = await full_tournament(flow)
    response = await checkin(flow, tournament, registrations[0], "checked_in")
    assert response.status_code == 200, response.text
    reg = await waiting(flow, tournament)
    await flow.db.tournaments.update_one({"id": tournament["id"]}, {"$set": {"max_participants": 3}})
    response = await checkin(flow, tournament, reg, "approved")
    assert response.status_code == 200, response.text
