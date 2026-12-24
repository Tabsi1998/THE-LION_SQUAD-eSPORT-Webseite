"""Löwen-Rahmen überall gleich (#2753): /auth/me und die Chatliste tragen Level und Prestige.

Kopf, Seitenleiste der Einstellungen und die Chatliste zeigen den Rahmen als Ring in Rangfarbe mit Level-Zahl. Dafür
reicht ein Blick in ``user_xp``. Die Chatliste nennt das Level nur, wo sie auch Name und Bild zeigt.
"""
import pathlib
import sys

import pytest
import pytest_asyncio

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

from flow_harness import make_flow, new_id  # noqa: E402
from models import now_utc  # noqa: E402
from services.levels import level_for_xp  # noqa: E402


@pytest_asyncio.fixture
async def flow():
    instance, shutdown = make_flow()
    try:
        yield instance
    finally:
        await shutdown()


@pytest.mark.asyncio
async def test_me_carries_level_and_prestige(flow):
    neon = await flow.add_user(name="NeonFalke")
    await flow.db.user_xp.insert_one({"user_id": neon["id"], "total": 99999, "prestige": 2})
    flow.act_as(neon)
    response = await flow.get("/api/auth/me")
    assert response.status_code == 200, response.text
    # Der Tagesbonus für die Anmeldung kommt vorher dazu.
    bonus = (await flow.db.user_xp.find_one({"user_id": neon["id"]}))["total"] - 99999
    assert response.json()["achievement_level"] == {"level": level_for_xp(99999 + bonus, 2), "prestige": 2}


@pytest.mark.asyncio
async def test_me_without_xp_is_level_one(flow):
    kiwi = await flow.add_user(name="KiwiKomet")
    flow.act_as(kiwi)
    response = await flow.get("/api/auth/me")
    assert response.status_code == 200, response.text
    assert response.json()["achievement_level"] == {"level": 1, "prestige": 0}


@pytest.mark.asyncio
async def test_direct_chat_carries_level_of_partner(flow):
    neon = await flow.add_user(name="NeonFalke")
    luna = await flow.add_user(name="LunaByte")
    await flow.db.users.update_one({"id": luna["id"]}, {"$set": {"privacy_public_profile": True}})
    await flow.db.user_xp.insert_one({"user_id": luna["id"], "total": 5000, "prestige": 1})
    await flow.db.direct_messages.insert_one({"id": new_id(), "sender_id": luna["id"], "recipient_id": neon["id"], "message": "gg!", "created_at": now_utc().isoformat()})
    flow.act_as(neon)
    response = await flow.get("/api/chats")
    assert response.status_code == 200, response.text
    item = next(i for i in response.json()["items"] if i["kind"] == "direct")
    assert (item["level"], item["prestige"]) == (level_for_xp(5000, 1), 1)
    assert item["level"] > 1


@pytest.mark.asyncio
async def test_private_profile_without_contact_shows_no_level(flow):
    neon = await flow.add_user(name="NeonFalke")
    ghost = await flow.add_user(name="StilleEule")
    await flow.db.users.update_one({"id": ghost["id"]}, {"$set": {"privacy_public_profile": False}})
    await flow.db.user_xp.insert_one({"user_id": ghost["id"], "total": 5000, "prestige": 0})
    # Nur Neon hat geschrieben - die stille Eule ist für Neon kein Kontakt.
    await flow.db.direct_messages.insert_one({"id": new_id(), "sender_id": neon["id"], "recipient_id": ghost["id"], "message": "Hallo?", "created_at": now_utc().isoformat()})
    flow.act_as(neon)
    response = await flow.get("/api/chats")
    assert response.status_code == 200, response.text
    item = next(i for i in response.json()["items"] if i["kind"] == "direct")
    assert "level" not in item
